from django.utils.functional import SimpleLazyObject

from .models import Notification


def unread_notifications(request):
    """Số thông báo chưa đọc cho chuông trên thanh menu (chỉ truy vấn khi template dùng)."""
    user = request.user
    if not user.is_authenticated:
        return {}
    return {
        'unread_notification_count': SimpleLazyObject(
            lambda: Notification.objects.filter(recipient=user, is_read=False).count(),
        ),
    }
