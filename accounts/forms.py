import zipfile

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError

from accounts.models import StudentProfile, User
from jobs.forms import SkillInputMixin
from jobs.models import Category, Company, Skill


class RegistrationForm(SkillInputMixin, UserCreationForm):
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
    skills = forms.ModelMultipleChoiceField(
        label='Kỹ năng',
        queryset=Skill.objects.all(),
        required=False,
    )
    company_name = forms.CharField(label='Tên công ty', max_length=255, required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email', 'role')

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get('role')

        if role == User.Role.STUDENT:
            for field in ('full_name', 'school', 'field_of_study'):
                if not cleaned_data.get(field):
                    self.add_error(field, 'Trường này là bắt buộc với sinh viên.')
        elif role == User.Role.EMPLOYER and not cleaned_data.get('company_name'):
            self.add_error('company_name', 'Vui lòng nhập tên công ty.')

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
                profile.skills.set(
                    [*self.cleaned_data['skills'], *self.new_skill_objects()],
                )
            else:
                Company.objects.create(
                    employer=user,
                    name=self.cleaned_data['company_name'],
                )
            self.save_m2m()

        return user


class StudentProfileForm(SkillInputMixin, forms.ModelForm):
    MAX_RESUME_SIZE = 5 * 1024 * 1024
    ALLOWED_RESUME_SIGNATURES = {
        '.pdf': (b'%PDF-',),
        '.doc': (bytes.fromhex('D0CF11E0A1B11AE1'),),
        '.docx': (b'PK\x03\x04',),
    }

    class Meta:
        model = StudentProfile
        fields = (
            'full_name',
            'school',
            'field_of_study',
            'skills',
            'interested_category',
            'resume',
        )
        widgets = {
            'resume': forms.FileInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['interested_category'].queryset = Category.objects.all()
        self.fields['resume'].required = False

    def _save_m2m(self):
        super()._save_m2m()
        self.instance.skills.add(*self.new_skill_objects())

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
