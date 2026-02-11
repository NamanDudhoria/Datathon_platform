import os

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import render

from core.datathon_schedule import datasets_released

# Allowed competition dataset filenames (whitelist)
ALLOWED_DATASET_FILES = {"train.csv", "transactions_datathon_ready.csv"}


def health(request):
    return JsonResponse({"status": "ok"})


def event_ended(request):
    """Shown when the datathon has ended (7 PM IST). Platform is locked; no re-entry until emergency unlock."""
    return render(request, "core/event_ended.html")


@login_required
def home(request):
    return render(request, "core/home.html")


def _get_achieved_flag_codes(user):
    """Return set of flag codes the user's team has achieved for the active event."""
    from events.models import Event, TeamMembership
    from flags.models import FlagProgress
    event = Event.objects.filter(is_active=True).order_by("-start_at").first()
    achieved_codes = set()
    if event:
        membership = TeamMembership.objects.filter(user=user, team__event=event).select_related("team").first()
        if membership:
            team_member_ids = TeamMembership.objects.filter(team=membership.team).values_list("user_id", flat=True)
            achieved_codes = set(
                FlagProgress.objects.filter(
                    participant_id__in=team_member_ids,
                    flag__event=event,
                    flag__is_active=True,
                ).values_list("flag__code", flat=True)
            )
    return achieved_codes


@login_required
def code_page(request):
    """Code: redirect to Google Colab + download team notebook."""
    return render(request, "core/code.html")


@login_required
def resources(request):
    return render(request, "core/resources.html")


# Short "what you submit" per flag code (for Flags page)
FLAG_SUBMIT_DESCRIPTIONS = {
    "problem_statement": "A short problem statement describing your ML objective and approach.",
    "data_cleaning": "A cleaned feature set suitable for training ML models (or schema/summary).",
    "baseline_signal": "A baseline model performance metric.",
    "transactional_gain": "A comparison showing performance with and without transaction-based features.",
    "behavioral_heterogeneity": "A behavioral statistic derived from transactions.",
    "temporal_awareness": "A comparison or statistic across time periods.",
    "segment_sensitivity": "Segment-wise metrics or analysis.",
    "robustness": "A robustness or stability comparison.",
    "key_insight": "A short explanation of the insight and a numeric/statistical result.",
}


@login_required
def flags_page(request):
    """Flags collection: all flags with per-flag submission forms and unlocked status."""
    from events.models import Event
    from flags.models import Flag
    event = Event.objects.filter(is_active=True).order_by("-start_at").first()
    achieved_codes = _get_achieved_flag_codes(request.user)
    flags = []
    if event:
        for f in Flag.objects.filter(event=event, is_active=True).order_by("order"):
            flags.append({
                "code": f.code,
                "name": f.name,
                "order": f.order,
                "achieved": f.code in achieved_codes,
                "description": FLAG_SUBMIT_DESCRIPTIONS.get(f.code, "Submit your response for this flag."),
            })
    return render(request, "core/flags.html", {"flags": flags, "achieved_codes": achieved_codes})


@login_required
def progress_flags(request):
    """Progress: flag progress tracking (X/9 unlocked)."""
    achieved_codes = _get_achieved_flag_codes(request.user)
    # Sort for consistent display; template shows count and list
    achieved_list = sorted(achieved_codes) if achieved_codes else []
    return render(
        request,
        "core/progress_flags.html",
        {"achieved_codes": achieved_list, "achieved_count": len(achieved_codes), "total_flags": 9},
    )


@login_required
def participant_app(request):
    """Legacy URL; redirect to Code."""
    from django.shortcuts import redirect
    return redirect("code")


@login_required
def dataset_list(request):
    """List competition datasets; available from 9:00 AM IST on 7 Feb 2026."""
    if not datasets_released():
        return render(
            request,
            "core/dataset_list.html",
            {"datasets": [], "release_message": "Datasets release at 9:00 AM IST on 7 February 2026."},
        )
    datasets = [
        {"filename": "train.csv", "label": "Train dataset"},
        {"filename": "transactions_datathon_ready.csv", "label": "Transactions (datathon ready)"},
    ]
    return render(request, "core/dataset_list.html", {"datasets": datasets, "release_message": None})


@login_required
def dataset_download(request, filename):
    """Serve a competition dataset file from 9:00 AM IST on 7 Feb 2026; filename must be in whitelist."""
    if not datasets_released():
        return JsonResponse(
            {"error": "Datasets release at 9:00 AM IST on 7 February 2026."},
            status=403,
        )
    if filename not in ALLOWED_DATASET_FILES:
        raise Http404("Dataset not found.")
    path = os.path.join(settings.DATASET_DIR, filename)
    if not os.path.isfile(path):
        raise Http404("File not found.")
    f = open(path, "rb")
    try:
        return FileResponse(
            f,
            as_attachment=True,
            filename=filename,
            content_type="text/csv",
        )
    except Exception:
        f.close()
        raise
