from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.core.mail import EmailMessage
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from events.models import Event, Team, TeamMembership

from .forms import TeamSignupForm

User = get_user_model()

# Photo to attach to welcome email: put your image here (e.g. datathon_welcome.jpg or .png)
WELCOME_EMAIL_ATTACHMENT_DIR = Path(settings.BASE_DIR) / "core" / "static" / "core" / "email"
WELCOME_EMAIL_ATTACHMENT_NAMES = ("datathon_welcome.jpeg", "datathon_welcome.jpg", "datathon_welcome.png")


def _welcome_email_subject() -> str:
    return "Your weekend plans?? Cancel them. The Sprint is ON!"


def _welcome_email_body(team_name: str, member_email: str) -> str:
    return f"""Welcome to the adventure! Get ready for 10 hours of innovation, collaboration, and data-driven finance - where creativity meets analytical thinking.

This is not just a competition, it's your chance to explore how data and AI can shape the finance of tomorrow. Expect intensity, teamwork, learning, and a touch of adrenaline in one unforgettable weekend.

Your journey starts now:

You're part of team {team_name}, all set with your four members.

Sign in on the platform using your IIFT email + your team password.

Grab the datasets, dive into the problem, and start exploring.

Unlock progress flags as you go! we're rooting for you!

Good luck, have fun, and let the datathon sprint begin!

— IIFT Kolkata Datathon Team | Momentum
"""


def _get_welcome_attachment_path() -> Path | None:
    """Return path to welcome email image if it exists (source dir or STATIC_ROOT after collectstatic)."""
    for base in (WELCOME_EMAIL_ATTACHMENT_DIR,):
        if not base.is_dir():
            continue
        for name in WELCOME_EMAIL_ATTACHMENT_NAMES:
            path = base / name
            if path.is_file():
                return path
    static_root = getattr(settings, "STATIC_ROOT", None)
    if static_root:
        base = Path(static_root) / "core" / "email"
        if base.is_dir():
            for name in WELCOME_EMAIL_ATTACHMENT_NAMES:
                path = base / name
                if path.is_file():
                    return path
    return None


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
            attachment_path = _get_welcome_attachment_path()
            attachment_content = None
            attachment_name = None
            attachment_mimetype = "image/jpeg"
            if attachment_path and attachment_path.is_file():
                try:
                    attachment_content = attachment_path.read_bytes()
                    attachment_name = attachment_path.name
                    if attachment_path.suffix.lower() == ".png":
                        attachment_mimetype = "image/png"
                except OSError:
                    attachment_content = None
            for user, email in created_users:
                try:
                    msg = EmailMessage(
                        subject=_welcome_email_subject(),
                        body=_welcome_email_body(team_name, email),
                        from_email=from_email,
                        to=[email],
                    )
                    if attachment_content and attachment_name:
                        msg.attach(attachment_name, attachment_content, attachment_mimetype)
                    msg.send(fail_silently=True)
                except Exception:
                    pass

            # Log in the first team member and send them to home
            login(request, created_users[0][0], backend="django.contrib.auth.backends.ModelBackend")
            return redirect("home")
        return render(request, "registration/signup_team.html", {"form": form, "event": event})
    return render(request, "registration/signup_team.html", {"form": TeamSignupForm(), "event": event})


def signup_success(request):
    return render(request, "registration/signup_success.html")
