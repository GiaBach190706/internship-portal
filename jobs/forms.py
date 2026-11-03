from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import Company, Job


class CompanyForm(forms.ModelForm):
    MAX_LOGO_SIZE = 2 * 1024 * 1024
    ALLOWED_LOGO_FORMATS = {'JPEG', 'PNG', 'WEBP'}

    class Meta:
        model = Company
        fields = (
            'name',
            'logo',
            'description',
            'website',
            'location',
            'address',
            'company_size',
        )
        widgets = {
            'logo': forms.FileInput(attrs={'accept': 'image/png,image/jpeg,image/webp'}),
        }
        help_texts = {
            'logo': 'Ảnh PNG, JPG hoặc WEBP, tối đa 2 MB. Nên dùng ảnh vuông.',
        }

    def clean_logo(self):
        logo = self.cleaned_data.get('logo')
        if not logo or logo == self.instance.logo:
            return logo

        if logo.size > self.MAX_LOGO_SIZE:
            raise ValidationError('Kích thước logo không được vượt quá 2 MB.')

        image = getattr(logo, 'image', None)
        if image is None or image.format not in self.ALLOWED_LOGO_FORMATS:
            raise ValidationError('Logo chỉ nhận ảnh PNG, JPG hoặc WEBP.')
        return logo


class JobForm(forms.ModelForm):
    class Meta:
        model = Job
        fields = (
            'title',
            'category',
            'job_type',
            'work_mode',
            'salary_min',
            'salary_max',
            'skills',
            'description',
            'requirements',
            'location',
            'deadline',
            'is_active',
        )
        widgets = {
            'deadline': forms.DateInput(attrs={'type': 'date'}),
            'salary_min': forms.NumberInput(attrs={'step': 500000, 'placeholder': 'VD: 3000000'}),
            'salary_max': forms.NumberInput(attrs={'step': 500000, 'placeholder': 'VD: 5000000'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].required = True

    def clean_deadline(self):
        deadline = self.cleaned_data['deadline']
        if self.instance._state.adding and deadline < timezone.localdate():
            raise forms.ValidationError('Hạn nộp không được là ngày trong quá khứ.')
        return deadline

    def clean(self):
        cleaned_data = super().clean()
        salary_min = cleaned_data.get('salary_min')
        salary_max = cleaned_data.get('salary_max')
        if salary_min and salary_max and salary_min > salary_max:
            self.add_error('salary_max', 'Mức lương tối đa phải lớn hơn hoặc bằng mức tối thiểu.')
        return cleaned_data
