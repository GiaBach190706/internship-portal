from collections import Counter

from django.core.management import BaseCommand
from django.db import transaction

from jobs.certificates import TYPES, sync_job_certificates
from jobs.models import Job, JobCertificate


class Command(BaseCommand):
    help = (
        'Dò chứng chỉ (IELTS, TOEIC, HSK, JLPT, MOS, bằng lái...) trong phần Yêu cầu của mọi tin '
        'tuyển dụng và lưu lại để trang Thống kê thị trường dùng. Chạy lại được nhiều lần.'
    )

    def handle(self, *args, **options):
        jobs = Job.objects.only('pk', 'requirements')
        with transaction.atomic():
            total = sync_job_certificates(jobs.iterator(chunk_size=2000))
        counts = Counter(JobCertificate.objects.values_list('code', flat=True))
        for code, count in counts.most_common():
            self.stdout.write(f'  {TYPES[code].label}: {count} tin')
        self.stdout.write(self.style.SUCCESS(
            f'Đã lưu {total} yêu cầu chứng chỉ của {Job.objects.count()} tin.',
        ))
