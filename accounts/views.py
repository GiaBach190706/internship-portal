from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.views import LoginView
from django.db import transaction
from urllib.parse import urlsplit

from django.shortcuts import get_object_or_404, redirect, render
from django.urls import Resolver404, resolve, reverse
from django.views.decorators.http import require_POST

from jobs.forms import CompanyOnboardingForm
from jobs.models import Company
from jobs.views import home_page

from .decorators import role_required, roles_required
from .forms import (
    RegistrationForm,
    StudentPreferencesForm,
    StudentProfileForm,
    StudentSkillsForm,
)
from .models import StudentProfile, User

# Trang mà mỗi vai trò được quay lại sau khi đăng nhập (tham số ?next=).
ROLE_NEXT_VIEWS = {
    User.Role.STUDENT: {
        'accounts:home',
        'accounts:student_profile',
        'jobs:job_list',
        'jobs:job_detail',
        'applications:my_applications',
        'jobs:saved_jobs',
        'accounts:onboarding',
        'accounts:onboarding_step',
    },
    User.Role.EMPLOYER: {
        'company_edit',
        'jobs:employer_dashboard',
        'jobs:job_create',
        'jobs:job_update',
        'jobs:employer_job_applications',
        'jobs:employer_application_detail',
        'accounts:onboarding',
        'accounts:onboarding_step',
    },
}

# Các bước onboarding sau khi đăng ký; bước cuối (len + 1) là màn hình hoàn tất.
ONBOARDING_STEPS = {
    User.Role.STUDENT: (
        {
            'title': 'Mong muốn công việc',
            'description': 'Cho chúng tôi biết bạn đang tìm công việc như thế nào để gợi ý chính xác hơn.',
            'icon': 'bi-bullseye',
            'form_class': StudentPreferencesForm,
        },
        {
            'title': 'Kỹ năng & CV',
            'description': 'Kỹ năng và CV giúp nhà tuyển dụng đánh giá bạn nhanh hơn. Cần có CV để ứng tuyển.',
            'icon': 'bi-stars',
            'form_class': StudentSkillsForm,
        },
    ),
    User.Role.EMPLOYER: (
        {
            'title': 'Thông tin công ty',
            'description': 'Hồ sơ công ty đầy đủ giúp sinh viên tin tưởng và ứng tuyển nhiều hơn.',
            'icon': 'bi-building',
            'form_class': CompanyOnboardingForm,
        },
    ),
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
        user = form.save()
        login(request, user)
        messages.success(request, 'Đăng ký thành công! Hãy hoàn thiện hồ sơ trong vài bước ngắn.')
        return redirect('accounts:onboarding')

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


def csrf_failure(request, reason=''):
    # Chỉ quay lại đúng trang hiện tại (GET) để lấy form với mã bảo mật mới.
    return render(
        request,
        'accounts/csrf_failure.html',
        {'retry_url': request.get_full_path()},
        status=403,
    )


@require_POST
def logout_view(request):
    logout(request)
    return redirect('accounts:login')


def get_student_profile(user):
    profile, _ = StudentProfile.objects.get_or_create(
        user=user,
        defaults={
            'full_name': user.get_full_name() or user.username,
            'school': '',
            'field_of_study': '',
        },
    )
    return profile


@role_required(User.Role.STUDENT)
def student_profile(request):
    profile = get_student_profile(request.user)
    form = StudentProfileForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=profile,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Đã cập nhật hồ sơ sinh viên.')
        return redirect('accounts:student_profile')

    return render(
        request,
        'accounts/student_profile.html',
        {
            'form': form,
            'completion_items': profile.completion_items(),
            'completion_percent': profile.completion_percent(),
        },
    )


@roles_required(User.Role.STUDENT, User.Role.EMPLOYER)
def onboarding(request, step=1):
    user = request.user
    if user.role == User.Role.STUDENT:
        instance = get_student_profile(user)
        finish_url = reverse('jobs:job_list')
    else:
        instance = get_object_or_404(Company, employer=user)
        finish_url = reverse('jobs:employer_dashboard')

    steps = ONBOARDING_STEPS[user.role]
    total_steps = len(steps) + 1
    if not 1 <= step <= total_steps:
        return redirect('accounts:onboarding')

    next_url = (
        reverse('accounts:onboarding_step', args=[step + 1])
        if step < total_steps
        else finish_url
    )
    context = {
        'steps': [item['title'] for item in steps] + ['Hoàn tất'],
        'step': step,
        'total_steps': total_steps,
        'progress': round(100 * step / total_steps),
        'next_url': next_url,
        'finish_url': finish_url,
        'previous_url': (
            reverse('accounts:onboarding_step', args=[step - 1])
            if step > 1
            else ''
        ),
        'completion_items': instance.completion_items(),
        'completion_percent': instance.completion_percent(),
    }

    if step == total_steps:
        return render(request, 'accounts/onboarding.html', context)

    current = steps[step - 1]
    form = current['form_class'](
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=instance,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect(next_url)

    context.update(form=form, current=current)
    return render(request, 'accounts/onboarding.html', context)
