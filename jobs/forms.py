import json
import re

from django import forms
from django.core.exceptions import ValidationError
from django.templatetags.static import static
from django.utils import timezone

from .certificates import sync_job_certificates
from .classification import match_group
from .models import (
    CATEGORY_SKILL_GROUPS,
    COMMON_SKILL_GROUPS,
    Category,
    Company,
    Job,
    JobGroup,
    Skill,
    grouped_job_group_choices,
    grouped_skill_choices,
)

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


def category_skill_hint_attrs(category_field=None, selected_category_ids=()):
    """Thuộc tính data-* để ô kỹ năng gợi ý trước các kỹ năng hợp với lĩnh vực đang chọn.

    category_field: tên ô lĩnh vực trong cùng form (đọc trực tiếp khi người dùng đổi lựa chọn);
    selected_category_ids: lĩnh vực đã lưu, dùng khi form không có ô lĩnh vực.
    """
    groups = {
        str(pk): [group.label for group in CATEGORY_SKILL_GROUPS[slug]]
        for pk, slug in Category.objects.values_list('pk', 'slug')
        if slug in CATEGORY_SKILL_GROUPS
    }
    attrs = {
        'data-category-groups': json.dumps(groups, ensure_ascii=False),
        'data-common-groups': json.dumps(
            [group.label for group in COMMON_SKILL_GROUPS],
            ensure_ascii=False,
        ),
    }
    if category_field:
        attrs['data-category-field'] = category_field
    if selected_category_ids:
        attrs['data-category-selected'] = json.dumps([str(pk) for pk in selected_category_ids])
    return attrs


class SkillInputMixin(forms.Form):
    """Hiển thị kỹ năng theo nhóm và cho phép nhập thêm kỹ năng chưa có trong danh sách."""

    MAX_NEW_SKILLS = 10
    MAX_SKILL_LENGTH = 50
    # Tên ô lĩnh vực trong cùng form, dùng để gợi ý kỹ năng theo lĩnh vực.
    skill_category_field = None

    new_skills = forms.CharField(
        label='Kỹ năng khác',
        required=False,
        max_length=500,
        help_text='Không thấy kỹ năng của bạn? Nhập thêm, phân cách bằng dấu phẩy. VD: Kế toán thuế, Photoshop',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['skills'].choices = grouped_skill_choices()
        self.fields['skills'].widget.attrs.update(
            category_skill_hint_attrs(
                self.skill_category_field,
                self.saved_skill_categories(),
            ),
        )

    def saved_skill_categories(self):
        """Lĩnh vực đã lưu để gợi ý kỹ năng khi form không có ô chọn lĩnh vực."""
        return []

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
    skill_category_field = 'category'

    class Meta:
        model = Job
        fields = (
            'title',
            'category',
            'group',
            'job_type',
            'work_mode',
            'salary_min',
            'salary_max',
            'skills',
            'experience',
            'education',
            'description',
            'requirements',
            'benefits',
            'location',
            'working_hours',
            'deadline',
            'is_active',
        )
        widgets = {
            'deadline': forms.DateInput(attrs={'type': 'date'}),
            'benefits': forms.Textarea(attrs={
                'rows': 5,
                'placeholder': 'Mỗi quyền lợi một dòng, VD: Phụ cấp ăn trưa, Được đào tạo bài bản...',
            }),
            'working_hours': forms.TextInput(attrs={'placeholder': 'VD: Thứ 2 - Thứ 6 (08:00 - 17:00)'}),
            'location': forms.TextInput(attrs={'placeholder': 'VD: Hà Nội, TP. Hồ Chí Minh'}),
            'salary_min': forms.NumberInput(attrs={'step': 500000, 'placeholder': 'VD: 3000000'}),
            'salary_max': forms.NumberInput(attrs={'step': 500000, 'placeholder': 'VD: 5000000'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].required = True
        group = self.fields['group']
        group.choices = [('', 'Tự gợi ý theo tiêu đề')] + grouped_job_group_choices()
        group.help_text = 'Không bắt buộc. Để trống, hệ thống sẽ tự chọn nhóm phù hợp với tiêu đề tin.'
        group.widget.attrs['data-filter-by'] = 'id_category'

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

        category, group = cleaned_data.get('category'), cleaned_data.get('group')
        if group and category and group.category_id != category.pk:
            self.add_error('group', f'Nhóm "{group.name}" không thuộc ngành nghề {category.name}.')
        elif not group and category and cleaned_data.get('title'):
            slug, group_category = match_group(cleaned_data['title'], category.slug)
            if slug and group_category == category.slug:
                cleaned_data['group'] = JobGroup.objects.filter(slug=slug).first()
        return cleaned_data

    def _save_m2m(self):
        super()._save_m2m()
        self.instance.skills.add(*self.new_skill_objects())
        sync_job_certificates([self.instance])
