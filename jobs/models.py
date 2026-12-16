import uuid

from django.db import models
from accounts.models import User, completion_percent

from .choices import Education, Experience, JobType, WorkMode


def company_logo_upload_to(instance, filename):
    extension = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    suffix = f'.{extension}' if extension else ''
    return f'logos/{uuid.uuid4().hex}{suffix}'


def format_million(amount):
    millions = amount / 1_000_000
    if millions == int(millions):
        return str(int(millions))
    return f'{millions:.1f}'.replace('.', ',')


class Category(models.Model):
    name = models.CharField('ngành nghề', max_length=100)
    slug = models.SlugField('đường dẫn', max_length=120, unique=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'ngành nghề'
        verbose_name_plural = 'ngành nghề'

    def __str__(self):
        return self.name


class JobGroup(models.Model):
    """Nhóm công việc trong một lĩnh vực (VD: Kế toán -> Kế toán thuế). Danh sách gốc: jobs/job_groups.py."""

    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name='groups',
        verbose_name='lĩnh vực',
    )
    name = models.CharField('nhóm công việc', max_length=100)
    slug = models.SlugField('đường dẫn', max_length=120, unique=True)
    position = models.PositiveSmallIntegerField('thứ tự', default=0)

    class Meta:
        ordering = ['category__name', 'position', 'name']
        verbose_name = 'nhóm công việc'
        verbose_name_plural = 'nhóm công việc'

    def __str__(self):
        return self.name


def grouped_job_group_choices(value_field='pk'):
    """[(tên lĩnh vực, [(giá trị, tên nhóm), ...]), ...] để hiển thị nhóm công việc theo optgroup."""
    choices = {}
    for group in JobGroup.objects.select_related('category').order_by('category__name', 'position'):
        choices.setdefault(group.category.name, []).append((getattr(group, value_field), group.name))
    return list(choices.items())


def sync_job_groups(category_model=None, group_model=None):
    """Tạo/cập nhật nhóm công việc theo jobs/job_groups.py (dùng được trong migration)."""
    from .job_groups import JOB_GROUPS

    category_model = category_model or Category
    group_model = group_model or JobGroup
    categories = {category.slug: category for category in category_model.objects.all()}
    for position, (category_slug, slug, name, _) in enumerate(JOB_GROUPS):
        if category_slug in categories:
            group_model.objects.update_or_create(
                slug=slug,
                defaults={'category': categories[category_slug], 'name': name, 'position': position},
            )


class Skill(models.Model):
    class Group(models.TextChoices):
        SOFT = 'soft', 'Kỹ năng mềm'
        LANGUAGE = 'language', 'Ngoại ngữ'
        OFFICE = 'office', 'Tin học văn phòng'
        IT = 'it', 'Công nghệ thông tin'
        MARKETING = 'marketing', 'Marketing - Truyền thông'
        SALES = 'sales', 'Kinh doanh - Chăm sóc khách hàng'
        FINANCE = 'finance', 'Kế toán - Tài chính'
        DESIGN = 'design', 'Thiết kế - Sáng tạo'
        HR = 'hr', 'Nhân sự - Hành chính - Pháp lý'
        OPERATIONS = 'operations', 'Vận hành - Logistics - Sản xuất'
        SERVICE = 'service', 'Giáo dục - Y tế - Dịch vụ'
        OTHER = 'other', 'Kỹ năng khác'

    name = models.CharField('kỹ năng', max_length=100, unique=True)
    group = models.CharField(
        'nhóm kỹ năng',
        max_length=20,
        choices=Group.choices,
        default=Group.OTHER,
        db_index=True,
    )

    class Meta:
        ordering = ['name']
        verbose_name = 'kỹ năng'
        verbose_name_plural = 'kỹ năng'

    def __str__(self):
        return self.name


G = Skill.Group

# Lĩnh vực (slug) -> các nhóm kỹ năng nên gợi ý trước khi chọn lĩnh vực đó.
CATEGORY_SKILL_GROUPS = {
    'cong-nghe-thong-tin': [G.IT],
    'marketing': [G.MARKETING, G.DESIGN],
    'kinh-doanh': [G.SALES, G.MARKETING],
    'cham-soc-khach-hang': [G.SALES, G.SERVICE],
    'ke-toan': [G.FINANCE, G.OFFICE],
    'tai-chinh-ngan-hang': [G.FINANCE, G.OFFICE],
    'thiet-ke': [G.DESIGN],
    'truyen-thong-bao-chi': [G.MARKETING, G.DESIGN],
    'nhan-su-hanh-chinh': [G.HR, G.OFFICE],
    'luat-phap-ly': [G.HR, G.OFFICE],
    'logistics-xuat-nhap-khau': [G.OPERATIONS, G.LANGUAGE],
    'san-xuat-ky-thuat': [G.OPERATIONS],
    'xay-dung-kien-truc': [G.DESIGN, G.OPERATIONS],
    'du-lich-nha-hang-khach-san': [G.SERVICE, G.LANGUAGE, G.SALES],
    'giao-duc-dao-tao': [G.SERVICE, G.LANGUAGE],
    'y-te-duoc': [G.SERVICE],
    'ngon-ngu-bien-phien-dich': [G.LANGUAGE],
    'dien-dien-tu-vien-thong': [G.OPERATIONS, G.IT],
    'nong-nghiep-moi-truong': [G.OPERATIONS],
}

# Nhóm kỹ năng dùng được cho hầu hết công việc, gợi ý sau nhóm theo lĩnh vực.
COMMON_SKILL_GROUPS = [G.SOFT, G.LANGUAGE, G.OFFICE]


def grouped_skill_choices(skills=None):
    """Danh sách lựa chọn kỹ năng dạng [(tên nhóm, [(id, tên), ...]), ...] theo thứ tự nhóm."""
    skills = Skill.objects.all() if skills is None else skills
    by_group = {}
    for skill in skills:
        by_group.setdefault(skill.group, []).append((skill.pk, skill.name))
    return [
        (label, by_group[value])
        for value, label in Skill.Group.choices
        if value in by_group
    ]


class Company(models.Model):
    class Size(models.TextChoices):
        UNDER_50 = 'under_50', 'Dưới 50'
        FROM_50_TO_200 = '50_200', '50-200'
        FROM_200_TO_1000 = '200_1000', '200-1000'
        OVER_1000 = 'over_1000', 'Trên 1000'

    employer = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='company',
        limit_choices_to={'role': User.Role.EMPLOYER},
    )
    name = models.CharField('tên công ty', max_length=255)
    description = models.TextField('mô tả', blank=True)
    website = models.URLField('website', blank=True)
    location = models.CharField('địa điểm', max_length=255, blank=True)
    address = models.CharField(
        'địa chỉ',
        max_length=500,
        blank=True,
        default='',
    )
    company_size = models.CharField(
        'quy mô',
        max_length=20,
        choices=Size.choices,
        blank=True,
        default='',
    )
    logo = models.ImageField(
        'logo',
        upload_to=company_logo_upload_to,
        blank=True,
    )
    industries = models.ManyToManyField(
        'Category',
        blank=True,
        related_name='companies',
        verbose_name='lĩnh vực hoạt động',
    )

    class Meta:
        verbose_name = 'công ty'
        verbose_name_plural = 'công ty'

    def __str__(self):
        return self.name

    def completion_items(self):
        return [
            ('Tên công ty', bool(self.name)),
            ('Logo', bool(self.logo)),
            ('Lĩnh vực hoạt động', self.industries.exists()),
            ('Giới thiệu công ty', bool(self.description)),
            ('Website', bool(self.website)),
            ('Địa điểm', bool(self.location or self.address)),
            ('Quy mô', bool(self.company_size)),
        ]

    def completion_percent(self):
        return completion_percent(self.completion_items())

    def save(self, *args, **kwargs):
        previous_logo = None
        if self.pk:
            previous_logo = (
                type(self).objects.filter(pk=self.pk)
                .values_list('logo', flat=True)
                .first()
            )

        super().save(*args, **kwargs)

        if previous_logo and previous_logo != self.logo.name:
            self.logo.storage.delete(previous_logo)


class Job(models.Model):
    JobType = JobType
    WorkMode = WorkMode
    Experience = Experience
    Education = Education

    class ClassifiedBy(models.TextChoices):
        RULE = 'rule', 'Luật từ khóa'
        AI = 'ai', 'AI'
        ADMIN = 'admin', 'Quản trị viên'

    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name='jobs',
        verbose_name='công ty',
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='jobs',
        verbose_name='ngành nghề',
    )
    group = models.ForeignKey(
        JobGroup,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='jobs',
        verbose_name='nhóm công việc',
    )
    title = models.CharField('tiêu đề', max_length=255)
    description = models.TextField('mô tả')
    requirements = models.TextField('yêu cầu')
    job_type = models.CharField(
        'loại công việc',
        max_length=20,
        choices=JobType.choices,
        default=JobType.INTERNSHIP,
        db_index=True,
    )
    work_mode = models.CharField(
        'hình thức làm việc',
        max_length=20,
        choices=WorkMode.choices,
        default=WorkMode.ONSITE,
        db_index=True,
    )
    salary_min = models.PositiveIntegerField(
        'lương/phụ cấp từ (VNĐ)',
        null=True,
        blank=True,
    )
    salary_max = models.PositiveIntegerField(
        'lương/phụ cấp đến (VNĐ)',
        null=True,
        blank=True,
    )
    skills = models.ManyToManyField(
        Skill,
        blank=True,
        related_name='jobs',
        verbose_name='kỹ năng',
    )
    location = models.CharField('địa điểm', max_length=255, db_index=True)
    experience = models.CharField(
        'kinh nghiệm',
        max_length=20,
        choices=Experience.choices,
        default=Experience.NONE,
        db_index=True,
    )
    education = models.CharField(
        'trình độ học vấn',
        max_length=20,
        choices=Education.choices,
        default=Education.NONE,
    )
    working_hours = models.CharField('thời gian làm việc', max_length=255, blank=True, default='')
    benefits = models.TextField('quyền lợi', blank=True, default='')
    deadline = models.DateField('hạn nộp', db_index=True)
    created_at = models.DateTimeField('ngày tạo', auto_now_add=True)
    updated_at = models.DateTimeField('cập nhật lần cuối', auto_now=True)
    is_active = models.BooleanField('đang hiển thị', default=True, db_index=True)

    # Tin nhập từ bộ dữ liệu ngoài: nguồn, mã tin bên nguồn và các trường gốc (chưa chuẩn hóa)
    # để sau này phân loại lại (bằng luật hoặc AI) mà không phải nhập lại.
    source = models.CharField('nguồn dữ liệu', max_length=30, blank=True, default='', db_index=True)
    source_id = models.CharField('mã tin ở nguồn', max_length=64, blank=True, default='')
    raw_data = models.JSONField('dữ liệu gốc', blank=True, default=dict)
    classified_by = models.CharField(
        'phân loại bởi',
        max_length=10,
        choices=ClassifiedBy.choices,
        blank=True,
        default='',
    )
    classification_confidence = models.PositiveSmallIntegerField(
        'độ tin cậy phân loại (%)',
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'tin tuyển dụng'
        verbose_name_plural = 'tin tuyển dụng'
        constraints = [
            models.UniqueConstraint(
                fields=['source', 'source_id'],
                condition=~models.Q(source=''),
                name='unique_job_per_source_id',
            ),
        ]

    def __str__(self):
        return self.title

    @property
    def salary_display(self):
        low, high = self.salary_min, self.salary_max
        if low and high:
            if low == high:
                return f'{format_million(low)} triệu'
            return f'{format_million(low)} - {format_million(high)} triệu'
        if low:
            return f'Từ {format_million(low)} triệu'
        if high:
            return f'Tới {format_million(high)} triệu'
        return 'Thỏa thuận'


class JobCertificate(models.Model):
    """Chứng chỉ tin tuyển dụng yêu cầu, dò từ phần Yêu cầu (xem jobs/certificates.py)."""

    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name='certificates',
        verbose_name='tin tuyển dụng',
    )
    code = models.CharField('chứng chỉ', max_length=30, db_index=True)
    level = models.FloatField('mức tối thiểu', null=True, blank=True)

    class Meta:
        verbose_name = 'chứng chỉ yêu cầu'
        verbose_name_plural = 'chứng chỉ yêu cầu'
        constraints = [
            models.UniqueConstraint(fields=['job', 'code'], name='unique_certificate_per_job'),
        ]

    def __str__(self):
        return f'{self.job_id}: {self.as_certificate()}'

    def as_certificate(self):
        from .certificates import Certificate

        return Certificate(self.code, self.level)


class SavedJob(models.Model):
    """Tin tuyển dụng sinh viên đã lưu (♡) để xem lại sau."""

    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='saved_jobs',
        limit_choices_to={'role': User.Role.STUDENT},
        verbose_name='sinh viên',
    )
    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name='saved_by',
        verbose_name='tin tuyển dụng',
    )
    created_at = models.DateTimeField('ngày lưu', auto_now_add=True)
    # Lưu hạn nộp đã nhắc thay vì cờ đúng/sai: tin được gia hạn thì sẽ nhắc lại theo hạn mới.
    reminded_deadline = models.DateField('đã nhắc cho hạn nộp', null=True, blank=True, editable=False)

    class Meta:
        ordering = ['-created_at', '-pk']
        verbose_name = 'việc làm đã lưu'
        verbose_name_plural = 'việc làm đã lưu'
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'job'],
                name='unique_saved_job_per_student',
            ),
        ]

    def __str__(self):
        return f'{self.student} - {self.job}'
