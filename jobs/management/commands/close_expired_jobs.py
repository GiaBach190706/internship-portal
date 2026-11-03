from django.core.management import BaseCommand
from django.utils import timezone

from jobs.models import Job


class Command(BaseCommand):
    help = 'Ẩn các tin tuyển dụng đang hiển thị đã quá hạn nộp.'

    def handle(self, *args, **options):
        closed_count = Job.objects.filter(
            is_active=True,
            deadline__lt=timezone.localdate(),
        ).update(is_active=False)
        self.stdout.write(
            self.style.SUCCESS(f'Đã đóng {closed_count} tin tuyển dụng hết hạn.'),
        )
