from django.db import models
from accounts.models import User


class Category(models.Model):
    name = models.CharField('ngành nghề', max_length=100)
    slug = models.SlugField('đường dẫn', max_length=120, unique=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'ngành nghề'
        verbose_name_plural = 'ngành nghề'

    def __str__(self):
        return self.name


class Skill(models.Model):
    name = models.CharField('kỹ năng', max_length=100, unique=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'kỹ năng'
        verbose_name_plural = 'kỹ năng'

    def __str__(self):
        return self.name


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

    class Meta:
        verbose_name = 'công ty'
        verbose_name_plural = 'công ty'

    def __str__(self):
        return self.name


class Job(models.Model):
    class JobType(models.TextChoices):
        INTERNSHIP = 'internship', 'Thực tập'
        PART_TIME = 'part_time', 'Bán thời gian'
        FULL_TIME = 'full_time', 'Toàn thời gian'

    class WorkMode(models.TextChoices):
        ONSITE = 'onsite', 'Tại văn phòng'
        REMOTE = 'remote', 'Từ xa'
        HYBRID = 'hybrid', 'Kết hợp'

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
    allowance = models.DecimalField(
        'phụ cấp hoặc lương',
        max_digits=12,
        decimal_places=2,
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
    deadline = models.DateField('hạn nộp', db_index=True)
    created_at = models.DateTimeField('ngày tạo', auto_now_add=True)
    updated_at = models.DateTimeField('cập nhật lần cuối', auto_now=True)
    is_active = models.BooleanField('đang hiển thị', default=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'tin tuyển dụng'
        verbose_name_plural = 'tin tuyển dụng'

    def __str__(self):
        return self.title
