from django import forms
from django.utils import timezone

from .models import Company, Job


class CompanyForm(forms.ModelForm):
    class Meta:
        model = Company
        fields = (
            'name',
            'description',
            'website',
            'location',
            'address',
            'company_size',
        )


class JobForm(forms.ModelForm):
    class Meta:
        model = Job
        fields = (
            'title',
            'category',
            'job_type',
            'work_mode',
            'allowance',
            'skills',
            'description',
            'requirements',
            'location',
            'deadline',
            'is_active',
        )
        widgets = {
            'deadline': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].required = True

    def clean_deadline(self):
        deadline = self.cleaned_data['deadline']
        if self.instance._state.adding and deadline < timezone.localdate():
            raise forms.ValidationError('Hạn nộp không được là ngày trong quá khứ.')
        return deadline
