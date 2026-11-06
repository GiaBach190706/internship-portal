import hashlib
from datetime import timedelta

from django.contrib import messages
from django.core.cache import cache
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
from .insights import missing_job_skills
from .locations import resolve_location
from .matching import StudentMatcher
from .models import (
    Category,
    Company,
    Job,
    JobGroup,
    SavedJob,
    Skill,
    grouped_job_group_choices,
    grouped_skill_choices,
)

SALARY_FILTERS = (
    ('3', 'Từ 3 triệu'),
    ('5', 'Từ 5 triệu'),
    ('10', 'Từ 10 triệu'),
    ('15', 'Từ 15 triệu'),
)


# Số gợi ý tối đa cho vị trí / công ty (lấy những cái có nhiều tin nhất) để dữ liệu gửi về gọn.
MAX_TITLE_SUGGESTIONS = 400
MAX_COMPANY_SUGGESTIONS = 150


def search_suggestions(request):
    """Gợi ý cho ô từ khóa: vị trí đang tuyển, ngành nghề, kỹ năng và công ty."""
    jobs = open_jobs()
    rows = []
    seen = set()

    def add(label, kind):
        if label and label.casefold() not in seen:
            seen.add(label.casefold())
            rows.append([label, kind])

    titles = (
        jobs.values('title').annotate(count=Count('id'))
        .order_by('-count', 'title')[:MAX_TITLE_SUGGESTIONS]
    )
    for title in sorted(row['title'] for row in titles):
        add(title, 'Vị trí')
    for name in Category.objects.filter(jobs__in=jobs).values_list('name', flat=True).distinct():
        add(name, 'Ngành nghề')
    for name in JobGroup.objects.filter(jobs__in=jobs).values_list('name', flat=True).distinct():
        add(name, 'Nhóm công việc')
    for name in Skill.objects.filter(jobs__in=jobs).values_list('name', flat=True).distinct():
        add(name, 'Kỹ năng')
    companies = (
        Company.objects.annotate(open_job_count=open_job_count())
        .filter(open_job_count__gt=0)
        .order_by('-open_job_count', 'name')
        .values_list('name', flat=True)[:MAX_COMPANY_SUGGESTIONS]
    )
    for name in companies:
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
# Trang chủ chỉ chấm điểm chừng này tin mới nhất cùng lĩnh vực / có kỹ năng trùng.
HOME_MATCH_CANDIDATES = 1500
MATCH_RANK_CACHE_SECONDS = 300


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


def jobs_in_order(queryset, ids):
    """Tải các tin theo đúng thứ tự ids."""
    by_id = queryset.in_bulk(ids)
    return [by_id[pk] for pk in ids if pk in by_id]


def ranked_job_ids(matcher, jobs, cache_scope):
    """Danh sách (id, %) đã xếp hạng, lưu cache ngắn để chuyển trang không phải chấm lại."""
    key = 'match-rank:' + hashlib.sha256(
        f'{matcher.profile.pk}|{matcher.fingerprint}|{cache_scope}'.encode(),
    ).hexdigest()
    ranked = cache.get(key)
    if ranked is None:
        ranked = matcher.rank(jobs)
        cache.set(key, ranked, MATCH_RANK_CACHE_SECONDS)
    return ranked


def home_page(request):
    jobs = open_jobs()
    matcher = student_matcher(request.user)
    can_match = bool(matcher and matcher.can_match)
    latest_jobs = list(
        jobs.select_related('company', 'category', 'group')
        .prefetch_related('skills')
        .order_by('-created_at')[:9]
    )
    matched_jobs = []
    if can_match:
        matcher.score_jobs(latest_jobs)
        related = Q(skills__in=list(matcher.skills)) | Q(category__in=matcher.category_ids)
        candidate_ids = list(
            jobs.filter(related)
            .exclude(applications__student=request.user)
            .order_by('-created_at')
            .values_list('pk', flat=True)
            .distinct()[:HOME_MATCH_CANDIDATES]
        )
        ranked = ranked_job_ids(matcher, Job.objects.filter(pk__in=candidate_ids), 'home')
        top_ids = [
            pk for pk, percent in ranked if percent >= MIN_MATCH_PERCENT_ON_HOME
        ][:MATCHED_JOBS_ON_HOME]
        matched_jobs = matcher.score_jobs(jobs_in_order(
            jobs.select_related('company', 'category', 'group').prefetch_related('skills'),
            top_ids,
        ))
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
        .select_related('company', 'category', 'group')
        .prefetch_related('skills')
    )
    category_slug = request.GET.get('category', '').strip()
    group_slug = request.GET.get('group', '').strip()
    job_type = request.GET.get('job_type', '').strip()
    work_mode = request.GET.get('work_mode', '').strip()
    location = request.GET.get('location', '').strip()
    skill_id = request.GET.get('skill', '').strip()
    salary = request.GET.get('salary', '').strip()
    experience = request.GET.get('experience', '').strip()
    search_query = request.GET.get('q', '').strip()
    ordering = request.GET.get('sort', 'newest').strip()
    matcher = student_matcher(request.user)
    can_match = bool(matcher and matcher.can_match)

    if category_slug:
        jobs = jobs.filter(category__slug=category_slug)
    if group_slug:
        jobs = jobs.filter(group__slug=group_slug)
    if job_type in Job.JobType.values:
        jobs = jobs.filter(job_type=job_type)
    if work_mode in Job.WorkMode.values:
        jobs = jobs.filter(work_mode=work_mode)
    if experience in Job.Experience.values:
        jobs = jobs.filter(experience=experience)
    else:
        experience = ''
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
            | Q(group__name__icontains=search_query)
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
        # Phải chấm điểm mọi tin đã lọc rồi mới sắp xếp và chia trang; chỉ tải đầy đủ tin của trang.
        filters = request.GET.copy()
        filters.pop('page', None)
        ranked = ranked_job_ids(matcher, jobs.distinct(), filters.urlencode())
        page_obj = Paginator([pk for pk, _ in ranked], 10).get_page(request.GET.get('page'))
        page_obj.object_list = matcher.score_jobs(jobs_in_order(jobs, list(page_obj.object_list)))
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
            'job_groups': grouped_job_group_choices('slug'),
            'selected_group': group_slug,
            'skill_groups': grouped_skill_choices(),
            'job_types': Job.JobType.choices,
            'work_modes': Job.WorkMode.choices,
            'salary_filters': SALARY_FILTERS,
            'experiences': Job.Experience.choices,
            'selected_experience': experience,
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


SIMILAR_JOBS = 5


def similar_jobs(job):
    """Tin cùng nhóm công việc (hoặc cùng lĩnh vực nếu tin chưa có nhóm), mới nhất trước."""
    if job.group_id:
        jobs = open_jobs().filter(group_id=job.group_id)
    elif job.category_id:
        jobs = open_jobs().filter(category_id=job.category_id)
    else:
        return []
    return list(
        jobs.exclude(pk=job.pk).select_related('company').order_by('-created_at')[:SIMILAR_JOBS]
    )


def job_detail(request, pk):
    job = get_object_or_404(
        open_jobs().select_related('company', 'category', 'group').prefetch_related('skills'),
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
            'similar_jobs': similar_jobs(job),
            'missing_skills': missing_job_skills(job, profile) if is_student else [],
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
