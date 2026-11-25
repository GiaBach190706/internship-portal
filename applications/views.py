import mimetypes
import os

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required, roles_required
from accounts.models import User
from jobs.models import Job
from notifications import services as notify

from .forms import ApplicationReviewForm
from .models import Application


@role_required(User.Role.STUDENT)
@require_POST
def apply_to_job(request, pk):
    job = get_object_or_404(
        Job,
        pk=pk,
        is_active=True,
        deadline__gte=timezone.localdate(),
    )
    if Application.objects.filter(student=request.user, job=job).exists():
        messages.info(request, 'Bạn đã ứng tuyển tin này.')
        return redirect('jobs:job_detail', pk=job.pk)

    profile = getattr(request.user, 'student_profile', None)
    if profile is None or not profile.resume:
        messages.error(request, 'Vui lòng tải CV lên hồ sơ trước khi ứng tuyển.')
        return redirect('accounts:student_profile')

    try:
        with transaction.atomic():
            application, created = Application.objects.get_or_create(
                student=request.user,
                job=job,
                defaults={
                    'cover_letter': request.POST.get('cover_letter', '').strip(),
                },
            )
            if created:
                notify.application_submitted(application)
    except IntegrityError:
        created = False

    if created:
        messages.success(request, 'Ứng tuyển thành công.')
    else:
        messages.info(request, 'Bạn đã ứng tuyển tin này.')
    return redirect('jobs:job_detail', pk=job.pk)


@role_required(User.Role.STUDENT)
def my_applications(request):
    applications = (
        Application.objects.filter(student=request.user)
        .select_related('job', 'job__company')
    )
    # Trang này đã hiện trạng thái mới nhất của mọi đơn.
    notify.mark_read(request.user, kind=notify.Notification.Kind.STATUS_CHANGED)
    return render(
        request,
        'applications/my_applications.html',
        {'applications': applications},
    )


@role_required(User.Role.STUDENT)
@require_POST
def withdraw_application(request, pk):
    application = get_object_or_404(
        Application.objects.select_related('job', 'job__company__employer'),
        pk=pk,
        student=request.user,
    )
    if application.status != Application.Status.SUBMITTED:
        messages.error(request, 'Chỉ có thể rút đơn đang ở trạng thái “Đã nộp”.')
    else:
        application.status = Application.Status.WITHDRAWN
        application.status_updated_at = timezone.now()
        with transaction.atomic():
            application.save(update_fields=['status', 'status_updated_at'])
            notify.application_withdrawn(application)
        messages.success(request, 'Đã rút đơn ứng tuyển.')
    return redirect('applications:my_applications')


def _application_for_reviewer(request, pk):
    if request.user.is_superuser or request.user.role == User.Role.ADMIN:
        return get_object_or_404(
            Application.objects.select_related(
                'job',
                'job__company',
                'student',
                'student__student_profile',
            ).prefetch_related('student__student_profile__skills'),
            pk=pk,
        )

    return get_object_or_404(
        Application.objects.select_related(
            'job',
            'job__company',
            'student',
            'student__student_profile',
        ).prefetch_related('student__student_profile__skills'),
        pk=pk,
        job__company__employer=request.user,
    )


@roles_required(User.Role.EMPLOYER, User.Role.ADMIN, allow_superuser=True)
def employer_job_applications(request, job_id):
    is_admin = request.user.is_superuser or request.user.role == User.Role.ADMIN

    jobs = Job.objects.all()
    if not is_admin:
        jobs = jobs.filter(company__employer=request.user)
    job = get_object_or_404(jobs.select_related('company'), pk=job_id)

    applications = job.applications.select_related(
        'student',
        'student__student_profile',
    ).prefetch_related(
        'student__student_profile__skills',
    )
    status = request.GET.get('status', '').strip()
    if status in Application.Status.values:
        applications = applications.filter(status=status)

    ordering = request.GET.get('sort', 'newest').strip()
    if ordering == 'oldest':
        applications = applications.order_by('applied_at', 'pk')
    else:
        ordering = 'newest'
        applications = applications.order_by('-applied_at', '-pk')

    page_obj = Paginator(applications, 10).get_page(request.GET.get('page'))
    query_params = request.GET.copy()
    if 'page' in query_params:
        del query_params['page']

    return render(
        request,
        'applications/employer_job_applications.html',
        {
            'job': job,
            'applications': page_obj.object_list,
            'page_obj': page_obj,
            'selected_status': status,
            'selected_sort': ordering,
            'statuses': Application.Status.choices,
            'query_string': query_params.urlencode(),
        },
    )


@roles_required(User.Role.EMPLOYER, User.Role.ADMIN, allow_superuser=True)
def employer_application_detail(request, pk):
    application = _application_for_reviewer(request, pk)
    if request.method == 'GET':
        notify.mark_read(request.user, application=application)
    profile = getattr(application.student, 'student_profile', None)
    allowed_statuses = {
        Application.Status.SUBMITTED: (
            Application.Status.REVIEWING,
            Application.Status.ACCEPTED,
            Application.Status.REJECTED,
        ),
        Application.Status.REVIEWING: (
            Application.Status.ACCEPTED,
            Application.Status.REJECTED,
        ),
    }.get(application.status, ())

    form = ApplicationReviewForm(
        request.POST if request.method == 'POST' else None,
        allowed_statuses=allowed_statuses,
        initial={
            'internal_note': application.internal_note,
        },
    )
    if request.method == 'POST' and allowed_statuses and form.is_valid():
        status_changed = application.status != form.cleaned_data['status']
        application.status = form.cleaned_data['status']
        application.internal_note = form.cleaned_data['internal_note']
        application.status_updated_at = timezone.now()
        with transaction.atomic():
            application.save(
                update_fields=['status', 'internal_note', 'status_updated_at'],
            )
            if status_changed:
                notify.application_status_changed(application)
        messages.success(request, 'Đã cập nhật trạng thái đơn ứng tuyển.')
        return redirect('jobs:employer_application_detail', pk=application.pk)

    job_skills = list(application.job.skills.all())
    profile_skill_ids = {skill.pk for skill in profile.skills.all()} if profile else set()
    return render(
        request,
        'applications/employer_application_detail.html',
        {
            'application': application,
            'profile': profile,
            'form': form,
            'can_update_status': bool(allowed_statuses),
            # Kỹ năng tin yêu cầu: ứng viên đã có / chưa có (không chấm % cho nhà tuyển dụng).
            'matched_skills': [skill for skill in job_skills if skill.pk in profile_skill_ids],
            'missing_skills': [skill for skill in job_skills if skill.pk not in profile_skill_ids],
        },
    )


@roles_required(User.Role.EMPLOYER, User.Role.ADMIN, allow_superuser=True)
def download_application_resume(request, pk):
    """CV của ứng viên: PDF mở xem ngay trên trình duyệt (?download=1 để tải về), DOC/DOCX luôn tải về."""
    application = _application_for_reviewer(request, pk)
    profile = getattr(application.student, 'student_profile', None)
    if profile is None or not profile.resume:
        raise Http404('CV không tồn tại.')

    stored_name = os.path.basename(profile.resume.name)
    content_type = mimetypes.guess_type(stored_name)[0] or 'application/octet-stream'
    view_inline = profile.resume_is_pdf and request.GET.get('download') != '1'
    return FileResponse(
        profile.resume.open('rb'),
        as_attachment=not view_inline,
        filename=profile.resume_display_name,
        content_type=content_type,
    )
