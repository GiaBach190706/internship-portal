"""Nhận diện chứng chỉ (ngoại ngữ, tin học, nghề nghiệp, bằng lái...) trong văn bản.

Dùng chung cho hai phía:
- tin tuyển dụng: dò trong phần Yêu cầu, lưu vào JobCertificate (kèm mức tối thiểu nếu tin ghi);
- sinh viên: dò trong ô "Ngoại ngữ / chứng chỉ" của hồ sơ (đã điền tay hoặc lấy từ CV).

Mỗi chứng chỉ có một mã (CODES). Chứng chỉ có thang điểm thì kèm mức (level), quy về số để so
sánh "đủ / chưa đủ": IELTS 6.0, TOEIC 650, HSK 4, JLPT N3 -> 3 (N càng nhỏ càng cao, xem meets()).
Chứng chỉ tiếng Anh khác thang (IELTS, TOEIC, TOEFL, B1/B2 theo khung châu Âu) được quy đổi
gần đúng sang khung CEFR để so với nhau, vì tin thường ghi "IELTS 6.0 hoặc tương đương".
"""
import re
from dataclasses import dataclass

from .locations import normalize_text


@dataclass(frozen=True)
class CertificateType:
    code: str
    label: str
    group: str  # english / language / office / profession / license
    scale: str = ''  # '' = không có thang điểm


CERTIFICATE_TYPES = (
    CertificateType('ielts', 'IELTS', 'english', 'score'),
    CertificateType('toeic', 'TOEIC', 'english', 'score'),
    CertificateType('toefl', 'TOEFL', 'english', 'score'),
    CertificateType('english_cefr', 'Tiếng Anh B1/B2 (khung châu Âu, VSTEP)', 'english', 'cefr'),
    CertificateType('hsk', 'HSK (tiếng Trung)', 'language', 'level'),
    CertificateType('jlpt', 'JLPT (tiếng Nhật)', 'language', 'jlpt'),
    CertificateType('topik', 'TOPIK (tiếng Hàn)', 'language', 'level'),
    CertificateType('mos', 'MOS (tin học văn phòng)', 'office'),
    CertificateType('ic3', 'IC3 / chứng chỉ ứng dụng CNTT', 'office'),
    CertificateType('acca', 'ACCA', 'profession'),
    CertificateType('cpa', 'CPA', 'profession'),
    CertificateType('cfa', 'CFA', 'profession'),
    CertificateType('chief_accountant', 'Chứng chỉ kế toán trưởng', 'profession'),
    CertificateType('pharmacy', 'Chứng chỉ hành nghề dược', 'profession'),
    CertificateType('teaching', 'Nghiệp vụ sư phạm', 'profession'),
    CertificateType('tour_guide', 'Thẻ hướng dẫn viên du lịch', 'profession'),
    CertificateType('driving', 'Bằng lái xe (xe máy, ô tô, xe nâng)', 'license'),
)
TYPES = {item.code: item for item in CERTIFICATE_TYPES}
CODES = [(item.code, item.label) for item in CERTIFICATE_TYPES]
GROUP_LABELS = {
    'english': 'Tiếng Anh',
    'language': 'Ngoại ngữ khác',
    'office': 'Tin học',
    'profession': 'Nghề nghiệp',
    'license': 'Giấy phép',
}

CEFR_RANK = {'A1': 1, 'A2': 2, 'B1': 3, 'B2': 4, 'C1': 5, 'C2': 6}
CEFR_NAMES = {rank: name for name, rank in CEFR_RANK.items()}
# Mức tối thiểu của từng thang để đạt bậc CEFR (quy đổi phổ biến, gần đúng).
ENGLISH_TO_CEFR = {
    'ielts': ((7.0, 5), (5.5, 4), (4.0, 3), (3.0, 2)),
    'toeic': ((945, 5), (785, 4), (550, 3), (225, 2)),
    'toefl': ((95, 5), (72, 4), (42, 3)),
}

# Điểm hợp lệ của từng thang: số nằm ngoài khoảng là số khác (năm, lương...), bỏ qua.
SCORE_RANGES = {'ielts': (3.0, 9.0), 'toeic': (200, 990), 'toefl': (30, 120)}

# Mẫu dò trên văn bản gốc (giữ dấu chấm của điểm số).
SCORE_PATTERNS = (
    ('ielts', re.compile(r'\bIELTS\b[^\d\n]{0,25}?(\d(?:[.,]\d)?)(?!\d)', re.I)),
    ('ielts', re.compile(r'\bIELTS\b', re.I)),
    ('toeic', re.compile(r'\bTOEIC\b[^\d\n]{0,25}?(\d{3})(?!\d)', re.I)),
    ('toeic', re.compile(r'\bTOEIC\b', re.I)),
    ('toefl', re.compile(r'\bTOEFL\b[^\d\n]{0,25}?(\d{2,3})(?!\d)', re.I)),
    ('toefl', re.compile(r'\bTOEFL\b', re.I)),
    ('hsk', re.compile(r'\bHSK\s*[-:]?\s*(?:c[aấ]p\s*)?([1-6])\b', re.I)),
    ('hsk', re.compile(r'\bHSK\b', re.I)),
    ('jlpt', re.compile(r'\b(?:JLPT|ti[eế]ng\s+Nh[aậ]t|Japanese)\b[^\n]{0,25}?\bN\s?([1-5])\b', re.I)),
    ('jlpt', re.compile(r'\bJLPT\b', re.I)),
    ('topik', re.compile(r'\bTOPIK\s*[-:]?\s*(?:c[aấ]p\s*)?([1-6])\b', re.I)),
    ('topik', re.compile(r'\bTOPIK\b', re.I)),
    ('english_cefr', re.compile(
        r'(?:ti[eế]ng\s+Anh|Anh\s+v[aă]n|English|VSTEP)[^\n.;]{0,30}?\b(?:b[aậ]c\s*)?([ABC][12])\b', re.I)),
)

# Mẫu dò trên văn bản đã chuẩn hóa (không dấu, chữ thường).
KEYWORD_PATTERNS = (
    ('mos', re.compile(r'\bmos\b')),
    ('ic3', re.compile(r'\bic3\b|\bchung chi (?:tin hoc )?ung dung (?:cong nghe thong tin|cntt)\b')),
    ('acca', re.compile(r'\bacca\b')),
    # "CPA" còn là chỉ số quảng cáo (cost per action): chỉ nhận khi đi cùng chứng chỉ / kế toán.
    ('cpa', re.compile(r'(?:chung chi|bang|hanh nghe|kiem toan)(?: \w+){0,6} cpa\b|\bcpa (?:viet nam|vn|australia|uk|my)\b')),
    ('cfa', re.compile(r'\bcfa\b')),
    ('chief_accountant', re.compile(r'\b(?:chung chi|bang) ke toan truong\b')),
    ('pharmacy', re.compile(r'\bchung chi hanh nghe duoc\b')),
    ('teaching', re.compile(r'\b(?:chung chi )?nghiep vu su pham\b|\bchung chi su pham\b')),
    ('tour_guide', re.compile(r'\bthe huong dan vien\b')),
    ('driving', re.compile(r'\bbang lai\b|\bgiay phep lai xe\b|\bgplx\b')),
)


@dataclass(frozen=True)
class Certificate:
    code: str
    level: float | None = None  # None: có chứng chỉ / tin không ghi mức

    @property
    def type(self):
        return TYPES[self.code]

    @property
    def label(self):
        return self.type.label

    @property
    def level_display(self):
        return level_display(self.code, self.level)

    def __str__(self):
        name = self.label.split(' (')[0]
        if self.code == 'english_cefr':
            name = 'Tiếng Anh'
        return f'{name} {self.level_display}'.strip()


def level_display(code, level):
    if level is None:
        return ''
    scale = TYPES[code].scale
    if scale == 'jlpt':
        return f'N{int(level)}'
    if scale == 'cefr':
        return CEFR_NAMES.get(int(level), '')
    if code == 'ielts':
        return f'{level:.1f}'
    return str(int(level))


def parse_level(code, raw):
    """Chuỗi điểm/bậc trong văn bản -> số; ngoài khoảng hợp lệ thì None."""
    scale = TYPES[code].scale
    raw = raw.replace(',', '.').upper()
    if scale == 'cefr':
        return float(CEFR_RANK[raw])
    value = float(raw)
    low, high = SCORE_RANGES.get(code, (1, 6))
    return value if low <= value <= high else None


def find_certificates(text):
    """Các chứng chỉ nhắc tới trong văn bản; mỗi mã một lần, giữ mức cao nhất nhắc tới.

    Với tin tuyển dụng, mức đó là mức tối thiểu tin đòi; với sinh viên, là mức đang có.
    """
    if not text:
        return []
    found = {}
    for code, pattern in SCORE_PATTERNS:
        for match in pattern.finditer(text):
            level = parse_level(code, match.group(1)) if match.groups() else None
            if code not in found:
                found[code] = level
            elif level is not None and found[code] is not None:
                # JLPT: N càng nhỏ càng cao.
                better = min if TYPES[code].scale == 'jlpt' else max
                found[code] = better(found[code], level)
            elif level is not None:
                found[code] = level
    normalized = normalize_text(text)
    for code, pattern in KEYWORD_PATTERNS:
        if code not in found and pattern.search(normalized):
            found[code] = None
    order = {item.code: index for index, item in enumerate(CERTIFICATE_TYPES)}
    return [Certificate(code, level) for code, level in sorted(found.items(), key=lambda item: order[item[0]])]


def english_cefr(certificate):
    """Bậc CEFR (số) tương đương của một chứng chỉ tiếng Anh, hoặc None."""
    if certificate.type.group != 'english':
        return None
    if certificate.code == 'english_cefr':
        return certificate.level
    if certificate.level is None:
        return None
    for minimum, rank in ENGLISH_TO_CEFR[certificate.code]:
        if certificate.level >= minimum:
            return float(rank)
    return 1.0


def meets(required, held):
    """Danh sách chứng chỉ đang có (held) có đáp ứng yêu cầu required không.

    Trả về 'ok', 'low' (có chứng chỉ cùng loại nhưng chưa đủ mức) hoặc 'missing'.
    Yêu cầu tiếng Anh được đáp ứng bởi bất kỳ chứng chỉ tiếng Anh nào đạt bậc CEFR tương đương.
    """
    if required.type.group == 'english':
        candidates = [cert for cert in held if cert.type.group == 'english']
        if not candidates:
            return 'missing'
        need = english_cefr(required)
        if need is None:
            return 'ok'
        same = [cert for cert in candidates if cert.code == required.code and cert.level is not None]
        if any(cert.level >= required.level for cert in same):
            return 'ok'
        ranks = [english_cefr(cert) for cert in candidates]
        if any(rank is not None and rank >= need for rank in ranks):
            return 'ok'
        return 'low'

    same = [cert for cert in held if cert.code == required.code]
    if not same:
        return 'missing'
    if required.level is None:
        return 'ok'
    levels = [cert.level for cert in same if cert.level is not None]
    if not levels:
        return 'low'
    if TYPES[required.code].scale == 'jlpt':
        return 'ok' if min(levels) <= required.level else 'low'
    return 'ok' if max(levels) >= required.level else 'low'


def sync_job_certificates(jobs):
    """Dò lại chứng chỉ trong phần Yêu cầu của các tin và lưu vào JobCertificate."""
    from .models import JobCertificate

    jobs = list(jobs)
    if not jobs:
        return 0
    rows = [
        JobCertificate(job_id=job.pk, code=cert.code, level=cert.level)
        for job in jobs
        for cert in find_certificates(job.requirements)
    ]
    JobCertificate.objects.filter(job_id__in=[job.pk for job in jobs]).delete()
    JobCertificate.objects.bulk_create(rows, batch_size=1000)
    return len(rows)
