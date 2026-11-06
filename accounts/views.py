import mimetypes
import os

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.views import LoginView
from django.db import transaction
from urllib.parse import urlencode, urlsplit

from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import Resolver404, resolve, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from jobs.forms import CompanyOnboardingForm
from jobs.insights import skill_gap
from jobs.models import Company, Skill
from jobs.views import home_page

from .decorators import role_required, roles_required
from .cv_parser import analyze_profile_resume
from .forms import (
    CVReviewForm,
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
        'accounts:cv_review',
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
        if 'resume' in form.changed_data:
            messages.success(request, f'Đã thay CV mới "{profile.resume_original_name}" và đọc xong nội dung.')
            return read_new_resume(profile, reverse('accounts:student_profile'))
        messages.success(request, 'Đã cập nhật hồ sơ sinh viên.')
        return redirect('accounts:student_profile')

    analysis = getattr(profile, 'cv_analysis', None)
    return render(
        request,
        'accounts/student_profile.html',
        {
            'form': form,
            'completion_items': profile.completion_items(),
            'completion_percent': profile.completion_percent(),
            'cv_analysis': analysis if analysis and analysis.is_current else None,
            'skill_gap': skill_gap(profile),
        },
    )


def read_new_resume(profile, next_url):
    """Đọc CV vừa tải lên rồi chuyển sang trang xem lại gợi ý."""
    analyze_profile_resume(profile)
    return redirect(f"{reverse('accounts:cv_review')}?{urlencode({'next': next_url})}")


def safe_next(request, default):
    next_url = request.POST.get('next') or request.GET.get('next') or ''
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return next_url
    return default


@role_required(User.Role.STUDENT)
def cv_review(request):
    """Xem lại thông tin đọc được từ CV, chọn mục nào đưa vào hồ sơ, và các điểm CV cần cải thiện."""
    profile = get_student_profile(request.user)
    analysis = getattr(profile, 'cv_analysis', None)
    next_url = safe_next(request, reverse('accounts:student_profile'))
    if not analysis or not analysis.is_current:
        if not profile.resume:
            messages.info(request, 'Bạn chưa tải CV lên.')
            return redirect('accounts:student_profile')
        analysis = analyze_profile_resume(profile)

    form = CVReviewForm(profile, analysis.extracted, request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        updated = form.apply()
        if updated:
            messages.success(request, f'Đã cập nhật {updated} mục trong hồ sơ từ CV.')
        return redirect(next_url)

    return render(
        request,
        'accounts/cv_review.html',
        {'analysis': analysis, 'form': form, 'next_url': next_url},
    )


@role_required(User.Role.STUDENT)
def my_resume(request):
    """Sinh viên xem lại CV của chính mình: PDF mở ngay trên trình duyệt, DOC/DOCX thì tải về."""
    profile = get_student_profile(request.user)
    if not profile.resume:
        raise Http404('Bạn chưa tải CV lên.')
    stored_name = os.path.basename(profile.resume.name)
    filename = profile.resume_original_name or stored_name
    content_type = mimetypes.guess_type(stored_name)[0] or 'application/octet-stream'
    return FileResponse(
        profile.resume.open('rb'),
        as_attachment=content_type != 'application/pdf',
        filename=filename,
        content_type=content_type,
    )


@require_POST
@role_required(User.Role.STUDENT)
def cv_analyze(request):
    """Đọc lại CV hiện tại (VD: sau khi bộ đọc được cải tiến)."""
    profile = get_student_profile(request.user)
    if not profile.resume:
        messages.info(request, 'Bạn chưa tải CV lên.')
        return redirect('accounts:student_profile')
    return read_new_resume(profile, reverse('accounts:student_profile'))


@require_POST
@role_required(User.Role.STUDENT)
def add_profile_skill(request, skill_id):
    """Thêm nhanh một kỹ năng được gợi ý vào hồ sơ."""
    profile = get_student_profile(request.user)
    skill = get_object_or_404(Skill, pk=skill_id)
    profile.skills.add(skill)
    messages.success(request, f'Đã thêm kỹ năng "{skill.name}" vào hồ sơ.')
    return redirect(safe_next(request, reverse('accounts:student_profile')))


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
        if 'resume' in getattr(form, 'changed_data', ()) and user.role == User.Role.STUDENT:
            return read_new_resume(instance, next_url)
        return redirect(next_url)

    context.update(form=form, current=current)
    return render(request, 'accounts/onboarding.html', context)
