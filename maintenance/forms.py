from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import MaintenanceWindow


class SiteDateTimeInput(forms.DateTimeInput):
    input_type = 'datetime-local'
    format = '%Y-%m-%dT%H:%M'


class MaintenanceWindowForm(forms.ModelForm):
    start_at = forms.DateTimeField(
        label='Start time',
        input_formats=('%Y-%m-%dT%H:%M',),
        widget=SiteDateTimeInput(),
        help_text='',
    )
    end_at = forms.DateTimeField(
        label='End time (optional)',
        required=False,
        input_formats=('%Y-%m-%dT%H:%M',),
        widget=SiteDateTimeInput(),
        help_text='Optional. Leave blank for open-ended maintenance.',
    )

    class Meta:
        model = MaintenanceWindow
        fields = ('title', 'message', 'start_at', 'end_at')
        widgets = {
            'title': forms.TextInput(attrs={'maxlength': 160}),
            'message': forms.Textarea(attrs={'rows': 4, 'maxlength': 2000}),
        }


class StartNowForm(forms.Form):
    title = forms.CharField(max_length=160)
    message = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(attrs={'rows': 4, 'maxlength': 2000}),
    )
    end_at = forms.DateTimeField(
        label='End time (optional)',
        required=False,
        input_formats=('%Y-%m-%dT%H:%M',),
        widget=SiteDateTimeInput(),
        help_text='Optional. Leave blank for open-ended maintenance.',
    )

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get('title') or not cleaned.get('message'):
            return cleaned
        candidate = MaintenanceWindow(
            title=cleaned['title'],
            message=cleaned['message'],
            start_at=timezone.now(),
            end_at=cleaned.get('end_at'),
            status=MaintenanceWindow.Status.ACTIVE,
        )
        try:
            candidate.full_clean()
        except ValidationError as exc:
            for field, errors in exc.message_dict.items():
                form_field = field if field in self.fields else None
                for error in errors:
                    self.add_error(form_field, error)
        return cleaned
