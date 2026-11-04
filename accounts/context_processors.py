from django.utils.functional import SimpleLazyObject

from .models import StudentProfile, User


def get_profile_completion(user):
    """% hoàn thiện hồ sơ của sinh viên / công ty; None nếu không áp dụng."""
    if not user.is_authenticated:
        return None
    if user.role == User.Role.STUDENT:
        profile = StudentProfile.objects.filter(user=user).first()
    elif user.role == User.Role.EMPLOYER:
        from jobs.models import Company

        profile = Company.objects.filter(employer=user).first()
    else:
        profile = None
    return profile.completion_percent() if profile else None


def profile_completion(request):
    # Lazy: chỉ truy vấn khi template thực sự dùng tới biến này.
    return {
        'profile_completion': SimpleLazyObject(
            lambda: get_profile_completion(request.user),
        ),
    }
