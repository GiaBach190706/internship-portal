from django.utils.functional import SimpleLazyObject

from accounts.models import User

from .models import SavedJob


def saved_jobs(request):
    """Tập id tin sinh viên đã lưu, để tô tim ♥ và đếm số tin trên thanh menu."""
    user = request.user
    if not (user.is_authenticated and user.role == User.Role.STUDENT):
        return {}
    # Lazy: chỉ truy vấn khi template thực sự dùng tới biến này.
    return {
        'saved_job_ids': SimpleLazyObject(
            lambda: set(
                SavedJob.objects.filter(student=user).values_list('job_id', flat=True),
            ),
        ),
    }
