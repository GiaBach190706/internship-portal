from datetime import timedelta

from django.core.management import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Exists, F, OuterRef, Q
from django.utils import timezone

from applications.models import Application
from jobs.models import SavedJob
from notifications.services import saved_job_deadline

DEFAULT_DAYS = 3


def due_saved_jobs(today, days=DEFAULT_DAYS):
    """Việc đã lưu còn mở, sắp hết hạn, sinh viên chưa nộp đơn và chưa được nhắc cho hạn này."""
    applied = Application.objects.filter(student=OuterRef('student'), job=OuterRef('job'))
    return (
        SavedJob.objects.filter(
            Q(reminded_deadline__isnull=True) | ~Q(reminded_deadline=F('job__deadline')),
            ~Exists(applied),
            student__is_active=True,
            job__is_active=True,
            job__deadline__range=(today, today + timedelta(days=days)),
        )
        .select_related('student', 'job__company')
        .order_by('job__deadline', 'pk')
    )


class Command(BaseCommand):
    help = 'Nhắc sinh viên về các việc đã lưu sắp hết hạn nộp (trong web và qua email).'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=DEFAULT_DAYS, help='Nhắc khi còn tối đa bao nhiêu ngày.')
        parser.add_argument('--dry-run', action='store_true', help='Chỉ đếm, không tạo thông báo hay gửi email.')

    def handle(self, *args, **options):
        if options['days'] < 0:
            raise CommandError('--days phải từ 0 trở lên.')

        today = timezone.localdate()
        due = due_saved_jobs(today, options['days'])
        if options['dry_run']:
            self.stdout.write(f'Có {due.count()} việc đã lưu cần nhắc.')
            return

        count = 0
        for saved in list(due):
            # Mỗi lời nhắc một giao dịch: dừng giữa chừng thì lần chạy sau chỉ nhắc phần còn lại.
            with transaction.atomic():
                SavedJob.objects.filter(pk=saved.pk).update(reminded_deadline=saved.job.deadline)
                saved_job_deadline(saved, today)
            count += 1
        self.stdout.write(self.style.SUCCESS(f'Đã nhắc {count} việc đã lưu sắp hết hạn.'))
