from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import StudentProfile, User

from .forms import CompanyForm, JobForm
from .locations import resolve_location
from .matching import StudentMatcher
from .models import Category, Company, Job, SavedJob, Skill, grouped_skill_choices

SALARY_FILTERS = (
    ('3', 'Từ 3 triệu'),
    ('5', 'Từ 5 triệu'),
    ('10', 'Từ 10 triệu'),
    ('15', 'Từ 15 triệu'),
)


def search_suggestions(request):
    """Gợi ý cho ô từ khóa: vị trí đang tuyển, ngành nghề, kỹ năng và công ty."""
    jobs = open_jobs()
    rows = []
    seen = set()

    def add(label, kind):
        if label and label.casefold() not in seen:
            seen.add(label.casefold())
            rows.append([label, kind])

    for title in jobs.order_by('title').values_list('title', flat=True).distinct():
        add(title, 'Vị trí')
    for name in Category.objects.filter(jobs__in=jobs).values_list('name', flat=True).distinct():
        add(name, 'Ngành nghề')
    for name in Skill.objects.filter(jobs__in=jobs).values_list('name', flat=True).distinct():
        add(name, 'Kỹ năng')
    for name in Company.objects.filter(jobs__in=jobs).values_list('name', flat=True).distinct():
        add(name, 'Công ty')
    return JsonResponse(rows, safe=False, json_dumps_params={'ensure_ascii': False})


def open_jobs():
    return Job.objects.filter(is_active=True, deadline__gte=timezone.localdate())


def open_job_count():
    return Count(
        'jobs',
        filter=Q(jobs__is_active=True, jobs__deadline__gte=timezone.localdate()),
    )


MATCHED_JOBS_ON_HOME = 6
MIN_MATCH_PERCENT_ON_HOME = 40


def student_matcher(user):
    """Bộ chấm % phù hợp cho sinh viên đang đăng nhập; None với khách / vai trò khác."""
    if not (user.is_authenticated and user.role == User.Role.STUDENT):
        return None
    profile = (
        StudentProfile.objects.filter(user=user)
        .prefetch_related('skills')
        .first()
    )
    return StudentMatcher(profile) if profile else None


def home_page(request):
    jobs = open_jobs()
    matcher = student_matcher(request.user)
    can_match = bool(matcher and matcher.can_match)
    latest_jobs = list(
        jobs.select_related('company', 'category')
        .prefetch_related('skills')
        .order_by('-created_at')[:9]
    )
    matched_jobs = []
    if can_match:
        matcher.score_jobs(latest_jobs)
        candidates = matcher.score_jobs(
            jobs.exclude(applications__student=request.user)
            .select_related('company', 'category')
            .prefetch_related('skills')
            .order_by('-created_at'),
        )
        matched_jobs = sorted(
            (
                job for job in candidates
                if job.match and job.match.percent >= MIN_MATCH_PERCENT_ON_HOME
            ),
            key=lambda job: job.match.percent,
            reverse=True,
        )[:MATCHED_JOBS_ON_HOME]
    return render(
        request,
        'jobs/home.html',
        {
            'open_count': jobs.count(),
            'new_today_count': jobs.filter(
                created_at__gte=timezone.now() - timedelta(hours=24),
            ).count(),
            'hiring_company_count': Company.objects.filter(
                jobs__in=jobs,
            ).distinct().count(),
            'latest_jobs': latest_jobs,
            'matched_jobs': matched_jobs,
            'match_prompt': bool(matcher) and not can_match,
            'top_categories': Category.objects.annotate(
                open_job_count=open_job_count(),
            ).order_by('-open_job_count', 'name')[:8],
            'top_companies': Company.objects.annotate(
                open_job_count=open_job_count(),
            ).filter(open_job_count__gt=0).prefetch_related(
                'industries',
            ).order_by('-open_job_count', 'name')[:6],
            'categories': Category.objects.all(),
            'skill_groups': grouped_skill_choices(),
            'job_types': Job.JobType.choices,
            'work_modes': Job.WorkMode.choices,
            'salary_filters': SALARY_FILTERS,
        },
    )


def job_list(request):
    jobs = (
        open_jobs()
        .select_related('company', 'category')
        .prefetch_related('skills')
    )
    category_slug = request.GET.get('category', '').strip()
    job_type = request.GET.get('job_type', '').strip()
    work_mode = request.GET.get('work_mode', '').strip()
    location = request.GET.get('location', '').strip()
    skill_id = request.GET.get('skill', '').strip()
    salary = request.GET.get('salary', '').strip()
    search_query = request.GET.get('q', '').strip()
    ordering = request.GET.get('sort', 'newest').strip()
    matcher = student_matcher(request.user)
    can_match = bool(matcher and matcher.can_match)

    if category_slug:
        jobs = jobs.filter(category__slug=category_slug)
    if job_type in Job.JobType.values:
        jobs = jobs.filter(job_type=job_type)
    if work_mode in Job.WorkMode.values:
        jobs = jobs.filter(work_mode=work_mode)
    if location:
        # Khớp cả chữ người dùng gõ lẫn tên chuẩn, vì địa điểm do nhà tuyển dụng tự nhập.
        typed_location, location = location, resolve_location(location)
        jobs = jobs.filter(
            Q(location__icontains=typed_location) | Q(location__icontains=location),
        )
    if skill_id.isdigit():
        jobs = jobs.filter(skills__id=int(skill_id))
    if salary in dict(SALARY_FILTERS):
        minimum = int(salary) * 1_000_000
        jobs = jobs.filter(
            Q(salary_max__gte=minimum)
            | Q(salary_max__isnull=True, salary_min__gte=minimum)
        )
    else:
        salary = ''
    if search_query:
        jobs = jobs.filter(
            Q(title__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(requirements__icontains=search_query)
            | Q(location__icontains=search_query)
            | Q(company__name__icontains=search_query)
            | Q(category__name__icontains=search_query)
            | Q(skills__name__icontains=search_query)
        )

    if ordering == 'deadline':
        jobs = jobs.order_by('deadline', '-created_at')
    elif ordering == 'match' and can_match:
        jobs = jobs.order_by('-created_at')
    else:
        ordering = 'newest'
        jobs = jobs.order_by('-created_at')

    if ordering == 'match':
        # Phải chấm điểm mọi tin đã lọc rồi mới sắp xếp và chia trang.
        scored = matcher.score_jobs(jobs.distinct())
        scored.sort(key=lambda job: job.match.percent if job.match else -1, reverse=True)
        page_obj = Paginator(scored, 10).get_page(request.GET.get('page'))
    else:
        page_obj = Paginator(jobs.distinct(), 10).get_page(request.GET.get('page'))
        if can_match:
            page_obj.object_list = matcher.score_jobs(page_obj.object_list)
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
            'skill_groups': grouped_skill_choices(),
            'job_types': Job.JobType.choices,
            'work_modes': Job.WorkMode.choices,
            'salary_filters': SALARY_FILTERS,
            'selected_salary': salary,
            'selected_category': category_slug,
            'selected_job_type': job_type,
            'selected_work_mode': work_mode,
            'selected_location': location,
            'selected_skill': skill_id,
            'selected_sort': ordering,
            'can_match': can_match,
            'search_query': search_query,
            'query_string': query_params.urlencode(),
        },
    )


def job_detail(request, pk):
    job = get_object_or_404(
        open_jobs().select_related('company', 'category').prefetch_related('skills'),
        pk=pk,
    )
    application = profile = match = None
    is_student = (
        request.user.is_authenticated
        and request.user.role == User.Role.STUDENT
    )
    matcher = student_matcher(request.user)
    if is_student:
        application = job.applications.filter(student=request.user).first()
        profile = matcher.profile if matcher else None
        if matcher and matcher.can_match:
            match = matcher.score(job)
    return render(
        request,
        'jobs/job_detail.html',
        {
            'job': job,
            'application': application,
            'student_profile': profile,
            'is_student': is_student,
            'match': match,
            'match_prompt': is_student and not (matcher and matcher.can_match),
        },
    )


def company_detail(request, pk):
    company = get_object_or_404(Company, pk=pk)
    jobs = open_jobs().filter(company=company).select_related(
        'category',
    ).order_by('-created_at', '-pk')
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
        request.FILES if request.method == 'POST' else None,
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


@role_required(User.Role.STUDENT)
@require_POST
def toggle_saved_job(request, pk):
    saved = SavedJob.objects.filter(student=request.user, job_id=pk)
    if saved.exists():
        saved.delete()
        is_saved = False
    else:
        # Chỉ lưu được tin đang mở; tin đã đóng thì vẫn bỏ lưu được (nhánh trên).
        job = get_object_or_404(open_jobs(), pk=pk)
        SavedJob.objects.get_or_create(student=request.user, job=job)
        is_saved = True

    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({
            'saved': is_saved,
            'count': SavedJob.objects.filter(student=request.user).count(),
        })

    messages.success(
        request,
        'Đã lưu việc làm.' if is_saved else 'Đã bỏ lưu việc làm.',
    )
    next_url = request.POST.get('next', '')
    if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect('jobs:saved_jobs')


@role_required(User.Role.STUDENT)
def saved_jobs(request):
    saved = (
        SavedJob.objects.filter(student=request.user)
        .select_related('job__company', 'job__category')
    )
    page_obj = Paginator(saved, 10).get_page(request.GET.get('page'))
    return render(
        request,
        'jobs/saved_jobs.html',
        {
            'saved_items': page_obj.object_list,
            'page_obj': page_obj,
            'today': timezone.localdate(),
        },
    )
