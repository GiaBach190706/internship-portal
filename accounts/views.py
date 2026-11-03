from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .decorators import role_required
from .forms import RegistrationForm, StudentProfileForm
from .models import StudentProfile, User


def role_home_url(user):
    if user.role == User.Role.STUDENT:
        return reverse('jobs:job_list')
    if user.role == User.Role.EMPLOYER:
        return reverse('jobs:employer_dashboard')
    return reverse('admin:index')


def home(request):
    if request.user.is_authenticated:
        return redirect(role_home_url(request.user))
    return redirect('accounts:login')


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
        return ''

    def get_success_url(self):
        return role_home_url(self.request.user)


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
