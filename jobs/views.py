from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import StudentProfile, User

from .forms import CompanyForm, JobForm
from .models import Category, Company, Job, Skill


@role_required(User.Role.STUDENT)
def job_list(request):
    jobs = (
        Job.objects.filter(is_active=True, deadline__gte=timezone.localdate())
        .select_related('company', 'category')
        .prefetch_related('skills')
    )
    category_slug = request.GET.get('category', '').strip()
    job_type = request.GET.get('job_type', '').strip()
    work_mode = request.GET.get('work_mode', '').strip()
    location = request.GET.get('location', '').strip()
    skill_id = request.GET.get('skill', '').strip()
    search_query = request.GET.get('q', '').strip()
    ordering = request.GET.get('sort', 'newest').strip()

    if category_slug:
        jobs = jobs.filter(category__slug=category_slug)
    if job_type in Job.JobType.values:
        jobs = jobs.filter(job_type=job_type)
    if work_mode in Job.WorkMode.values:
        jobs = jobs.filter(work_mode=work_mode)
    if location:
        jobs = jobs.filter(location__icontains=location)
    if skill_id.isdigit():
        jobs = jobs.filter(skills__id=int(skill_id))
    if search_query:
        jobs = jobs.filter(
            Q(title__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(requirements__icontains=search_query)
            | Q(location__icontains=search_query)
            | Q(company__name__icontains=search_query)
        )

    if ordering == 'deadline':
        jobs = jobs.order_by('deadline', '-created_at')
    else:
        ordering = 'newest'
        jobs = jobs.order_by('-created_at')

    paginator = Paginator(jobs.distinct(), 10)
    page_obj = paginator.get_page(request.GET.get('page'))
    query_params = request.GET.copy()
    if 'page' in query_params:
        del query_params['page']
    return render(
        request,
        'jobs/job_list.html',
        {
            'jobs': page_obj.object_list,
            'page_obj': page_obj,
            'categories': Category.objects.all(),
            'skills': Skill.objects.all(),
            'job_types': Job.JobType.choices,
            'work_modes': Job.WorkMode.choices,
            'selected_category': category_slug,
            'selected_job_type': job_type,
            'selected_work_mode': work_mode,
            'selected_location': location,
            'selected_skill': skill_id,
            'selected_sort': ordering,
            'search_query': search_query,
            'query_string': query_params.urlencode(),
        },
    )


@role_required(User.Role.STUDENT)
def job_detail(request, pk):
    job = get_object_or_404(
        Job.objects.filter(
            is_active=True,
            deadline__gte=timezone.localdate(),
        ).select_related('company', 'category').prefetch_related('skills'),
        pk=pk,
    )
    application = job.applications.filter(student=request.user).first()
    profile = StudentProfile.objects.filter(user=request.user).first()
    return render(
        request,
        'jobs/job_detail.html',
        {'job': job, 'application': application, 'student_profile': profile},
    )


def company_detail(request, pk):
    company = get_object_or_404(Company, pk=pk)
    jobs = company.jobs.filter(
        is_active=True,
        deadline__gte=timezone.localdate(),
    ).select_related('category').order_by('-created_at', '-pk')
    page_obj = Paginator(jobs, 10).get_page(request.GET.get('page'))
    return render(
        request,
        'jobs/company_detail.html',
        {'company': company, 'jobs': page_obj.object_list, 'page_obj': page_obj},
    )


@role_required(User.Role.EMPLOYER)
def company_edit(request):
    company = get_object_or_404(Company, employer=request.user)
    form = CompanyForm(
        request.POST if request.method == 'POST' else None,
        instance=company,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Đã cập nhật hồ sơ công ty.')
        return redirect('company_edit')

    return render(request, 'jobs/company_form.html', {'form': form})


@role_required(User.Role.EMPLOYER)
def employer_dashboard(request):
    jobs = (
        Job.objects.filter(company__employer=request.user)
        .annotate(application_count=Count('applications'))
    )
    return render(
        request,
        'jobs/employer_dashboard.html',
        {'jobs': jobs, 'today': timezone.localdate()},
    )


@role_required(User.Role.EMPLOYER)
@require_POST
def toggle_job_visibility(request, pk):
    job = get_object_or_404(Job, pk=pk, company__employer=request.user)
    if not job.is_active and job.deadline < timezone.localdate():
        messages.error(
            request,
            'Không thể hiện lại tin đã hết hạn. Vui lòng sửa hạn nộp sang ngày trong tương lai trước.',
        )
        return redirect('jobs:employer_dashboard')

    job.is_active = not job.is_active
    job.save(update_fields=['is_active', 'updated_at'])
    if job.is_active:
        messages.success(request, 'Đã hiện lại tin tuyển dụng.')
    else:
        messages.success(request, 'Đã ẩn tin tuyển dụng.')
    return redirect('jobs:employer_dashboard')


@role_required(User.Role.EMPLOYER)
def job_create(request):
    company = get_object_or_404(Company, employer=request.user)
    form = JobForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        job = form.save(commit=False)
        job.company = company
        job.save()
        form.save_m2m()
        messages.success(request, 'Đã thêm tin tuyển dụng.')
        return redirect('jobs:employer_dashboard')

    return render(request, 'jobs/job_form.html', {'form': form, 'is_create': True})


@role_required(User.Role.EMPLOYER)
def job_update(request, pk):
    job = get_object_or_404(
        Job,
        pk=pk,
        company__employer=request.user,
    )
    form = JobForm(
        request.POST if request.method == 'POST' else None,
        instance=job,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Đã cập nhật tin tuyển dụng.')
        return redirect('jobs:employer_dashboard')

    return render(
        request,
        'jobs/job_form.html',
        {'form': form, 'is_create': False, 'job': job},
    )


@role_required(User.Role.EMPLOYER)
def job_delete(request, pk):
    job = get_object_or_404(
        Job,
        pk=pk,
        company__employer=request.user,
    )
    if request.method == 'POST':
        job.delete()
        messages.success(request, 'Đã xóa tin tuyển dụng.')
        return redirect('jobs:employer_dashboard')

    return render(request, 'jobs/job_confirm_delete.html', {'job': job})
