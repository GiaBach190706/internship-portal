import random
from collections import Counter

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.cv_parser import analyze_profile_resume
from accounts.models import StudentProfile
from applications.models import Application
from jobs import stats
from jobs.certificates import find_certificates
from jobs.models import Category, Job, Skill
from jobs.sample_cvs import DEFAULT_COUNT, SAMPLE_PROFILES, SEED, TIERS, build_samples, find_fonts, render

APPLICATIONS_PER_STUDENT = (3, 5)
SAME_CITY_SHARE = 0.7  # phần đơn nộp vào tin cùng thành phố với sinh viên


def sample_users():
    return get_user_model().objects.filter(username__startswith=stats.SAMPLE_STUDENT_PREFIX, is_staff=False)


def delete_samples():
    """Xóa sinh viên mẫu cùng file CV, hồ sơ, đơn ứng tuyển của họ. Trả về số tài khoản đã xóa."""
    users = sample_users()
    for profile in StudentProfile.objects.filter(user__in=users).exclude(resume=''):
        profile.resume.delete(save=False)
    count = users.count()
    users.delete()
    return count


class Command(BaseCommand):
    help = (
        'Tạo CV mẫu (dữ liệu MÔ PHỎNG) cho phân tích "Ứng viên thường thiếu gì?" trên trang Thống kê: '
        'mỗi sinh viên mẫu có file CV PDF/DOCX, được bộ đọc CV đọc rồi nộp 3-5 đơn vào tin còn hạn đúng ngành. '
        'Không gửi email hay thông báo. --delete để xóa toàn bộ dữ liệu mẫu.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--count', type=int, default=DEFAULT_COUNT, help=f'Số CV (mặc định {DEFAULT_COUNT}).')
        parser.add_argument('--seed', type=int, default=SEED, help='Seed ngẫu nhiên (giữ nguyên để ra cùng bộ dữ liệu).')
        parser.add_argument('--reset', action='store_true', help='Xóa dữ liệu mẫu cũ rồi tạo lại.')
        parser.add_argument('--delete', action='store_true', help='Chỉ xóa dữ liệu mẫu.')

    def handle(self, *args, **options):
        if options['delete'] or options['reset']:
            with transaction.atomic():
                count = delete_samples()
            self.stdout.write(self.style.SUCCESS(f'Đã xóa {count} sinh viên mẫu cùng CV và đơn ứng tuyển của họ.'))
            if options['delete']:
                return
        elif sample_users().exists():
            raise CommandError('Đã có dữ liệu mẫu. Dùng --reset để tạo lại hoặc --delete để xóa.')

        categories = {category.slug: category for category in Category.objects.filter(slug__in=SAMPLE_PROFILES)}
        missing = set(SAMPLE_PROFILES) - set(categories)
        if missing:
            raise CommandError(f'Thiếu lĩnh vực: {", ".join(sorted(missing))}. Chạy seed_demo_data trước.')
        open_jobs = {
            slug: list(
                Job.objects.filter(is_active=True, deadline__gte=timezone.localdate(), category=category)
                .values_list('pk', 'location')
            )
            for slug, category in categories.items()
        }
        empty = [slug for slug, jobs in open_jobs.items() if len(jobs) < APPLICATIONS_PER_STUDENT[1]]
        if empty:
            raise CommandError(f'Không đủ tin còn hạn để nộp đơn ở: {", ".join(empty)}.')

        fonts = find_fonts()
        if not fonts:
            self.stdout.write(self.style.WARNING('Không tìm thấy font Unicode để tạo PDF: mọi CV sẽ là DOCX.'))
        skills_by_name = {skill.name: skill for skill in Skill.objects.all()}
        rng = random.Random(options['seed'])
        samples = build_samples(options['count'], options['seed'])
        quality = Counter()
        formats = Counter()
        applications = []

        with transaction.atomic():
            for sample in samples:
                user = get_user_model().objects.create_user(
                    sample.username, email=sample.email, role='student', email_notifications=False,
                )  # không mật khẩu: không đăng nhập được, không nhận email
                profile = StudentProfile.objects.create(
                    user=user, full_name=sample.full_name, school=sample.school, field_of_study=sample.major,
                    academic_year=sample.academic_year, phone=sample.phone,
                    preferred_location=sample.city, preferred_job_type=sample.preferred_job_type,
                )
                profile.interested_categories.add(categories[sample.category_slug])
                content, file_format = render(sample, fonts)
                formats[file_format] += 1
                sample.file_format = file_format
                profile.resume.save(sample.file_name, ContentFile(content), save=False)
                profile.resume_original_name = sample.file_name
                profile.resume_uploaded_at = timezone.now()
                profile.save()

                # Như sinh viên tải CV lên rồi bấm "Dùng các gợi ý": hồ sơ lấy kỹ năng, chứng chỉ từ bộ đọc CV.
                analysis = analyze_profile_resume(profile)
                extracted = analysis.extracted if analysis.status == 'ok' else {}
                parsed_skills = [name for name in extracted.get('skills', []) if name in skills_by_name]
                profile.skills.set([skills_by_name[name] for name in parsed_skills])
                profile.certificates = ', '.join(extracted.get('certificates', []))[:255]
                profile.save(update_fields=['certificates'])

                quality['read_ok'] += analysis.status == 'ok'
                intended = set(sample.skills)
                found = set(parsed_skills)
                quality['skills_intended'] += len(intended)
                quality['skills_found'] += len(intended & found)
                quality['skills_extra'] += len(found - intended)
                intended_certs = {cert.code for cert in find_certificates(', '.join(sample.certificates))}
                found_certs = {cert.code for cert in find_certificates(profile.certificates)}
                quality['certs_intended'] += len(intended_certs)
                quality['certs_found'] += len(intended_certs & found_certs)
                quality['school_ok'] += extracted.get('school') == sample.school
                quality['major_ok'] += extracted.get('field_of_study') == sample.major

                jobs = open_jobs[sample.category_slug]
                local = [job for job in jobs if sample.city in job[1]]
                wanted = rng.randint(*APPLICATIONS_PER_STUDENT)
                chosen = set()
                while len(chosen) < wanted:
                    pool = local if local and rng.random() < SAME_CITY_SHARE else jobs
                    chosen.add(rng.choice(pool)[0])
                applications += [Application(student=user, job_id=job_id) for job_id in sorted(chosen)]

            Application.objects.bulk_create(applications)

        total = len(samples)
        tiers = Counter(sample.tier for sample in samples)
        tier_labels = {key: label for key, label, *_ in TIERS}
        self.stdout.write(self.style.SUCCESS(
            f'Đã tạo {total} sinh viên mẫu ({formats["pdf"]} CV PDF, {formats["docx"]} CV DOCX) '
            f'và {len(applications)} đơn ứng tuyển.'
        ))
        self.stdout.write('Mức hồ sơ: ' + ', '.join(f'{tier_labels[key]} {tiers[key]}' for key, *_ in TIERS))
        self.stdout.write('Kiểm tra bộ đọc CV trên bộ mẫu (biết trước đáp án):')
        self.stdout.write(f'  Đọc được chữ: {quality["read_ok"]}/{total} CV')
        self.stdout.write(f'  Nhận đúng trường: {quality["school_ok"]}/{total}, ngành: {quality["major_ok"]}/{total}')
        self.stdout.write(
            f'  Kỹ năng: nhận ra {quality["skills_found"]}/{quality["skills_intended"]} '
            f'({stats.percent(quality["skills_found"], quality["skills_intended"])}%), '
            f'nhận thêm {quality["skills_extra"]} kỹ năng ngoài danh sách'
        )
        self.stdout.write(
            f'  Chứng chỉ: nhận ra {quality["certs_found"]}/{quality["certs_intended"]} '
            f'({stats.percent(quality["certs_found"], quality["certs_intended"])}%)'
        )
