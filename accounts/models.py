import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models

from jobs.choices import JobType, WorkMode


def student_resume_upload_to(instance, filename):
    extension = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    suffix = f'.{extension}' if extension else ''
    return f'resumes/{uuid.uuid4().hex}{suffix}'


def completion_percent(items):
    """Tỉ lệ % các mục đã hoàn thành trong danh sách (nhãn, đã_xong)."""
    if not items:
        return 100
    return round(100 * sum(1 for _, done in items if done) / len(items))


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = 'student', 'Sinh viên'
        EMPLOYER = 'employer', 'Nhà tuyển dụng'
        ADMIN = 'admin', 'Quản trị viên'

    role = models.CharField(
        'vai trò',
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
    )

    def __str__(self):
        return self.username


class StudentProfile(models.Model):
    class AcademicYear(models.TextChoices):
        YEAR_1 = 'year_1', 'Năm 1'
        YEAR_2 = 'year_2', 'Năm 2'
        YEAR_3 = 'year_3', 'Năm 3'
        YEAR_4 = 'year_4', 'Năm 4'
        YEAR_5 = 'year_5', 'Năm 5 trở lên'
        GRADUATED = 'graduated', 'Đã tốt nghiệp'

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='student_profile',
        limit_choices_to={'role': User.Role.STUDENT},
    )
    full_name = models.CharField('họ tên', max_length=255)
    school = models.CharField('trường', max_length=255)
    field_of_study = models.CharField('ngành học', max_length=255)
    skills = models.ManyToManyField(
        'jobs.Skill',
        blank=True,
        related_name='student_profiles',
        verbose_name='kỹ năng',
    )
    interested_categories = models.ManyToManyField(
        'jobs.Category',
        blank=True,
        related_name='interested_profiles',
        verbose_name='lĩnh vực muốn làm việc',
    )
    resume = models.FileField(
        'CV',
        upload_to=student_resume_upload_to,
        blank=True,
    )
    academic_year = models.CharField(
        'năm học',
        max_length=20,
        choices=AcademicYear.choices,
        blank=True,
        default='',
    )
    preferred_job_type = models.CharField(
        'hình thức mong muốn',
        max_length=20,
        choices=JobType.choices,
        blank=True,
        default='',
    )
    preferred_work_mode = models.CharField(
        'chế độ làm việc mong muốn',
        max_length=20,
        choices=WorkMode.choices,
        blank=True,
        default='',
    )
    preferred_location = models.CharField(
        'nơi làm việc mong muốn',
        max_length=255,
        blank=True,
        default='',
    )
    expected_salary = models.PositiveIntegerField(
        'mức lương mong muốn (VNĐ/tháng)',
        null=True,
        blank=True,
    )
    available_from = models.DateField(
        'có thể bắt đầu từ',
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = 'hồ sơ sinh viên'
        verbose_name_plural = 'hồ sơ sinh viên'

    def __str__(self):
        return self.full_name

    def completion_items(self):
        return [
            ('Họ tên', bool(self.full_name)),
            ('Trường', bool(self.school)),
            ('Ngành học', bool(self.field_of_study)),
            ('Năm học', bool(self.academic_year)),
            ('Lĩnh vực muốn làm việc', self.interested_categories.exists()),
            ('Mong muốn công việc', bool(
                self.preferred_job_type
                or self.preferred_work_mode
                or self.preferred_location
            )),
            ('Kỹ năng', self.skills.exists()),
            ('CV (bắt buộc để ứng tuyển)', bool(self.resume)),
        ]

    def completion_percent(self):
        return completion_percent(self.completion_items())

    def save(self, *args, **kwargs):
        previous_resume = None
        if self.pk:
            previous_resume = (
                type(self).objects.filter(pk=self.pk)
                .values_list('resume', flat=True)
                .first()
            )

        super().save(*args, **kwargs)

        if previous_resume and previous_resume != self.resume.name:
            self.resume.storage.delete(previous_resume)
