from django.db import models


class JobType(models.TextChoices):
    INTERNSHIP = 'internship', 'Thực tập'
    PART_TIME = 'part_time', 'Bán thời gian'
    FULL_TIME = 'full_time', 'Toàn thời gian'
    COLLABORATOR = 'collaborator', 'Cộng tác viên/Thời vụ'


class WorkMode(models.TextChoices):
    ONSITE = 'onsite', 'Tại văn phòng'
    REMOTE = 'remote', 'Từ xa'
    HYBRID = 'hybrid', 'Kết hợp'


class Experience(models.TextChoices):
    NONE = 'none', 'Không yêu cầu'
    UNDER_1 = 'under_1', 'Dưới 1 năm'
    ONE = '1', '1 năm'
    TWO = '2', '2 năm'
    THREE_FOUR = '3_4', '3 - 4 năm'
    FIVE_PLUS = '5_plus', 'Từ 5 năm'


class Education(models.TextChoices):
    NONE = 'none', 'Không yêu cầu'
    HIGH_SCHOOL = 'high_school', 'THPT'
    VOCATIONAL = 'vocational', 'Trung cấp'
    COLLEGE = 'college', 'Cao đẳng'
    UNIVERSITY = 'university', 'Đại học'
    POSTGRADUATE = 'postgraduate', 'Sau đại học'
