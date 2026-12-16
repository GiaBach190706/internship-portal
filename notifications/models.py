from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Kind(models.TextChoices):
        APPLICATION_SUBMITTED = 'application_submitted', 'Có đơn ứng tuyển mới'
        APPLICATION_WITHDRAWN = 'application_withdrawn', 'Ứng viên rút đơn'
        STATUS_CHANGED = 'status_changed', 'Đơn ứng tuyển đổi trạng thái'
        SAVED_JOB_DEADLINE = 'saved_job_deadline', 'Việc đã lưu sắp hết hạn'

    class Tone(models.TextChoices):
        INFO = 'info', 'Thông tin'
        SUCCESS = 'success', 'Tích cực'
        WARNING = 'warning', 'Cần chú ý'
        DANGER = 'danger', 'Tiêu cực'

    ICONS = {
        Kind.APPLICATION_SUBMITTED: 'bi-person-plus',
        Kind.APPLICATION_WITHDRAWN: 'bi-person-dash',
        Kind.SAVED_JOB_DEADLINE: 'bi-alarm',
    }
    STATUS_ICONS = {
        Tone.SUCCESS: 'bi-check-circle',
        Tone.DANGER: 'bi-x-circle',
    }

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name='người nhận',
    )
    kind = models.CharField('loại', max_length=40, choices=Kind.choices)
    tone = models.CharField('sắc thái', max_length=20, choices=Tone.choices, default=Tone.INFO)
    application = models.ForeignKey(
        'applications.Application',
        on_delete=models.CASCADE,
        related_name='notifications',
        null=True,
        blank=True,
        verbose_name='đơn ứng tuyển',
    )
    title = models.CharField('tiêu đề', max_length=255)
    message = models.TextField('nội dung')
    link = models.CharField('đường dẫn', max_length=500, blank=True)
    is_read = models.BooleanField('đã đọc', default=False)
    created_at = models.DateTimeField('thời điểm tạo', auto_now_add=True)
    emailed_at = models.DateTimeField('thời điểm gửi email', null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        indexes = [models.Index(fields=['recipient', 'is_read'], name='notif_recipient_read_idx')]
        verbose_name = 'thông báo'
        verbose_name_plural = 'thông báo'

    def __str__(self):
        return f'{self.recipient} - {self.title}'

    @property
    def icon(self):
        if self.kind == self.Kind.STATUS_CHANGED:
            return self.STATUS_ICONS.get(self.tone, 'bi-hourglass-split')
        return self.ICONS.get(self.kind, 'bi-bell')
