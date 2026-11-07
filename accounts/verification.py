"""Xác nhận email khi đăng ký: link ký số (không cần lưu token trong DB)."""
import logging
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from .models import User

logger = logging.getLogger(__name__)

SALT = 'accounts.email-verification'
SESSION_KEY = 'pending_verification_user_id'
SESSION_SENT_AT = 'verification_sent_at'
RESEND_COOLDOWN_SECONDS = 60


def timeout():
    return settings.EMAIL_VERIFICATION_TIMEOUT


def make_token(user):
    # Gắn cả email: đổi email thì link cũ hết hiệu lực.
    return signing.dumps({'u': user.pk, 'e': user.email.lower()}, salt=SALT)


class InvalidToken(Exception):
    def __init__(self, user=None, expired=False):
        super().__init__('invalid verification token')
        self.user = user
        self.expired = expired


def _user_for(payload):
    user = User.objects.filter(pk=payload.get('u')).first()
    if user is None or user.email.lower() != payload.get('e'):
        return None
    return user


def user_from_token(token):
    """Trả về user nếu link hợp lệ; link hết hạn vẫn cho biết user để mời gửi lại."""
    try:
        payload = signing.loads(token, salt=SALT, max_age=timeout())
    except signing.SignatureExpired:
        payload = signing.loads(token, salt=SALT)
        raise InvalidToken(user=_user_for(payload), expired=True) from None
    except signing.BadSignature:
        raise InvalidToken() from None

    user = _user_for(payload)
    if user is None:
        raise InvalidToken()
    return user


def send_verification_email(request, user):
    verify_url = request.build_absolute_uri(
        reverse('accounts:verify_email', args=[make_token(user)]),
    )
    context = {
        'user': user,
        'verify_url': verify_url,
        'valid_hours': timeout() // 3600,
    }
    try:
        send_mail(
            subject='[Internship Portal] Xác nhận email đăng ký',
            message=render_to_string('accounts/emails/verify_email.txt', context),
            from_email=None,
            recipient_list=[user.email],
            html_message=render_to_string('accounts/emails/verify_email.html', context),
        )
    except Exception:  # noqa: BLE001 - lỗi SMTP không được làm sập trang đăng ký
        logger.exception('Không gửi được email xác nhận cho user %s', user.pk)
        return False
    request.session[SESSION_SENT_AT] = timezone.now().timestamp()
    return True


def seconds_until_resend(request):
    sent_at = request.session.get(SESSION_SENT_AT)
    if not sent_at:
        return 0
    waited = timezone.now().timestamp() - sent_at
    return max(0, int(RESEND_COOLDOWN_SECONDS - waited))


def stale_unverified(email):
    """Tài khoản chưa xác nhận quá hạn link đang giữ email này: được giải phóng khi người khác đăng ký."""
    cutoff = timezone.now() - timedelta(seconds=timeout())
    return User.objects.filter(email__iexact=email, email_verified=False, date_joined__lt=cutoff)
