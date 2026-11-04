from django.db import models


class JobType(models.TextChoices):
    INTERNSHIP = 'internship', 'Thực tập'
    PART_TIME = 'part_time', 'Bán thời gian'
    FULL_TIME = 'full_time', 'Toàn thời gian'


class WorkMode(models.TextChoices):
    ONSITE = 'onsite', 'Tại văn phòng'
    REMOTE = 'remote', 'Từ xa'
    HYBRID = 'hybrid', 'Kết hợp'
