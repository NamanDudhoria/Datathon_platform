from django import forms
from django.core.exceptions import ValidationError

from .models import User


class TeamSignupForm(forms.Form):
    team_name = forms.CharField(
        max_length=255,
        label="Team name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. DataNinjas", "class": "form-field"}),
    )
    member1_email = forms.EmailField(label="Member 1 email", widget=forms.EmailInput(attrs={"class": "form-field"}))
    member2_email = forms.EmailField(label="Member 2 email", widget=forms.EmailInput(attrs={"class": "form-field"}))
    member3_email = forms.EmailField(label="Member 3 email", widget=forms.EmailInput(attrs={"class": "form-field"}))
    member4_email = forms.EmailField(label="Member 4 email", widget=forms.EmailInput(attrs={"class": "form-field"}))
    team_password = forms.CharField(
        label="Team password (shared by all members)",
        widget=forms.PasswordInput(attrs={"class": "form-field", "autocomplete": "new-password"}),
        min_length=8,
        help_text="Minimum 8 characters. All 4 members will use this password to sign in.",
    )

    def clean(self):
        data = super().clean()
        emails = [
            data.get("member1_email"),
            data.get("member2_email"),
            data.get("member3_email"),
            data.get("member4_email"),
        ]
        emails = [e.strip().lower() for e in emails if e]
        if len(emails) != 4:
            return data
        if len(set(emails)) != 4:
            raise ValidationError("All four member emails must be different.")
        for email in emails:
            if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
                raise ValidationError(f"The email {email} is already registered. Use a different email or sign in.")
        return data
