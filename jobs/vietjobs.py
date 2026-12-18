"""Nhập tin tuyển dụng thật từ bộ dữ liệu VietJobs (LREC 2026, thu thập từ TopCV tháng 7/2025).

Bộ dữ liệu không có thông tin công ty nên tin được gom vào các công ty mô phỏng theo lĩnh vực
và tỉnh/thành; không có hạn nộp nên hạn nộp được sinh ngẫu nhiên trong khoảng cho trước.
"""
import ast
import csv
import random
import re
from collections import defaultdict
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .certificates import sync_job_certificates
from .classification import JobRecord, get_classifier
from .locations import split_provinces
from .models import Category, Company, Job, JobGroup, Skill, sync_job_groups

SOURCE = 'vietjobs'
EMPLOYER_PREFIX = 'vj_company_'
JOBS_PER_COMPANY = 25
CREATED_WITHIN_DAYS = 30

# Kinh nghiệm được xem là phù hợp sinh viên với tin toàn thời gian.
STUDENT_EXPERIENCE = {'Không yêu cầu', '2 tháng', '3 tháng', '6 tháng', '8 tháng', '9 tháng'}
STUDENT_CONTRACTS = ('Thực tập', 'Bán thời gian', 'Thời vụ', 'Cộng tác viên')
INTERN_TITLE_WORDS = ('thực tập', 'intern')

COMPANY_KINDS = ('Công ty TNHH', 'Công ty Cổ phần')
COMPANY_SECTORS = {
    'cong-nghe-thong-tin': ('Công nghệ', 'Giải pháp Phần mềm', 'Công nghệ Số'),
    'marketing': ('Truyền thông', 'Quảng cáo', 'Marketing'),
    'ke-toan': ('Dịch vụ Kế toán', 'Tư vấn Tài chính'),
    'tai-chinh-ngan-hang': ('Đầu tư Tài chính', 'Bảo hiểm', 'Tài chính'),
    'thiet-ke': ('Thiết kế Sáng tạo', 'Media', 'Nội thất'),
    'kinh-doanh': ('Thương mại', 'Thương mại Dịch vụ', 'Phân phối'),
    'cham-soc-khach-hang': ('Dịch vụ Khách hàng', 'Thương mại Dịch vụ'),
    'nhan-su-hanh-chinh': ('Tư vấn Nhân sự', 'Dịch vụ Văn phòng'),
    'luat-phap-ly': ('Tư vấn Luật', 'Tư vấn Doanh nghiệp'),
    'truyen-thong-bao-chi': ('Truyền thông', 'Media', 'Sự kiện'),
    'san-xuat-ky-thuat': ('Sản xuất', 'Cơ khí', 'Công nghiệp'),
    'xay-dung-kien-truc': ('Xây dựng', 'Kiến trúc', 'Bất động sản'),
    'du-lich-nha-hang-khach-san': ('Du lịch', 'Nhà hàng', 'Khách sạn'),
    'giao-duc-dao-tao': ('Giáo dục', 'Đào tạo'),
    'y-te-duoc': ('Dược phẩm', 'Y tế', 'Thiết bị Y tế'),
    'logistics-xuat-nhap-khau': ('Logistics', 'Vận tải', 'Xuất nhập khẩu'),
    'ngon-ngu-bien-phien-dich': ('Dịch thuật', 'Ngoại ngữ'),
    'dien-dien-tu-vien-thong': ('Điện tử', 'Kỹ thuật Điện', 'Viễn thông'),
    'nong-nghiep-moi-truong': ('Nông nghiệp', 'Môi trường', 'Năng lượng'),
}
BRAND_WORDS = (
    'An', 'Bình', 'Minh', 'Phúc', 'Thịnh', 'Hưng', 'Tâm', 'Lam', 'Sơn', 'Kim', 'Hải', 'Ngọc',
    'Quang', 'Trí', 'Gia', 'Thành', 'Khang', 'Vĩnh', 'Đạt', 'Nhật', 'Hoàng', 'Tín', 'Lộc', 'Phát',
    'Hòa', 'Mai', 'Tùng', 'Bảo', 'Thiên', 'Nguyên',
)
COMPANY_SIZES = [value for value, _ in Company.Size.choices]


def parse_list(text):
    """"['A', 'B']" -> ['A', 'B']; chuỗi thường -> [chuỗi]."""
    text = (text or '').strip()
    if not text or text in ('[]', 'UNK'):
        return []
    if text.startswith('['):
        try:
            return [str(item).strip() for item in ast.literal_eval(text) if str(item).strip()]
        except (ValueError, SyntaxError):
            pass
    return [part.strip() for part in text.split(',') if part.strip()]


def split_sentences(line):
    """Tách câu sau . ; ! ? khi câu sau viết hoa; không tách sau viết tắt ngắn như "TP." hay "Q."."""
    sentences = []
    for piece in re.split(r'(?<=[.;!?])\s+', line):
        last_word = sentences[-1].rsplit(' ', 1)[-1] if sentences else ''
        if sentences and (not piece[:1].isupper() or len(last_word) <= 3):
            sentences[-1] += ' ' + piece
        else:
            sentences.append(piece)
    return sentences


def format_paragraph(text):
    """Tách đoạn văn liền (bộ dữ liệu đã gộp dòng) thành từng ý trên một dòng cho dễ đọc."""
    text = (text or '').strip()
    if '\n' in text:
        return '\n'.join(line.strip() for line in text.splitlines() if line.strip())
    text = re.sub(r'\s{2,}', '\n', text)
    parts = [part.strip() for line in text.splitlines() for part in split_sentences(line)]
    parts = [part for part in parts if part]
    if len(parts) < 3:
        return '\n'.join(parts)
    return '\n'.join(part if part[:1] in '-•+*' else f'- {part}' for part in parts)


def skill_texts_of(raw):
    """Các danh sách kỹ năng của một tin (dòng CSV hoặc raw_data đã lưu)."""
    return [
        item
        for key in ('technical_skills', 'soft_skills', 'languages_required')
        for item in (raw.get(key) if isinstance(raw.get(key), list) else parse_list(raw.get(key, '')))
    ]


def is_student_suitable(row):
    if row['country'] != 'Việt Nam':
        return False
    title = row['job_title'].lower()
    contract = row['contract_type']
    return (
        any(word in title for word in INTERN_TITLE_WORDS)
        or any(kind in contract for kind in STUDENT_CONTRACTS)
        or row['experience_required'] in STUDENT_EXPERIENCE
    )


def to_vnd(millions):
    try:
        value = float(millions)
    except (TypeError, ValueError):
        return None
    return int(value * 1_000_000) if value > 0 else None


def read_rows(path):
    csv.field_size_limit(10**9)
    with open(path, encoding='utf-8-sig', newline='') as file:
        for number, row in enumerate(csv.DictReader(file), start=1):
            yield number, row


def delete_imported():
    """Xóa toàn bộ tin, công ty và tài khoản mô phỏng đã nhập từ VietJobs. Trả về số tin đã xóa."""
    job_count = Job.objects.filter(source=SOURCE).count()
    Job.objects.filter(source=SOURCE).delete()
    get_user_model().objects.filter(username__startswith=EMPLOYER_PREFIX).delete()
    return job_count


class Importer:
    def __init__(self, deadline_from, deadline_to, seed=2026, limit=None, stdout=None):
        self.deadline_from = deadline_from
        self.deadline_to = deadline_to
        self.random = random.Random(seed)
        self.limit = limit
        self.classifier = get_classifier()
        self.categories = {category.slug: category for category in Category.objects.all()}
        sync_job_groups()
        self.groups = {group.slug: group for group in JobGroup.objects.all()}
        self.skills = {skill.name: skill for skill in Skill.objects.all()}
        self.used_company_names = set(Company.objects.values_list('name', flat=True))
        self.stats = defaultdict(int)

    # ---------- Đọc và chuẩn hóa ----------

    def build_job(self, number, row):
        qualifications = parse_list(row['qualifications'])
        result = self.classifier.classify(JobRecord(
            title=row['job_title'],
            description=row['description'],
            requirements=row['requirements_text'],
            source_category=row['category'],
            contract_type=row['contract_type'],
            experience=row['experience_required'],
            qualifications=qualifications,
            skill_texts=skill_texts_of(row),
            working_hours=row['working_hours'],
        ))
        provinces, _ = split_provinces(row['location'])
        location = ', '.join(provinces) or row['location'].strip().title() or 'Toàn quốc'
        salary_min, salary_max = to_vnd(row['salary_min']), to_vnd(row['salary_max'])
        if salary_min and salary_max and salary_min > salary_max:
            salary_min, salary_max = salary_max, salary_min
        benefits = parse_list(row['benefits'])

        job = Job(
            title=row['job_title'].strip()[:255],
            category=self.categories.get(result.category_slug),
            group=self.groups.get(result.group_slug),
            description=format_paragraph(row['description']) or row['job_title'],
            requirements=format_paragraph(row['requirements_text']) or '- ' + '\n- '.join(qualifications),
            benefits='\n'.join(f'- {item}' for item in benefits),
            job_type=result.job_type,
            work_mode=result.work_mode,
            experience=result.experience,
            education=result.education,
            working_hours=row['working_hours'].strip()[:255],
            salary_min=salary_min,
            salary_max=salary_max,
            location=location[:255],
            deadline=self.random_deadline(),
            is_active=True,
            source=SOURCE,
            source_id=str(number),
            raw_data={
                'category': row['category'],
                'contract_type': row['contract_type'],
                'experience_required': row['experience_required'],
                'qualifications': qualifications,
                'technical_skills': parse_list(row['technical_skills']),
                'soft_skills': parse_list(row['soft_skills']),
                'languages_required': parse_list(row['languages_required']),
                'salary': row['salary'],
                'location': row['location'],
            },
            classified_by=result.classified_by,
            classification_confidence=result.confidence,
        )
        job.skill_names = result.skills
        job.province = provinces[0] if provinces else 'Khác'
        return job

    def random_deadline(self):
        span = (self.deadline_to - self.deadline_from).days
        return self.deadline_from + timedelta(days=self.random.randint(0, max(span, 0)))

    def random_created_at(self):
        now = timezone.now()
        return now - timedelta(minutes=self.random.randint(0, CREATED_WITHIN_DAYS * 24 * 60))

    # ---------- Công ty mô phỏng ----------

    def company_name(self, slug):
        sectors = COMPANY_SECTORS.get(slug, ('Thương mại Dịch vụ', 'Đầu tư Phát triển'))
        for _ in range(1000):
            name = '{} {} {} {}'.format(
                self.random.choice(COMPANY_KINDS),
                self.random.choice(sectors),
                *self.random.sample(BRAND_WORDS, 2),
            )
            if name not in self.used_company_names:
                self.used_company_names.add(name)
                return name
        raise RuntimeError('Không sinh được tên công ty mới.')

    def create_companies(self, jobs):
        """Gom tin theo (lĩnh vực, tỉnh đầu tiên), mỗi công ty tối đa JOBS_PER_COMPANY tin."""
        User = get_user_model()
        groups = defaultdict(list)
        for job in jobs:
            groups[(job.category.slug if job.category else '', job.province)].append(job)

        start = User.objects.filter(username__startswith=EMPLOYER_PREFIX).count() + 1
        number = start
        for (slug, province), group in sorted(groups.items()):
            category = self.categories.get(slug)
            for offset in range(0, len(group), JOBS_PER_COMPANY):
                user = User(
                    username=f'{EMPLOYER_PREFIX}{number:04}',
                    email=f'{EMPLOYER_PREFIX}{number:04}@example.test',
                    role=User.Role.EMPLOYER,
                )
                user.set_unusable_password()
                user.save()
                name = self.company_name(slug)
                field_text = f'lĩnh vực {category.name}' if category else 'nhiều lĩnh vực'
                company = Company.objects.create(
                    employer=user,
                    name=name,
                    description=(
                        f'{name} là doanh nghiệp mô phỏng hoạt động trong {field_text} tại {province}. '
                        'Các tin tuyển dụng của công ty được lấy từ bộ dữ liệu VietJobs '
                        '(LREC 2026, thu thập từ TopCV tháng 7/2025); tên và thông tin công ty là giả lập.'
                    ),
                    location=province,
                    company_size=self.random.choice(COMPANY_SIZES),
                )
                if category:
                    company.industries.add(category)
                for job in group[offset:offset + JOBS_PER_COMPANY]:
                    job.company = company
                number += 1
        self.stats['companies'] = number - start

    # ---------- Chạy ----------

    def run(self, path):
        jobs = []
        for number, row in read_rows(path):
            self.stats['rows'] += 1
            if not is_student_suitable(row):
                continue
            jobs.append(self.build_job(number, row))
            if self.limit and len(jobs) >= self.limit:
                break

        with transaction.atomic():
            self.create_companies(jobs)
            Job.objects.bulk_create(jobs, batch_size=500)
            created_at = [self.random_created_at() for _ in jobs]
            for job, moment in zip(jobs, created_at):
                job.created_at = moment
            Job.objects.bulk_update(jobs, ['created_at'], batch_size=500)

            Through = Job.skills.through
            links = [
                Through(job_id=job.pk, skill_id=self.skills[name].pk)
                for job in jobs
                for name in job.skill_names
                if name in self.skills
            ]
            Through.objects.bulk_create(links, batch_size=1000)
            self.stats['certificates'] = sync_job_certificates(jobs)

        self.stats['jobs'] = len(jobs)
        self.stats['skill_links'] = len(links)
        self.stats['uncategorized'] = sum(1 for job in jobs if not job.category)
        return self.stats


def parse_date(text):
    return datetime.strptime(text, '%Y-%m-%d').date()


MIN_DEADLINE_SPAN = timedelta(weeks=8)


def default_deadline_range(today=None):
    """Khoảng hạn nộp mặc định: 05/11 - 31/12/2026, không sớm hơn ngày mai.

    Nhập sau thời điểm đó thì khoảng hạn nộp kéo dài ít nhất 8 tuần tính từ ngày mai,
    để tin không hết hạn cùng lúc ngay sau khi nhập.
    """
    today = today or timezone.localdate()
    start = max(parse_date('2026-11-05'), today + timedelta(days=1))
    end = max(parse_date('2026-12-31'), start + MIN_DEADLINE_SPAN)
    return start, end
