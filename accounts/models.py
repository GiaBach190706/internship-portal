import os
import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models

from jobs.choices import JobType, WorkMode


def student_resume_upload_to(instance, filename):
    extension = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    suffix = f'.{extension}' if extension else ''
    return f'resumes/{uuid.uuid4().hex}{suffix}'


def completion_percent(items):
    """Tỉ lệ % các mục đã hoàn thành trong danh sách (nhãn, đã_xong)."""
    if not items:
        return 100
    return round(100 * sum(1 for _, done in items if done) / len(items))


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = 'student', 'Sinh viên'
        EMPLOYER = 'employer', 'Nhà tuyển dụng'
        ADMIN = 'admin', 'Quản trị viên'

    role = models.CharField(
        'vai trò',
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
    )
    email_notifications = models.BooleanField('nhận thông báo qua email', default=True)
    # Mặc định True cho tài khoản tạo bằng admin/lệnh; form đăng ký đặt False tới khi bấm link xác nhận.
    email_verified = models.BooleanField('đã xác nhận email', default=True)

    def __str__(self):
        return self.username


class StudentProfile(models.Model):
    class AcademicYear(models.TextChoices):
        YEAR_1 = 'year_1', 'Năm 1'
        YEAR_2 = 'year_2', 'Năm 2'
        YEAR_3 = 'year_3', 'Năm 3'
        YEAR_4 = 'year_4', 'Năm 4'
        YEAR_5 = 'year_5', 'Năm 5 trở lên'
        GRADUATED = 'graduated', 'Đã tốt nghiệp'

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='student_profile',
        limit_choices_to={'role': User.Role.STUDENT},
    )
    full_name = models.CharField('họ tên', max_length=255)
    school = models.CharField('trường', max_length=255)
    field_of_study = models.CharField('ngành học', max_length=255)
    skills = models.ManyToManyField(
        'jobs.Skill',
        blank=True,
        related_name='student_profiles',
        verbose_name='kỹ năng',
    )
    interested_categories = models.ManyToManyField(
        'jobs.Category',
        blank=True,
        related_name='interested_profiles',
        verbose_name='lĩnh vực muốn làm việc',
    )
    resume = models.FileField(
        'CV',
        upload_to=student_resume_upload_to,
        blank=True,
    )
    resume_original_name = models.CharField('tên file CV gốc', max_length=255, blank=True, default='')
    resume_uploaded_at = models.DateTimeField('thời điểm tải CV', null=True, blank=True)
    academic_year = models.CharField(
        'năm học',
        max_length=20,
        choices=AcademicYear.choices,
        blank=True,
        default='',
    )
    preferred_job_type = models.CharField(
        'hình thức mong muốn',
        max_length=20,
        choices=JobType.choices,
        blank=True,
        default='',
    )
    preferred_work_mode = models.CharField(
        'chế độ làm việc mong muốn',
        max_length=20,
        choices=WorkMode.choices,
        blank=True,
        default='',
    )
    preferred_location = models.CharField(
        'nơi làm việc mong muốn',
        max_length=255,
        blank=True,
        default='',
    )
    expected_salary = models.PositiveIntegerField(
        'mức lương mong muốn (VNĐ/tháng)',
        null=True,
        blank=True,
    )
    available_from = models.DateField(
        'có thể bắt đầu từ',
        null=True,
        blank=True,
    )
    phone = models.CharField('số điện thoại', max_length=20, blank=True, default='')
    certificates = models.CharField(
        'ngoại ngữ / chứng chỉ',
        max_length=255,
        blank=True,
        default='',
        help_text='Cách nhau bằng dấu phẩy, VD: IELTS 6.5, TOEIC 750, MOS Excel.',
    )
    experience = models.TextField(
        'kinh nghiệm / hoạt động',
        blank=True,
        default='',
        help_text='Việc làm thêm, thực tập, dự án môn học, hoạt động CLB... mỗi ý một dòng.',
    )

    class Meta:
        verbose_name = 'hồ sơ sinh viên'
        verbose_name_plural = 'hồ sơ sinh viên'

    def __str__(self):
        return self.full_name

    @property
    def resume_is_pdf(self):
        """CV dạng PDF thì trình duyệt mở xem được ngay; DOC/DOCX phải tải về."""
        return bool(self.resume) and self.resume.name.lower().endswith('.pdf')

    @property
    def resume_display_name(self):
        """Tên file gốc sinh viên tải lên (file trên đĩa mang tên ngẫu nhiên)."""
        if not self.resume:
            return ''
        return self.resume_original_name or os.path.basename(self.resume.name)

    @property
    def summary_line(self):
        """Tóm tắt một dòng cho nhà tuyển dụng: 'Năm 4 · Kế toán · ĐH Kinh tế Quốc dân · IELTS 6.5'."""
        parts = [
            self.get_academic_year_display() if self.academic_year else '',
            self.field_of_study,
            self.school,
            self.certificates,
        ]
        return ' · '.join(part for part in parts if part)

    def completion_items(self):
        return [
            ('Họ tên', bool(self.full_name)),
            ('Trường', bool(self.school)),
            ('Ngành học', bool(self.field_of_study)),
            ('Năm học', bool(self.academic_year)),
            ('Lĩnh vực muốn làm việc', self.interested_categories.exists()),
            ('Mong muốn công việc', bool(
                self.preferred_job_type
                or self.preferred_work_mode
                or self.preferred_location
            )),
            ('Kỹ năng', self.skills.exists()),
            ('CV (bắt buộc để ứng tuyển)', bool(self.resume)),
        ]

    def completion_percent(self):
        return completion_percent(self.completion_items())

    def save(self, *args, **kwargs):
        previous_resume = None
        if self.pk:
            previous_resume = (
                type(self).objects.filter(pk=self.pk)
                .values_list('resume', flat=True)
                .first()
            )

        super().save(*args, **kwargs)

        if previous_resume and previous_resume != self.resume.name:
            self.resume.storage.delete(previous_resume)


class CVAnalysis(models.Model):
    """Kết quả đọc CV gần nhất của sinh viên: gợi ý điền hồ sơ và các điểm CV còn thiếu.

    Không lưu toàn văn CV, chỉ lưu thông tin trích ra để sinh viên xem lại và xác nhận.
    """

    class Status(models.TextChoices):
        OK = 'ok', 'Đọc được'
        NO_TEXT = 'no_text', 'Không có chữ (CV dạng ảnh)'
        UNSUPPORTED = 'unsupported', 'Định dạng không đọc tự động'
        ERROR = 'error', 'Lỗi khi đọc'

    profile = models.OneToOneField(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name='cv_analysis',
        verbose_name='hồ sơ sinh viên',
    )
    resume_name = models.CharField('file CV đã đọc', max_length=255)
    status = models.CharField('trạng thái', max_length=20, choices=Status.choices)
    page_count = models.PositiveSmallIntegerField('số trang', default=0)
    word_count = models.PositiveIntegerField('số từ', default=0)
    extracted = models.JSONField('thông tin trích ra', blank=True, default=dict)
    issues = models.JSONField('điểm cần cải thiện', blank=True, default=list)
    parser = models.CharField('bộ đọc', max_length=20, default='rule')
    analyzed_at = models.DateTimeField('thời điểm đọc', auto_now=True)

    class Meta:
        verbose_name = 'kết quả đọc CV'
        verbose_name_plural = 'kết quả đọc CV'

    def __str__(self):
        return f'{self.profile} - {self.resume_name}'

    @property
    def is_current(self):
        """Kết quả có ứng với file CV hiện tại của hồ sơ không."""
        return bool(self.profile.resume) and self.profile.resume.name == self.resume_name
