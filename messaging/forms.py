from django import forms

from accounts.models import User
from .models import Conversation


class GroupConversationForm(forms.ModelForm):
    participants = forms.ModelMultipleChoiceField(
        queryset=User.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        help_text="Select eligible members. You will be a group administrator.",
    )

    class Meta:
        model = Conversation
        fields = ("name", "description", "group_picture")
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def clean_group_picture(self):
        picture = self.cleaned_data.get("group_picture")
        if picture and picture.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Group pictures must be 5 MB or smaller.")
        return picture

    def clean_participants(self):
        participants = self.cleaned_data["participants"]
        if not participants.exists():
            raise forms.ValidationError("Select at least one other participant.")
        return participants
