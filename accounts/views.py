from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import LoginView
from django.db import transaction
from urllib.parse import urlsplit

from django.shortcuts import redirect, render
from django.urls import Resolver404, resolve, reverse
from django.views.decorators.http import require_POST

from jobs.views import home_page

from .decorators import role_required
from .forms import RegistrationForm, StudentProfileForm
from .models import StudentProfile, User

# Trang mà mỗi vai trò được quay lại sau khi đăng nhập (tham số ?next=).
ROLE_NEXT_VIEWS = {
    User.Role.STUDENT: {
        'accounts:home',
        'accounts:student_profile',
        'jobs:job_list',
        'jobs:job_detail',
        'applications:my_applications',
    },
    User.Role.EMPLOYER: {
        'company_edit',
        'jobs:employer_dashboard',
        'jobs:job_create',
        'jobs:job_update',
        'jobs:employer_job_applications',
        'jobs:employer_application_detail',
    },
}


def role_home_url(user):
    if user.role == User.Role.STUDENT:
        return reverse('jobs:job_list')
    if user.role == User.Role.EMPLOYER:
        return reverse('jobs:employer_dashboard')
    return reverse('admin:index')


def home(request):
    user = request.user
    if user.is_authenticated and user.role != User.Role.STUDENT:
        return redirect(role_home_url(user))
    return home_page(request)


@transaction.atomic
def register(request):
    if request.user.is_authenticated:
        return redirect(role_home_url(request.user))

    form = RegistrationForm(
        request.POST if request.method == 'POST' else None,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Đăng ký thành công. Vui lòng đăng nhập.')
        return redirect('accounts:login')

    return render(request, 'accounts/register.html', {'form': form})


class RoleLoginView(LoginView):
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True

    def get_redirect_url(self):
        redirect_to = super().get_redirect_url()
        user = self.request.user
        if not redirect_to or not user.is_authenticated:
            return redirect_to

        try:
            view_name = resolve(urlsplit(redirect_to).path).view_name
        except Resolver404:
            return ''
        if view_name in ROLE_NEXT_VIEWS.get(user.role, ()):
            return redirect_to
        return ''

    def get_success_url(self):
        return self.get_redirect_url() or role_home_url(self.request.user)


@require_POST
def logout_view(request):
    logout(request)
    return redirect('accounts:login')


@role_required(User.Role.STUDENT)
def student_profile(request):
    profile, _ = StudentProfile.objects.get_or_create(
        user=request.user,
        defaults={
            'full_name': request.user.get_full_name() or request.user.username,
            'school': '',
            'field_of_study': '',
        },
    )
    form = StudentProfileForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=profile,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Đã cập nhật hồ sơ sinh viên.')
        return redirect('accounts:student_profile')

    return render(request, 'accounts/student_profile.html', {'form': form})
