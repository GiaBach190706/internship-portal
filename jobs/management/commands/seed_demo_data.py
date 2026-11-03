from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import StudentProfile
from applications.models import Application
from jobs.models import Category, Company, Job, Skill


DEMO_PASSWORD = 'DemoPass123!'


class Command(BaseCommand):
    help = 'Tạo dữ liệu mẫu có thể chạy lặp lại an toàn (chỉ dùng khi DEBUG=True).'

    def add_arguments(self, parser):
        parser.add_argument('--employers', type=int, default=5)
        parser.add_argument('--students', type=int, default=30)
        parser.add_argument('--jobs', type=int, default=100)
        parser.add_argument('--applications', type=int, default=200)

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('seed_demo_data chỉ được chạy khi DEBUG=True.')

        counts = {
            name: options[name]
            for name in ('employers', 'students', 'jobs', 'applications')
        }
        if any(count < 0 for count in counts.values()):
            raise CommandError('Các số lượng không được là số âm.')
        if counts['jobs'] and not counts['employers']:
            raise CommandError('Cần ít nhất một nhà tuyển dụng để tạo tin tuyển dụng.')
        if counts['applications'] and (
            not counts['students'] or not counts['jobs']
        ):
            raise CommandError(
                'Cần có sinh viên và tin tuyển dụng để tạo đơn ứng tuyển.',
            )
        if counts['applications'] > counts['students'] * counts['jobs']:
            raise CommandError(
                'Số đơn vượt quá số cặp sinh viên/tin tuyển dụng duy nhất.',
            )

        with transaction.atomic():
            employers = self._create_employers(counts['employers'])
            students = self._create_students(counts['students'])
            jobs = self._create_jobs(employers, counts['jobs'])
            self._create_applications(
                students,
                jobs,
                counts['applications'],
            )

        self.stdout.write(self.style.SUCCESS('Đã tạo/đồng bộ dữ liệu mẫu.'))
        self.stdout.write(f'Nhà tuyển dụng: {counts["employers"]}')
        self.stdout.write(f'Sinh viên: {counts["students"]}')
        self.stdout.write(f'Tin tuyển dụng: {counts["jobs"]}')
        self.stdout.write(f'Đơn ứng tuyển: {counts["applications"]}')
        self.stdout.write('Tài khoản mẫu (mật khẩu chung: DemoPass123!):')
        if employers:
            self.stdout.write('  Nhà tuyển dụng: demo_employer_001')
        if students:
            self.stdout.write('  Sinh viên: demo_student_001')

    def _create_user(self, username, email, role):
        User = get_user_model()
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                'email': email,
                'role': role,
                'is_active': True,
            },
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=['password'])
        elif user.role != role:
            user.role = role
            user.save(update_fields=['role'])
        return user

    def _create_employers(self, count):
        categories = list(Category.objects.order_by('pk'))
        employers = []
        for index in range(count):
            number = index + 1
            employer = self._create_user(
                f'demo_employer_{number:03}',
                f'demo_employer_{number:03}@example.test',
                get_user_model().Role.EMPLOYER,
            )
            company, _ = Company.objects.get_or_create(
                employer=employer,
                defaults={
                    'name': f'Công ty Demo {number:03}',
                    'description': 'Công ty mẫu dùng để trình diễn đồ án.',
                    'location': 'TP. Hồ Chí Minh',
                },
            )
            if categories and not company.industries.exists():
                company.industries.add(categories[index % len(categories)])
            employers.append(employer)
        return employers

    def _create_students(self, count):
        categories = list(Category.objects.order_by('pk'))
        skills = list(Skill.objects.order_by('pk'))
        students = []
        for index in range(count):
            number = index + 1
            student = self._create_user(
                f'demo_student_{number:03}',
                f'demo_student_{number:03}@example.test',
                get_user_model().Role.STUDENT,
            )
            profile, _ = StudentProfile.objects.get_or_create(
                user=student,
                defaults={
                    'full_name': f'Sinh viên Demo {number:03}',
                    'school': 'Đại học Demo',
                    'field_of_study': 'Công nghệ thông tin',
                },
            )
            if categories:
                profile.interested_categories.add(categories[index % len(categories)])
            if skills:
                profile.skills.add(skills[index % len(skills)])
            students.append(student)
        return students

    def _create_jobs(self, employers, count):
        categories = list(Category.objects.order_by('pk'))
        skills = list(Skill.objects.order_by('pk'))
        if count and (not categories or not skills):
            raise CommandError('Cần có dữ liệu Category và Skill trước khi seed tin.')

        jobs = []
        for index in range(count):
            number = index + 1
            company = employers[index % len(employers)].company
            category = categories[index % len(categories)]
            skill = skills[index % len(skills)]
            deadline = timezone.localdate() + timedelta(days=30 + index % 60)
            active = True
            if index % 12 == 0:
                deadline = timezone.localdate() - timedelta(days=1)
            elif index % 12 == 1:
                active = False

            job, _ = Job.objects.get_or_create(
                company=company,
                title=f'[Demo {number:03}] Thực tập {category.name}',
                defaults={
                    'category': category,
                    'description': 'Mô tả công việc mẫu để kiểm thử website.',
                    'requirements': f'Quan tâm đến {category.name}.',
                    'job_type': Job.JobType.values[index % len(Job.JobType.values)],
                    'work_mode': Job.WorkMode.values[index % len(Job.WorkMode.values)],
                    'salary_min': 3000000 + (index % 5) * 1000000,
                    'salary_max': 5000000 + (index % 5) * 2000000,
                    'location': (
                        'Hà Nội'
                        if index % 2 == 0
                        else 'TP. Hồ Chí Minh'
                    ),
                    'deadline': deadline,
                    'is_active': active,
                },
            )
            job.skills.add(skill)
            jobs.append(job)
        return jobs

    def _create_applications(self, students, jobs, count):
        statuses = list(Application.Status.values)
        for index in range(count):
            student = students[index % len(students)]
            job = jobs[(index // len(students)) % len(jobs)]
            Application.objects.get_or_create(
                student=student,
                job=job,
                defaults={
                    'status': statuses[index % len(statuses)],
                    'cover_letter': 'Thư giới thiệu mẫu.',
                    'internal_note': 'Ghi chú nội bộ mẫu.',
                },
            )
