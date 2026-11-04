import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def versioned_static(path):
    """URL file tĩnh kèm ?v=<thời điểm sửa> để trình duyệt tải lại khi file thay đổi."""
    url = static(path)
    absolute_path = finders.find(path)
    if not absolute_path:
        return url
    return f'{url}?v={int(os.path.getmtime(absolute_path))}'


@register.filter
def thousands(value):
    """15000 -> '15.000' (dấu chấm phân cách hàng nghìn kiểu Việt Nam)."""
    try:
        return f'{int(value):,}'.replace(',', '.')
    except (TypeError, ValueError):
        return value
