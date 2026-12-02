import csv
import shutil
from collections import Counter
from pathlib import Path

from django.core.management import BaseCommand, CommandError

from accounts.models import StudentProfile
from applications.models import Application
from jobs.sample_cvs import TIERS, build_samples
from jobs.stats import SAMPLE_STUDENT_PREFIX


class Command(BaseCommand):
    help = (
        'Xuất bộ CV mẫu (do seed_sample_cvs tạo) ra một thư mục để xem / trình bày: mỗi ngành một thư mục con, '
        'file mang tên dễ đọc, kèm danh_sach_cv_mau.csv (mở bằng Excel) ghi mức hồ sơ, kỹ năng, chứng chỉ, số đơn.'
    )

    def add_arguments(self, parser):
        parser.add_argument('out', help='Thư mục đích (tạo mới nếu chưa có).')

    def handle(self, *args, **options):
        profiles = list(
            StudentProfile.objects.filter(user__username__startswith=SAMPLE_STUDENT_PREFIX)
            .select_related('user').prefetch_related('skills', 'interested_categories')
            .order_by('user__username')
        )
        if not profiles:
            raise CommandError('Chưa có CV mẫu. Chạy seed_sample_cvs trước.')

        out = Path(options['out'])
        out.mkdir(parents=True, exist_ok=True)
        samples = {sample.username: sample for sample in build_samples(len(profiles) + 50)}
        tier_labels = {key: label for key, label, *_ in TIERS}
        applications = Counter(
            Application.objects.filter(student__in=[profile.user for profile in profiles])
            .values_list('student__username', flat=True)
        )

        rows = []
        for number, profile in enumerate(profiles, start=1):
            category = profile.interested_categories.first()
            folder = out / (category.name if category else 'Khác').replace('/', '-')
            folder.mkdir(exist_ok=True)
            target = folder / f'{number:03d}_{profile.resume_display_name}'
            with profile.resume.open('rb') as source, open(target, 'wb') as destination:
                shutil.copyfileobj(source, destination)
            sample = samples.get(profile.user.username)
            rows.append([
                number, profile.full_name, category.name if category else '',
                tier_labels.get(sample.tier, '') if sample else '',
                profile.school, profile.field_of_study, profile.get_academic_year_display(),
                ', '.join(skill.name for skill in profile.skills.all()),
                profile.certificates, applications[profile.user.username],
                str(target.relative_to(out)),
            ])

        with open(out / 'danh_sach_cv_mau.csv', 'w', encoding='utf-8-sig', newline='') as file:
            writer = csv.writer(file)
            writer.writerow([
                'STT', 'Họ tên (giả)', 'Ngành ứng tuyển', 'Mức hồ sơ', 'Trường', 'Chuyên ngành', 'Năm học',
                'Kỹ năng (bộ đọc CV nhận ra)', 'Chứng chỉ', 'Số đơn đã nộp', 'File CV',
            ])
            writer.writerows(rows)
        (out / 'DOC_TRUOC.txt').write_text(
            'BỘ CV MẪU - DỮ LIỆU MÔ PHỎNG\n\n'
            'Các CV này do hệ thống Internship Portal tự tạo (lệnh seed_sample_cvs) để minh họa phân tích\n'
            '"Ứng viên thường thiếu gì?". Tên, số điện thoại là giả; email dùng tên miền example.com.\n'
            'Kỹ năng, chứng chỉ được chọn theo chương trình học phổ biến của từng ngành, chia 3 mức hồ sơ\n'
            '(Tốt / Trung bình / Yếu). Đây không phải CV của sinh viên thật.\n\n'
            'danh_sach_cv_mau.csv: danh sách đầy đủ, mở bằng Excel.\n',
            encoding='utf-8',
        )
        self.stdout.write(self.style.SUCCESS(f'Đã xuất {len(rows)} CV mẫu vào {out}'))
