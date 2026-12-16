from django import forms
from django.core.exceptions import ValidationError
from .models import Hostel, HostelImage, PropertyReport, Room


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        if isinstance(data, (list, tuple)):
            if len(data) > 10:
                raise ValidationError("Upload no more than 10 hostel photos.")
            cleaned_files = []
            for uploaded_file in data:
                if uploaded_file.size > 5 * 1024 * 1024:
                    raise ValidationError("Each hostel photo must be 5 MB or smaller.")
                cleaned_files.append(super(MultipleImageField, self).clean(uploaded_file))
            return cleaned_files
        return super().clean(data, initial)


class HostelForm(forms.ModelForm):
    images = MultipleImageField(
        required=True,
        label="Hostel photos",
        help_text="Upload 1–10 JPG, PNG or other supported image files, up to 5 MB each.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.images.exists():
            self.fields["images"].required = False

    def clean(self):
        cleaned_data = super().clean()
        category_fields = (
            "bedsitter_count",
            "single_room_count",
            "one_bedroom_count",
            "two_bedroom_count",
        )
        if not any(cleaned_data.get(field_name, 0) for field_name in category_fields):
            self.add_error(None, "Enter a quantity for at least one room category.")
        return cleaned_data

    class Meta:
        model = Hostel
        fields = (
            "name", "description", "county", "town", "physical_location",
            "latitude", "longitude", "nearby_universities", "phone",
            "amenities", "house_rules", "bedsitter_count", "single_room_count",
            "one_bedroom_count", "two_bedroom_count",
        )


class RoomForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = (
            "room_number", "room_type", "bed_count", "available_beds",
            "occupied_beds", "price", "amenities", "is_available",
        )


class PropertyReportForm(forms.ModelForm):
    class Meta:
        model = PropertyReport
        fields = ("reason", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}
