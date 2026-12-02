"""Đọc CV của sinh viên: lấy chữ từ PDF/DOCX, trích thông tin gợi ý điền hồ sơ và kiểm tra CV còn thiếu gì.

Bộ đọc mặc định (RuleCVParser) dùng luật và từ khóa, chạy ngay trên máy chủ, miễn phí. Muốn dùng AI,
viết một lớp có cùng phương thức parse(text) -> CVData rồi trỏ settings.CV_PARSER tới lớp đó.
Kết quả chỉ là gợi ý: hồ sơ chỉ thay đổi khi sinh viên xác nhận ở trang xem lại.
"""
import json
import logging
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from functools import lru_cache

from django.conf import settings
from django.contrib.staticfiles import finders
from django.utils import timezone
from django.utils.module_loading import import_string

from jobs.certificates import find_certificates
from jobs.classification import SKILL_KEYWORDS, contains_any
from jobs.locations import normalize_text

# File hỏng được báo lại cho sinh viên qua kết quả đọc; không cần pypdf in cảnh báo ra log.
logging.getLogger('pypdf').setLevel(logging.ERROR)

MAX_PAGES = 5  # CV sinh viên hiếm khi dài hơn; giới hạn để file lạ không làm chậm máy chủ
MAX_EXPERIENCE_CHARS = 1500
MAX_SKILLS = 15
MIN_TEXT_CHARS = 150  # ít hơn thế coi như CV dạng ảnh hoặc chữ bị lỗi font
RECOMMENDED_MAX_PAGES = 2
MIN_WORDS = 150

# Tiêu đề mục trong CV (đã chuẩn hóa) -> khóa mục.
SECTION_HEADINGS = {
    'education': ('hoc van', 'trinh do hoc van', 'qua trinh hoc tap', 'education', 'dao tao'),
    'experience': (
        'kinh nghiem', 'kinh nghiem lam viec', 'qua trinh lam viec', 'experience', 'work experience',
        'employment',
    ),
    'projects': ('du an', 'cac du an', 'projects', 'project', 'do an'),
    'activities': (
        'hoat dong', 'hoat dong ngoai khoa', 'activities', 'extracurricular activities', 'tinh nguyen',
        'volunteer',
    ),
    'skills': ('ky nang', 'skills', 'ky nang chuyen mon', 'technical skills', 'ky nang mem'),
    'objective': (
        'muc tieu', 'muc tieu nghe nghiep', 'objective', 'career objective', 'gioi thieu', 'gioi thieu ban than',
        'about me', 'tom tat', 'summary', 'profile',
    ),
    'certificates': ('chung chi', 'certificates', 'certifications', 'giai thuong', 'awards', 'thanh tich'),
    'languages': ('ngoai ngu', 'languages', 'language'),
}
EXPERIENCE_SECTIONS = ('experience', 'projects', 'activities')

EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
PHONE = re.compile(r'(?<!\d)(?:\+84|84|0)[\s.\-]?(?:\d[\s.\-]?){8,9}\d?(?!\d)')
CERTIFICATES = (
    (re.compile(r'\bIELTS\b[^\d\n]{0,20}(\d(?:[.,]\d)?)', re.I), 'IELTS {}'),
    (re.compile(r'\bTOEIC\b[^\d\n]{0,20}(\d{3})', re.I), 'TOEIC {}'),
    (re.compile(r'\bTOEFL\b[^\d\n]{0,20}(\d{2,3})', re.I), 'TOEFL {}'),
    # "N2" trơn dễ trùng mã khác: chỉ nhận khi đi kèm JLPT / tiếng Nhật.
    (re.compile(r'(?:JLPT|Nhật|Japanese)[^\n]{0,15}?\b(N[1-5])\b', re.I), 'JLPT {}'),
    (re.compile(r'\bTOPIK\b[^\dIV\n]{0,10}([1-6]|I{1,2})', re.I), 'TOPIK {}'),
    (re.compile(r'\bHSK\b[^\d\n]{0,10}([1-6])', re.I), 'HSK {}'),
    (re.compile(r'\bVSTEP\b[^\n]{0,10}?([ABC][12])', re.I), 'VSTEP {}'),
    (re.compile(r'\bMOS\b[^\n]{0,15}?(Word|Excel|PowerPoint)', re.I), 'MOS {}'),
    (re.compile(r'\b(IC3)\b'), '{}'),
)
MAJOR_LABEL = re.compile(r'(?:chuy[eê]n\s+ng[aà]nh|ng[aà]nh\s+h[oọ]c|\bng[aà]nh|major)\s*[:\-]\s*([^\n]+)', re.I)
ENGLISH_CODES = {'ielts', 'toeic', 'toefl', 'english_cefr'}
ACADEMIC_YEAR_TEXT =re.compile(r'(?:sinh vi[eê]n\s+)?n[aă]m\s+(?:th[uứ]\s+)?([1-5])\b|\byear\s+([1-5])\b', re.I)
YEAR_RANGE = re.compile(r'\b(20\d\d)\s*[-–—~]\s*(20\d\d|nay|hiện tại|hien tai|present|now)', re.I)


@dataclass
class CVData:
    email: str = ''
    phone: str = ''
    school: str = ''
    field_of_study: str = ''
    academic_year: str = ''
    skills: list = field(default_factory=list)
    certificates: list = field(default_factory=list)
    experience: str = ''
    sections: list = field(default_factory=list)


@dataclass
class CVResult:
    status: str  # theo CVAnalysis.Status
    page_count: int = 0
    word_count: int = 0
    data: CVData = field(default_factory=CVData)
    issues: list = field(default_factory=list)  # [{'level': 'missing'|'tip', 'text': ...}]
    parser: str = 'rule'


# ---------- Lấy chữ ----------

def extract_text(file, name):
    """(trạng thái, chữ, số trang) của file CV đang mở."""
    extension = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    try:
        if extension == 'pdf':
            from pypdf import PdfReader

            reader = PdfReader(file)
            pages = len(reader.pages)
            text = '\n'.join(page.extract_text() or '' for page in reader.pages[:MAX_PAGES])
        elif extension == 'docx':
            from docx import Document

            document = Document(file)
            lines = [paragraph.text for paragraph in document.paragraphs]
            for table in document.tables:  # nhiều mẫu CV Word dàn trang bằng bảng
                for row in table.rows:
                    for cell in row.cells:
                        lines.extend(paragraph.text for paragraph in cell.paragraphs)
            text = '\n'.join(lines)
            pages = max(1, round(len(text.split()) / 450))  # DOCX không lưu số trang: ước theo số từ
        else:
            return 'unsupported', '', 0
    except Exception:  # file hỏng/lạ: không để lỗi làm hỏng trang
        return 'error', '', 0
    text = clean_extracted_text(text)
    if not looks_readable(text):
        return 'no_text', text, pages
    return 'ok', text, pages


def is_mark_only(line):
    """Dòng chỉ gồm dấu thanh/dấu mũ rời (PDF Canva hay tách dấu xuống dòng riêng)."""
    stripped = line.strip()
    return bool(stripped) and all(unicodedata.combining(char) for char in stripped.replace(' ', ''))


def unspace_line(line):
    """'K I N H  N G H I E ̣ ̂ M' -> 'KINH NGHIỆM': chữ giãn cách (letter-spacing) khi lấy ra từ PDF
    thành từng ký tự cách nhau 1 dấu cách, các từ cách nhau từ 2 dấu cách trở lên."""
    tokens = line.split()
    if len(tokens) < 3:
        return line
    single = sum(1 for token in tokens if len(token) == 1 or all(unicodedata.combining(c) for c in token))
    if single / len(tokens) < 0.7:
        return line
    words = re.split(r' {2,}', line.strip())
    return ' '.join(word.replace(' ', '') for word in words)


def clean_extracted_text(text):
    """Sửa chữ lấy từ PDF thiết kế (Canva...): ghép dấu rời vào chữ, bỏ giãn cách, chuẩn hóa Unicode."""
    lines = text.splitlines()
    merged = []
    index = 0
    while index < len(lines):
        line = lines[index]
        # "Đ Ô" / "́" / "I  T Ư Ợ N G": dấu nằm riêng một dòng -> ghép 3 dòng thành một từ.
        while index + 1 < len(lines) and is_mark_only(lines[index + 1]):
            line += lines[index + 1].strip()
            index += 1
            if index + 1 < len(lines):
                following = lines[index + 1]
                line += ('  ' + following.lstrip()) if following.startswith(' ') else following
                index += 1
        merged.append(line)
        index += 1
    return unicodedata.normalize('NFC', '\n'.join(unspace_line(line) for line in merged))


def looks_readable(text):
    """Đủ chữ và phần lớn là chữ cái thật (PDF lỗi font thường ra ký hiệu lạ)."""
    stripped = ''.join(text.split())
    if len(stripped) < MIN_TEXT_CHARS:
        return False
    letters = sum(char.isalpha() for char in stripped)
    return letters / len(stripped) > 0.6


# ---------- Danh mục trường / ngành ----------

def read_static_json(path):
    found = finders.find(path)
    if not found:
        return []
    with open(found, encoding='utf-8') as file:
        return json.load(file)


@lru_cache(maxsize=1)
def university_lookup():
    """[(tên chuẩn hóa, tên)] dài trước, và {viết tắt: tên}."""
    names, abbreviations = [], {}
    for row in read_static_json('portal/data/universities.json'):
        name, abbreviation = row[0], row[1] if len(row) > 1 else ''
        names.append((normalize_text(name), name))
        if abbreviation and len(abbreviation) >= 3:
            abbreviations.setdefault(abbreviation, name)
    names.sort(key=lambda item: len(item[0]), reverse=True)
    return names, abbreviations


@lru_cache(maxsize=1)
def major_lookup():
    names = [(normalize_text(row[0]), row[0]) for row in read_static_json('portal/data/majors.json')]
    return sorted(names, key=lambda item: len(item[0]), reverse=True)


# ---------- Bộ đọc theo luật ----------

def split_sections(text):
    """{khóa mục: chữ của mục}; phần trước tiêu đề đầu tiên vào khóa 'header'."""
    sections = {'header': []}
    current = 'header'
    for line in text.splitlines():
        key = normalize_text(line)
        heading = None
        if key and len(key.split()) <= 5:
            heading = next(
                (section for section, titles in SECTION_HEADINGS.items()
                 if any(key == title or key.startswith(title + ' ') for title in titles)),
                None,
            )
            # Dòng viết HOA ngắn là tiêu đề của mục khác (VD: "ĐỐI TƯỢNG DẠY HỌC"): kết thúc mục đang đọc.
            letters = [char for char in line if char.isalpha()]
            if not heading and len(letters) >= 4 and all(char.isupper() for char in letters):
                heading = 'other'
        if heading:
            current = heading
            sections.setdefault(current, [])
        else:
            sections.setdefault(current, []).append(line)
    return {section: '\n'.join(lines).strip() for section, lines in sections.items()}


def academic_year_from(text, today=None):
    from accounts.models import StudentProfile

    Year = StudentProfile.AcademicYear
    by_number = {1: Year.YEAR_1, 2: Year.YEAR_2, 3: Year.YEAR_3, 4: Year.YEAR_4, 5: Year.YEAR_5}
    match = ACADEMIC_YEAR_TEXT.search(text)
    if match:
        return by_number[int(match.group(1) or match.group(2))]
    ranges = YEAR_RANGE.findall(text)
    if not ranges:
        return ''
    today = today or timezone.localdate()
    # Lấy khoảng bắt đầu muộn nhất (đại học), bỏ qua các mốc cũ như cấp 3.
    start, end = max(ranges, key=lambda item: int(item[0]))
    start = int(start)
    if end.isdigit() and int(end) < today.year or (end.isdigit() and int(end) == today.year and today.month >= 7):
        return Year.GRADUATED
    # Năm học bắt đầu tháng 9: nhập học 2023, đến 11/2026 là năm 4.
    number = today.year - start + (1 if today.month >= 9 else 0)
    return by_number.get(min(max(number, 1), 5), '')


class RuleCVParser:
    name = 'rule'

    def parse(self, text):
        sections = split_sections(text)
        normalized = normalize_text(text)
        education = sections.get('education', '') or text
        data = CVData(sections=sorted(key for key in sections if key not in ('header', 'other')))

        email = EMAIL.search(text)
        data.email = email.group(0) if email else ''
        phone = PHONE.search(text)
        data.phone = re.sub(r'[\s.\-]', '', phone.group(0)) if phone else ''

        data.school = self.find_school(education, text)
        # Dòng ghi rõ "Chuyên ngành: ..." đáng tin nhất; còn lại bỏ tên trường ra trước khi dò,
        # để "Trường ĐH Công nghệ Thông tin" không bị hiểu là ngành Công nghệ thông tin.
        labeled = ' '.join(MAJOR_LABEL.findall(education)) or ' '.join(MAJOR_LABEL.findall(text))
        data.field_of_study = (
            self.find_major(labeled)
            or self.find_major(education, exclude=data.school)
            or self.find_major(text, exclude=data.school)
        )
        data.academic_year = academic_year_from(education)

        # Có mục Kỹ năng thì chỉ dò ở các mục liên quan (đỡ nhầm từ trong phần giới thiệu), không thì dò cả CV.
        if 'skills' in sections:
            skill_text = normalize_text(' | '.join(
                sections.get(key, '')
                for key in ('skills', 'languages', 'certificates', *EXPERIENCE_SECTIONS)
            ))
        else:
            skill_text = normalized
        data.skills = [
            name for name, keywords in SKILL_KEYWORDS.items() if contains_any(skill_text, keywords)
        ][:MAX_SKILLS]

        found = []
        for pattern, template in CERTIFICATES:
            for match in pattern.finditer(text):
                value = template.format(match.group(1).replace(',', '.').upper() if template != 'MOS {}'
                                        else match.group(1).title())
                if value not in found:
                    found.append(value)
        # Chứng chỉ nghề nghiệp / bằng lái / "tiếng Anh B2": dùng chung bộ nhận diện với tin tuyển dụng.
        covered = {cert.code for cert in find_certificates(' , '.join(found))}
        found += [
            str(cert) for cert in find_certificates(text)
            if cert.code not in covered and not (cert.code == 'english_cefr' and covered & ENGLISH_CODES)
        ]
        data.certificates = found

        experience = '\n'.join(
            sections[key] for key in EXPERIENCE_SECTIONS if sections.get(key)
        )
        data.experience = '\n'.join(
            line.strip() for line in experience.splitlines() if line.strip()
        )[:MAX_EXPERIENCE_CHARS]
        return data

    def find_school(self, education, text):
        key = f' {normalize_text(education)} '
        for name_key, name in university_lookup()[0]:
            if f' {name_key} ' in key:
                return name
        for abbreviation, name in university_lookup()[1].items():
            if re.search(rf'\b{re.escape(abbreviation)}\b', text):
                return name
        return ''

    def find_major(self, text, exclude=''):
        key = f' {normalize_text(text)} '
        if exclude:
            key = key.replace(f' {normalize_text(exclude)} ', ' ')
        for name_key, name in major_lookup():
            if len(name_key) > 4 and f' {name_key} ' in key:
                return name
        return ''


def get_cv_parser():
    return import_string(getattr(settings, 'CV_PARSER', 'accounts.cv_parser.RuleCVParser'))()


# ---------- Kiểm tra CV ----------

def check_cv(status, data, page_count, word_count):
    """Các điểm CV còn thiếu / nên cải thiện, xếp quan trọng trước."""
    if status == 'no_text':
        return [{'level': 'missing', 'text': (
            'Không đọc được chữ trong CV (có thể CV là ảnh hoặc bản scan). Nhiều nhà tuyển dụng dùng hệ thống '
            'lọc CV tự động cũng sẽ không đọc được: nên xuất lại CV dạng PDF có chữ (Word, Google Docs, '
            'Canva → Tải xuống PDF chuẩn, không chọn "làm phẳng").'
        )}]
    if status == 'unsupported':
        return [{'level': 'tip', 'text': (
            'File .doc (Word 2003) không đọc tự động được. Nên lưu lại CV dạng PDF hoặc DOCX: '
            'hiển thị ổn định hơn trên mọi máy.'
        )}]
    if status == 'error':
        return [{'level': 'missing', 'text': 'File CV có vẻ bị lỗi, không mở được. Hãy kiểm tra và tải lại.'}]

    issues = []
    sections = set(data.sections)
    if not data.email:
        issues.append({'level': 'missing', 'text': 'CV chưa có email liên hệ.'})
    if not data.phone:
        issues.append({'level': 'missing', 'text': 'CV chưa có số điện thoại.'})
    if 'education' not in sections and not data.school:
        issues.append({'level': 'missing', 'text': 'CV thiếu mục Học vấn (trường, ngành, thời gian học).'})
    if 'skills' not in sections and len(data.skills) < 3:
        issues.append({'level': 'missing', 'text': 'CV thiếu mục Kỹ năng: liệt kê rõ kỹ năng chuyên môn, tin học, ngoại ngữ.'})
    if not sections & set(EXPERIENCE_SECTIONS):
        issues.append({'level': 'missing', 'text': (
            'CV chưa có Kinh nghiệm, Dự án hoặc Hoạt động. Sinh viên chưa đi làm vẫn nên ghi dự án môn học, '
            'đồ án, việc làm thêm, hoạt động CLB/tình nguyện.'
        )})
    if 'objective' not in sections:
        issues.append({'level': 'tip', 'text': 'Nên thêm Mục tiêu nghề nghiệp 2–3 câu ở đầu CV, nói rõ vị trí bạn muốn ứng tuyển.'})
    if not data.certificates and 'certificates' not in sections:
        issues.append({'level': 'tip', 'text': 'Nếu có chứng chỉ ngoại ngữ, tin học (IELTS, TOEIC, MOS...) hãy thêm vào CV.'})
    if page_count > RECOMMENDED_MAX_PAGES:
        issues.append({'level': 'tip', 'text': f'CV dài {page_count} trang: CV thực tập nên gói gọn trong 1–2 trang.'})
    if word_count < MIN_WORDS:
        issues.append({'level': 'tip', 'text': f'CV khá ngắn (khoảng {word_count} từ): nên mô tả cụ thể hơn việc đã làm và kết quả đạt được.'})
    return issues


def analyze_file(file, name):
    """Đọc một file CV, trả về CVResult (không ghi gì vào cơ sở dữ liệu)."""
    status, text, page_count = extract_text(file, name)
    word_count = len(text.split())
    parser = get_cv_parser()
    data = parser.parse(text) if status == 'ok' else CVData()
    return CVResult(
        status=status,
        page_count=page_count,
        word_count=word_count,
        data=data,
        issues=check_cv(status, data, page_count, word_count),
        parser=getattr(parser, 'name', 'rule'),
    )


def analyze_profile_resume(profile):
    """Đọc CV hiện tại của hồ sơ và lưu kết quả vào CVAnalysis. Trả về CVAnalysis hoặc None nếu chưa có CV."""
    from accounts.models import CVAnalysis

    if not profile.resume:
        return None
    with profile.resume.open('rb') as file:
        result = analyze_file(file, profile.resume.name)
    analysis, _ = CVAnalysis.objects.update_or_create(
        profile=profile,
        defaults={
            'resume_name': profile.resume.name,
            'status': result.status,
            'page_count': result.page_count,
            'word_count': result.word_count,
            'extracted': asdict(result.data),
            'issues': result.issues,
            'parser': result.parser,
        },
    )
    return analysis
