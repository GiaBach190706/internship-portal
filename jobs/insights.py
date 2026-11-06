"""Gợi ý nâng cấp hồ sơ: kỹ năng mà các tin sinh viên quan tâm hay yêu cầu nhưng hồ sơ chưa có."""
from dataclasses import dataclass, field

from django.db.models import Count, Q
from django.utils import timezone

from .models import Job, Skill

INTEREST_JOB_LIMIT = 1500  # số tin mới nhất thuộc lĩnh vực quan tâm đem ra thống kê
MIN_BASIS_JOBS = 5  # ít tin quá thì tỉ lệ không có ý nghĩa
MIN_SHARE = 10  # % số tin tối thiểu để một kỹ năng đáng gợi ý
TOP_TECHNICAL = 5
TOP_SOFT = 4


@dataclass
class SkillDemand:
    skill: Skill
    share: int  # % số tin yêu cầu
    has: bool = False


@dataclass
class SkillGap:
    basis_count: int
    basis_label: str
    technical: list = field(default_factory=list)  # kỹ năng chuyên môn còn thiếu
    soft: list = field(default_factory=list)  # kỹ năng mềm phổ biến (có / chưa có)


def interest_jobs(profile):
    """(id các tin sinh viên quan tâm, mô tả nguồn): đã lưu, đã ứng tuyển, thuộc lĩnh vực quan tâm."""
    user = profile.user
    explicit = set(
        Job.objects.filter(Q(saved_by__student=user) | Q(applications__student=user))
        .values_list('pk', flat=True)
    )
    categories = list(profile.interested_categories.all())
    by_category = []
    if categories:
        by_category = list(
            Job.objects.filter(
                is_active=True, deadline__gte=timezone.localdate(), category__in=categories,
            ).order_by('-created_at').values_list('pk', flat=True)[:INTEREST_JOB_LIMIT]
        )
    parts = []
    if explicit:
        parts.append('tin bạn đã lưu/ứng tuyển')
    if categories:
        parts.append('tin thuộc lĩnh vực ' + ', '.join(category.name for category in categories))
    return explicit | set(by_category), ' và '.join(parts)


def skill_gap(profile):
    """Gợi ý kỹ năng nên bổ sung, hoặc None khi chưa đủ dữ liệu."""
    if profile is None:
        return None
    job_ids, label = interest_jobs(profile)
    if len(job_ids) < MIN_BASIS_JOBS:
        return None
    counts = dict(
        Job.skills.through.objects.filter(job_id__in=job_ids)
        .values('skill_id').annotate(n=Count('job_id', distinct=True))
        .values_list('skill_id', 'n')
    )
    have = set(profile.skills.values_list('pk', flat=True))
    total = len(job_ids)
    demands = sorted(
        (
            SkillDemand(skill, round(100 * counts[skill.pk] / total), skill.pk in have)
            for skill in Skill.objects.filter(pk__in=counts)
        ),
        key=lambda demand: demand.share,
        reverse=True,
    )
    return SkillGap(
        basis_count=total,
        basis_label=label,
        technical=[
            demand for demand in demands
            if demand.skill.group != Skill.Group.SOFT and not demand.has and demand.share >= MIN_SHARE
        ][:TOP_TECHNICAL],
        soft=[demand for demand in demands if demand.skill.group == Skill.Group.SOFT][:TOP_SOFT],
    )


def missing_job_skills(job, profile):
    """Kỹ năng chuyên môn tin yêu cầu mà hồ sơ chưa có (cần prefetch job.skills)."""
    if profile is None:
        return []
    have = set(profile.skills.values_list('pk', flat=True))
    return [
        skill for skill in job.skills.all()
        if skill.pk not in have and skill.group != Skill.Group.SOFT
    ]
