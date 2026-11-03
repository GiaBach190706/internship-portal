import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


def student_resume_upload_to(instance, filename):
    extension = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    suffix = f'.{extension}' if extension else ''
    return f'resumes/{uuid.uuid4().hex}{suffix}'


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
    interested_category = models.ForeignKey(
        'jobs.Category',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='interested_students',
        verbose_name='ngành nghề quan tâm',
    )
    resume = models.FileField(
        'CV',
        upload_to=student_resume_upload_to,
        blank=True,
    )

    class Meta:
        verbose_name = 'hồ sơ sinh viên'
        verbose_name_plural = 'hồ sơ sinh viên'

    def __str__(self):
        return self.full_name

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
