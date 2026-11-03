from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render


def roles_required(*roles, allow_superuser=False):
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapped_view(request, *args, **kwargs):
            if request.user.role not in roles and not (
                allow_superuser and request.user.is_superuser
            ):
                return render(
                    request,
                    'accounts/forbidden.html',
                    status=403,
                )
            return view_func(request, *args, **kwargs)

        return wrapped_view

    return decorator


def role_required(role):
    return roles_required(role)
