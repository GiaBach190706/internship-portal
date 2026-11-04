import re

from django import forms
from django.core.exceptions import ValidationError
from django.templatetags.static import static
from django.utils import timezone

from .models import Category, Company, Job, Skill, grouped_skill_choices

MAX_SELECTED_CATEGORIES = 3


def category_choice_field(label, help_text, required=False):
    return forms.ModelMultipleChoiceField(
        label=label,
        queryset=Category.objects.all(),
        required=required,
        widget=forms.CheckboxSelectMultiple,
        help_text=help_text,
    )


def validate_category_count(categories):
    if len(categories) > MAX_SELECTED_CATEGORIES:
        raise ValidationError(
            f'Chỉ chọn tối đa {MAX_SELECTED_CATEGORIES} lĩnh vực.',
        )
    return categories


class SkillInputMixin(forms.Form):
    """Hiển thị kỹ năng theo nhóm và cho phép nhập thêm kỹ năng chưa có trong danh sách."""

    MAX_NEW_SKILLS = 10
    MAX_SKILL_LENGTH = 50

    new_skills = forms.CharField(
        label='Kỹ năng khác',
        required=False,
        max_length=500,
        help_text='Không thấy kỹ năng của bạn? Nhập thêm, phân cách bằng dấu phẩy. VD: Kế toán thuế, Photoshop',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['skills'].choices = grouped_skill_choices()

    def clean_new_skills(self):
        names = []
        seen = set()
        for raw_name in re.split(r'[,;\n]', self.cleaned_data.get('new_skills', '')):
            name = ' '.join(raw_name.split())
            if not name or name.casefold() in seen:
                continue
            if len(name) > self.MAX_SKILL_LENGTH:
                raise ValidationError(
                    f'Mỗi kỹ năng tối đa {self.MAX_SKILL_LENGTH} ký tự.',
                )
            seen.add(name.casefold())
            names.append(name)

        if len(names) > self.MAX_NEW_SKILLS:
            raise ValidationError(
                f'Chỉ thêm tối đa {self.MAX_NEW_SKILLS} kỹ năng mỗi lần.',
            )
        return names

    def new_skill_objects(self):
        skills = []
        for name in self.cleaned_data.get('new_skills', []):
            skill = Skill.objects.filter(name__iexact=name).first()
            if skill is None:
                skill = Skill.objects.create(name=name)
            skills.append(skill)
        return skills


class CompanyForm(forms.ModelForm):
    MAX_LOGO_SIZE = 2 * 1024 * 1024
    ALLOWED_LOGO_FORMATS = {'JPEG', 'PNG', 'WEBP'}

    class Meta:
        model = Company
        fields = (
            'name',
            'logo',
            'industries',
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

    industries = category_choice_field(
        'Lĩnh vực hoạt động',
        f'Chọn tối đa {MAX_SELECTED_CATEGORIES} lĩnh vực chính của công ty.',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['company_size'].choices = [
            ('', 'Chọn quy mô'),
            *Company.Size.choices,
        ]
        self.fields['website'].widget.attrs['placeholder'] = 'https://congty.vn'
        self.fields['location'].widget.attrs.update({
            'data-suggest': static('portal/data/provinces.json'),
            'autocomplete': 'off',
            'placeholder': 'VD: Hà Nội',
        })
        self.fields['address'].widget.attrs['placeholder'] = 'Số nhà, đường, phường/xã...'

    def clean_industries(self):
        return validate_category_count(self.cleaned_data['industries'])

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


class CompanyOnboardingForm(CompanyForm):
    """Bước onboarding của nhà tuyển dụng: bổ sung các thông tin còn thiếu khi đăng ký."""

    industries = None

    class Meta(CompanyForm.Meta):
        fields = (
            'logo',
            'description',
            'website',
            'company_size',
            'location',
            'address',
        )


class JobForm(SkillInputMixin, forms.ModelForm):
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

    def _save_m2m(self):
        super()._save_m2m()
        self.instance.skills.add(*self.new_skill_objects())
