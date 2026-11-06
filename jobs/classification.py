"""Phân loại tin tuyển dụng nhập từ nguồn ngoài: lĩnh vực, kỹ năng, kinh nghiệm, trình độ...

Bộ phân loại mặc định dùng luật từ khóa (RuleClassifier). Muốn đổi sang AI, viết một lớp có
cùng phương thức classify(record) -> Classification rồi trỏ settings.JOB_CLASSIFIER tới lớp đó;
lệnh nhập dữ liệu không cần sửa gì.
"""
import re
from dataclasses import dataclass, field
from functools import lru_cache

from django.conf import settings
from django.utils.module_loading import import_string

from .choices import Education, Experience, JobType, WorkMode
from .job_groups import JOB_GROUPS
from .locations import normalize_text

# Điểm cộng khi nhóm khớp thuộc đúng lĩnh vực bộ dữ liệu đã gán (chỉ để phân xử khi hai nhóm
# khớp gần ngang nhau; tiêu đề vẫn quyết định chính vì nhãn lĩnh vực của bộ dữ liệu hay sai).
SAME_CATEGORY_BONUS = 5

# Lĩnh vực của VietJobs -> (slug mặc định, [(từ khóa trong tiêu đề, slug thay thế)]).
# Một số lĩnh vực của bộ dữ liệu gộp nhiều lĩnh vực của web nên tách tiếp theo tiêu đề.
VIETJOBS_CATEGORIES = {
    'kinh_doanh_bán_hàng_chăm_sóc_khách_hàng': ('kinh-doanh', [
        (('cham soc khach hang', 'cskh', 'customer service', 'tong dai', 'call center', 'hotline'),
         'cham-soc-khach-hang'),
    ]),
    'sản_xuất_lao_động_phổ_thông_cơ_khí': ('san-xuat-ky-thuat', []),
    'marketing_truyền_thông_quảng_cáo_nội_dung': ('marketing', [
        (('truyen thong', 'bien tap', 'phong vien', 'bao chi', 'pr '), 'truyen-thong-bao-chi'),
    ]),
    'tài_chính_kế_toán_ngân_hàng_bảo_hiểm': ('tai-chinh-ngan-hang', [
        (('ke toan', 'kiem toan', 'thu quy', 'accountant', 'accounting'), 'ke-toan'),
    ]),
    'du_lịch_nhà_hàng_khách_sạn_dịch_vụ': ('du-lich-nha-hang-khach-san', []),
    'thiết_kế_nghệ_thuật_giải_trí_truyền_hình_báo_chí': ('thiet-ke', [
        (('phong vien', 'bien tap', 'bao chi', 'truyen hinh', 'dan chuong trinh', 'mc '), 'truyen-thong-bao-chi'),
    ]),
    'nhân_sự_hành_chính_pháp_chế_tư_vấn': ('nhan-su-hanh-chinh', [
        (('phap che', 'phap ly', 'luat', 'legal'), 'luat-phap-ly'),
    ]),
    'xây_dựng_kiến_trúc_bất_động_sản': ('xay-dung-kien-truc', [
        (('kinh doanh', 'sale', 'tu van', 'moi gioi', 'chuyen vien bat dong san'), 'kinh-doanh'),
    ]),
    'công_nghệ_thông_tin_kỹ_thuật_số': ('cong-nghe-thong-tin', []),
    'logistics_vận_tải_chuỗi_cung_ứng': ('logistics-xuat-nhap-khau', []),
    'kỹ_thuật_điện_điện_tử_viễn_thông': ('dien-dien-tu-vien-thong', []),
    'giáo_dục_đào_tạo_nghiên_cứu': ('giao-duc-dao-tao', []),
    'y_tế_dược_chăm_sóc_sức_khỏe_công_nghệ_sinh_học': ('y-te-duoc', []),
    'ngôn_ngữ_dịch_thuật': ('ngon-ngu-bien-phien-dich', []),
    'nông_nghiệp_năng_lượng_môi_trường': ('nong-nghiep-moi-truong', []),
    'nhóm_nghề_khác': (None, []),
}

# Kỹ năng trong danh mục -> từ khóa (đã chuẩn hóa) để dò trong danh sách kỹ năng của tin.
SKILL_KEYWORDS = {
    'Giao tiếp': ('giao tiep', 'communication'),
    'Làm việc nhóm': ('lam viec nhom', 'teamwork', 'lam viec theo nhom'),
    'Thuyết trình': ('thuyet trinh', 'presentation'),
    'Quản lý thời gian': ('quan ly thoi gian', 'time management'),
    'Giải quyết vấn đề': ('giai quyet van de', 'problem solving'),
    'Tư duy phản biện': ('tu duy phan bien', 'tu duy logic', 'critical thinking'),
    'Đàm phán': ('dam phan', 'thuong luong', 'negotiation'),
    'Lãnh đạo nhóm': ('lanh dao', 'quan ly nhom', 'leadership'),
    'Sáng tạo': ('sang tao', 'creative', 'creativity'),
    'Chịu được áp lực': ('ap luc',),
    'Tiếng Anh': ('tieng anh', 'english', 'toeic', 'ielts'),
    'Tiếng Nhật': ('tieng nhat', 'japanese', 'jlpt'),
    'Tiếng Hàn': ('tieng han', 'korean', 'topik'),
    'Tiếng Trung': ('tieng trung', 'tieng hoa', 'chinese', 'hsk'),
    'Tiếng Pháp': ('tieng phap', 'french'),
    'Tiếng Đức': ('tieng duc', 'german'),
    'Tin học văn phòng': ('tin hoc van phong', 'ms office', 'microsoft office'),
    'Excel': ('excel',),
    'Word': ('word',),
    'PowerPoint': ('powerpoint',),
    'Google Workspace': ('google sheet', 'google workspace', 'google docs'),
    'Soạn thảo văn bản': ('soan thao van ban',),
    'Python': ('python',),
    'Django': ('django',),
    'SQL': ('sql', 'mysql', 'postgresql', 'sql server'),
    'JavaScript': ('javascript', 'typescript', 'nodejs', 'node js'),
    'Java': ('java', 'spring boot'),
    'C#': ('c sharp', 'net core', 'asp net'),
    'PHP': ('php', 'laravel'),
    'HTML/CSS': ('html', 'css'),
    'ReactJS': ('react', 'reactjs'),
    'Git': ('git', 'github', 'gitlab'),
    'Kiểm thử phần mềm': ('kiem thu', 'tester', 'testing', 'qa qc phan mem'),
    'Phân tích dữ liệu': ('phan tich du lieu', 'data analysis', 'power bi', 'tableau'),
    'Quản trị mạng': ('quan tri mang', 'network', 'ccna'),
    'Digital Marketing': ('digital marketing', 'marketing online'),
    'SEO': ('seo',),
    'Content Marketing': ('content', 'viet bai', 'sang tao noi dung'),
    'Facebook Ads': ('facebook ads', 'fb ads', 'quang cao facebook'),
    'Google Ads': ('google ads', 'quang cao google'),
    'Quản lý mạng xã hội': ('mang xa hoi', 'social media', 'fanpage', 'tiktok'),
    'Copywriting': ('copywriting', 'copywriter'),
    'Nghiên cứu thị trường': ('nghien cuu thi truong', 'market research'),
    'PR - Quan hệ công chúng': ('quan he cong chung', 'public relations'),
    'Tư vấn bán hàng': ('tu van ban hang', 'ky nang ban hang', 'ban hang'),
    'Telesales': ('telesale', 'telesales'),
    'Chăm sóc khách hàng': ('cham soc khach hang', 'cskh', 'customer service'),
    'Phát triển thị trường': ('phat trien thi truong', 'mo rong thi truong'),
    'Quản lý quan hệ khách hàng (CRM)': ('crm',),
    'Thương mại điện tử': ('thuong mai dien tu', 'shopee', 'lazada', 'tiktok shop', 'e commerce', 'ecommerce'),
    'Kế toán tổng hợp': ('ke toan tong hop',),
    'Kế toán thuế': ('ke toan thue', 'bao cao thue', 'quyet toan thue'),
    'Phần mềm MISA': ('misa',),
    'Lập báo cáo tài chính': ('bao cao tai chinh',),
    'Phân tích tài chính': ('phan tich tai chinh', 'financial analysis'),
    'Kiểm toán': ('kiem toan', 'audit'),
    'Photoshop': ('photoshop',),
    'Illustrator': ('illustrator',),
    'Figma': ('figma',),
    'Canva': ('canva',),
    'Thiết kế UI/UX': ('ui ux', 'ui design', 'ux design'),
    'Dựng video': ('dung video', 'edit video', 'premiere', 'capcut', 'after effects', 'chinh sua video'),
    'AutoCAD': ('autocad', 'cad'),
    'Chụp ảnh': ('chup anh', 'nhiep anh', 'photography'),
    'Tuyển dụng': ('tuyen dung', 'recruitment'),
    'Hành chính văn phòng': ('hanh chinh van phong', 'hanh chinh nhan su'),
    'Lương thưởng (C&B)': ('c b', 'tinh luong', 'luong thuong', 'bao hiem xa hoi'),
    'Đào tạo nội bộ': ('dao tao noi bo',),
    'Soạn thảo hợp đồng': ('soan thao hop dong',),
    'Nghiên cứu pháp luật': ('phap luat', 'phap ly'),
    'Xuất nhập khẩu': ('xuat nhap khau', 'thu tuc hai quan', 'import export'),
    'Logistics': ('logistics', 'van tai', 'chuoi cung ung', 'supply chain'),
    'Quản lý kho': ('quan ly kho', 'thu kho', 'kho van', 'nhap xuat kho'),
    'Mua hàng': ('mua hang', 'purchasing'),
    'Quản lý chất lượng (QA/QC)': ('qa', 'qc', 'quan ly chat luong', 'kiem soat chat luong'),
    # Không dùng "ban ve" trơn: bỏ dấu thì "bán vé" cũng thành "ban ve".
    'Đọc bản vẽ kỹ thuật': (
        'doc ban ve', 'hieu ban ve', 'ban ve ky thuat', 'ban ve thiet ke', 'ban ve xay dung', 'trien khai ban ve',
    ),
    'Giảng dạy': ('giang day', 'su pham', 'teaching'),
    'Gia sư': ('gia su',),
    'Điều dưỡng': ('dieu duong',),
    'Dược': ('duoc si', 'duoc pham'),
    'Lễ tân': ('le tan', 'receptionist'),
    'Hướng dẫn du lịch': ('huong dan vien', 'huong dan du lich', 'tour guide'),
    'Pha chế': ('pha che', 'barista', 'bartender'),
    'Điện công nghiệp': ('dien cong nghiep',),
    'Điện tử - Viễn thông': ('dien tu vien thong', 'vien thong', 'linh kien dien tu', 'mach dien tu'),
    'Lập trình PLC': ('plc',),
    'Bảo trì - Sửa chữa thiết bị': ('bao tri', 'sua chua', 'bao duong'),
    'Kỹ thuật nông nghiệp': ('nong nghiep', 'trong trot', 'chan nuoi', 'nong hoc'),
    'Xử lý môi trường': ('xu ly nuoc thai', 'xu ly chat thai', 'ky thuat moi truong', 'quan trac moi truong'),
    'An toàn lao động': ('an toan lao dong', 'atvsld', 'hse'),
}
MAX_SKILLS_PER_JOB = 8

# Loại hợp đồng của VietJobs -> loại công việc (xét theo thứ tự).
JOB_TYPE_KEYWORDS = (
    ('thuc tap', JobType.INTERNSHIP),
    ('cong tac vien', JobType.COLLABORATOR),
    ('thoi vu', JobType.COLLABORATOR),
    ('ban thoi gian', JobType.PART_TIME),
)
INTERN_TITLE_KEYWORDS = ('thuc tap', 'intern', 'tts ')

REMOTE_KEYWORDS = ('remote', 'lam viec tu xa', 'work from home', 'wfh', 'online tai nha', 'lam tai nha')
HYBRID_KEYWORDS = ('hybrid',)

# Trình độ: từ khóa -> mức, lấy mức thấp nhất được nhắc ("Cao đẳng trở lên", "Cao đẳng, Đại học").
EDUCATION_KEYWORDS = (
    (('khong yeu cau',), Education.NONE),
    (('thpt', 'pho thong', 'cap 3', '12 12', 'trung hoc'), Education.HIGH_SCHOOL),
    (('trung cap',), Education.VOCATIONAL),
    (('cao dang',), Education.COLLEGE),
    (('dai hoc', 'cu nhan', 'dh ', 'university', 'bachelor', 'ky su'), Education.UNIVERSITY),
    (('thac si', 'sau dai hoc', 'tien si', 'master'), Education.POSTGRADUATE),
)


@dataclass
class JobRecord:
    """Một tin ở dạng thô, chưa chuẩn hóa (đầu vào của bộ phân loại)."""
    title: str
    description: str = ''
    requirements: str = ''
    source_category: str = ''
    contract_type: str = ''
    experience: str = ''
    qualifications: list = field(default_factory=list)
    skill_texts: list = field(default_factory=list)
    working_hours: str = ''


@dataclass
class Classification:
    category_slug: str | None
    skills: list
    job_type: str
    work_mode: str
    experience: str
    education: str
    confidence: int  # 0..100, độ tin cậy của phần lĩnh vực / nhóm
    group_slug: str | None = None
    classified_by: str = 'rule'


@lru_cache(maxsize=None)
def padded_keywords(keywords):
    return tuple(f' {normalize_text(keyword)} ' for keyword in keywords)


def contains_any(text, keywords):
    """text đã chuẩn hóa có chứa trọn một từ khóa nào không (so khớp theo nguyên từ)."""
    padded = f' {text} '
    return any(keyword in padded for keyword in padded_keywords(tuple(keywords)))


@lru_cache(maxsize=1)
def group_rules():
    """[(từ khóa có đệm khoảng trắng, độ dài, slug nhóm, slug lĩnh vực)]."""
    return [
        (f' {normalize_text(keyword)} ', len(normalize_text(keyword)), slug, category_slug)
        for category_slug, slug, _, keywords in JOB_GROUPS
        for keyword in keywords
    ]


def match_group(title, base_category=None):
    """Nhóm công việc theo tiêu đề: từ khóa khớp dài nhất thắng. Trả về (slug nhóm, slug lĩnh vực)."""
    title = re.sub(r'\([^)]*\)', ' ', title)  # "(Biết tiếng Trung)", "(N2, không cần KN)" chỉ là ghi chú
    padded = f' {normalize_text(title)} '
    best, best_score = (None, None), 0
    for keyword, length, slug, category_slug in group_rules():
        if keyword in padded:
            score = length + (SAME_CATEGORY_BONUS if category_slug == base_category else 0)
            if score > best_score:
                best, best_score = (slug, category_slug), score
    return best


class RuleClassifier:
    def classify(self, record):
        title = normalize_text(record.title)
        category, confidence = self.category(record.source_category, title)
        group, group_category = match_group(record.title, category)
        if group:
            confidence = 85 if group_category == category else 70
            category = group_category
        return Classification(
            group_slug=group,
            category_slug=category,
            skills=self.skills(record),
            job_type=self.job_type(record.contract_type, title),
            work_mode=self.work_mode(record, title),
            experience=self.experience(record.experience),
            education=self.education(record.qualifications),
            confidence=confidence,
        )

    def category(self, source_category, title):
        default, overrides = VIETJOBS_CATEGORIES.get(source_category, (None, []))
        for keywords, slug in overrides:
            if contains_any(title, keywords):
                return slug, 80
        if default is None:
            return None, 0
        return default, 90 if not overrides else 75

    def skills(self, record):
        text = ' | '.join(normalize_text(item) for item in record.skill_texts)
        found = [name for name, keywords in SKILL_KEYWORDS.items() if contains_any(text, keywords)]
        return found[:MAX_SKILLS_PER_JOB]

    def job_type(self, contract_type, title):
        if contains_any(title, INTERN_TITLE_KEYWORDS):
            return JobType.INTERNSHIP
        contract = normalize_text(contract_type)
        for keyword, job_type in JOB_TYPE_KEYWORDS:
            if keyword in contract:
                return job_type
        return JobType.FULL_TIME

    def work_mode(self, record, title):
        if contains_any(title, REMOTE_KEYWORDS) or contains_any(normalize_text(record.working_hours), REMOTE_KEYWORDS):
            return WorkMode.REMOTE
        description = normalize_text(record.description)
        if contains_any(description, HYBRID_KEYWORDS + REMOTE_KEYWORDS):
            return WorkMode.HYBRID
        return WorkMode.ONSITE

    def experience(self, text):
        """'Không yêu cầu', '6 tháng', '2 năm' -> Experience."""
        match = re.match(r'\s*(\d+)\s*(tháng|năm)', text or '')
        if not match:
            return Experience.NONE
        months = int(match.group(1)) * (12 if match.group(2) == 'năm' else 1)
        if months < 12:
            return Experience.UNDER_1
        if months < 24:
            return Experience.ONE
        if months < 36:
            return Experience.TWO
        if months < 60:
            return Experience.THREE_FOUR
        return Experience.FIVE_PLUS

    def education(self, qualifications):
        text = normalize_text(' | '.join(qualifications))
        levels = list(Education.values)
        found = [
            level for keywords, level in EDUCATION_KEYWORDS
            if level != Education.NONE and contains_any(text, keywords)
        ]
        return min(found, key=levels.index) if found else Education.NONE


def get_classifier():
    return import_string(getattr(settings, 'JOB_CLASSIFIER', 'jobs.classification.RuleClassifier'))()
