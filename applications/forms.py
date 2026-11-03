from django import forms

from .models import Application


class ApplicationReviewForm(forms.Form):
    status = forms.ChoiceField(label='Trạng thái')
    internal_note = forms.CharField(
        label='Ghi chú nội bộ',
        required=False,
        widget=forms.Textarea(attrs={'rows': 4}),
    )

    def __init__(self, *args, allowed_statuses=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['status'].choices = [
            (status, label)
            for status, label in Application.Status.choices
            if status in allowed_statuses
        ]
