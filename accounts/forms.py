import os
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.db import models
from PIL import Image, UnidentifiedImageError
from .models import LandlordApplication, User


def validate_verification_file(upload):
    if not upload:
        return upload
    extension = os.path.splitext(upload.name)[1].lower()
    if extension not in {".pdf", ".jpg", ".jpeg", ".png"}:
        raise forms.ValidationError("Upload a PDF, JPG or PNG document.")
    if upload.size > 5 * 1024 * 1024:
        raise forms.ValidationError("Each document must be 5 MB or smaller.")
    try:
        if extension == ".pdf":
            header = upload.read(5)
            upload.seek(0)
            if header != b"%PDF-":
                raise forms.ValidationError("The uploaded file is not a valid PDF.")
        else:
            image = Image.open(upload)
            image.verify()
            upload.seek(0)
    except (UnidentifiedImageError, OSError, ValueError):
        raise forms.ValidationError("The uploaded image is invalid.")
    return upload


class RegistrationForm(UserCreationForm):
    role = forms.ChoiceField(
        choices=((User.Role.STUDENT, "Student"), (User.Role.LANDLORD, "Landlord")),
    )
    national_id = forms.CharField(max_length=30, required=False, label="National ID number")
    hostel_name = forms.CharField(max_length=150, required=False, label="Hostel name")
    county = forms.CharField(max_length=100, required=False)
    location = forms.CharField(max_length=200, required=False)
    ownership_information = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    identity_document = forms.FileField(required=False)
    ownership_document = forms.FileField(required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone", "role")

    def clean_identity_document(self):
        return validate_verification_file(self.cleaned_data.get("identity_document"))

    def clean_ownership_document(self):
        return validate_verification_file(self.cleaned_data.get("ownership_document"))

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("role") == User.Role.LANDLORD:
            required_fields = {
                "national_id": "National ID number",
                "hostel_name": "Hostel name",
                "county": "County",
                "location": "Town or location",
                "ownership_information": "Property ownership or authorization information",
                "identity_document": "Identity document",
                "ownership_document": "Ownership or authorization document",
            }
            for field_name, label in required_fields.items():
                if not cleaned_data.get(field_name):
                    self.add_error(field_name, f"{label} is required for landlord applications.")
        return cleaned_data


class LandlordApplicationForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in (
            "national_id",
            "hostel_name",
            "county",
            "location",
            "ownership_information",
        ):
            self.fields[field_name].required = True
        for field_name in ("identity_document", "ownership_document"):
            self.fields[field_name].required = not bool(getattr(self.instance, field_name))

    class Meta:
        model = LandlordApplication
        fields = (
            "national_id",
            "hostel_name",
            "county",
            "location",
            "ownership_information",
            "identity_document",
            "ownership_document",
        )
        labels = {"national_id": "National ID number"}
        widgets = {
            "ownership_information": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_identity_document(self):
        return validate_verification_file(self.cleaned_data.get("identity_document"))

    def clean_ownership_document(self):
        return validate_verification_file(self.cleaned_data.get("ownership_document"))


class LandlordReviewForm(forms.Form):
    class Action(models.TextChoices):
        APPROVE = "approve", "Approve"
        REJECT = "reject", "Dismiss landlord request"
        REQUEST_INFORMATION = "request_information", "Request more information"
        SUSPEND = "suspend", "Suspend access"

    action = forms.ChoiceField(choices=Action.choices)
    note = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="Reason or information required",
    )

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("action") in {
            self.Action.REJECT,
            self.Action.REQUEST_INFORMATION,
        } and not cleaned_data.get("note", "").strip():
            self.add_error("note", "Provide a reason or explain what information is needed.")
        return cleaned_data
