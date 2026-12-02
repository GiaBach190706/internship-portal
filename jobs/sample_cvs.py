"""Bộ CV mẫu (dữ liệu MÔ PHỎNG) để minh họa phân tích "Ứng viên thường thiếu gì?".

Mỗi CV được sinh từ hồ sơ ngành (SAMPLE_PROFILES): kỹ năng và chứng chỉ sinh viên ngành đó
thường có, kèm xác suất, dựa theo chương trình học phổ biến (VD: sinh viên Kế toán thường có
Excel, MISA; ít người có ACCA). Có 3 mức hồ sơ: tốt / trung bình / yếu.

Sinh ngẫu nhiên có seed cố định nên chạy lại cho ra đúng bộ dữ liệu cũ. Tên, số điện thoại là
giả; email dùng tên miền example.com (không gửi được thư). Kết quả mô phỏng chỉ để chạy thử
hệ thống, không phải số liệu khảo sát sinh viên thật.
"""
import io
import random
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

SEED = 20261202
DEFAULT_COUNT = 120
PDF_SHARE = 0.7  # còn lại là DOCX

FONT_CANDIDATES = (
    (r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\arialbd.ttf'),
    ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
    ('/Library/Fonts/Arial Unicode.ttf', '/Library/Fonts/Arial Unicode.ttf'),
    ('/System/Library/Fonts/Supplemental/Arial.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf'),
)

TIERS = (  # (khóa, nhãn, tỉ lệ, hệ số xác suất kỹ năng, xác suất có chứng chỉ tiếng Anh)
    ('strong', 'Tốt', 0.25, 1.3, 0.65),
    ('average', 'Trung bình', 0.5, 1.0, 0.35),
    ('weak', 'Yếu', 0.25, 0.55, 0.1),
)
TIER_YEARS = {
    'strong': ('year_3', 'year_4', 'year_4', 'graduated'),
    'average': ('year_2', 'year_3', 'year_3', 'year_4'),
    'weak': ('year_2', 'year_2', 'year_3', 'year_4'),
}
YEAR_TEXT = {
    'year_2': 'Sinh viên năm 2', 'year_3': 'Sinh viên năm 3', 'year_4': 'Sinh viên năm 4',
    'graduated': 'Đã tốt nghiệp',
}
YEAR_START = {'year_2': 2024, 'year_3': 2023, 'year_4': 2022, 'graduated': 2021}

# Trường -> nhóm ngành trường thực sự đào tạo, để CV không bị "học Kế toán ở ĐH Công nghệ Thông tin".
B, I, E, D = 'business', 'it', 'engineering', 'design'
SCHOOLS = {
    'Hà Nội': [
        ('Đại học Kinh tế Quốc dân', {B}), ('Trường Đại học Ngoại thương', {B}),
        ('Trường Đại học Thương mại', {B}), ('Học viện Tài chính', {B}), ('Học viện Ngân hàng', {B}),
        ('Trường Đại học Công nghiệp Hà Nội', {B, I, E}), ('Trường Đại học Mở Hà Nội', {B, I, D}),
        ('Đại học Bách khoa Hà Nội', {I, E}), ('Học viện Công nghệ Bưu chính Viễn thông', {I}),
        ('Trường Đại học Lao động - Xã hội', {B}), ('Trường Đại học Kinh tế - Kỹ thuật Công nghiệp', {B, E}),
        ('Trường Đại học Kiến trúc Hà Nội', {D}), ('Trường Đại học Mỹ thuật Công nghiệp', {D}),
    ],
    'TP. Hồ Chí Minh': [
        ('Trường Đại học Tôn Đức Thắng', {B, I, E, D}), ('Trường Đại học Công nghiệp TP.HCM', {B, I, E}),
        ('Trường Đại học Văn Lang', {B, I, D}), ('Trường Đại học Hoa Sen', {B, D}),
        ('Trường Đại học Công nghệ TP.HCM', {B, I, E, D}), ('Trường Đại học Mở TP.HCM', {B, I}),
        ('Trường Đại học Ngân hàng TP.HCM', {B}), ('Trường Đại học Công nghệ Thông tin - ĐHQG TP.HCM', {I}),
        ('Trường Đại học Kiến trúc TP.HCM', {D}),
    ],
    'Đà Nẵng': [
        ('Trường Đại học Kinh tế - Đại học Đà Nẵng', {B}), ('Trường Đại học Bách khoa - Đại học Đà Nẵng', {I, E}),
        ('Trường Đại học Công nghệ Thông tin và Truyền thông Việt - Hàn', {I}),
        ('Trường Đại học Kiến trúc Đà Nẵng', {D}),
    ],
}
CITY_WEIGHTS = (('Hà Nội', 0.5), ('TP. Hồ Chí Minh', 0.4), ('Đà Nẵng', 0.1))
CATEGORY_SCHOOL_TYPE = {'cong-nghe-thong-tin': I, 'san-xuat-ky-thuat': E, 'thiet-ke': D}  # còn lại: B

LAST_NAMES = ('Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Huỳnh', 'Phan', 'Vũ', 'Võ', 'Đặng', 'Bùi', 'Đỗ', 'Hồ', 'Ngô', 'Dương', 'Lý')
MIDDLE_NAMES = {
    'f': ('Thị', 'Ngọc', 'Thu', 'Minh', 'Phương', 'Thanh', 'Khánh', 'Bảo', 'Hải'),
    'm': ('Văn', 'Minh', 'Đức', 'Quang', 'Hoàng', 'Gia', 'Thành', 'Tuấn', 'Hữu'),
}
FIRST_NAMES = {
    'f': ('Anh', 'Linh', 'Trang', 'Hà', 'Mai', 'Hương', 'Ngân', 'Thảo', 'Vy', 'Yến', 'Nhung', 'Phương', 'Quỳnh', 'Hạnh', 'Giang', 'Châu'),
    'm': ('Nam', 'Hùng', 'Dũng', 'Long', 'Khoa', 'Huy', 'Phúc', 'Tùng', 'Sơn', 'Bảo', 'Đạt', 'Hiếu', 'Kiên', 'Minh', 'Thắng', 'Vinh'),
}

# Kỹ năng chung, xác suất trước khi nhân hệ số mức hồ sơ.
COMMON_SKILLS = {
    'Giao tiếp': 0.8, 'Làm việc nhóm': 0.8, 'Tin học văn phòng': 0.6, 'Word': 0.35, 'Excel': 0.45,
    'PowerPoint': 0.35, 'Thuyết trình': 0.4, 'Quản lý thời gian': 0.3, 'Giải quyết vấn đề': 0.25,
    'Tiếng Anh': 0.45, 'Chịu được áp lực': 0.2, 'Tư duy phản biện': 0.15,
}

# slug lĩnh vực -> hồ sơ ngành. skills: kỹ năng ngành + xác suất (ghi đè COMMON_SKILLS).
# certificates: [(xác suất, mẫu chứng chỉ)]; english_mix: tỉ lệ IELTS / TOEIC / VSTEP khi có chứng chỉ tiếng Anh.
SAMPLE_PROFILES = {
    'kinh-doanh': {
        'majors': ('Quản trị kinh doanh', 'Kinh doanh thương mại', 'Kinh doanh quốc tế', 'Thương mại điện tử'),
        'position': 'Thực tập sinh Kinh doanh',
        'skills': {
            'Tư vấn bán hàng': 0.6, 'Chăm sóc khách hàng': 0.5, 'Đàm phán': 0.35, 'Phát triển thị trường': 0.2,
            'Telesales': 0.2, 'Quản lý quan hệ khách hàng (CRM)': 0.12, 'Thương mại điện tử': 0.25,
            'Nghiên cứu thị trường': 0.3, 'Giao tiếp': 0.9, 'Thuyết trình': 0.5, 'Chịu được áp lực': 0.3,
        },
        'certificates': ((0.4, 'Bằng lái xe máy A1'), (0.05, 'Bằng lái xe ô tô B2')),
        'experience': (
            'Nhân viên bán hàng bán thời gian tại cửa hàng thời trang (6 tháng): tư vấn sản phẩm, đạt doanh số tháng.',
            'Cộng tác viên bán hàng online trên Shopee: đăng sản phẩm, trả lời tin nhắn khách hàng.',
            'Thành viên CLB Kinh doanh của trường: tổ chức hội chợ khởi nghiệp sinh viên.',
            'Đồ án môn Quản trị bán hàng: xây dựng kế hoạch bán hàng cho một sản phẩm đồ uống.',
            'Telesales bán thời gian cho trung tâm tiếng Anh (3 tháng): gọi điện tư vấn khóa học.',
        ),
    },
    'marketing': {
        'majors': ('Marketing', 'Marketing', 'Quản trị kinh doanh', 'Thương mại điện tử'),
        'position': 'Thực tập sinh Marketing',
        'skills': {
            'Content Marketing': 0.6, 'Copywriting': 0.35, 'Quản lý mạng xã hội': 0.55, 'Facebook Ads': 0.3,
            'Google Ads': 0.12, 'SEO': 0.2, 'Digital Marketing': 0.4, 'Nghiên cứu thị trường': 0.4,
            'Canva': 0.65, 'Photoshop': 0.2, 'Dựng video': 0.2, 'PR - Quan hệ công chúng': 0.2,
            'Sáng tạo': 0.6, 'Phân tích dữ liệu': 0.1,
        },
        'certificates': ((0.15, 'Google Digital Marketing (Garage)'),),
        'experience': (
            'Quản trị fanpage CLB Truyền thông của trường: lên lịch đăng bài, tăng 3.000 lượt theo dõi.',
            'Cộng tác viên viết bài cho một trang tin về du lịch (4 tháng).',
            'Đồ án môn Marketing căn bản: lập kế hoạch truyền thông cho thương hiệu trà sữa.',
            'Chạy thử quảng cáo Facebook cho cửa hàng online của gia đình, ngân sách 3 triệu/tháng.',
            'Ban truyền thông sự kiện chào tân sinh viên: thiết kế ấn phẩm bằng Canva.',
        ),
    },
    'ke-toan': {
        'majors': ('Kế toán', 'Kiểm toán', 'Tài chính - Ngân hàng'),
        'position': 'Thực tập sinh Kế toán',
        'skills': {
            'Excel': 0.85, 'Phần mềm MISA': 0.45, 'Kế toán tổng hợp': 0.5, 'Kế toán thuế': 0.25,
            'Lập báo cáo tài chính': 0.35, 'Kiểm toán': 0.12, 'Phân tích tài chính': 0.2, 'Word': 0.5,
            'Tin học văn phòng': 0.75, 'Quản lý thời gian': 0.35,
        },
        'certificates': ((0.3, 'MOS Excel'), (0.06, 'ACCA (đã qua các môn F1 - F3)'), (0.05, 'IC3')),
        'experience': (
            'Thực tập kế toán tại một công ty thương mại nhỏ (3 tháng): nhập chứng từ, đối chiếu công nợ.',
            'Thực hành kế toán trên phần mềm MISA trong học phần Kế toán máy.',
            'Đồ án môn Kế toán tài chính: lập báo cáo tài chính cho doanh nghiệp giả định.',
            'Thủ quỹ CLB Tình nguyện của khoa: quản lý thu chi, lập báo cáo quỹ hằng tháng.',
            'Gia sư Toán lớp 9 (1 năm).',
        ),
    },
    'nhan-su-hanh-chinh': {
        'majors': ('Quản trị nhân lực', 'Quản trị nhân lực', 'Quản trị văn phòng', 'Luật kinh tế'),
        'position': 'Thực tập sinh Nhân sự',
        'skills': {
            'Tuyển dụng': 0.45, 'Hành chính văn phòng': 0.5, 'Soạn thảo văn bản': 0.55, 'Đào tạo nội bộ': 0.15,
            'Lương thưởng (C&B)': 0.15, 'Soạn thảo hợp đồng': 0.15, 'Word': 0.55, 'Excel': 0.5,
            'Tin học văn phòng': 0.75, 'Giao tiếp': 0.9, 'Thuyết trình': 0.45,
        },
        'certificates': ((0.25, 'MOS Word'), (0.1, 'MOS Excel')),
        'experience': (
            'Ban nhân sự CLB Kỹ năng của trường: phỏng vấn, tuyển thành viên mới mỗi kỳ.',
            'Cộng tác viên hành chính tại văn phòng khoa (6 tháng): soạn công văn, sắp xếp hồ sơ.',
            'Đồ án môn Tuyển dụng nhân lực: xây dựng quy trình tuyển dụng cho công ty giả định.',
            'Tình nguyện viên hỗ trợ ngày hội việc làm sinh viên.',
        ),
    },
    'thiet-ke': {
        'majors': ('Thiết kế đồ họa', 'Công nghệ đa phương tiện', 'Thiết kế nội thất', 'Kiến trúc'),
        'position': 'Thực tập sinh Thiết kế',
        'skills': {
            'Photoshop': 0.85, 'Illustrator': 0.7, 'Canva': 0.5, 'Figma': 0.3, 'Thiết kế UI/UX': 0.2,
            'Dựng video': 0.35, 'Chụp ảnh': 0.3, 'AutoCAD': 0.2, 'Sáng tạo': 0.85, 'Tin học văn phòng': 0.3,
            'Giao tiếp': 0.5, 'Tiếng Anh': 0.35,
        },
        'certificates': (),
        'experience': (
            'Thiết kế tự do (freelance): logo, bộ nhận diện cho 5 cửa hàng nhỏ.',
            'Thiết kế ấn phẩm truyền thông cho CLB Nhiếp ảnh của trường.',
            'Đồ án tốt nghiệp môn Thiết kế bao bì: bộ bao bì cho sản phẩm cà phê.',
            'Dựng video giới thiệu khoa cho ngày hội tuyển sinh.',
        ),
    },
    'cong-nghe-thong-tin': {
        'majors': ('Công nghệ thông tin', 'Kỹ thuật phần mềm', 'Khoa học máy tính', 'Hệ thống thông tin'),
        'position': 'Thực tập sinh Lập trình',
        'skills': {
            'Java': 0.4, 'Python': 0.45, 'JavaScript': 0.45, 'HTML/CSS': 0.55, 'SQL': 0.55, 'Git': 0.4,
            'ReactJS': 0.2, 'PHP': 0.15, 'Django': 0.1, 'Kiểm thử phần mềm': 0.15, 'Quản trị mạng': 0.1,
            'Phân tích dữ liệu': 0.15, 'Tiếng Anh': 0.6, 'Giải quyết vấn đề': 0.5, 'Làm việc nhóm': 0.75,
        },
        'certificates': (),
        'experience': (
            'Đồ án môn Công nghệ web: website bán sách (HTML/CSS, JavaScript, MySQL).',
            'Dự án nhóm: ứng dụng quản lý thư viện viết bằng Java.',
            'Tham gia cuộc thi lập trình cấp trường, đạt giải khuyến khích.',
            'Hỗ trợ kỹ thuật phòng máy của khoa (6 tháng): cài đặt phần mềm, xử lý sự cố mạng.',
            'Bài tập lớn môn Trí tuệ nhân tạo: phân loại ảnh bằng Python.',
        ),
    },
    'san-xuat-ky-thuat': {
        'majors': ('Kỹ thuật cơ khí', 'Kỹ thuật điện', 'Kỹ thuật cơ điện tử', 'Kỹ thuật điều khiển và tự động hóa', 'Công nghệ kỹ thuật ô tô'),
        'position': 'Thực tập sinh Kỹ thuật',
        'skills': {
            'AutoCAD': 0.6, 'Đọc bản vẽ kỹ thuật': 0.55, 'Điện công nghiệp': 0.3, 'Lập trình PLC': 0.2,
            'Bảo trì - Sửa chữa thiết bị': 0.3, 'Quản lý chất lượng (QA/QC)': 0.15, 'An toàn lao động': 0.25,
            'Quản lý kho': 0.08, 'Tin học văn phòng': 0.5, 'Excel': 0.35, 'Làm việc nhóm': 0.8,
            'Chịu được áp lực': 0.35,
        },
        'certificates': ((0.45, 'Bằng lái xe máy A1'), (0.08, 'Chứng chỉ an toàn điện')),
        'experience': (
            'Thực tập tại xưởng cơ khí (2 tháng): vận hành máy tiện, đọc bản vẽ chi tiết.',
            'Đồ án môn Thiết kế máy: thiết kế hộp giảm tốc bằng AutoCAD.',
            'Mô hình băng tải phân loại sản phẩm dùng PLC (bài tập lớn).',
            'Thành viên đội Robocon của khoa.',
        ),
    },
    'cham-soc-khach-hang': {
        'majors': ('Quản trị kinh doanh', 'Quản trị dịch vụ du lịch và lữ hành', 'Ngôn ngữ Anh', 'Marketing'),
        'position': 'Thực tập sinh Chăm sóc khách hàng',
        'skills': {
            'Chăm sóc khách hàng': 0.7, 'Tư vấn bán hàng': 0.4, 'Telesales': 0.25,
            'Quản lý quan hệ khách hàng (CRM)': 0.1, 'Giao tiếp': 0.9, 'Giải quyết vấn đề': 0.4,
            'Chịu được áp lực': 0.4, 'Tiếng Anh': 0.5, 'Tin học văn phòng': 0.6, 'Lễ tân': 0.15,
        },
        'certificates': ((0.2, 'Bằng lái xe máy A1'),),
        'experience': (
            'Nhân viên phục vụ bán thời gian tại quán cà phê (1 năm): tiếp đón, xử lý phàn nàn của khách.',
            'Tổng đài viên cộng tác cho trung tâm tiếng Anh: trả lời câu hỏi học viên.',
            'Lễ tân sự kiện cho các hội thảo của khoa.',
            'Tình nguyện viên hướng dẫn khách tại hội chợ du lịch.',
        ),
    },
}
OBJECTIVE = (
    'Mong muốn được làm việc ở vị trí {position} để áp dụng kiến thức đã học, rèn luyện kỹ năng thực tế '
    'và gắn bó lâu dài với công ty.'
)
ACTIVITIES = (
    'Tình nguyện viên Mùa hè xanh của trường.',
    'Thành viên CLB Tiếng Anh, tham gia sinh hoạt hằng tuần.',
    'Ban tổ chức giải bóng đá sinh viên của khoa.',
    'Hiến máu tình nguyện.',
)
ENGLISH_MIX = (('ielts', 0.4), ('toeic', 0.5), ('vstep', 0.1))
OTHER_LANGUAGES = ((0.05, 'HSK {}', (2, 3, 4)), (0.04, 'JLPT N{}', (4, 3)), (0.03, 'TOPIK {}', (2, 3)))
PREFERRED_JOB_TYPES = ('internship', 'internship', 'part_time', 'full_time')


@dataclass
class SampleCV:
    index: int
    category_slug: str
    tier: str
    full_name: str
    gender: str
    email: str
    phone: str
    city: str
    school: str
    major: str
    academic_year: str
    gpa: str
    skills: list = field(default_factory=list)
    certificates: list = field(default_factory=list)
    experience: list = field(default_factory=list)
    activities: list = field(default_factory=list)
    has_objective: bool = True
    file_format: str = 'pdf'
    preferred_job_type: str = 'internship'

    @property
    def username(self):
        from .stats import SAMPLE_STUDENT_PREFIX

        return f'{SAMPLE_STUDENT_PREFIX}{self.index:03d}'

    @property
    def position(self):
        return SAMPLE_PROFILES[self.category_slug]['position']

    @property
    def file_name(self):
        ascii_name = unicodedata.normalize('NFD', self.full_name.replace('Đ', 'D').replace('đ', 'd'))
        ascii_name = ''.join(char for char in ascii_name if char.isascii() and char.isalnum())
        return f'CV_{ascii_name}.{self.file_format}'


def weighted_choice(rng, pairs):
    roll, total = rng.random(), 0
    for value, weight in pairs:
        total += weight
        if roll < total:
            return value
    return pairs[-1][0]


def english_certificate(rng, tier):
    kind = weighted_choice(rng, ENGLISH_MIX)
    if kind == 'ielts':
        scores = {'strong': (6.0, 6.5, 7.0, 7.5), 'average': (5.0, 5.5, 6.0, 6.5), 'weak': (4.5, 5.0, 5.5)}[tier]
        return f'IELTS {rng.choice(scores):.1f}'
    if kind == 'toeic':
        scores = {'strong': (650, 750, 800, 850, 900), 'average': (450, 500, 550, 600, 650, 700), 'weak': (350, 400, 450, 500)}[tier]
        return f'TOEIC {rng.choice(scores)}'
    return f'Tiếng Anh {rng.choice(("B1", "B1", "B2"))} (VSTEP)'


def build_samples(count=DEFAULT_COUNT, seed=SEED):
    """Danh sách SampleCV, chia đều cho các lĩnh vực, cố định theo seed."""
    rng = random.Random(seed)
    slugs = list(SAMPLE_PROFILES)
    used_names = set()
    samples = []
    for index in range(1, count + 1):
        slug = slugs[(index - 1) % len(slugs)]
        profile = SAMPLE_PROFILES[slug]
        tier = weighted_choice(rng, [(key, share) for key, _, share, _, _ in TIERS])
        _, _, _, factor, english_rate = next(item for item in TIERS if item[0] == tier)

        gender = rng.choice('fm')
        while True:
            name = f'{rng.choice(LAST_NAMES)} {rng.choice(MIDDLE_NAMES[gender])} {rng.choice(FIRST_NAMES[gender])}'
            if name not in used_names:
                used_names.add(name)
                break
        city = weighted_choice(rng, CITY_WEIGHTS)
        school_type = CATEGORY_SCHOOL_TYPE.get(slug, B)
        schools = [name for name, types in SCHOOLS[city] if school_type in types]
        academic_year = rng.choice(TIER_YEARS[tier])

        probabilities = {**COMMON_SKILLS, **profile['skills']}
        skills = [
            skill for skill, probability in probabilities.items()
            if probability and rng.random() < min(0.95, probability * factor)
        ]

        certificates = []
        if rng.random() < english_rate:
            certificates.append(english_certificate(rng, tier))
        for probability, template, levels in OTHER_LANGUAGES:
            if rng.random() < probability * factor:
                certificates.append(template.format(rng.choice(levels)))
        for probability, label in profile['certificates']:
            if rng.random() < min(0.9, probability * factor):
                certificates.append(label)
        if any(cert.startswith(('IELTS', 'TOEIC', 'Tiếng Anh')) for cert in certificates) and 'Tiếng Anh' not in skills:
            skills.append('Tiếng Anh')

        experience_count = {'strong': 3, 'average': 2, 'weak': rng.choice((0, 1))}[tier]
        ascii_first = unicodedata.normalize('NFD', name.split()[-1].replace('Đ', 'D').replace('đ', 'd'))
        ascii_first = ''.join(char for char in ascii_first if char.isascii()).lower()
        samples.append(SampleCV(
            index=index,
            category_slug=slug,
            tier=tier,
            full_name=name,
            gender=gender,
            email=f'{ascii_first}.sv{index:03d}@example.com',
            phone='09' + ''.join(str(rng.randint(0, 9)) for _ in range(8)),
            city=city,
            school=rng.choice(schools),
            major=rng.choice(profile['majors']),
            academic_year=academic_year,
            gpa=f'{rng.uniform(*{"strong": (3.2, 3.8), "average": (2.7, 3.3), "weak": (2.2, 2.8)}[tier]):.2f}',
            skills=skills,
            certificates=certificates,
            experience=rng.sample(profile['experience'], min(experience_count, len(profile['experience']))),
            activities=rng.sample(ACTIVITIES, {'strong': 2, 'average': 1, 'weak': rng.choice((0, 1))}[tier]),
            has_objective=tier != 'weak' or rng.random() < 0.4,
            file_format='pdf' if rng.random() < PDF_SHARE else 'docx',
            preferred_job_type=rng.choice(PREFERRED_JOB_TYPES),
        ))
    return samples


# ---------- Xuất file CV ----------

def cv_sections(sample):
    """[(tiêu đề mục, [dòng])] theo thứ tự trong CV."""
    start = YEAR_START[sample.academic_year]
    end = 'nay' if sample.academic_year != 'graduated' else '2025'
    sections = []
    if sample.has_objective:
        sections.append(('MỤC TIÊU NGHỀ NGHIỆP', [OBJECTIVE.format(position=sample.position.lower())]))
    sections.append(('HỌC VẤN', [
        f'{sample.school} ({start} - {end})',
        f'Chuyên ngành: {sample.major}',
        f'{YEAR_TEXT[sample.academic_year]} - GPA: {sample.gpa}/4.0',
    ]))
    if sample.experience:
        sections.append(('KINH NGHIỆM', [f'- {line}' for line in sample.experience]))
    if sample.activities:
        sections.append(('HOẠT ĐỘNG', [f'- {line}' for line in sample.activities]))
    if sample.skills:
        sections.append(('KỸ NĂNG', [f'- {skill}' for skill in sample.skills]))
    if sample.certificates:
        sections.append(('CHỨNG CHỈ', [f'- {cert}' for cert in sample.certificates]))
    return sections


def find_fonts():
    for regular, bold in FONT_CANDIDATES:
        if Path(regular).exists() and Path(bold).exists():
            return regular, bold
    return None


def render_pdf(sample, fonts):
    from fpdf import FPDF

    pdf = FPDF(format='A4')
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_font('CV', '', fonts[0])
    pdf.add_font('CV', 'B', fonts[1])
    pdf.add_page()
    pdf.set_margins(18, 16, 18)
    pdf.set_y(16)
    pdf.set_font('CV', 'B', 20)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 10, sample.full_name.upper(), new_x='LMARGIN', new_y='NEXT')
    pdf.set_font('CV', '', 11)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(0, 6, sample.position, new_x='LMARGIN', new_y='NEXT')
    pdf.cell(0, 6, f'Email: {sample.email}   |   Điện thoại: {sample.phone}   |   {sample.city}', new_x='LMARGIN', new_y='NEXT')
    for title, lines in cv_sections(sample):
        pdf.ln(4)
        pdf.set_font('CV', 'B', 12)
        pdf.set_text_color(37, 99, 235)
        pdf.cell(0, 7, title, new_x='LMARGIN', new_y='NEXT')
        pdf.set_draw_color(191, 219, 254)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(1.5)
        pdf.set_font('CV', '', 10.5)
        pdf.set_text_color(15, 23, 42)
        for line in lines:
            pdf.multi_cell(0, 5.6, line, new_x='LMARGIN', new_y='NEXT')
    return bytes(pdf.output())


def render_docx(sample):
    from docx import Document
    from docx.shared import Pt, RGBColor

    document = Document()
    heading = document.add_paragraph()
    run = heading.add_run(sample.full_name.upper())
    run.bold, run.font.size, run.font.color.rgb = True, Pt(20), RGBColor(30, 58, 138)
    document.add_paragraph(sample.position)
    document.add_paragraph(f'Email: {sample.email} | Điện thoại: {sample.phone} | {sample.city}')
    for title, lines in cv_sections(sample):
        paragraph = document.add_paragraph()
        run = paragraph.add_run(title)
        run.bold, run.font.size, run.font.color.rgb = True, Pt(13), RGBColor(37, 99, 235)
        for line in lines:
            document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def render(sample, fonts):
    """(bytes, định dạng thực tế): không có font Unicode để vẽ PDF thì xuất DOCX."""
    if sample.file_format == 'pdf' and fonts:
        return render_pdf(sample, fonts), 'pdf'
    return render_docx(sample), 'docx'
