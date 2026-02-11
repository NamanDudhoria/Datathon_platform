from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from events.models import Event, TeamMembership

from .models import Flag, FlagProgress, FlagSubmission
from .validators import evaluate_flag


def get_active_event():
    return Event.objects.filter(is_active=True).order_by("-start_at").first()


def get_user_team(user):
    membership = (
        TeamMembership.objects.filter(user=user)
        .filter(team__event__is_active=True)
        .order_by("-team__event__start_at")
        .select_related("team", "team__event")
        .first()
    )
    return membership.team if membership else None


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def flag_list(request):
    """List flags for the active event."""
    event = get_active_event()
    if not event:
        return Response({"detail": "No active event."}, status=status.HTTP_404_NOT_FOUND)
    flags = Flag.objects.filter(event=event, is_active=True).order_by("order")
    team = get_user_team(request.user)
    progress = {}
    if request.user.is_authenticated and team:
        from events.models import TeamMembership
        team_member_ids = list(TeamMembership.objects.filter(team=team).values_list("user_id", flat=True))
        progress_qs = FlagProgress.objects.filter(
            participant_id__in=team_member_ids,
            flag__event=event,
        ).values_list("flag_id", flat=True).distinct()
        progress = {fid: True for fid in progress_qs}
    out = []
    for f in flags:
        out.append({
            "id": f.id,
            "code": f.code,
            "name": f.name,
            "order": f.order,
            "achieved": progress.get(f.id, False),
        })
    return Response({"flags": out})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def flag_submit(request, code):
    """Submit payload for a flag; evaluate and return result."""
    event = get_active_event()
    if not event:
        return Response({"detail": "No active event."}, status=status.HTTP_404_NOT_FOUND)
    try:
        flag = Flag.objects.get(event=event, code=code, is_active=True)
    except Flag.DoesNotExist:
        return Response({"detail": "Flag not found."}, status=status.HTTP_404_NOT_FOUND)

    payload = request.data if isinstance(request.data, dict) else {}
    team = get_user_team(request.user)

    submission = FlagSubmission.objects.create(
        flag=flag,
        user=request.user,
        team=team,
        payload=payload,
        status=FlagSubmission.Status.PENDING,
    )

    context = {"gemini_api_key": getattr(request, "gemini_api_key", None)}
    config = dict(flag.config or {})
    config["name"] = flag.name
    result = evaluate_flag(flag.code, payload, config, context)

    submission.status = FlagSubmission.Status.PASSED if result.passed else FlagSubmission.Status.FAILED
    submission.score = result.score
    submission.feedback = result.feedback
    submission.evaluated_at = timezone.now()
    submission.save()

    if result.passed:
        FlagProgress.objects.get_or_create(flag=flag, participant=request.user)

    return Response({
        "submission_id": submission.id,
        "passed": result.passed,
        "score": result.score,
        "feedback": result.feedback,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_submissions(request, code=None):
    """List your team's submissions (any member) for a flag or all flags."""
    event = get_active_event()
    if not event:
        return Response({"detail": "No active event."}, status=status.HTTP_404_NOT_FOUND)
    team = get_user_team(request.user)
    if not team:
        return Response({"submissions": []})
    qs = FlagSubmission.objects.filter(team=team, flag__event=event).select_related("flag", "user")
    if code:
        qs = qs.filter(flag__code=code)
    qs = qs.order_by("-created_at")[:50]
    out = [
        {
            "id": s.id,
            "flag_code": s.flag.code,
            "flag_name": s.flag.name,
            "status": s.status,
            "score": s.score,
            "feedback": s.feedback,
            "created_at": s.created_at.isoformat(),
            "submitted_by": s.user.username[:50] if s.user else None,
        }
        for s in qs
    ]
    return Response({"submissions": out})
