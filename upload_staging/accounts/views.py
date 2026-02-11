from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.core.mail import send_mail
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from events.models import Event, Team, TeamMembership

from .forms import TeamSignupForm

User = get_user_model()


def _welcome_email_body(team_name: str, member_email: str) -> str:
    return f"""Hello,

Welcome to the Datathon — you're in!

This is an IIFT Kolkata initiative under Momentum. Your team "{team_name}" is all set. All four members can sign in with their registered email and your shared team password.

What's next:
• Sign in at the platform (use this email + your team password).
• Grab the datasets, read the problem, and start exploring.
• Unlock progress flags as you go — we're rooting for you.

Good luck, and have fun.

— IIFT Kolkata Datathon Team | Momentum
"""


@require_http_methods(["GET", "POST"])
def team_signup(request):
    if request.user.is_authenticated:
        return redirect("/")
    event = Event.objects.filter(is_active=True).order_by("-start_at").first()
    if not event:
        return render(
            request,
            "registration/signup_team.html",
            {"form": TeamSignupForm(), "error": "Signup is not yet open. The platform will open team registration once the Datathon event is created (ensure_datathon_event)."},
        )
    if request.method == "POST":
        form = TeamSignupForm(request.POST)
        if form.is_valid():
            team_name = form.cleaned_data["team_name"].strip()
            emails = [
                form.cleaned_data["member1_email"].strip().lower(),
                form.cleaned_data["member2_email"].strip().lower(),
                form.cleaned_data["member3_email"].strip().lower(),
                form.cleaned_data["member4_email"].strip().lower(),
            ]
            password = form.cleaned_data["team_password"]

            team = Team.objects.create(event=event, name=team_name)
            created_users = []
            for i, email in enumerate(emails):
                username = email[:150]  # User.username max_length
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    role=User.Role.PARTICIPANT,
                    is_approved=True,
                )
                TeamMembership.objects.create(
                    team=team,
                    user=user,
                    role=TeamMembership.Role.LEADER if i == 0 else TeamMembership.Role.MEMBER,
                )
                created_users.append((user, email))

            from_email = getattr(settings, "DEFAULT_FROM_EMAIL", None) or getattr(settings, "EMAIL_HOST_USER", "ief@iift.edu")
            for user, email in created_users:
                try:
                    send_mail(
                        subject="Welcome to the Datathon — IIFT Kolkata | Momentum",
                        message=_welcome_email_body(team_name, email),
                        from_email=from_email,
                        recipient_list=[email],
                        fail_silently=True,
                    )
                except Exception:
                    pass

            # Log in the first team member and send them to home
            login(request, created_users[0][0], backend="django.contrib.auth.backends.ModelBackend")
            return redirect("home")
        return render(request, "registration/signup_team.html", {"form": form, "event": event})
    return render(request, "registration/signup_team.html", {"form": TeamSignupForm(), "event": event})


def signup_success(request):
    return render(request, "registration/signup_success.html")
