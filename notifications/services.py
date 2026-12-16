"""Tạo thông báo trong web và gửi email kèm theo cho đơn ứng tuyển và việc đã lưu."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from .models import Notification

logger = logging.getLogger(__name__)

EMAIL_SUBJECT_PREFIX = '[Internship Portal] '


def wants_email(user):
    """Chỉ gửi email cho tài khoản đăng nhập được, có email và không tắt nhận email.

    Công ty mô phỏng từ dữ liệu VietJobs không có mật khẩu dùng được nên không nhận email.
    """
    return bool(
        user.is_active
        and user.email
        and user.email_notifications
        and user.has_usable_password(),
    )


def absolute_url(path):
    if not path:
        path = reverse('notifications:list')
    return settings.SITE_URL.rstrip('/') + path


def notify(recipient, kind, title, message, link='', application=None, tone=Notification.Tone.INFO):
    notification = Notification.objects.create(
        recipient=recipient,
        kind=kind,
        tone=tone,
        title=title,
        message=message,
        link=link,
        application=application,
    )
    if wants_email(recipient):
        # Gửi sau khi lưu xong giao dịch: lỗi gửi mail không làm hỏng thao tác chính.
        transaction.on_commit(lambda: send_notification_email(notification.pk))
    return notification


def send_notification_email(notification_pk):
    notification = (
        Notification.objects.select_related('recipient')
        .filter(pk=notification_pk)
        .first()
    )
    if notification is None or notification.emailed_at:
        return False

    recipient = notification.recipient
    context = {
        'notification': notification,
        'recipient': recipient,
        'action_url': absolute_url(notification.link),
        'settings_url': absolute_url(reverse('notifications:list')),
    }
    try:
        send_mail(
            subject=EMAIL_SUBJECT_PREFIX + notification.title,
            message=render_to_string('notifications/email.txt', context),
            from_email=None,
            recipient_list=[recipient.email],
            html_message=render_to_string('notifications/email.html', context),
        )
    except Exception:  # noqa: BLE001 - mất mạng/sai cấu hình SMTP không được làm sập trang
        logger.exception('Không gửi được email thông báo %s', notification.pk)
        return False

    Notification.objects.filter(pk=notification.pk).update(emailed_at=timezone.now())
    return True


def _student_name(application):
    profile = getattr(application.student, 'student_profile', None)
    return (profile.full_name if profile and profile.full_name else '') or application.student.username


def _employer_link(application):
    return reverse('jobs:employer_application_detail', args=[application.pk])


def _student_link(application):
    return reverse('applications:my_applications') + f'#application-{application.pk}'


def application_submitted(application):
    job = application.job
    return notify(
        recipient=job.company.employer,
        kind=Notification.Kind.APPLICATION_SUBMITTED,
        title=f'Đơn ứng tuyển mới: {job.title}',
        message=f'{_student_name(application)} vừa ứng tuyển vị trí “{job.title}”.',
        link=_employer_link(application),
        application=application,
    )


def application_withdrawn(application):
    job = application.job
    return notify(
        recipient=job.company.employer,
        kind=Notification.Kind.APPLICATION_WITHDRAWN,
        title=f'Ứng viên rút đơn: {job.title}',
        message=f'{_student_name(application)} đã rút đơn ứng tuyển vị trí “{job.title}”.',
        link=_employer_link(application),
        application=application,
        tone=Notification.Tone.WARNING,
    )


def application_status_changed(application):
    """Báo sinh viên khi nhà tuyển dụng đổi trạng thái. Không bao giờ kèm ghi chú nội bộ."""
    from applications.models import Application

    job = application.job
    company = job.company.name
    content = {
        Application.Status.REVIEWING: (
            Notification.Tone.INFO,
            f'Đơn ứng tuyển “{job.title}” đang được xem xét',
            f'{company} đang xem xét đơn ứng tuyển vị trí “{job.title}” của bạn.',
        ),
        Application.Status.ACCEPTED: (
            Notification.Tone.SUCCESS,
            f'Chúc mừng! Đơn ứng tuyển “{job.title}” đã được chấp nhận',
            f'{company} đã chấp nhận đơn ứng tuyển vị trí “{job.title}”. '
            'Nhà tuyển dụng sẽ liên hệ với bạn qua email hoặc số điện thoại trong hồ sơ.',
        ),
        Application.Status.REJECTED: (
            Notification.Tone.DANGER,
            f'Kết quả đơn ứng tuyển “{job.title}”',
            f'Rất tiếc, {company} chưa chọn hồ sơ của bạn cho vị trí “{job.title}” lần này. '
            'Đừng nản, còn nhiều cơ hội phù hợp đang chờ bạn.',
        ),
    }.get(application.status)
    if content is None:
        return None

    tone, title, message = content
    return notify(
        recipient=application.student,
        kind=Notification.Kind.STATUS_CHANGED,
        title=title,
        message=message,
        link=_student_link(application),
        application=application,
        tone=tone,
    )


def saved_job_deadline(saved, today):
    """Nhắc sinh viên về một việc đã lưu sắp hết hạn nộp."""
    job = saved.job
    days_left = (job.deadline - today).days
    left = f'còn {days_left} ngày' if days_left > 0 else 'hết hạn hôm nay'
    return notify(
        recipient=saved.student,
        kind=Notification.Kind.SAVED_JOB_DEADLINE,
        title=f'Việc đã lưu sắp hết hạn: {job.title}',
        message=(
            f'Tin “{job.title}” của {job.company.name} {left} '
            f'(hạn nộp {job.deadline:%d/%m/%Y}). Bạn chưa nộp đơn cho vị trí này.'
        ),
        link=reverse('jobs:job_detail', args=[job.pk]),
        tone=Notification.Tone.WARNING,
    )


def mark_read(user, **filters):
    return Notification.objects.filter(recipient=user, is_read=False, **filters).update(is_read=True)
