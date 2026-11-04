import zipfile

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.templatetags.static import static

from accounts.models import StudentProfile, User
from jobs.forms import (
    MAX_SELECTED_CATEGORIES,
    SkillInputMixin,
    category_choice_field,
    validate_category_count,
)
from jobs.models import Company

INTERESTS_HELP = f'Chọn tối đa {MAX_SELECTED_CATEGORIES} lĩnh vực để nhận gợi ý việc làm phù hợp.'


def add_school_suggestions(fields):
    """Gắn danh sách gợi ý trường/ngành; sinh viên vẫn có thể tự nhập nếu không có trong danh sách."""
    fields['school'].widget.attrs.update({
        'data-suggest': static('portal/data/universities.json'),
        'autocomplete': 'off',
        'placeholder': 'Gõ tên hoặc viết tắt, VD: Bách khoa, NEU...',
    })
    fields['field_of_study'].widget.attrs.update({
        'data-suggest': static('portal/data/majors.json'),
        'autocomplete': 'off',
        'placeholder': 'Gõ tên ngành, VD: Kế toán, Marketing...',
    })


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(label='Email')
    role = forms.ChoiceField(
        label='Vai trò',
        choices=(
            (User.Role.STUDENT, 'Sinh viên'),
            (User.Role.EMPLOYER, 'Nhà tuyển dụng'),
        ),
    )
    full_name = forms.CharField(label='Họ tên', max_length=255, required=False)
    school = forms.CharField(label='Trường', max_length=255, required=False)
    field_of_study = forms.CharField(
        label='Ngành học',
        max_length=255,
        required=False,
    )
    interested_categories = category_choice_field('Lĩnh vực muốn làm việc', INTERESTS_HELP)
    company_name = forms.CharField(label='Tên công ty', max_length=255, required=False)
    company_industries = category_choice_field(
        'Lĩnh vực hoạt động',
        f'Chọn tối đa {MAX_SELECTED_CATEGORIES} lĩnh vực chính của công ty.',
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email', 'role')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_school_suggestions(self.fields)

    def clean_interested_categories(self):
        return validate_category_count(self.cleaned_data['interested_categories'])

    def clean_company_industries(self):
        return validate_category_count(self.cleaned_data['company_industries'])

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get('role')

        if role == User.Role.STUDENT:
            for field in ('full_name', 'school', 'field_of_study'):
                if not cleaned_data.get(field):
                    self.add_error(field, 'Trường này là bắt buộc với sinh viên.')
            if (
                'interested_categories' in cleaned_data
                and not cleaned_data['interested_categories']
            ):
                self.add_error(
                    'interested_categories',
                    'Vui lòng chọn ít nhất 1 lĩnh vực.',
                )
        elif role == User.Role.EMPLOYER:
            if not cleaned_data.get('company_name'):
                self.add_error('company_name', 'Vui lòng nhập tên công ty.')
            if (
                'company_industries' in cleaned_data
                and not cleaned_data['company_industries']
            ):
                self.add_error(
                    'company_industries',
                    'Vui lòng chọn ít nhất 1 lĩnh vực hoạt động.',
                )

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.role = self.cleaned_data['role']

        if commit:
            user.save()
            if user.role == User.Role.STUDENT:
                profile = StudentProfile.objects.create(
                    user=user,
                    full_name=self.cleaned_data['full_name'],
                    school=self.cleaned_data['school'],
                    field_of_study=self.cleaned_data['field_of_study'],
                )
                profile.interested_categories.set(
                    self.cleaned_data['interested_categories'],
                )
            else:
                company = Company.objects.create(
                    employer=user,
                    name=self.cleaned_data['company_name'],
                )
                company.industries.set(self.cleaned_data['company_industries'])
            self.save_m2m()

        return user


PREFERENCE_FIELDS = (
    'academic_year',
    'preferred_job_type',
    'preferred_work_mode',
    'preferred_location',
    'expected_salary',
    'available_from',
)

PREFERENCE_WIDGETS = {
    'preferred_location': forms.TextInput(attrs={
        'data-suggest': static('portal/data/provinces.json'),
        'autocomplete': 'off',
        'placeholder': 'VD: Hà Nội, TP. Hồ Chí Minh...',
    }),
    'expected_salary': forms.NumberInput(attrs={
        'step': 500000,
        'min': 0,
        'placeholder': 'VD: 4000000',
    }),
    'available_from': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
    'resume': forms.FileInput(),
}

PREFERENCE_HELP_TEXTS = {
    'expected_salary': 'Để trống nếu bạn chưa có mong muốn cụ thể.',
}


def label_blank_choices(fields):
    """Đổi lựa chọn trống "---------" của các ô chọn thành chữ dễ hiểu."""
    blank_labels = {
        'academic_year': 'Chọn năm học',
        'preferred_job_type': 'Hình thức bất kỳ',
        'preferred_work_mode': 'Chế độ bất kỳ',
    }
    for name, label in blank_labels.items():
        if name in fields:
            fields[name].choices = [('', label), *list(fields[name].choices)[1:]]


class ResumeFieldMixin:
    MAX_RESUME_SIZE = 5 * 1024 * 1024
    ALLOWED_RESUME_SIGNATURES = {
        '.pdf': (b'%PDF-',),
        '.doc': (bytes.fromhex('D0CF11E0A1B11AE1'),),
        '.docx': (b'PK',),
    }

    def clean_resume(self):
        resume = self.cleaned_data.get('resume')
        if (
            not resume
            or isinstance(resume, str)
            or resume == self.instance.resume
        ):
            return resume

        extension = resume.name.rsplit('.', 1)[-1].lower() if '.' in resume.name else ''
        extension = f'.{extension}'
        signatures = self.ALLOWED_RESUME_SIGNATURES.get(extension)
        if signatures is None:
            raise ValidationError('CV chỉ nhận file PDF, DOC hoặc DOCX.')

        if resume.size > self.MAX_RESUME_SIZE:
            raise ValidationError('Kích thước CV không được vượt quá 5 MB.')

        header = resume.read(8)
        resume.seek(0)
        if not any(header.startswith(signature) for signature in signatures):
            raise ValidationError('Nội dung file không khớp với định dạng CV đã chọn.')

        if extension == '.docx':
            try:
                with zipfile.ZipFile(resume) as archive:
                    members = set(archive.namelist())
            except zipfile.BadZipFile as error:
                raise ValidationError(
                    'File DOCX không phải là tài liệu Word hợp lệ.',
                ) from error
            finally:
                resume.seek(0)

            if not {
                '[Content_Types].xml',
                'word/document.xml',
            }.issubset(members):
                raise ValidationError(
                    'File DOCX không phải là tài liệu Word hợp lệ.',
                )

        return resume


class StudentProfileForm(ResumeFieldMixin, SkillInputMixin, forms.ModelForm):
    skill_category_field = 'interested_categories'

    class Meta:
        model = StudentProfile
        fields = (
            'full_name',
            'school',
            'field_of_study',
            'interested_categories',
            'skills',
            *PREFERENCE_FIELDS,
            'resume',
        )
        widgets = PREFERENCE_WIDGETS
        help_texts = PREFERENCE_HELP_TEXTS

    interested_categories = category_choice_field('Lĩnh vực muốn làm việc', INTERESTS_HELP)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['resume'].required = False
        add_school_suggestions(self.fields)
        label_blank_choices(self.fields)

    def clean_interested_categories(self):
        return validate_category_count(self.cleaned_data['interested_categories'])

    def _save_m2m(self):
        super()._save_m2m()
        self.instance.skills.add(*self.new_skill_objects())


class StudentPreferencesForm(forms.ModelForm):
    """Bước 1 của onboarding sinh viên: mong muốn về công việc."""

    class Meta:
        model = StudentProfile
        fields = PREFERENCE_FIELDS
        widgets = PREFERENCE_WIDGETS
        help_texts = PREFERENCE_HELP_TEXTS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        label_blank_choices(self.fields)


class StudentSkillsForm(ResumeFieldMixin, SkillInputMixin, forms.ModelForm):
    """Bước 2 của onboarding sinh viên: kỹ năng và CV."""

    class Meta:
        model = StudentProfile
        fields = ('skills', 'resume')
        widgets = {'resume': forms.FileInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['resume'].required = False

    def saved_skill_categories(self):
        if not self.instance.pk:
            return []
        return list(self.instance.interested_categories.values_list('pk', flat=True))

    def _save_m2m(self):
        super()._save_m2m()
        self.instance.skills.add(*self.new_skill_objects())
