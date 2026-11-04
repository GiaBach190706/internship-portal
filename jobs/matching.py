"""Tính % phù hợp giữa hồ sơ sinh viên và tin tuyển dụng.

Mỗi tiêu chí có điểm tối đa (WEIGHTS), tổng quy về thang 100.
- Tin không ghi thông tin của tiêu chí: bỏ tiêu chí đó khỏi phép tính.
- Sinh viên chưa điền: tạm tính MISSING_PROFILE_SCORE (50%), để hồ sơ sơ sài
  không được 100% chỉ nhờ một hai tiêu chí trùng.
"""
import json
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache

from django.contrib.staticfiles import finders

from .choices import WorkMode
from .locations import normalize_text, resolve_location
from .models import Job, format_million

WEIGHTS = {
    'skills': 25,
    'category': 20,
    'major': 10,
    'location': 15,
    'job_type': 10,
    'salary': 15,
    'work_mode': 5,
}

# Trùng chừng này kỹ năng (hoặc tất cả, nếu tin yêu cầu ít hơn) là đủ điểm kỹ năng.
SKILLS_FOR_FULL_SCORE = 3
# Tin không gắn kỹ năng: dò kỹ năng của sinh viên trong nội dung, trùng 2 là đủ điểm.
TEXT_SKILLS_FOR_FULL_SCORE = 2
# Lương tối đa của tin thấp hơn mong muốn không quá 20% thì được nửa điểm.
SALARY_TOLERANCE = 0.8
# Tỉ lệ điểm tạm tính cho tiêu chí sinh viên chưa điền trong hồ sơ.
MISSING_PROFILE_SCORE = 0.5

# Các cột cần để chấm điểm; khi xếp hạng hàng nghìn tin chỉ tải chừng này cho nhẹ.
SCORING_FIELDS = (
    'id', 'title', 'description', 'requirements', 'category', 'location',
    'work_mode', 'job_type', 'salary_min', 'salary_max', 'created_at',
)

LEVELS = (
    (80, 'high', 'Rất phù hợp'),
    (60, 'good', 'Phù hợp'),
    (40, 'fair', 'Khá phù hợp'),
)

# Nhóm ngành học (theo majors.json) -> các lĩnh vực (slug) liên quan.
MAJOR_GROUP_CATEGORIES = {
    'Máy tính và công nghệ thông tin': {'cong-nghe-thong-tin'},
    'Kỹ thuật và công nghệ kỹ thuật': {
        'san-xuat-ky-thuat', 'cong-nghe-thong-tin', 'xay-dung-kien-truc', 'logistics-xuat-nhap-khau',
        'dien-dien-tu-vien-thong',
    },
    'Kinh doanh và quản lý': {
        'kinh-doanh', 'marketing', 'ke-toan', 'tai-chinh-ngan-hang', 'nhan-su-hanh-chinh',
        'logistics-xuat-nhap-khau', 'cham-soc-khach-hang',
    },
    'Khoa học xã hội và hành vi': {
        'nhan-su-hanh-chinh', 'truyen-thong-bao-chi', 'giao-duc-dao-tao', 'marketing', 'cham-soc-khach-hang',
    },
    'Khoa học giáo dục và đào tạo giáo viên': {'giao-duc-dao-tao'},
    'Nhân văn': {
        'ngon-ngu-bien-phien-dich', 'giao-duc-dao-tao', 'truyen-thong-bao-chi', 'du-lich-nha-hang-khach-san',
    },
    'Sức khỏe': {'y-te-duoc'},
    'Nghệ thuật': {'thiet-ke', 'truyen-thong-bao-chi', 'marketing'},
    'Khoa học tự nhiên': {
        'y-te-duoc', 'san-xuat-ky-thuat', 'giao-duc-dao-tao', 'cong-nghe-thong-tin', 'nong-nghiep-moi-truong',
    },
    'Kiến trúc và xây dựng': {'xay-dung-kien-truc', 'thiet-ke'},
    'Báo chí và thông tin': {'truyen-thong-bao-chi', 'marketing'},
    'Nông, lâm nghiệp và thủy sản': {'nong-nghiep-moi-truong', 'san-xuat-ky-thuat', 'kinh-doanh'},
    'Du lịch, khách sạn, thể thao và dịch vụ cá nhân': {'du-lich-nha-hang-khach-san', 'cham-soc-khach-hang'},
    'Pháp luật': {'luat-phap-ly', 'nhan-su-hanh-chinh'},
    'Sản xuất và chế biến': {'san-xuat-ky-thuat'},
    'Dịch vụ vận tải': {'logistics-xuat-nhap-khau'},
    'Môi trường và bảo vệ môi trường': {'nong-nghiep-moi-truong', 'san-xuat-ky-thuat', 'xay-dung-kien-truc'},
    'Dịch vụ xã hội': {'nhan-su-hanh-chinh', 'giao-duc-dao-tao', 'cham-soc-khach-hang'},
}


@lru_cache(maxsize=1)
def major_groups():
    """Tên ngành (đã chuẩn hóa) -> nhóm ngành, đọc từ majors.json."""
    path = finders.find('portal/data/majors.json')
    if not path:
        return {}
    with open(path, encoding='utf-8') as file:
        return {normalize_text(name): group for name, group in json.load(file)}


@dataclass
class Reason:
    ok: bool | None  # True: đạt, None: đạt một phần, False: chưa đạt
    text: str
    missing: bool = False  # hồ sơ chưa điền tiêu chí này (text là tên tiêu chí)


@dataclass
class MatchResult:
    percent: int
    reasons: list = field(default_factory=list)
    total_criteria: int = len(WEIGHTS)

    @property
    def known_reasons(self):
        return [reason for reason in self.reasons if not reason.missing]

    @property
    def missing_reasons(self):
        return [reason for reason in self.reasons if reason.missing]

    @property
    def level(self):
        for minimum, key, _ in LEVELS:
            if self.percent >= minimum:
                return key
        return ''

    @property
    def label(self):
        for minimum, _, label in LEVELS:
            if self.percent >= minimum:
                return label
        return ''


class StudentMatcher:
    """Chuẩn bị dữ liệu hồ sơ một lần, rồi chấm điểm cho từng tin (cần prefetch skills)."""

    def __init__(self, profile):
        self.profile = profile
        self.skills = {skill.pk: skill.name for skill in profile.skills.all()} if profile else {}
        self.skill_keys = {
            pk: normalize_text(name) for pk, name in self.skills.items()
        }
        self.category_ids = (
            set(profile.interested_categories.values_list('pk', flat=True)) if profile else set()
        )
        self.major_categories = set()
        if profile and profile.field_of_study:
            group = major_groups().get(normalize_text(profile.field_of_study))
            self.major_categories = MAJOR_GROUP_CATEGORIES.get(group, set())
        self.location_key = (
            normalize_text(resolve_location(profile.preferred_location))
            if profile and profile.preferred_location
            else ''
        )
        self._job_location_keys = {}  # nhiều tin cùng địa điểm: chỉ chuẩn hóa một lần

    @property
    def can_match(self):
        """Cần ít nhất kỹ năng hoặc lĩnh vực thì % mới có ý nghĩa."""
        return bool(self.skills or self.category_ids)

    def score(self, job):
        earned = possible = 0
        reasons = []
        for criterion in (
            self._skills, self._category, self._major, self._location,
            self._job_type, self._salary, self._work_mode,
        ):
            outcome = criterion(job)
            if outcome is None:
                continue
            ratio, reason = outcome
            weight = WEIGHTS[criterion.__name__.lstrip('_')]
            earned += weight * ratio
            possible += weight
            reasons.append(reason)
        if not possible:
            return None
        return MatchResult(percent=round(100 * earned / possible), reasons=reasons)

    def score_jobs(self, jobs):
        """Gắn job.match cho từng tin; trả về danh sách tin."""
        jobs = list(jobs)
        for job in jobs:
            job.match = self.score(job) if self.can_match else None
        return jobs

    def rank(self, jobs):
        """Xếp hạng mọi tin trong queryset: [(id, percent)] giảm dần theo %, cùng % giữ thứ tự cũ."""
        light = list(
            jobs.select_related(None).prefetch_related(None)
            .only(*SCORING_FIELDS)
            .select_related('category')
        )
        # Một truy vấn lấy mọi cặp (tin, kỹ năng) thay cho prefetch (nhanh hơn nhiều với hàng nghìn tin).
        skill_ids = defaultdict(set)
        links = Job.skills.through.objects.filter(job__in=jobs.order_by().values('pk'))
        for job_id, skill_id in links.values_list('job_id', 'skill_id'):
            skill_ids[job_id].add(skill_id)
        for job in light:
            job.skill_ids = skill_ids[job.pk]
        ranked = [
            (job.pk, job.match.percent if job.match else -1)
            for job in self.score_jobs(light)
        ]
        ranked.sort(key=lambda row: row[1], reverse=True)
        return ranked

    @property
    def fingerprint(self):
        """Chuỗi đại diện cho dữ liệu hồ sơ dùng để chấm điểm (làm khóa cache)."""
        profile = self.profile
        return '|'.join(str(part) for part in (
            sorted(self.skills), sorted(self.category_ids), profile.field_of_study, self.location_key,
            profile.preferred_job_type, profile.expected_salary, profile.preferred_work_mode,
        ))

    # ---------- Các tiêu chí: trả về None (bỏ qua) hoặc (tỉ lệ 0..1, Reason) ----------

    @staticmethod
    def _missing(label):
        return MISSING_PROFILE_SCORE, Reason(None, label, missing=True)

    def _skills(self, job):
        if not self.skills:
            return self._missing('kỹ năng')
        job_skill_ids = getattr(job, 'skill_ids', None)
        if job_skill_ids is None:
            job_skill_ids = {skill.pk for skill in job.skills.all()}
        tagged = [self.skills[pk] for pk in self.skills if pk in job_skill_ids]
        needed = min(len(job_skill_ids), SKILLS_FOR_FULL_SCORE) if job_skill_ids else TEXT_SKILLS_FOR_FULL_SCORE
        mentioned = []
        # Chỉ dò nội dung khi kỹ năng gắn tag chưa đủ điểm (bỏ dấu cả mô tả khá tốn thời gian).
        if len(tagged) < needed:
            text = f' {normalize_text(" ".join((job.title, job.description, job.requirements)))} '
            mentioned = [
                self.skills[pk] for pk, key in self.skill_keys.items()
                if pk not in job_skill_ids and len(key) >= 3 and f' {key} ' in text
            ]
        matched = tagged + mentioned

        if not job_skill_ids and not mentioned:
            return None

        ratio = min(len(matched) / needed, 1)
        if not matched:
            return 0, Reason(False, 'Chưa có kỹ năng nào trùng với yêu cầu của tin')
        names = ', '.join(tagged + [f'{name} (nhắc trong mô tả)' for name in mentioned])
        return ratio, Reason(True if ratio == 1 else None, f'Kỹ năng phù hợp: {names}')

    def _category(self, job):
        if not job.category_id:
            return None
        if not self.category_ids:
            return self._missing('lĩnh vực quan tâm')
        if job.category_id in self.category_ids:
            return 1, Reason(True, f'Đúng lĩnh vực bạn quan tâm: {job.category.name}')
        return 0, Reason(False, f'Lĩnh vực {job.category.name} chưa nằm trong lựa chọn của bạn')

    def _major(self, job):
        if not job.category_id:
            return None
        if not (self.profile and self.profile.field_of_study):
            return self._missing('ngành học')
        if not self.major_categories:
            return None  # ngành tự nhập, không thuộc danh mục nên không đánh giá được
        if job.category.slug in self.major_categories:
            return 1, Reason(True, f'Ngành {self.profile.field_of_study} liên quan đến {job.category.name}')
        return 0, Reason(False, f'Ngành {self.profile.field_of_study} ít liên quan đến {job.category.name}')

    def _location(self, job):
        if not self.location_key:
            return self._missing('nơi làm việc mong muốn')
        if job.work_mode == WorkMode.REMOTE:
            return 1, Reason(True, 'Làm việc từ xa, không phụ thuộc địa điểm')
        job_key = self._job_location_keys.get(job.location)
        if job_key is None:
            job_key = self._job_location_keys[job.location] = normalize_text(resolve_location(job.location))
        if self.location_key in job_key or (job_key and job_key in self.location_key):
            return 1, Reason(True, f'Đúng nơi làm việc mong muốn: {job.location}')
        return 0, Reason(False, f'Làm việc tại {job.location}, khác nơi bạn mong muốn')

    def _job_type(self, job):
        preferred = self.profile.preferred_job_type if self.profile else ''
        if not preferred:
            return self._missing('loại công việc mong muốn')
        if job.job_type == preferred:
            return 1, Reason(True, f'Đúng hình thức mong muốn: {job.get_job_type_display()}')
        return 0, Reason(False, f'Hình thức {job.get_job_type_display()}, khác mong muốn của bạn')

    def _salary(self, job):
        expected = self.profile.expected_salary if self.profile else None
        if not expected:
            return self._missing('mức lương mong muốn')
        top = job.salary_max or job.salary_min
        if not top:
            return 0.5, Reason(None, 'Lương thỏa thuận, chưa rõ có đạt mong muốn không')
        wanted = f'{format_million(expected)} triệu'
        if top >= expected:
            return 1, Reason(True, f'Lương {job.salary_display}, đạt mức mong muốn {wanted}')
        if top >= expected * SALARY_TOLERANCE:
            return 0.5, Reason(None, f'Lương {job.salary_display}, thấp hơn một chút so với {wanted}')
        return 0, Reason(False, f'Lương {job.salary_display}, thấp hơn mức mong muốn {wanted}')

    def _work_mode(self, job):
        preferred = self.profile.preferred_work_mode if self.profile else ''
        if not preferred:
            return self._missing('hình thức làm việc mong muốn')
        if job.work_mode == preferred:
            return 1, Reason(True, f'Đúng chế độ làm việc: {job.get_work_mode_display()}')
        if WorkMode.HYBRID in (job.work_mode, preferred):
            return 0.5, Reason(None, f'Chế độ {job.get_work_mode_display()}, gần với mong muốn của bạn')
        return 0, Reason(False, f'Chế độ {job.get_work_mode_display()}, khác mong muốn của bạn')
