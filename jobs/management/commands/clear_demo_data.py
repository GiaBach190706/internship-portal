from django.contrib.auth import get_user_model
from django.core.management import BaseCommand
from django.db import transaction

from applications.models import Application
from jobs.models import Company, Job
from jobs.vietjobs import EMPLOYER_PREFIX, SOURCE, delete_imported

DEMO_PREFIXES = ('demo_employer_', 'demo_student_')


class Command(BaseCommand):
    help = (
        'Xóa dữ liệu mẫu do seed_demo_data tạo (tài khoản demo_*). Thêm --vietjobs để xóa cả '
        'dữ liệu nhập từ VietJobs. Không đụng tới tài khoản admin hay tài khoản tự đăng ký.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--vietjobs', action='store_true', help='Xóa cả tin và công ty mô phỏng từ VietJobs.')
        parser.add_argument('--yes', action='store_true', help='Không hỏi xác nhận.')

    def handle(self, *args, **options):
        User = get_user_model()
        demo_users = User.objects.none()
        for prefix in DEMO_PREFIXES:
            demo_users = demo_users | User.objects.filter(username__startswith=prefix, is_staff=False)
        demo_jobs = Job.objects.filter(company__employer__in=demo_users)
        jobs = demo_jobs
        if options['vietjobs']:
            jobs = jobs | Job.objects.filter(source=SOURCE)

        counts = {
            'tài khoản mẫu': demo_users.count(),
            'công ty mẫu': Company.objects.filter(employer__in=demo_users).count(),
            'tin tuyển dụng': jobs.count(),
        }
        if options['vietjobs']:
            counts['công ty mô phỏng VietJobs'] = Company.objects.filter(
                employer__username__startswith=EMPLOYER_PREFIX,
            ).count()
        # Đơn của tài khoản thật nộp vào tin sắp xóa cũng mất theo: báo riêng để người chạy biết.
        real_applications = Application.objects.filter(job__in=jobs).exclude(student__in=demo_users).count()

        for label, count in counts.items():
            self.stdout.write(f'Sẽ xóa {count} {label}.')
        if real_applications:
            self.stdout.write(self.style.WARNING(
                f'Cảnh báo: {real_applications} đơn ứng tuyển của tài khoản thật vào các tin này cũng sẽ bị xóa.',
            ))
        if not any(counts.values()):
            self.stdout.write('Không có dữ liệu mẫu để xóa.')
            return
        if not options['yes'] and input('Xác nhận xóa? (y/n): ').strip().lower() != 'y':
            self.stdout.write('Đã hủy.')
            return

        with transaction.atomic():
            demo_jobs.delete()
            demo_users.delete()
            if options['vietjobs']:
                delete_imported()
        self.stdout.write(self.style.SUCCESS('Đã xóa dữ liệu mẫu.'))
