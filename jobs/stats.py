"""Số liệu cho trang Thống kê thị trường.

- market_stats(): thị trường tuyển dụng, tính trên tin thật (nhập từ VietJobs + tin nhà tuyển dụng đăng).
- applicant_gaps(): ứng viên thường thiếu kỹ năng / chứng chỉ gì, tính trên các đơn ứng tuyển:
  so yêu cầu của tin với hồ sơ người nộp. Đơn của sinh viên mẫu (SAMPLE_STUDENT_PREFIX) được đếm
  riêng để trang ghi rõ phần nào là dữ liệu mô phỏng.
- personal_comparison(): so hồ sơ một sinh viên với kỹ năng / chứng chỉ ngành đó hay yêu cầu.

market_stats() quét hàng nghìn tin nên được cache CACHE_SECONDS cho mỗi bộ lọc (khóa cache gồm
cả dấu vân tay dữ liệu, xem data_version()).
"""
import hashlib
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from django.core.cache import cache
from django.db.models import Count, Max
from django.utils import timezone

from .certificates import TYPES, Certificate, find_certificates, level_display, meets
from .choices import Education, Experience, JobType, WorkMode
from .models import Category, Job, JobCertificate, Skill

CACHE_SECONDS = 3600
CACHE_VERSION = 1
SAMPLE_STUDENT_PREFIX = 'sample_sv_'

TOP_CATEGORIES = 12
TOP_LOCATIONS = 10
TOP_SKILLS = 15
PROVINCE_FILTER_CHOICES = 20
MIN_SALARY_JOBS = 20  # ngành có ít tin ghi lương hơn thì không tính trung vị
SALARY_BUCKETS = (  # (nhãn, cận dưới, cận trên) tính bằng triệu đồng
    ('Dưới 5 triệu', 0, 5),
    ('5 - 10 triệu', 5, 10),
    ('10 - 15 triệu', 10, 15),
    ('15 - 20 triệu', 15, 20),
    ('Trên 20 triệu', 20, None),
)
SALARY_AXIS_MAX = 30  # triệu, cận phải của thanh "Lương theo ngành"
MIN_GAP_APPLICATIONS = 5  # ngành có ít đơn hơn thì chưa kết luận
TOP_GAP_SKILLS = 8
TOP_GAP_SOFT = 5
PERSONAL_TOP_SKILLS = 10
PERSONAL_TOP_CERTIFICATES = 3
PERSONAL_MIN_CERT_SHARE = 1  # % số tin của ngành


def percent(part, whole):
    return round(100 * part / whole) if whole else 0


def data_version():
    """Dấu vân tay của dữ liệu tin: đổi khi có tin thêm / sửa / xóa hoặc chứng chỉ được dò lại.

    Đưa vào khóa cache nên số liệu tự tính lại khi dữ liệu đổi, kể cả khi lệnh nhập dữ liệu
    chạy ở tiến trình khác với máy chủ web.
    """
    jobs = Job.objects.aggregate(n=Count('id'), last=Max('updated_at'), top=Max('id'))
    certificates = JobCertificate.objects.aggregate(n=Count('id'), top=Max('id'))
    return f'{jobs["n"]}-{jobs["top"]}-{jobs["last"]}-{certificates["n"]}-{certificates["top"]}'


def cache_key(name, category=None, province=None):
    raw = f'{CACHE_VERSION}:{name}:{category.slug if category else "-"}:{province or "-"}:{data_version()}'
    return 'stats:' + hashlib.md5(raw.encode()).hexdigest()


def market_jobs(category=None, province=None):
    jobs = Job.objects.filter(is_active=True)
    if category:
        jobs = jobs.filter(category=category)
    if province:
        jobs = jobs.filter(location__icontains=province)
    return jobs


def split_locations(location):
    """'Hà Nội, TP. Hồ Chí Minh' -> ['Hà Nội', 'TP. Hồ Chí Minh'] (tin nhập đã chuẩn hóa tên tỉnh)."""
    return [part.strip() for part in location.split(',') if part.strip()]


def province_choices():
    """Các tỉnh/thành nhiều tin nhất, cho ô lọc."""
    key = cache_key('provinces')
    cached = cache.get(key)
    if cached is None:
        counter = Counter()
        for location in Job.objects.filter(is_active=True).values_list('location', flat=True):
            counter.update(split_locations(location))
        cached = [name for name, _ in counter.most_common(PROVINCE_FILTER_CHOICES)]
        cache.set(key, cached, CACHE_SECONDS)
    return cached


def job_salary(low, high):
    """Mức lương đại diện của một tin (triệu đồng): trung bình khoảng lương, hoặc mức duy nhất có ghi."""
    values = [value for value in (low, high) if value]
    return sum(values) / len(values) / 1_000_000 if values else None


def quartiles(values):
    if len(values) < 4:
        return None
    q1, median, q3 = statistics.quantiles(values, n=4)
    return {'p25': round(q1, 1), 'median': round(median, 1), 'p75': round(q3, 1)}


def distribution(jobs, field_name, choices):
    counts = dict(jobs.values_list(field_name).annotate(n=Count('id')))
    total = sum(counts.values())
    return [
        {'label': label, 'count': counts.get(value, 0), 'share': percent(counts.get(value, 0), total)}
        for value, label in choices
        if counts.get(value)
    ]


def certificate_rows(certificates, total):
    """[(code, level)] của các tin -> dòng thống kê: số tin, %, mức hay yêu cầu nhất."""
    by_code = defaultdict(list)
    for code, level in certificates:
        by_code[code].append(level)
    rows = []
    for code, levels in by_code.items():
        stated = Counter(level for level in levels if level is not None)
        common = stated.most_common(1)[0][0] if stated else None
        rows.append({
            'code': code,
            'label': TYPES[code].label,
            'group': TYPES[code].group,
            'count': len(levels),
            'share': percent(len(levels), total),
            'common_level': level_display(code, common) if common is not None else '',
            'stated_count': sum(stated.values()),
        })
    return sorted(rows, key=lambda row: row['count'], reverse=True)


def compute_market_stats(category=None, province=None):
    jobs = market_jobs(category, province)
    today = timezone.localdate()
    total = jobs.count()

    rows = list(jobs.values_list('salary_min', 'salary_max', 'category__name', 'location'))
    salaries = [job_salary(low, high) for low, high, _, _ in rows]
    with_salary = [value for value in salaries if value is not None]

    salary_buckets = []
    for label, low, high in SALARY_BUCKETS:
        count = sum(1 for value in with_salary if value >= low and (high is None or value < high))
        salary_buckets.append({'label': label, 'count': count, 'share': percent(count, len(with_salary))})

    by_category = defaultdict(list)
    for (low, high, name, _), value in zip(rows, salaries):
        if value is not None and name:
            by_category[name].append(value)

    category_counts = list(
        market_jobs(None, province).exclude(category=None)
        .values('category__name', 'category__slug').annotate(n=Count('id')).order_by('-n')
    )
    categories = [
        {
            'name': row['category__name'], 'slug': row['category__slug'], 'count': row['n'],
            'share': percent(row['n'], sum(item['n'] for item in category_counts)),
        }
        for row in category_counts[:TOP_CATEGORIES]
    ]
    salary_by_category = []
    for row in category_counts:
        values = by_category.get(row['category__name'], [])
        if len(values) >= MIN_SALARY_JOBS:
            spread = quartiles(values)
            position = {  # vị trí trên thanh 0 - SALARY_AXIS_MAX triệu, tính bằng %
                f'bar_{key}': round(100 * min(spread[name], SALARY_AXIS_MAX) / SALARY_AXIS_MAX, 1)
                for key, name in (('left', 'p25'), ('median', 'median'), ('right', 'p75'))
            }
            position['bar_width'] = round(position.pop('bar_right') - position['bar_left'], 1)
            salary_by_category.append({'name': row['category__name'], 'count': len(values), **spread, **position})
    salary_by_category.sort(key=lambda row: row['median'], reverse=True)

    location_counter = Counter()
    for *_, location in rows:
        location_counter.update(split_locations(location))
    locations = [
        {'name': name, 'count': count, 'share': percent(count, total)}
        for name, count in location_counter.most_common(TOP_LOCATIONS)
    ]

    skill_counts = (
        Job.skills.through.objects.filter(job__in=jobs)
        .values('skill_id').annotate(n=Count('job_id')).order_by('-n')[:TOP_SKILLS]
    )
    skill_names = {skill.pk: skill for skill in Skill.objects.all()}
    skills = [
        {
            'id': row['skill_id'],
            'name': skill_names[row['skill_id']].name,
            'group': skill_names[row['skill_id']].get_group_display(),
            'soft': skill_names[row['skill_id']].group == Skill.Group.SOFT,
            'count': row['n'],
            'share': percent(row['n'], total),
        }
        for row in skill_counts
    ]

    certificates = certificate_rows(
        JobCertificate.objects.filter(job__in=jobs).values_list('code', 'level'), total,
    )

    return {
        'overview': {
            'total': total,
            'open': jobs.filter(deadline__gte=today).count(),
            'companies': jobs.values('company').distinct().count(),
            'internships': jobs.filter(job_type=JobType.INTERNSHIP).count(),
            'with_salary': len(with_salary),
            'salary_share': percent(len(with_salary), total),
            'median_salary': round(statistics.median(with_salary), 1) if with_salary else None,
            'with_certificate': jobs.filter(certificates__isnull=False).distinct().count(),
        },
        'categories': categories,
        'salary_buckets': salary_buckets,
        'salary_by_category': salary_by_category,
        'locations': locations,
        'skills': skills,
        'certificates': certificates,
        'experience': distribution(jobs, 'experience', Experience.choices),
        'education': distribution(jobs, 'education', Education.choices),
        'job_types': distribution(jobs, 'job_type', JobType.choices),
        'work_modes': distribution(jobs, 'work_mode', WorkMode.choices),
    }


def market_stats(category=None, province=None):
    key = cache_key('market', category, province)
    data = cache.get(key)
    if data is None:
        data = compute_market_stats(category, province)
        cache.set(key, data, CACHE_SECONDS)
    return data


# ---------- Ứng viên thường thiếu gì ----------

def profile_certificates(profile):
    return find_certificates(profile.certificates) if profile else []


@dataclass
class ApplicationGap:
    """So một đơn: yêu cầu của tin với hồ sơ người nộp."""
    required_skills: set
    missing_skills: set
    certificate_status: dict = field(default_factory=dict)  # code -> 'ok' / 'low' / 'missing'

    @property
    def requirement_count(self):
        return len(self.required_skills) + len(self.certificate_status)

    @property
    def met_count(self):
        return (
            len(self.required_skills - self.missing_skills)
            + sum(1 for status in self.certificate_status.values() if status == 'ok')
        )


def compare(required_skills, required_certificates, have_skills, have_certificates):
    return ApplicationGap(
        required_skills=set(required_skills),
        missing_skills=set(required_skills) - set(have_skills),
        certificate_status={cert.code: meets(cert, have_certificates) for cert in required_certificates},
    )


def compute_applicant_gaps(category=None, province=None):
    from accounts.models import StudentProfile
    from applications.models import Application

    applications = list(
        Application.objects.exclude(status=Application.Status.WITHDRAWN)
        .filter(job__in=market_jobs(category, province))
        .values_list('job_id', 'job__category__name', 'student_id', 'student__username')
    )
    job_ids = {row[0] for row in applications}
    student_ids = {row[2] for row in applications}

    job_skills = defaultdict(set)
    for job_id, skill_id in Job.skills.through.objects.filter(job_id__in=job_ids).values_list('job_id', 'skill_id'):
        job_skills[job_id].add(skill_id)
    job_certs = defaultdict(list)
    for job_id, code, level in JobCertificate.objects.filter(job_id__in=job_ids).values_list('job_id', 'code', 'level'):
        job_certs[job_id].append(Certificate(code, level))

    profiles = {
        profile.user_id: profile
        for profile in StudentProfile.objects.filter(user_id__in=student_ids).prefetch_related('skills')
    }
    student_skills = {user_id: {skill.pk for skill in profile.skills.all()} for user_id, profile in profiles.items()}
    student_certs = {user_id: profile_certificates(profile) for user_id, profile in profiles.items()}

    skills = {skill.pk: skill for skill in Skill.objects.all()}

    def empty_group():
        return {
            'applications': 0, 'students': set(), 'sample': 0, 'coverage': [], 'cert_apps': 0,
            'skill_required': Counter(), 'skill_missing': Counter(),
            'cert_required': Counter(), 'cert_missing': Counter(), 'cert_low': Counter(),
        }

    overall = empty_group()
    per_category = defaultdict(empty_group)
    for job_id, category_name, student_id, username in applications:
        if student_id not in profiles:
            continue
        gap = compare(
            job_skills[job_id], job_certs[job_id], student_skills[student_id], student_certs[student_id],
        )
        for group in (overall, per_category[category_name or 'Chưa phân loại']):
            group['applications'] += 1
            group['students'].add(student_id)
            group['sample'] += username.startswith(SAMPLE_STUDENT_PREFIX)
            if gap.requirement_count:
                group['coverage'].append(gap.met_count / gap.requirement_count)
            group['skill_required'].update(gap.required_skills)
            group['skill_missing'].update(gap.missing_skills)
            group['cert_apps'] += bool(gap.certificate_status)
            for code, status in gap.certificate_status.items():
                group['cert_required'][code] += 1
                if status == 'missing':
                    group['cert_missing'][code] += 1
                elif status == 'low':
                    group['cert_low'][code] += 1

    def skill_rows(group, soft, limit):
        rows = [
            {
                'name': skills[skill_id].name,
                'group': skills[skill_id].get_group_display(),
                'required': group['skill_required'][skill_id],
                'missing': missing,
                'rate': percent(missing, group['skill_required'][skill_id]),
                'share': percent(missing, group['applications']),
            }
            for skill_id, missing in group['skill_missing'].most_common()
            if (skills[skill_id].group == Skill.Group.SOFT) == soft
        ]
        return rows[:limit]

    def cert_rows(group):
        rows = [
            {
                'code': code,
                'label': TYPES[code].label,
                'required': required,
                'missing': group['cert_missing'][code],
                'low': group['cert_low'][code],
                'rate': percent(group['cert_missing'][code] + group['cert_low'][code], required),
            }
            for code, required in group['cert_required'].items()
        ]
        return sorted(rows, key=lambda row: (row['missing'] + row['low'], row['required']), reverse=True)

    def summary(group):
        return {
            'applications': group['applications'],
            'students': len(group['students']),
            'sample': group['sample'],
            'sample_share': percent(group['sample'], group['applications']),
            'coverage': percent(sum(group['coverage']), len(group['coverage'])),
            'skills': skill_rows(group, soft=False, limit=TOP_GAP_SKILLS),
            'soft_skills': skill_rows(group, soft=True, limit=TOP_GAP_SOFT),
            'certificates': cert_rows(group),
            'missing_certificates': [row for row in cert_rows(group) if row['missing'] + row['low']],
            'cert_applications': group['cert_apps'],
        }

    categories = [
        {'name': name, **summary(group)}
        for name, group in per_category.items()
        if group['applications'] >= MIN_GAP_APPLICATIONS
    ]
    categories.sort(key=lambda row: row['applications'], reverse=True)
    return {'overall': summary(overall), 'categories': categories}


def applicant_gaps(category=None, province=None):
    """Không cache: vài trăm đơn tính trong vài chục ms, và phải phản ánh ngay đơn / hồ sơ mới."""
    return compute_applicant_gaps(category, province)


# ---------- So sánh với hồ sơ của sinh viên ----------

def personal_category(profile, category=None):
    """Ngành dùng để so: ngành đang lọc, không thì ngành quan tâm đầu tiên, không thì ngành nộp đơn nhiều nhất."""
    if category:
        return category
    interested = profile.interested_categories.order_by('pk').first()
    if interested:
        return interested
    row = (
        Category.objects.filter(jobs__applications__student=profile.user)
        .annotate(n=Count('jobs__applications')).order_by('-n').first()
    )
    return row


def personal_comparison(profile, category=None):
    category = personal_category(profile, category) if profile else None
    if category is None:
        return None
    jobs = market_jobs(category)
    total = jobs.count()
    if not total:
        return None
    have_skills = set(profile.skills.values_list('pk', flat=True))
    top = (
        Job.skills.through.objects.filter(job__in=jobs)
        .values('skill_id').annotate(n=Count('job_id')).order_by('-n')[:PERSONAL_TOP_SKILLS]
    )
    names = {skill.pk: skill for skill in Skill.objects.filter(pk__in=[row['skill_id'] for row in top])}
    skills = [
        {
            'name': names[row['skill_id']].name,
            'share': percent(row['n'], total),
            'has': row['skill_id'] in have_skills,
        }
        for row in top
    ]

    held = profile_certificates(profile)
    certificates = []
    for row in certificate_rows(JobCertificate.objects.filter(job__in=jobs).values_list('code', 'level'), total):
        if row['share'] < PERSONAL_MIN_CERT_SHARE and len(certificates) >= 1:
            continue
        level = JobCertificate.objects.filter(job__in=jobs, code=row['code']).exclude(level=None)
        common = Counter(level.values_list('level', flat=True)).most_common(1)
        required = Certificate(row['code'], common[0][0] if common else None)
        certificates.append({**row, 'status': meets(required, held), 'required': str(required)})
        if len(certificates) >= PERSONAL_TOP_CERTIFICATES:
            break

    return {
        'category': category,
        'total_jobs': total,
        'skills': skills,
        'have_count': sum(1 for skill in skills if skill['has']),
        'missing': [skill for skill in skills if not skill['has']],
        'certificates': certificates,
        'held_certificates': [str(cert) for cert in held],
    }
