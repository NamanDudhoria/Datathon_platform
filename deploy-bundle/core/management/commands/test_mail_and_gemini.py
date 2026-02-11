"""
Test mail sending and Gemini connectivity.
Usage:
  python manage.py test_mail_and_gemini
  python manage.py test_mail_and_gemini --email your@email.com
"""
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Test email delivery and Gemini API connection."

    def add_arguments(self, parser):
        parser.add_argument(
            "--email",
            type=str,
            default="",
            help="Email address to send the test message to (default: FROM address).",
        )

    def handle(self, *args, **options):
        to_email = (options["email"] or "").strip() or getattr(settings, "EMAIL_HOST_USER", "")
        if not to_email:
            self.stdout.write(self.style.ERROR("No recipient. Set --email or EMAIL_HOST_USER."))
            return

        # --- Test 1: Email ---
        self.stdout.write("Testing mail...")
        try:
            send_mail(
                subject="[Datathon] Mail test — IIFT Kolkata | Momentum",
                message="This is a test email from the Datathon platform. If you see this, mail sending works.",
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "ief@iift.edu"),
                recipient_list=[to_email],
                fail_silently=False,
            )
            self.stdout.write(self.style.SUCCESS(f"Mail sent to {to_email}."))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Mail failed: {e}"))
        else:
            self.stdout.write("")

        # --- Test 2: Gemini, then Groq fallback ---
        self.stdout.write("Testing Gemini...")
        gemini_ok = False
        api_key = getattr(settings, "GEMINI_API_KEY", None)
        if api_key:
            try:
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", category=FutureWarning)
                    import google.generativeai as genai
                genai.configure(api_key=api_key)
                model_name = getattr(settings, "GEMINI_MODEL", "gemini-2.0-flash")
                model = genai.GenerativeModel(model_name)
                response = model.generate_content("Reply with exactly: OK")
                text = (response.text or "").strip()
                if "OK" in text.upper() or text:
                    self.stdout.write(self.style.SUCCESS(f"Gemini OK. Response: {text[:80]}"))
                    gemini_ok = True
                else:
                    self.stdout.write(self.style.WARNING(f"Gemini replied but no OK: {text[:80]}"))
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"Gemini failed: {e}"))
                if "429" in str(e) or "quota" in str(e).lower():
                    self.stdout.write(
                        self.style.WARNING(
                            "Quota/rate limit. Flag scoring will use Groq if GROQ_API_KEY is set."
                        )
                    )
        else:
            self.stdout.write(self.style.WARNING("GEMINI_API_KEY not set."))

        if not gemini_ok and getattr(settings, "GROQ_API_KEY", None):
            self.stdout.write("Trying Groq (free fallback)...")
            from flags.validators import _score_with_groq, _get_dataset_context
            score, fb = _score_with_groq(
                api_key=settings.GROQ_API_KEY,
                flag_code="problem_statement",
                flag_name="Problem Statement",
                rubric="Score 0-10; reply with number then one sentence.",
                dataset_context=_get_dataset_context(),
                payload={"test": "ok"},
            )
            if score is not None:
                self.stdout.write(self.style.SUCCESS(f"Groq OK. Score: {score}, feedback: {fb[:60]}..."))
            else:
                self.stdout.write(self.style.ERROR(f"Groq failed: {fb}"))
        elif not gemini_ok:
            self.stdout.write(
                self.style.WARNING("Set GROQ_API_KEY (free at https://console.groq.com) to use fallback scoring.")
            )
