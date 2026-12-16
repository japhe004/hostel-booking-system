from django import forms
from django.db import models
from bookings.models import BookingDispute
from properties.models import Hostel, PropertyReport


class HostelReviewForm(forms.Form):
    class Action(models.TextChoices):
        APPROVE = "approve", "Approve listing"
        REJECT = "reject", "Reject listing"
        REQUEST_INFORMATION = "request_information", "Request corrections"

    action = forms.ChoiceField(choices=Action.choices)
    note = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="Review note",
    )

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("action") in {
            self.Action.REJECT,
            self.Action.REQUEST_INFORMATION,
        } and not cleaned_data.get("note", "").strip():
            self.add_error("note", "Provide a reason or list the corrections required.")
        return cleaned_data


class DisputeReviewForm(forms.ModelForm):
    class Meta:
        model = BookingDispute
        fields = ("status", "resolution_note")
        widgets = {"resolution_note": forms.Textarea(attrs={"rows": 3})}


class PropertyReportReviewForm(forms.ModelForm):
    class Meta:
        model = PropertyReport
        fields = ("status", "admin_note")
        widgets = {"admin_note": forms.Textarea(attrs={"rows": 3})}
