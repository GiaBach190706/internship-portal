from django.utils import timezone
from django.db import models
from accounts.models import User
from jobs.models import Job


class Application(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = 'submitted', 'Đã nộp'
        REVIEWING = 'reviewing', 'Đang xét'
        ACCEPTED = 'accepted', 'Chấp nhận'
        REJECTED = 'rejected', 'Từ chối'
        WITHDRAWN = 'withdrawn', 'Đã rút'

    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='applications',
        limit_choices_to={'role': User.Role.STUDENT},
        verbose_name='sinh viên',
    )
    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name='applications',
        verbose_name='tin tuyển dụng',
    )
    status = models.CharField(
        'trạng thái',
        max_length=20,
        choices=Status.choices,
        default=Status.SUBMITTED,
    )
    cover_letter = models.TextField('thư giới thiệu', blank=True)
    internal_note = models.TextField('ghi chú nội bộ', blank=True)
    applied_at = models.DateTimeField('ngày ứng tuyển', auto_now_add=True)
    status_updated_at = models.DateTimeField(
        'cập nhật trạng thái lần cuối',
        default=timezone.now,
    )

    class Meta:
        ordering = ['-applied_at']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'job'],
                name='unique_application_per_student_job',
            ),
        ]
        verbose_name = 'đơn ứng tuyển'
        verbose_name_plural = 'đơn ứng tuyển'

    def __str__(self):
        return f'{self.student} - {self.job}'
