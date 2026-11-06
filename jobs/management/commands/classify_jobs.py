from collections import Counter

from django.core.management import BaseCommand
from django.db import transaction

from jobs.classification import JobRecord, get_classifier, match_group
from jobs.models import Category, Job, JobGroup, Skill, sync_job_groups
from jobs.vietjobs import skill_texts_of


class Command(BaseCommand):
    help = (
        'Phân loại lại tin tuyển dụng theo bộ phân loại hiện hành (settings.JOB_CLASSIFIER) mà không cần '
        'nhập lại dữ liệu. Tin nhập từ nguồn ngoài: tính lại lĩnh vực, nhóm và kỹ năng từ dữ liệu gốc. '
        'Tin nhà tuyển dụng tự đăng: chỉ gán nhóm (trong đúng lĩnh vực đã chọn) nếu còn trống. '
        'Tin admin đã sửa tay được giữ nguyên.'
    )

    def handle(self, *args, **options):
        sync_job_groups()
        categories = {category.slug: category for category in Category.objects.all()}
        groups = {group.slug: group for group in JobGroup.objects.all()}
        skills = {skill.name: skill.pk for skill in Skill.objects.all()}
        classifier = get_classifier()
        stats = Counter()

        imported = list(
            Job.objects.exclude(source='')
            .exclude(classified_by=Job.ClassifiedBy.ADMIN)
            .select_related('category')
        )
        new_links = []
        for job in imported:
            raw = job.raw_data
            result = classifier.classify(JobRecord(
                title=job.title,
                description=job.description,
                requirements=job.requirements,
                source_category=raw.get('category', ''),
                contract_type=raw.get('contract_type', ''),
                experience=raw.get('experience_required', ''),
                qualifications=raw.get('qualifications', []),
                skill_texts=skill_texts_of(raw),
                working_hours=job.working_hours,
            ))
            category = categories.get(result.category_slug)
            if category != job.category:
                stats['category_changed'] += 1
            job.category = category
            job.group = groups.get(result.group_slug)
            job.classified_by = result.classified_by
            job.classification_confidence = result.confidence
            new_links += [(job.pk, skills[name]) for name in result.skills if name in skills]
            stats['grouped' if job.group else 'ungrouped'] += 1

        manual = list(Job.objects.filter(source='', group__isnull=True).select_related('category'))
        for job in manual:
            slug, category_slug = match_group(job.title, job.category.slug if job.category else None)
            if slug and job.category and category_slug == job.category.slug:
                job.group = groups.get(slug)
                stats['manual_grouped'] += 1

        Through = Job.skills.through
        with transaction.atomic():
            Job.objects.bulk_update(
                imported, ['category', 'group', 'classified_by', 'classification_confidence'], batch_size=500,
            )
            Job.objects.bulk_update(manual, ['group'], batch_size=500)
            Through.objects.filter(job_id__in=[job.pk for job in imported]).delete()
            Through.objects.bulk_create(
                [Through(job_id=job_id, skill_id=skill_id) for job_id, skill_id in new_links],
                batch_size=1000,
            )

        self.stdout.write(self.style.SUCCESS('Đã phân loại lại tin tuyển dụng.'))
        self.stdout.write(f'Tin nhập từ nguồn ngoài: {len(imported)}')
        self.stdout.write(f'  - có nhóm công việc: {stats["grouped"]}, chưa có nhóm: {stats["ungrouped"]}')
        self.stdout.write(f'  - đổi lĩnh vực so với trước: {stats["category_changed"]}')
        self.stdout.write(f'Tin tự đăng được gán nhóm: {stats["manual_grouped"]}/{len(manual)}')
