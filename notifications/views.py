from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Notification
from .services import mark_read


@login_required
def notification_list(request):
    notifications = Notification.objects.filter(recipient=request.user)
    page_obj = Paginator(notifications, 20).get_page(request.GET.get('page'))
    return render(
        request,
        'notifications/notification_list.html',
        {
            'page_obj': page_obj,
            'notifications': page_obj.object_list,
            'unread_count': notifications.filter(is_read=False).count(),
        },
    )


@login_required
def open_notification(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=['is_read'])
    # link luôn do hệ thống tạo bằng reverse(), chỉ chấp nhận đường dẫn nội bộ.
    link = notification.link
    if link.startswith('/') and not link.startswith('//'):
        return redirect(link)
    return redirect('notifications:list')


@login_required
@require_POST
def mark_all_read(request):
    count = mark_read(request.user)
    if count:
        messages.success(request, f'Đã đánh dấu {count} thông báo là đã đọc.')
    return redirect('notifications:list')


@login_required
@require_POST
def email_preference(request):
    enabled = request.POST.get('email_notifications') == 'on'
    request.user.email_notifications = enabled
    request.user.save(update_fields=['email_notifications'])
    if enabled:
        messages.success(request, 'Đã bật nhận thông báo qua email.')
    else:
        messages.success(request, 'Đã tắt email. Bạn vẫn nhận thông báo trong web.')
    return redirect('notifications:list')
