import re
import zipfile

from django import forms
from django.conf import settings
from django.contrib.auth.forms import (
    AuthenticationForm,
    SetPasswordForm,
    UserCreationForm,
)
from django.core.exceptions import ValidationError
from django.templatetags.static import static
from django.utils import timezone

from accounts.models import StudentProfile, User
from jobs.forms import (
    MAX_SELECTED_CATEGORIES,
    SkillInputMixin,
    category_choice_field,
    validate_category_count,
)
from jobs.models import Company, Skill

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

    def clean_email(self):
        from .verification import stale_unverified

        email = self.cleaned_data['email'].strip()
        taken = User.objects.filter(email__iexact=email).exclude(
            pk__in=stale_unverified(email).values('pk'),
        )
        if taken.exists():
            raise ValidationError(
                'Email này đã được dùng cho một tài khoản khác. '
                'Nếu đó là bạn, hãy đăng nhập hoặc dùng "Quên mật khẩu".',
            )
        return email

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
        # Bật xác thực email thì phải bấm link trong email mới đăng nhập được.
        user.email_verified = not settings.REQUIRE_EMAIL_VERIFICATION

        if commit:
            from .verification import stale_unverified

            stale_unverified(user.email).delete()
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

    def save(self, commit=True):
        # File được lưu với tên ngẫu nhiên; giữ tên gốc và thời điểm tải để sinh viên nhận ra CV nào.
        if 'resume' in self.changed_data and self.cleaned_data.get('resume'):
            self.instance.resume_original_name = self.cleaned_data['resume'].name[:255]
            self.instance.resume_uploaded_at = timezone.now()
        return super().save(commit)


CONTACT_FIELDS = ('phone', 'certificates', 'experience')

CONTACT_WIDGETS = {
    'phone': forms.TextInput(attrs={'placeholder': 'VD: 0912 345 678', 'inputmode': 'tel'}),
    'certificates': forms.TextInput(attrs={'placeholder': 'VD: IELTS 6.5, MOS Excel'}),
    'experience': forms.Textarea(attrs={
        'rows': 4,
        'placeholder': 'VD: Cộng tác viên kế toán - Công ty ABC (06/2025 - 09/2025)',
    }),
}


def clean_phone_number(phone):
    """Chỉ giữ số và dấu + đầu; số Việt Nam 10 chữ số (hoặc +84...)."""
    phone = re.sub(r'[\s.\-()]', '', phone or '')
    if phone and not re.fullmatch(r'(\+84|0)\d{9,10}', phone):
        raise ValidationError('Số điện thoại chưa đúng, VD: 0912345678 hoặc +84912345678.')
    return phone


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
            *CONTACT_FIELDS,
            'resume',
        )
        widgets = {**PREFERENCE_WIDGETS, **CONTACT_WIDGETS}
        help_texts = PREFERENCE_HELP_TEXTS

    interested_categories = category_choice_field('Lĩnh vực muốn làm việc', INTERESTS_HELP)

    def clean_phone(self):
        return clean_phone_number(self.cleaned_data.get('phone', ''))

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


class CVReviewForm(forms.Form):
    """Sinh viên chọn những thông tin đọc được từ CV để đưa vào hồ sơ (không tick thì giữ nguyên)."""

    TEXT_FIELDS = (
        ('school', 'Trường'),
        ('field_of_study', 'Ngành học'),
        ('phone', 'Số điện thoại'),
        ('certificates', 'Ngoại ngữ / chứng chỉ'),
        ('experience', 'Kinh nghiệm / hoạt động'),
    )

    def __init__(self, profile, extracted, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.profile = profile
        self.rows = []  # (tên trường, nhãn, giá trị hiện tại) để template hiển thị theo thứ tự

        suggestions = dict(extracted)
        suggestions['certificates'] = ', '.join(extracted.get('certificates') or [])
        for name, label in self.TEXT_FIELDS:
            value = (suggestions.get(name) or '').strip()
            current = getattr(profile, name)
            if not value or value == current:
                continue
            widget = forms.Textarea(attrs={'rows': 4}) if name == 'experience' else forms.TextInput()
            self.fields[name] = forms.CharField(label=label, initial=value, required=False, widget=widget)
            # Ô trống thì đề xuất điền luôn; đã có giá trị khác thì để sinh viên tự quyết.
            self.fields[f'apply_{name}'] = forms.BooleanField(required=False, initial=not current)
            self.rows.append((name, label, current))

        year = extracted.get('academic_year') or ''
        if year in StudentProfile.AcademicYear.values and year != profile.academic_year:
            self.fields['academic_year'] = forms.ChoiceField(
                label='Năm học', choices=StudentProfile.AcademicYear.choices, initial=year, required=False,
            )
            self.fields['apply_academic_year'] = forms.BooleanField(
                required=False, initial=not profile.academic_year,
            )
            self.rows.append(('academic_year', 'Năm học', profile.get_academic_year_display()))

        have = set(profile.skills.values_list('name', flat=True))
        new_skills = Skill.objects.filter(name__in=extracted.get('skills') or []).exclude(name__in=have)
        if new_skills:
            self.fields['skills'] = forms.ModelMultipleChoiceField(
                label='Kỹ năng tìm thấy trong CV',
                queryset=new_skills,
                initial=list(new_skills),
                required=False,
                widget=forms.CheckboxSelectMultiple,
            )

    @property
    def has_suggestions(self):
        return bool(self.fields)

    @property
    def review_rows(self):
        """[(nhãn, ô giá trị, ô tick áp dụng, giá trị hiện tại)] theo thứ tự hiển thị."""
        return [(label, self[name], self[f'apply_{name}'], current) for name, label, current in self.rows]

    def clean_phone(self):
        return clean_phone_number(self.cleaned_data.get('phone', ''))

    def apply(self):
        """Ghi các mục đã tick vào hồ sơ; trả về số mục đã cập nhật."""
        updated = []
        for name, _, _ in self.rows:
            if self.cleaned_data.get(f'apply_{name}') and self.cleaned_data.get(name):
                setattr(self.profile, name, self.cleaned_data[name])
                updated.append(name)
        if updated:
            self.profile.save(update_fields=updated)
        skills = self.cleaned_data.get('skills') or []
        if skills:
            self.profile.skills.add(*skills)
        return len(updated) + (1 if skills else 0)



class LoginForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        'email_unverified': (
            'Tài khoản chưa được kích hoạt. Hãy bấm link xác nhận trong email đăng ký.'
        ),
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if settings.REQUIRE_EMAIL_VERIFICATION and not user.email_verified:
            raise ValidationError(self.error_messages['email_unverified'], code='email_unverified')


class PortalSetPasswordForm(SetPasswordForm):
    def save(self, commit=True):
        # Đặt lại mật khẩu qua link trong email cũng chứng minh email là của người dùng.
        self.user.email_verified = True
        return super().save(commit=commit)
