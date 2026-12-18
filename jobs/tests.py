import tempfile
from datetime import timedelta
from io import BytesIO, StringIO

from django import forms
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from applications.models import Application
from .models import Category, Company, Job, SavedJob, Skill

User = get_user_model()


class EmployerJobManagementTests(TestCase):
    def setUp(self):
        self.employer_a = User.objects.create_user(
            username='employer_a',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.company_a = Company.objects.create(
            employer=self.employer_a,
            name='Company A',
        )
        self.category = Category.objects.get(slug='cong-nghe-thong-tin')
        self.marketing_category = Category.objects.get(slug='marketing')
        self.python_skill = Skill.objects.get(name='Python')
        self.employer_b = User.objects.create_user(
            username='employer_b',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.company_b = Company.objects.create(
            employer=self.employer_b,
            name='Company B',
        )
        self.job_b = Job.objects.create(
            company=self.company_b,
            title='Tin cua B',
            description='Mo ta',
            requirements='Yeu cau',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=10),
        )
        self.client.force_login(self.employer_a)

    def job_data(self, **overrides):
        data = {
            'title': 'Thuc tap Django',
            'description': 'Mo ta cong viec',
            'requirements': 'Biet Python',
            'location': 'Ha Noi',
            'deadline': (timezone.localdate() + timedelta(days=10)).isoformat(),
            'category': self.category.pk,
            'job_type': Job.JobType.INTERNSHIP,
            'experience': Job.Experience.NONE,
            'education': Job.Education.NONE,
            'work_mode': Job.WorkMode.ONSITE,
            'skills': [],
            'is_active': 'on',
        }
        data.update(overrides)
        return data

    def test_create_job_attaches_employers_company(self):
        response = self.client.post(
            reverse('jobs:job_create'),
            self.job_data(),
        )

        self.assertRedirects(response, reverse('jobs:employer_dashboard'))
        job = Job.objects.get(title='Thuc tap Django')
        self.assertEqual(job.company, self.company_a)

    def test_create_job_with_category_and_skills(self):
        response = self.client.post(
            reverse('jobs:job_create'),
            self.job_data(skills=[self.python_skill.pk]),
        )

        self.assertRedirects(response, reverse('jobs:employer_dashboard'))
        job = Job.objects.get(title='Thuc tap Django')
        self.assertEqual(job.category, self.category)
        self.assertQuerySetEqual(job.skills.all(), [self.python_skill])

    def test_create_job_rejects_past_deadline(self):
        response = self.client.post(
            reverse('jobs:job_create'),
            self.job_data(
                deadline=(timezone.localdate() - timedelta(days=1)).isoformat(),
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Hạn nộp không được là ngày trong quá khứ.')
        self.assertFalse(Job.objects.filter(title='Thuc tap Django').exists())

    def test_create_job_returns_404_when_employer_has_no_company(self):
        employer = User.objects.create_user(
            username='employer_no_company',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.client.force_login(employer)

        response = self.client.post(reverse('jobs:job_create'), self.job_data())

        self.assertEqual(response.status_code, 404)
        self.assertFalse(Job.objects.filter(title='Thuc tap Django').exists())

    def test_dashboard_only_lists_own_jobs_and_application_count(self):
        own_job = Job.objects.create(
            company=self.company_a,
            title='Tin cua A',
            description='Mo ta',
            requirements='Yeu cau',
            location='Da Nang',
            deadline=timezone.localdate() + timedelta(days=5),
        )

        response = self.client.get(reverse('jobs:employer_dashboard'))

        self.assertContains(response, own_job.title)
        self.assertNotContains(response, self.job_b.title)
        self.assertContains(response, '0')

    def test_dashboard_shows_received_application_count(self):
        own_job = Job.objects.create(
            company=self.company_a,
            title='Tin co don',
            description='Mo ta',
            requirements='Yeu cau',
            location='Da Nang',
            deadline=timezone.localdate() + timedelta(days=5),
        )
        student = User.objects.create_user(
            username='applicant',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        Application.objects.create(student=student, job=own_job)

        response = self.client.get(reverse('jobs:employer_dashboard'))

        self.assertContains(response, own_job.title)
        self.assertContains(response, '<td>1</td>', html=True)

    def test_dashboard_query_count_does_not_grow_with_job_count(self):
        Job.objects.create(
            company=self.company_a,
            title='First query test job',
            description='Description',
            requirements='Requirements',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=5),
        )
        with CaptureQueriesContext(connection) as initial_queries:
            self.client.get(reverse('jobs:employer_dashboard'))

        for index in range(10):
            Job.objects.create(
                company=self.company_a,
                title=f'Query test job {index}',
                description='Description',
                requirements='Requirements',
                location='Ha Noi',
                deadline=timezone.localdate() + timedelta(days=5),
            )
        with CaptureQueriesContext(connection) as expanded_queries:
            self.client.get(reverse('jobs:employer_dashboard'))

        self.assertEqual(len(initial_queries), len(expanded_queries))

    def test_employer_management_pages_redirect_anonymous_users_to_login(self):
        self.client.logout()
        protected_urls = (
            reverse('jobs:employer_dashboard'),
            reverse('jobs:job_create'),
            reverse('jobs:job_update', args=[self.job_b.pk]),
            reverse('jobs:job_delete', args=[self.job_b.pk]),
        )

        for url in protected_urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(
                    response,
                    f"{reverse('accounts:login')}?next={url}",
                )

    def test_edit_own_job(self):
        job = Job.objects.create(
            company=self.company_a,
            title='Tin cu',
            description='Mo ta',
            requirements='Yeu cau',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=5),
        )

        response = self.client.post(
            reverse('jobs:job_update', args=[job.pk]),
            self.job_data(title='Tin da cap nhat'),
        )

        self.assertRedirects(response, reverse('jobs:employer_dashboard'))
        job.refresh_from_db()
        self.assertEqual(job.title, 'Tin da cap nhat')

    def test_employer_cannot_edit_another_company_job(self):
        response = self.client.get(
            reverse('jobs:job_update', args=[self.job_b.pk]),
        )

        self.assertEqual(response.status_code, 404)
        self.job_b.refresh_from_db()
        self.assertEqual(self.job_b.title, 'Tin cua B')

    def test_employer_cannot_delete_another_company_job(self):
        response = self.client.post(
            reverse('jobs:job_delete', args=[self.job_b.pk]),
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(Job.objects.filter(pk=self.job_b.pk).exists())

    def test_delete_requires_confirmation_then_deletes_on_post(self):
        own_job = Job.objects.create(
            company=self.company_a,
            title='Can xoa',
            description='Mo ta',
            requirements='Yeu cau',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=5),
        )
        delete_url = reverse('jobs:job_delete', args=[own_job.pk])

        confirmation = self.client.get(delete_url)
        self.assertEqual(confirmation.status_code, 200)
        self.assertTrue(Job.objects.filter(pk=own_job.pk).exists())

        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('jobs:employer_dashboard'))
        self.assertFalse(Job.objects.filter(pk=own_job.pk).exists())

    def test_student_cannot_access_employer_job_management(self):
        student = User.objects.create_user(
            username='student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        self.client.force_login(student)

        response = self.client.get(reverse('jobs:employer_dashboard'))

        self.assertEqual(response.status_code, 403)


class StudentJobFilteringTests(TestCase):
    def setUp(self):
        student = User.objects.create_user(
            username='student_filter',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        self.client.force_login(student)
        employer = User.objects.create_user(
            username='employer_filter',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        company = Company.objects.create(employer=employer, name='Filter Company')
        self.it_category = Category.objects.get(slug='cong-nghe-thong-tin')
        self.marketing_category = Category.objects.get(slug='marketing')
        self.python_skill = Skill.objects.get(name='Python')
        self.it_job = Job.objects.create(
            company=company,
            category=self.it_category,
            title='Python Internship',
            description='Development',
            requirements='Python',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=10),
            job_type=Job.JobType.INTERNSHIP,
        )
        self.it_job.skills.add(self.python_skill)
        self.marketing_job = Job.objects.create(
            company=company,
            category=self.marketing_category,
            title='Marketing Assistant',
            description='Marketing work',
            requirements='Excel',
            location='Ho Chi Minh',
            deadline=timezone.localdate() + timedelta(days=10),
            job_type=Job.JobType.PART_TIME,
        )

    def test_filter_jobs_by_category(self):
        response = self.client.get(
            reverse('jobs:job_list'),
            {'category': self.it_category.slug},
        )

        self.assertContains(response, self.it_job.title)
        self.assertNotContains(response, self.marketing_job.title)

    def test_filter_jobs_by_job_type(self):
        response = self.client.get(
            reverse('jobs:job_list'),
            {'job_type': Job.JobType.PART_TIME},
        )

        self.assertContains(response, self.marketing_job.title)
        self.assertNotContains(response, self.it_job.title)

    def test_search_matches_job_title_description_and_company(self):
        response = self.client.get(reverse('jobs:job_list'), {'q': 'Python'})
        self.assertContains(response, self.it_job.title)
        self.assertNotContains(response, self.marketing_job.title)

        response = self.client.get(reverse('jobs:job_list'), {'q': 'Filter Company'})
        self.assertContains(response, self.it_job.title)
        self.assertContains(response, self.marketing_job.title)

    def test_search_matches_job_requirements_and_location(self):
        response = self.client.get(reverse('jobs:job_list'), {'q': 'Excel'})
        self.assertContains(response, self.marketing_job.title)
        self.assertNotContains(response, self.it_job.title)

        response = self.client.get(reverse('jobs:job_list'), {'q': 'Ho Chi Minh'})
        self.assertContains(response, self.marketing_job.title)
        self.assertNotContains(response, self.it_job.title)

    def test_company_names_link_to_public_company_page(self):
        listing = self.client.get(reverse('jobs:job_list'))
        self.assertContains(
            listing,
            f'href="{reverse("company_detail", args=[self.it_job.company_id])}"',
        )

        detail = self.client.get(
            reverse('jobs:job_detail', args=[self.it_job.pk]),
        )
        self.assertContains(
            detail,
            f'href="{reverse("company_detail", args=[self.it_job.company_id])}"',
        )

    def test_combined_filters_match_all_selected_fields(self):
        response = self.client.get(
            reverse('jobs:job_list'),
            {
                'category': self.it_category.slug,
                'job_type': Job.JobType.INTERNSHIP,
                'experience': Job.Experience.NONE,
                'education': Job.Education.NONE,
                'work_mode': Job.WorkMode.ONSITE,
                'location': 'ha noi',
                'skill': self.python_skill.pk,
            },
        )

        self.assertContains(response, self.it_job.title)
        self.assertNotContains(response, self.marketing_job.title)

    def test_expired_and_inactive_jobs_are_not_listed(self):
        self.it_job.deadline = timezone.localdate() - timedelta(days=1)
        self.it_job.save(update_fields=['deadline'])
        self.marketing_job.is_active = False
        self.marketing_job.save(update_fields=['is_active'])

        response = self.client.get(reverse('jobs:job_list'))

        self.assertNotContains(response, self.it_job.title)
        self.assertNotContains(response, self.marketing_job.title)

    def test_pagination_preserves_filter_values(self):
        for index in range(11):
            Job.objects.create(
                company=self.it_job.company,
                category=self.it_category,
                title=f'Python role {index}',
                description='Development',
                requirements='Python',
                location='Ha Noi',
                deadline=timezone.localdate() + timedelta(days=10),
                job_type=Job.JobType.INTERNSHIP,
            )

        response = self.client.get(
            reverse('jobs:job_list'),
            {'q': 'Python', 'category': self.it_category.slug, 'page': 1},
        )

        self.assertEqual(len(response.context['jobs']), 10)
        self.assertContains(response, 'q=Python')
        self.assertContains(response, f'category={self.it_category.slug}')

    def test_job_list_query_count_does_not_grow_with_result_count(self):
        with CaptureQueriesContext(connection) as initial_queries:
            self.client.get(reverse('jobs:job_list'))

        for index in range(10):
            Job.objects.create(
                company=self.it_job.company,
                category=self.it_category,
                title=f'Query listing job {index}',
                description='Development',
                requirements='Python',
                location='Ha Noi',
                deadline=timezone.localdate() + timedelta(days=10),
            )

        with CaptureQueriesContext(connection) as expanded_queries:
            self.client.get(reverse('jobs:job_list'))

        self.assertEqual(len(initial_queries), len(expanded_queries))

    def test_anonymous_users_can_browse_jobs_but_must_log_in_to_apply(self):
        self.client.logout()
        detail_url = reverse('jobs:job_detail', args=[self.it_job.pk])

        listing = self.client.get(reverse('jobs:job_list'))
        self.assertContains(listing, self.it_job.title)

        detail = self.client.get(detail_url)
        self.assertContains(detail, self.it_job.title)
        self.assertContains(detail, f"{reverse('accounts:login')}?next={detail_url}")
        self.assertNotContains(detail, reverse('jobs:apply', args=[self.it_job.pk]))

        apply_url = reverse('jobs:apply', args=[self.it_job.pk])
        response = self.client.post(apply_url)
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={apply_url}",
            fetch_redirect_response=False,
        )

    def test_employer_can_view_jobs_but_not_apply(self):
        employer = User.objects.get(username='employer_filter')
        self.client.force_login(employer)

        response = self.client.get(reverse('jobs:job_detail', args=[self.it_job.pk]))

        self.assertContains(response, 'Chỉ tài khoản sinh viên mới có thể ứng tuyển.')
        self.assertNotContains(response, reverse('jobs:apply', args=[self.it_job.pk]))

    def test_filter_jobs_by_minimum_salary(self):
        self.it_job.salary_min = 8_000_000
        self.it_job.salary_max = 12_000_000
        self.it_job.save()
        self.marketing_job.salary_min = 3_000_000
        self.marketing_job.salary_max = None
        self.marketing_job.save()

        response = self.client.get(reverse('jobs:job_list'), {'salary': '10'})

        self.assertContains(response, self.it_job.title)
        self.assertNotContains(response, self.marketing_job.title)


class SalaryRangeTests(TestCase):
    def make_job(self, salary_min=None, salary_max=None):
        return Job(salary_min=salary_min, salary_max=salary_max)

    def test_salary_display_formats(self):
        cases = (
            (None, None, 'Thỏa thuận'),
            (5_000_000, None, 'Từ 5 triệu'),
            (None, 7_500_000, 'Tới 7,5 triệu'),
            (10_000_000, 20_000_000, '10 - 20 triệu'),
            (6_000_000, 6_000_000, '6 triệu'),
        )
        for salary_min, salary_max, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(
                    self.make_job(salary_min, salary_max).salary_display,
                    expected,
                )

    def test_job_form_rejects_minimum_above_maximum(self):
        from .forms import JobForm

        form = JobForm(data={
            'title': 'Salary job',
            'category': Category.objects.first().pk,
            'job_type': Job.JobType.INTERNSHIP,
            'experience': Job.Experience.NONE,
            'education': Job.Education.NONE,
            'work_mode': Job.WorkMode.ONSITE,
            'salary_min': 9_000_000,
            'salary_max': 5_000_000,
            'description': 'Description',
            'requirements': 'Requirements',
            'location': 'Ha Noi',
            'deadline': (timezone.localdate() + timedelta(days=5)).isoformat(),
        })

        self.assertFalse(form.is_valid())
        self.assertIn('salary_max', form.errors)


class SkillCatalogTests(TestCase):
    def test_catalog_covers_many_fields_and_is_grouped(self):
        from .models import grouped_skill_choices

        groups = dict(grouped_skill_choices())
        self.assertGreaterEqual(len(groups), 10)
        self.assertIn(
            'Kế toán thuế',
            [name for _, name in groups['Kế toán - Tài chính']],
        )
        self.assertEqual(Skill.objects.get(name='Python').group, Skill.Group.IT)
        self.assertTrue(Category.objects.filter(slug='y-te-duoc').exists())

    def test_new_skills_are_created_once_and_reuse_existing_names(self):
        from .forms import SkillInputMixin

        class SkillForm(SkillInputMixin):
            skills = forms.ModelMultipleChoiceField(
                queryset=Skill.objects.all(),
                required=False,
            )

        form = SkillForm(data={'new_skills': 'Kế toán thuế, kế toán THUẾ, Bartender ,  ;Bartender'})
        self.assertTrue(form.is_valid(), form.errors)
        skills = form.new_skill_objects()

        self.assertEqual(
            [skill.name for skill in skills],
            ['Kế toán thuế', 'Bartender'],
        )
        self.assertEqual(Skill.objects.filter(name__iexact='kế toán thuế').count(), 1)
        self.assertEqual(Skill.objects.get(name='Bartender').group, Skill.Group.OTHER)

    def test_new_skills_limits(self):
        from .forms import SkillInputMixin

        class SkillForm(SkillInputMixin):
            skills = forms.ModelMultipleChoiceField(
                queryset=Skill.objects.all(),
                required=False,
            )

        too_many = ', '.join(f'Skill {index}' for index in range(11))
        self.assertFalse(SkillForm(data={'new_skills': too_many}).is_valid())
        self.assertFalse(SkillForm(data={'new_skills': 'x' * 51}).is_valid())

    def test_employer_can_add_custom_skill_to_job(self):
        employer = User.objects.create_user(
            username='skill_employer',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        Company.objects.create(employer=employer, name='Skill Company')
        self.client.force_login(employer)

        response = self.client.post(reverse('jobs:job_create'), {
            'title': 'Nurse intern',
            'category': Category.objects.get(slug='y-te-duoc').pk,
            'job_type': Job.JobType.INTERNSHIP,
            'experience': Job.Experience.NONE,
            'education': Job.Education.NONE,
            'work_mode': Job.WorkMode.ONSITE,
            'skills': [Skill.objects.get(name='Điều dưỡng').pk],
            'new_skills': 'Sơ cứu',
            'description': 'Description',
            'requirements': 'Requirements',
            'location': 'Ha Noi',
            'deadline': (timezone.localdate() + timedelta(days=5)).isoformat(),
            'is_active': 'on',
        })

        self.assertRedirects(response, reverse('jobs:employer_dashboard'))
        job = Job.objects.get(title='Nurse intern')
        self.assertEqual(
            sorted(job.skills.values_list('name', flat=True)),
            ['Sơ cứu', 'Điều dưỡng'],
        )


def make_image(image_format='PNG', name='logo.png'):
    from PIL import Image

    buffer = BytesIO()
    Image.new('RGB', (40, 40), '#2563eb').save(buffer, format=image_format)
    return SimpleUploadedFile(name, buffer.getvalue())


class CompanyLogoTests(TestCase):
    def setUp(self):
        media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(media_dir.cleanup)
        settings_override = override_settings(MEDIA_ROOT=media_dir.name)
        settings_override.enable()
        self.addCleanup(settings_override.disable)

        self.employer = User.objects.create_user(
            username='logo_owner',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.company = Company.objects.create(employer=self.employer, name='Logo Company')
        self.client.force_login(self.employer)

    def post_logo(self, logo):
        return self.client.post(
            reverse('company_edit'),
            {'name': 'Logo Company', 'logo': logo},
        )

    def test_logo_upload_is_saved_with_random_name_and_shown_publicly(self):
        response = self.post_logo(make_image())

        self.assertRedirects(response, reverse('company_edit'))
        self.company.refresh_from_db()
        self.assertRegex(self.company.logo.name, r'^logos/[0-9a-f]{32}\.png$')

        page = self.client.get(reverse('company_detail', args=[self.company.pk]))
        self.assertContains(page, self.company.logo.url)

    def test_replacing_logo_deletes_previous_file(self):
        self.post_logo(make_image())
        self.company.refresh_from_db()
        old_name = self.company.logo.name

        self.post_logo(make_image('JPEG', 'new.jpg'))
        self.company.refresh_from_db()

        self.assertNotEqual(self.company.logo.name, old_name)
        self.assertFalse(self.company.logo.storage.exists(old_name))

    def test_logo_rejects_non_images_and_unsupported_formats(self):
        for upload in (
            SimpleUploadedFile('fake.png', b'not an image'),
            make_image('GIF', 'animated.gif'),
        ):
            with self.subTest(name=upload.name):
                response = self.post_logo(upload)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context['form'].errors.get('logo'))

        self.company.refresh_from_db()
        self.assertFalse(self.company.logo)


class HomePageTests(TestCase):
    def setUp(self):
        employer = User.objects.create_user(
            username='home_employer',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.employer = employer
        company = Company.objects.create(employer=employer, name='Home Company')
        category = Category.objects.get(slug='cong-nghe-thong-tin')
        self.open_job = Job.objects.create(
            company=company,
            category=category,
            title='Open home job',
            description='Description',
            requirements='Requirements',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=5),
        )
        Job.objects.create(
            company=company,
            category=category,
            title='Hidden home job',
            description='Description',
            requirements='Requirements',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=5),
            is_active=False,
        )

    def test_anonymous_home_shows_open_jobs_categories_and_stats(self):
        response = self.client.get(reverse('accounts:home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.open_job.title)
        self.assertNotContains(response, 'Hidden home job')
        self.assertContains(response, 'Home Company')
        self.assertEqual(response.context['open_count'], 1)
        self.assertEqual(response.context['new_today_count'], 1)
        self.assertEqual(response.context['hiring_company_count'], 1)
        it_category = next(
            category for category in response.context['top_categories']
            if category.slug == 'cong-nghe-thong-tin'
        )
        self.assertEqual(it_category.open_job_count, 1)

    def test_student_sees_home_and_employer_is_sent_to_dashboard(self):
        student = User.objects.create_user(
            username='home_student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        self.client.force_login(student)
        self.assertContains(self.client.get(reverse('accounts:home')), self.open_job.title)

        self.client.force_login(self.employer)
        self.assertRedirects(
            self.client.get(reverse('accounts:home')),
            reverse('jobs:employer_dashboard'),
        )

class SeedDemoDataTests(TestCase):
    @override_settings(DEBUG=True)
    def test_seed_command_is_idempotent_and_prints_demo_credentials(self):
        output = StringIO()
        options = {
            'employers': 2,
            'students': 2,
            'jobs': 3,
            'applications': 5,
            'stdout': output,
        }

        call_command('seed_demo_data', **options)
        first_counts = (
            User.objects.filter(username__startswith='demo_employer_').count(),
            User.objects.filter(username__startswith='demo_student_').count(),
            Job.objects.filter(title__startswith='[Demo ').count(),
            Application.objects.filter(
                student__username__startswith='demo_student_',
            ).count(),
        )
        call_command('seed_demo_data', **options)
        second_counts = (
            User.objects.filter(username__startswith='demo_employer_').count(),
            User.objects.filter(username__startswith='demo_student_').count(),
            Job.objects.filter(title__startswith='[Demo ').count(),
            Application.objects.filter(
                student__username__startswith='demo_student_',
            ).count(),
        )

        self.assertEqual(first_counts, (2, 2, 3, 5))
        self.assertEqual(second_counts, first_counts)
        self.assertIn('demo_employer_001', output.getvalue())
        self.assertIn('demo_student_001', output.getvalue())
        self.assertIn('DemoPass123!', output.getvalue())
        self.assertTrue(Job.objects.filter(deadline__lt=timezone.localdate()).exists())
        self.assertTrue(Job.objects.filter(is_active=False).exists())
        self.assertEqual(
            set(Application.objects.values_list('status', flat=True)),
            set(Application.Status.values),
        )

    @override_settings(DEBUG=False)
    def test_seed_command_refuses_to_run_when_debug_is_false(self):
        with self.assertRaises(CommandError):
            call_command(
                'seed_demo_data',
                employers=0,
                students=0,
                jobs=0,
                applications=0,
            )


class CompanyProfileAndVisibilityTests(TestCase):
    def setUp(self):
        self.employer = User.objects.create_user(
            username='company_owner',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.company = Company.objects.create(
            employer=self.employer,
            name='Company Profile',
        )
        self.other_employer = User.objects.create_user(
            username='other_company_owner',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.other_company = Company.objects.create(
            employer=self.other_employer,
            name='Other Company',
        )
        self.client.force_login(self.employer)

    def make_job(self, company=None, *, days=10, is_active=True, title='Job'):
        return Job.objects.create(
            company=company or self.company,
            title=title,
            description='Description',
            requirements='Requirements',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=days),
            is_active=is_active,
        )

    def test_employer_can_edit_own_company_profile(self):
        response = self.client.post(
            reverse('company_edit'),
            {
                'name': 'Updated Company',
                'description': 'Company description',
                'website': 'https://example.com',
                'location': 'Ha Noi',
                'address': '123 Example Street',
                'company_size': Company.Size.FROM_50_TO_200,
                'industries': [Category.objects.get(slug='san-xuat-ky-thuat').pk],
            },
        )

        self.assertRedirects(response, reverse('company_edit'))
        self.company.refresh_from_db()
        self.assertEqual(self.company.name, 'Updated Company')
        self.assertQuerySetEqual(
            self.company.industries.all(),
            [Category.objects.get(slug='san-xuat-ky-thuat')],
        )
        self.assertEqual(self.company.address, '123 Example Street')
        self.assertEqual(
            self.company.company_size,
            Company.Size.FROM_50_TO_200,
        )

    def test_employer_cannot_edit_another_company_profile(self):
        self.client.force_login(self.other_employer)
        response = self.client.post(
            reverse('company_edit'),
            {'name': 'Unauthorized change'},
        )

        self.assertRedirects(response, reverse('company_edit'))
        self.company.refresh_from_db()
        self.assertEqual(self.company.name, 'Company Profile')
        self.other_company.refresh_from_db()
        self.assertEqual(self.other_company.name, 'Unauthorized change')

    def test_student_cannot_access_company_edit(self):
        student = User.objects.create_user(
            username='company_edit_student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        self.client.force_login(student)

        response = self.client.get(reverse('company_edit'))

        self.assertEqual(response.status_code, 403)

    def test_public_company_page_lists_only_active_unexpired_jobs(self):
        visible_job = self.make_job(title='Visible position')
        self.make_job(title='Hidden position', is_active=False)
        self.make_job(title='Expired position', days=-1)
        self.client.logout()

        response = self.client.get(
            reverse('company_detail', args=[self.company.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, visible_job.title)
        self.assertNotContains(response, 'Hidden position')
        self.assertNotContains(response, 'Expired position')

    def test_public_company_jobs_are_paginated_by_ten(self):
        for index in range(11):
            self.make_job(title=f'Public position {index}')
        self.client.logout()

        response = self.client.get(
            reverse('company_detail', args=[self.company.pk]),
        )

        self.assertEqual(len(response.context['jobs']), 10)
        self.assertContains(response, '?page=2')

    def test_employer_can_hide_and_restore_own_job(self):
        job = self.make_job()
        url = reverse('jobs:toggle_job_visibility', args=[job.pk])

        response = self.client.get(url)
        self.assertEqual(response.status_code, 405)
        self.assertTrue(job.is_active)

        response = self.client.post(url)
        self.assertRedirects(response, reverse('jobs:employer_dashboard'))
        job.refresh_from_db()
        self.assertFalse(job.is_active)

        response = self.client.post(url)
        self.assertRedirects(response, reverse('jobs:employer_dashboard'))
        job.refresh_from_db()
        self.assertTrue(job.is_active)

    def test_visibility_endpoint_requires_csrf_for_post(self):
        job = self.make_job()
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.employer)
        dashboard_url = reverse('jobs:employer_dashboard')
        csrf_client.get(dashboard_url)
        csrf_token = csrf_client.cookies['csrftoken'].value

        response = csrf_client.post(
            reverse('jobs:toggle_job_visibility', args=[job.pk]),
        )
        self.assertEqual(response.status_code, 403)

        response = csrf_client.post(
            reverse('jobs:toggle_job_visibility', args=[job.pk]),
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(response.status_code, 302)
        job.refresh_from_db()
        self.assertFalse(job.is_active)

    def test_dashboard_displays_active_hidden_and_expired_states(self):
        self.make_job(title='Displayed job')
        self.make_job(title='Hidden job', is_active=False)
        self.make_job(title='Expired job', days=-1)

        response = self.client.get(reverse('jobs:employer_dashboard'))

        self.assertContains(response, 'Đang hiển thị')
        self.assertContains(response, 'Đã ẩn')
        self.assertContains(response, 'Hết hạn')

    def test_employer_cannot_toggle_another_company_job(self):
        job = self.make_job(company=self.other_company, title='Other job')

        response = self.client.post(
            reverse('jobs:toggle_job_visibility', args=[job.pk]),
        )

        self.assertEqual(response.status_code, 404)
        job.refresh_from_db()
        self.assertTrue(job.is_active)

    def test_expired_job_cannot_be_restored(self):
        job = self.make_job(days=-1, is_active=False, title='Expired hidden')

        response = self.client.post(
            reverse('jobs:toggle_job_visibility', args=[job.pk]),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.url,
            reverse('jobs:employer_dashboard'),
        )
        self.assertContains(
            self.client.get(reverse('jobs:employer_dashboard')),
            'Không thể hiện lại tin đã hết hạn',
        )
        job.refresh_from_db()
        self.assertFalse(job.is_active)

    def test_hidden_job_rejects_new_application_but_keeps_existing_application(self):
        job = self.make_job(is_active=False, title='Hidden with application')
        student = User.objects.create_user(
            username='hidden_job_student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        application = Application.objects.create(student=student, job=job)
        self.client.force_login(student)

        response = self.client.post(reverse('jobs:apply', args=[job.pk]))
        self.assertEqual(response.status_code, 404)
        student_applications = self.client.get(
            reverse('applications:my_applications'),
        )
        self.assertEqual(student_applications.status_code, 200)
        self.assertContains(student_applications, job.title)

        self.client.force_login(self.employer)
        detail_url = reverse(
            'jobs:employer_application_detail',
            args=[application.pk],
        )
        response = self.client.get(detail_url)
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            detail_url,
            {
                'status': Application.Status.REVIEWING,
                'internal_note': '',
            },
        )
        self.assertRedirects(response, detail_url)
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.REVIEWING)


class CloseExpiredJobsCommandTests(TestCase):
    def setUp(self):
        employer = User.objects.create_user(
            username='close_expired_employer',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.company = Company.objects.create(
            employer=employer,
            name='Close Expired Company',
        )

    def make_job(self, title, *, days, is_active=True):
        return Job.objects.create(
            company=self.company,
            title=title,
            description='Description',
            requirements='Requirements',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=days),
            is_active=is_active,
        )

    def test_close_expired_jobs_is_idempotent_and_reports_count(self):
        expired_active = self.make_job('Expired active', days=-1)
        expired_inactive = self.make_job(
            'Expired inactive',
            days=-2,
            is_active=False,
        )
        current_job = self.make_job('Current job', days=1)

        first_output = StringIO()
        call_command('close_expired_jobs', stdout=first_output)
        second_output = StringIO()
        call_command('close_expired_jobs', stdout=second_output)

        expired_active.refresh_from_db()
        expired_inactive.refresh_from_db()
        current_job.refresh_from_db()
        self.assertFalse(expired_active.is_active)
        self.assertFalse(expired_inactive.is_active)
        self.assertTrue(current_job.is_active)
        self.assertIn('1', first_output.getvalue())
        self.assertIn('0', second_output.getvalue())


class SearchSuggestionTests(TestCase):
    def setUp(self):
        employer = User.objects.create_user(
            username='employer',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.company = Company.objects.create(employer=employer, name='Công ty Gợi Ý')
        self.category = Category.objects.get(slug='marketing')
        self.skill = Skill.objects.create(name='Viết content')
        job = Job.objects.create(
            company=self.company,
            category=self.category,
            title='Thực tập Marketing',
            description='Mô tả',
            requirements='Yêu cầu',
            location='Hà Nội',
            deadline=timezone.localdate() + timedelta(days=10),
        )
        job.skills.add(self.skill)
        Job.objects.create(
            company=self.company,
            title='Tin đã hết hạn',
            description='Mô tả',
            requirements='Yêu cầu',
            location='Hà Nội',
            deadline=timezone.localdate() - timedelta(days=1),
        )

    def test_suggestions_list_titles_categories_skills_and_companies_of_open_jobs(self):
        response = self.client.get(reverse('jobs:search_suggestions'))

        self.assertEqual(response.status_code, 200)
        rows = response.json()
        self.assertIn(['Thực tập Marketing', 'Vị trí'], rows)
        self.assertIn(['Viết content', 'Kỹ năng'], rows)
        self.assertIn(['Công ty Gợi Ý', 'Công ty'], rows)
        self.assertNotIn(['Tin đã hết hạn', 'Vị trí'], rows)
        self.assertIn([self.category.name, 'Ngành nghề'], rows)

    def test_keyword_search_matches_skill_names(self):
        response = self.client.get(reverse('jobs:job_list'), {'q': 'Viết content'})

        self.assertContains(response, 'Thực tập Marketing')

    def test_location_typed_without_accents_or_abbreviated_still_matches(self):
        for typed in ('ha noi', 'HN', 'Hà Nội'):
            with self.subTest(typed=typed):
                response = self.client.get(reverse('jobs:job_list'), {'location': typed})
                self.assertContains(response, 'Thực tập Marketing')
                self.assertEqual(response.context['selected_location'], 'Hà Nội')

    def test_search_inputs_use_suggestion_combobox(self):
        response = self.client.get(reverse('jobs:job_list'))

        self.assertContains(response, f'data-suggest="{reverse("jobs:search_suggestions")}"')
        self.assertContains(response, 'portal/data/provinces.json')


class SavedJobTests(TestCase):
    def setUp(self):
        employer = User.objects.create_user(
            username='employer',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        company = Company.objects.create(employer=employer, name='Cong ty A')
        self.job = Job.objects.create(
            company=company,
            title='Thuc tap Marketing',
            description='Mo ta',
            requirements='Yeu cau',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=10),
        )
        self.closed_job = Job.objects.create(
            company=company,
            title='Tin da dong',
            description='Mo ta',
            requirements='Yeu cau',
            location='Ha Noi',
            deadline=timezone.localdate() - timedelta(days=1),
        )
        self.student = User.objects.create_user(
            username='student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        self.employer = employer

    def toggle(self, job, **extra):
        return self.client.post(
            reverse('jobs:toggle_saved_job', args=[job.pk]),
            {'next': reverse('jobs:job_list')},
            **extra,
        )

    def test_student_can_save_and_unsave_job(self):
        self.client.force_login(self.student)

        response = self.toggle(self.job)
        self.assertRedirects(response, reverse('jobs:job_list'))
        self.assertTrue(SavedJob.objects.filter(student=self.student, job=self.job).exists())

        self.toggle(self.job)
        self.assertFalse(SavedJob.objects.filter(student=self.student).exists())

    def test_ajax_toggle_returns_state_and_count(self):
        self.client.force_login(self.student)

        response = self.toggle(self.job, HTTP_X_REQUESTED_WITH='XMLHttpRequest')

        self.assertEqual(response.json(), {'saved': True, 'count': 1})

    def test_cannot_save_closed_job_but_can_unsave_it(self):
        self.client.force_login(self.student)
        self.assertEqual(self.toggle(self.closed_job).status_code, 404)

        SavedJob.objects.create(student=self.student, job=self.closed_job)
        self.toggle(self.closed_job)
        self.assertFalse(SavedJob.objects.filter(student=self.student).exists())

    def test_toggle_requires_post_and_student_role(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse('jobs:toggle_saved_job', args=[self.job.pk]))
        self.assertEqual(response.status_code, 405)

        self.client.force_login(self.employer)
        self.assertEqual(self.toggle(self.job).status_code, 403)
        self.assertFalse(SavedJob.objects.exists())

    def test_unsafe_next_url_is_ignored(self):
        self.client.force_login(self.student)
        response = self.client.post(
            reverse('jobs:toggle_saved_job', args=[self.job.pk]),
            {'next': 'https://evil.example.com/'},
        )

        self.assertRedirects(response, reverse('jobs:saved_jobs'))

    def test_saved_jobs_page_lists_saved_jobs_with_status(self):
        SavedJob.objects.create(student=self.student, job=self.job)
        SavedJob.objects.create(student=self.student, job=self.closed_job)
        self.client.force_login(self.student)

        response = self.client.get(reverse('jobs:saved_jobs'))

        self.assertContains(response, 'Thuc tap Marketing')
        self.assertContains(response, 'Tin da dong')
        self.assertContains(response, 'Đã hết hạn')
        self.assertNotContains(response, f'href="{reverse("jobs:job_detail", args=[self.closed_job.pk])}"')

    def test_saved_jobs_page_is_only_for_students(self):
        self.client.force_login(self.employer)
        self.assertEqual(self.client.get(reverse('jobs:saved_jobs')).status_code, 403)

    def test_job_list_marks_saved_jobs_and_shows_count(self):
        SavedJob.objects.create(student=self.student, job=self.job)
        self.client.force_login(self.student)

        response = self.client.get(reverse('jobs:job_list'))

        self.assertContains(response, 'portal-save-btn is-saved')
        self.assertContains(response, 'data-saved-count>1<')

    def test_guest_sees_login_link_and_employer_sees_no_save_button(self):
        response = self.client.get(reverse('jobs:job_detail', args=[self.job.pk]))
        self.assertContains(
            response,
            f"{reverse('accounts:login')}?next={reverse('jobs:job_detail', args=[self.job.pk])}",
        )

        self.client.force_login(self.employer)
        response = self.client.get(reverse('jobs:job_detail', args=[self.job.pk]))
        self.assertNotContains(response, 'portal-save-btn')


class JobMatchingTests(TestCase):
    def setUp(self):
        from accounts.models import StudentProfile

        employer = User.objects.create_user(
            username='employer',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.company = Company.objects.create(employer=employer, name='Cong ty A')
        self.marketing = Category.objects.get(slug='marketing')
        self.it = Category.objects.get(slug='cong-nghe-thong-tin')
        self.excel = Skill.objects.get_or_create(name='Excel')[0]
        self.communication = Skill.objects.get_or_create(name='Giao tiếp')[0]
        self.english = Skill.objects.get_or_create(name='Tiếng Anh')[0]
        self.sql = Skill.objects.get_or_create(name='SQL')[0]

        self.student = User.objects.create_user(
            username='student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        self.profile = StudentProfile.objects.create(
            user=self.student,
            full_name='Sinh vien',
            school='Dai hoc A',
            field_of_study='Quản trị kinh doanh',
            preferred_location='Hà Nội',
            preferred_job_type=Job.JobType.INTERNSHIP,
            preferred_work_mode=Job.WorkMode.ONSITE,
            expected_salary=5_000_000,
        )
        self.profile.skills.add(self.excel, self.communication, self.english)
        self.profile.interested_categories.add(self.marketing)

    def make_job(self, title='Thuc tap Marketing', skills=(), **fields):
        values = {
            'company': self.company,
            'category': self.marketing,
            'title': title,
            'description': 'Mo ta',
            'requirements': 'Yeu cau',
            'location': 'Hà Nội',
            'job_type': Job.JobType.INTERNSHIP,
            'experience': Job.Experience.NONE,
            'education': Job.Education.NONE,
            'work_mode': Job.WorkMode.HYBRID,
            'salary_min': 3_000_000,
            'salary_max': 4_000_000,
            'deadline': timezone.localdate() + timedelta(days=10),
        }
        values.update(fields)
        job = Job.objects.create(**values)
        job.skills.add(*skills)
        return job

    def score(self, job):
        from .matching import StudentMatcher

        return StudentMatcher(self.profile).score(job)

    def test_worked_example(self):
        job = self.make_job(skills=[self.excel, self.communication, self.english, self.sql])

        result = self.score(job)

        # Đủ 3 kỹ năng (25) + lĩnh vực 20 + ngành 10 + địa điểm 15 + hình thức 10
        # + lương 4tr so với 5tr mong muốn (7.5) + chế độ kết hợp (2.5) = 90
        self.assertEqual(result.percent, 90)
        self.assertEqual(result.level, 'high')
        self.assertEqual(result.label, 'Rất phù hợp')

    def test_three_matching_skills_is_full_skill_score_even_if_job_lists_many(self):
        many = [Skill.objects.get_or_create(name=f'Ky nang {i}')[0] for i in range(5)]
        job = self.make_job(skills=[self.excel, self.communication, self.english, *many])

        self.assertIs(self.score(job).reasons[0].ok, True)

    def test_one_of_three_skills_gives_partial_score(self):
        job = self.make_job(
            skills=[self.excel, self.sql, Skill.objects.get_or_create(name='Python')[0]],
            category=None,
            work_mode=Job.WorkMode.ONSITE,
            salary_max=6_000_000,
        )

        result = self.score(job)

        # Kỹ năng 25*1/3 + địa điểm 15 + hình thức 10 + lương 15 + chế độ 5, trên tổng 70
        self.assertEqual(result.percent, round(100 * (25 / 3 + 45) / 70))
        self.assertIsNone(result.reasons[0].ok)

    def test_skills_mentioned_in_description_count_when_job_has_no_tags(self):
        job = self.make_job(requirements='Thành thạo excel và giao tiep tot')

        reason = self.score(job).reasons[0]

        self.assertIs(reason.ok, True)
        self.assertIn('Excel (nhắc trong mô tả)', reason.text)

    def test_missing_preferences_count_half_instead_of_full(self):
        self.profile.preferred_location = ''
        self.profile.preferred_job_type = ''
        self.profile.preferred_work_mode = ''
        self.profile.expected_salary = None
        self.profile.save()
        job = self.make_job(skills=[self.excel], location='Đà Nẵng')

        result = self.score(job)

        # Kỹ năng 25 + lĩnh vực 20 + ngành 10 đạt đủ; nơi làm việc 15, loại việc 10, lương 15,
        # chế độ 5 chưa điền nên chỉ tính một nửa: hồ sơ sơ sài không còn được 100%.
        self.assertEqual(result.percent, round(55 + 45 / 2))
        self.assertEqual(
            [reason.text for reason in result.missing_reasons],
            ['nơi làm việc mong muốn', 'loại công việc mong muốn', 'mức lương mong muốn',
             'hình thức làm việc mong muốn'],
        )
        self.assertEqual(len(result.known_reasons), 3)

    def test_location_typed_differently_and_remote_jobs_match(self):
        def location_reason(job):
            return next(r for r in self.score(job).reasons if 'Làm việc' in r.text or 'nơi làm việc' in r.text)

        self.assertIs(location_reason(self.make_job(location='Ha Noi')).ok, True)
        remote = self.make_job(location='TP. Hồ Chí Minh', work_mode=Job.WorkMode.REMOTE)
        self.assertIn('từ xa', location_reason(remote).text)
        self.assertIs(location_reason(self.make_job(location='Đà Nẵng')).ok, False)

    def test_salary_and_mismatched_category_reasons(self):
        job = self.make_job(category=self.it, salary_min=None, salary_max=None)

        texts = [reason.text for reason in self.score(job).reasons]

        self.assertIn('Lĩnh vực Công nghệ thông tin chưa nằm trong lựa chọn của bạn', texts)
        self.assertIn('Lương thỏa thuận, chưa rõ có đạt mong muốn không', texts)

    def test_job_list_shows_match_badge_and_sorts_by_match(self):
        weak = self.make_job(title='Viec it phu hop', category=self.it, location='Đà Nẵng')
        strong = self.make_job(title='Viec rat phu hop', skills=[self.excel])
        weak.created_at = timezone.now() + timedelta(minutes=1)
        weak.save()
        self.client.force_login(self.student)

        newest = self.client.get(reverse('jobs:job_list'))
        self.assertContains(newest, 'Phù hợp nhất')
        self.assertEqual(list(newest.context['jobs']), [weak, strong])

        ordered = self.client.get(reverse('jobs:job_list'), {'sort': 'match'})
        jobs = list(ordered.context['jobs'])
        self.assertEqual(jobs, [strong, weak])
        self.assertGreater(jobs[0].match.percent, jobs[1].match.percent)
        self.assertContains(ordered, f'Phù hợp {jobs[0].match.percent}%')

    def test_guests_get_no_match_sorting(self):
        self.make_job()
        response = self.client.get(reverse('jobs:job_list'), {'sort': 'match'})

        self.assertEqual(response.context['selected_sort'], 'newest')
        self.assertNotContains(response, 'Phù hợp nhất')

    def test_home_lists_matched_jobs_excluding_applied_ones(self):
        applied = self.make_job(title='Da ung tuyen', skills=[self.excel])
        Application.objects.create(job=applied, student=self.student)
        self.make_job(title='Goi y cho ban', skills=[self.excel])
        self.client.force_login(self.student)

        response = self.client.get(reverse('accounts:home'))

        titles = [job.title for job in response.context['matched_jobs']]
        self.assertEqual(titles, ['Goi y cho ban'])
        self.assertContains(response, 'Việc làm phù hợp với bạn')

    def test_job_detail_explains_match_or_prompts_for_profile(self):
        job = self.make_job(skills=[self.excel])
        self.client.force_login(self.student)

        response = self.client.get(reverse('jobs:job_detail', args=[job.pk]))
        self.assertContains(response, 'Mức độ phù hợp với bạn')
        self.assertContains(response, 'Đúng lĩnh vực bạn quan tâm: Marketing')

        self.profile.skills.clear()
        self.profile.interested_categories.clear()
        response = self.client.get(reverse('jobs:job_detail', args=[job.pk]))
        self.assertContains(response, 'Thêm kỹ năng hoặc lĩnh vực muốn làm việc')


class HomeQuickFilterTests(TestCase):
    def test_home_page_has_quick_filters_that_submit_to_job_list(self):
        response = self.client.get(reverse('accounts:home'))

        self.assertContains(response, f'action="{reverse("jobs:job_list")}" id="home-search"')
        for name in ('category', 'job_type', 'work_mode', 'skill', 'salary'):
            with self.subTest(name=name):
                self.assertContains(response, f'name="{name}" form="home-search"')
        self.assertContains(response, 'value="marketing"')
        self.assertContains(response, 'Từ 5 triệu')


class SkillSuggestionByCategoryTests(TestCase):
    def test_every_category_has_suggested_skill_groups(self):
        from .models import CATEGORY_SKILL_GROUPS

        missing = set(Category.objects.values_list('slug', flat=True)) - set(CATEGORY_SKILL_GROUPS)
        self.assertEqual(missing, set())

    def test_skill_inputs_carry_category_hints(self):
        import json

        from accounts.forms import StudentProfileForm, StudentSkillsForm
        from accounts.models import StudentProfile

        from .forms import JobForm

        it = Category.objects.get(slug='cong-nghe-thong-tin')
        student = User.objects.create_user(
            username='student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        profile = StudentProfile.objects.create(
            user=student,
            full_name='Sinh vien',
            school='Dai hoc A',
            field_of_study='CNTT',
        )
        profile.interested_categories.add(it)

        attrs = StudentProfileForm(instance=profile).fields['skills'].widget.attrs
        self.assertEqual(attrs['data-category-field'], 'interested_categories')
        self.assertEqual(json.loads(attrs['data-category-groups'])[str(it.pk)], ['Công nghệ thông tin'])
        self.assertIn('Kỹ năng mềm', json.loads(attrs['data-common-groups']))

        onboarding = StudentSkillsForm(instance=profile).fields['skills'].widget.attrs
        self.assertEqual(json.loads(onboarding['data-category-selected']), [str(it.pk)])

        self.assertEqual(JobForm().fields['skills'].widget.attrs['data-category-field'], 'category')


VIETJOBS_HEADER = [
    'job_title', 'location', 'country', 'qualifications', 'technical_skills', 'soft_skills',
    'languages_required', 'experience_required', 'salary', 'contract_type', 'working_hours', 'benefits',
    'description', 'requirements_text', 'category', 'salary_min', 'salary_max', 'salary_avg',
]


def vietjobs_row(**overrides):
    row = {
        'job_title': 'Thực Tập Sinh Marketing',
        'location': 'cầu giấy, hồ chí minh',
        'country': 'Việt Nam',
        'qualifications': "['Cao đẳng trở lên', 'Đại học']",
        'technical_skills': "['Thành thạo Canva', 'Biết dùng CapCut']",
        'soft_skills': "['Giao tiếp tốt', 'Làm việc nhóm']",
        'languages_required': 'tiếng anh',
        'experience_required': 'Không yêu cầu',
        'salary': '3.0 - 5.0 triệu',
        'contract_type': 'Thực tập',
        'working_hours': 'Thứ 2 - Thứ 6 (từ 08:00 đến 17:00)',
        'benefits': "['Phụ cấp ăn trưa', 'Được đào tạo']",
        'description': 'Lên ý tưởng nội dung cho fanpage. Viết bài quảng cáo sản phẩm. Hỗ trợ chạy quảng cáo.',
        'requirements_text': 'Sinh viên năm cuối.',
        'category': 'marketing_truyền_thông_quảng_cáo_nội_dung',
        'salary_min': '3',
        'salary_max': '5',
        'salary_avg': '4 triệu',
    }
    row.update(overrides)
    return row


class LocationResolutionTests(TestCase):
    def test_districts_old_provinces_and_aliases_resolve_to_new_provinces(self):
        from .locations import resolve_location, split_provinces

        self.assertEqual(resolve_location('Bình Dương'), 'TP. Hồ Chí Minh')
        self.assertEqual(resolve_location('cau giay'), 'Hà Nội')
        self.assertEqual(resolve_location('tp vinh'), 'Nghệ An')
        self.assertEqual(resolve_location('Thừa Thiên Huế'), 'Huế')
        self.assertEqual(resolve_location('Nơi lạ'), 'Nơi lạ')
        self.assertEqual(
            split_provinces('hà đông, hồ chí minh, hà nội, quận 7, Lào'),
            (['Hà Nội', 'TP. Hồ Chí Minh'], ['Lào']),
        )

    def test_job_with_several_provinces_matches_each_of_them_in_filter(self):
        employer = User.objects.create_user('employer', password='x', role=User.Role.EMPLOYER)
        company = Company.objects.create(employer=employer, name='Cong ty')
        Job.objects.create(
            company=company, title='Nhan vien kinh doanh', description='Mo ta', requirements='Yeu cau',
            location='Hà Nội, TP. Hồ Chí Minh', deadline=timezone.localdate() + timedelta(days=5),
        )

        for typed in ('Hà Nội', 'hcm', 'Bình Dương'):
            with self.subTest(typed=typed):
                response = self.client.get(reverse('jobs:job_list'), {'location': typed})
                self.assertContains(response, 'Nhan vien kinh doanh')


class RuleClassifierTests(TestCase):
    def setUp(self):
        from .classification import RuleClassifier

        self.classifier = RuleClassifier()

    def classify(self, **fields):
        from .classification import JobRecord

        return self.classifier.classify(JobRecord(**{'title': 'Nhân viên', **fields}))

    def test_experience_education_and_job_type(self):
        self.assertEqual(self.classifier.experience('Không yêu cầu'), Job.Experience.NONE)
        self.assertEqual(self.classifier.experience('6 tháng'), Job.Experience.UNDER_1)
        self.assertEqual(self.classifier.experience('18 tháng'), Job.Experience.ONE)
        self.assertEqual(self.classifier.experience('4 năm'), Job.Experience.THREE_FOUR)
        self.assertEqual(
            self.classifier.education(['Cao đẳng trở lên', 'Đại học']), Job.Education.COLLEGE,
        )
        self.assertEqual(self.classifier.education(['Sức khỏe tốt']), Job.Education.NONE)
        self.assertEqual(self.classify(contract_type='Thời vụ').job_type, Job.JobType.COLLABORATOR)
        self.assertEqual(
            self.classify(title='Intern Kế Toán', contract_type='Toàn thời gian').job_type,
            Job.JobType.INTERNSHIP,
        )
        self.assertEqual(self.classify(contract_type='Toàn thời gian').job_type, Job.JobType.FULL_TIME)

    def test_categories_are_split_by_title_when_dataset_merges_them(self):
        merged = 'tài_chính_kế_toán_ngân_hàng_bảo_hiểm'
        self.assertEqual(self.classify(title='Kế Toán Tổng Hợp', source_category=merged).category_slug, 'ke-toan')
        self.assertEqual(
            self.classify(title='Chuyên viên tín dụng', source_category=merged).category_slug,
            'tai-chinh-ngan-hang',
        )
        self.assertIsNone(self.classify(source_category='nhóm_nghề_khác').category_slug)

    def test_skills_are_matched_by_whole_words_without_accent_collisions(self):
        result = self.classify(skill_texts=['Thành thạo Excel, Word', 'Giao tiếp tốt', 'Kỹ năng bán vé'])

        self.assertEqual(result.skills, ['Giao tiếp', 'Excel', 'Word'])
        self.assertNotIn('Đọc bản vẽ kỹ thuật', result.skills)


@override_settings(DEBUG=True)
class ImportVietJobsCommandTests(TestCase):
    def write_csv(self, rows):
        import csv

        directory = tempfile.mkdtemp()
        path = f'{directory}/VietJobs.csv'
        with open(path, 'w', encoding='utf-8', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=VIETJOBS_HEADER)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def run_import(self, path, *args):
        output = StringIO()
        call_command(
            'import_vietjobs', path, '--deadline-from', '2026-11-05', '--deadline-to', '2026-12-31',
            *args, stdout=output,
        )
        return output.getvalue()

    def test_default_deadline_range_stays_open_when_importing_later(self):
        from datetime import date

        from jobs.vietjobs import default_deadline_range

        self.assertEqual(default_deadline_range(date(2026, 11, 1)), (date(2026, 11, 5), date(2026, 12, 31)))
        start, end = default_deadline_range(date(2027, 3, 10))
        self.assertEqual(start, date(2027, 3, 11))
        self.assertEqual(end - start, timedelta(weeks=8))

    def test_imports_only_student_suitable_jobs_with_normalized_fields(self):
        path = self.write_csv([
            vietjobs_row(),
            vietjobs_row(job_title='Trưởng Phòng Kinh Doanh', contract_type='Toàn thời gian',
                         experience_required='5 năm'),
            vietjobs_row(job_title='Nhân Viên Bán Hàng', contract_type='Toàn thời gian',
                         experience_required='6 tháng', salary_min='0', salary_max='0',
                         category='kinh_doanh_bán_hàng_chăm_sóc_khách_hàng'),
            vietjobs_row(job_title='Software Engineer', country='Mỹ'),
        ])

        output = self.run_import(path)

        self.assertIn('Tin phù hợp sinh viên đã nhập: 2', output)
        job = Job.objects.get(title='Thực Tập Sinh Marketing')
        self.assertEqual(job.source, 'vietjobs')
        self.assertEqual(job.source_id, '1')
        self.assertEqual(job.category.slug, 'marketing')
        self.assertEqual(job.job_type, Job.JobType.INTERNSHIP)
        self.assertEqual(job.experience, Job.Experience.NONE)
        self.assertEqual(job.education, Job.Education.COLLEGE)
        self.assertEqual(job.location, 'Hà Nội, TP. Hồ Chí Minh')
        self.assertEqual((job.salary_min, job.salary_max), (3_000_000, 5_000_000))
        self.assertEqual(job.benefits, '- Phụ cấp ăn trưa\n- Được đào tạo')
        self.assertEqual(job.description.count('\n- '), 2)
        self.assertEqual(
            set(job.skills.values_list('name', flat=True)),
            {'Canva', 'Dựng video', 'Giao tiếp', 'Làm việc nhóm', 'Tiếng Anh'},
        )
        self.assertTrue(timezone.datetime(2026, 11, 5).date() <= job.deadline <= timezone.datetime(2026, 12, 31).date())
        self.assertEqual(job.raw_data['experience_required'], 'Không yêu cầu')

        sales = Job.objects.get(title='Nhân Viên Bán Hàng')
        self.assertEqual(sales.experience, Job.Experience.UNDER_1)
        self.assertEqual(sales.salary_display, 'Thỏa thuận')

        company = job.company
        self.assertTrue(company.employer.username.startswith('vj_company_'))
        self.assertFalse(company.employer.has_usable_password())
        self.assertIn('mô phỏng', company.description)
        self.assertEqual(list(company.industries.values_list('slug', flat=True)), ['marketing'])

    def test_rerun_requires_replace_and_replace_reimports(self):
        path = self.write_csv([vietjobs_row()])
        self.run_import(path)

        with self.assertRaisesMessage(CommandError, '--replace'):
            self.run_import(path)

        self.run_import(path, '--replace')
        self.assertEqual(Job.objects.filter(source='vietjobs').count(), 1)
        self.assertEqual(Company.objects.filter(employer__username__startswith='vj_company_').count(), 1)

    def test_clear_demo_data_keeps_real_accounts(self):
        call_command('seed_demo_data', employers=1, students=1, jobs=2, applications=1, stdout=StringIO())
        self.run_import(self.write_csv([vietjobs_row()]))
        real_employer = User.objects.create_user('real_employer', password='x', role=User.Role.EMPLOYER)
        real_company = Company.objects.create(employer=real_employer, name='That')
        Job.objects.create(
            company=real_company, title='Tin that', description='x', requirements='x',
            location='Hà Nội', deadline=timezone.localdate() + timedelta(days=3),
        )
        admin = User.objects.create_superuser('boss', password='x')

        call_command('clear_demo_data', '--yes', stdout=StringIO())

        self.assertFalse(User.objects.filter(username__startswith='demo_').exists())
        self.assertTrue(Job.objects.filter(source='vietjobs').exists())

        call_command('clear_demo_data', '--yes', '--vietjobs', stdout=StringIO())

        self.assertFalse(Job.objects.filter(source='vietjobs').exists())
        self.assertFalse(User.objects.filter(username__startswith='vj_company_').exists())
        self.assertEqual(list(Job.objects.values_list('title', flat=True)), ['Tin that'])
        self.assertTrue(User.objects.filter(pk=admin.pk).exists())


class JobExtraFieldsTests(TestCase):
    def setUp(self):
        self.employer = User.objects.create_user('employer', password='Safe-password-2026', role=User.Role.EMPLOYER)
        self.company = Company.objects.create(employer=self.employer, name='Cong ty')
        self.category = Category.objects.get(slug='marketing')

    def make_job(self, title, **fields):
        return Job.objects.create(
            company=self.company, title=title, description='Mo ta', requirements='Yeu cau',
            location='Hà Nội', deadline=timezone.localdate() + timedelta(days=5), **fields,
        )

    def test_employer_saves_benefits_experience_education_and_hours(self):
        self.client.force_login(self.employer)

        response = self.client.post(reverse('jobs:job_create'), {
            'title': 'Thuc tap Content',
            'category': self.category.pk,
            'job_type': Job.JobType.COLLABORATOR,
            'work_mode': Job.WorkMode.ONSITE,
            'experience': Job.Experience.UNDER_1,
            'education': Job.Education.UNIVERSITY,
            'description': 'Viet bai',
            'requirements': 'Sinh vien',
            'benefits': 'Phu cap an trua',
            'location': 'Hà Nội, Đà Nẵng',
            'working_hours': 'Thứ 2 - Thứ 6',
            'deadline': (timezone.localdate() + timedelta(days=10)).isoformat(),
            'skills': [],
            'is_active': 'on',
        })

        self.assertRedirects(response, reverse('jobs:employer_dashboard'))
        job = Job.objects.get(title='Thuc tap Content')
        self.assertEqual(
            (job.job_type, job.experience, job.education, job.benefits, job.working_hours),
            ('collaborator', 'under_1', 'university', 'Phu cap an trua', 'Thứ 2 - Thứ 6'),
        )
        detail = self.client.get(reverse('jobs:job_detail', args=[job.pk]))
        self.assertContains(detail, 'Quyền lợi')
        self.assertContains(detail, 'Phu cap an trua')
        self.assertContains(detail, 'Dưới 1 năm')
        self.assertContains(detail, 'Thứ 2 - Thứ 6')
        self.assertContains(detail, 'Cộng tác viên/Thời vụ')

    def test_job_list_filters_by_experience(self):
        self.make_job('Khong can kinh nghiem')
        self.make_job('Can hai nam', experience=Job.Experience.TWO)

        response = self.client.get(reverse('jobs:job_list'), {'experience': Job.Experience.NONE})

        self.assertContains(response, 'Khong can kinh nghiem')
        self.assertNotContains(response, 'Can hai nam')
        self.assertContains(response, 'name="experience"')

    def test_admin_edit_of_category_marks_job_as_classified_by_admin(self):
        job = self.make_job('Tin nhap', source='vietjobs', source_id='9', classified_by='rule',
                            classification_confidence=75, category=self.category)
        admin = User.objects.create_superuser('boss', password='x')
        self.client.force_login(admin)
        url = reverse('admin:jobs_job_change', args=[job.pk])
        form = self.client.get(url).context['adminform'].form
        data = {
            name: value for name, value in form.initial.items()
            if name in form.fields and value is not None
        }
        data.update({
            'category': Category.objects.get(slug='kinh-doanh').pk,
            'company': self.company.pk,
            'deadline': job.deadline.isoformat(),
            'skills': [],
            'is_active': 'on',
        })

        self.client.post(url, data)

        job.refresh_from_db()
        self.assertEqual(job.category.slug, 'kinh-doanh')
        self.assertEqual(job.classified_by, Job.ClassifiedBy.ADMIN)


class MatchRankingTests(TestCase):
    def test_sort_by_match_ranks_all_jobs_and_loads_full_page(self):
        from accounts.models import StudentProfile

        employer = User.objects.create_user('employer', password='x', role=User.Role.EMPLOYER)
        company = Company.objects.create(employer=employer, name='Cong ty')
        marketing = Category.objects.get(slug='marketing')
        canva = Skill.objects.get(name='Canva')
        deadline = timezone.localdate() + timedelta(days=5)
        for index in range(12):
            Job.objects.create(
                company=company, title=f'Tin khac {index}', description='x', requirements='x',
                location='Cần Thơ', deadline=deadline,
            )
        best = Job.objects.create(
            company=company, title='Tin hop nhat', description='x', requirements='x',
            location='Hà Nội', deadline=deadline, category=marketing,
        )
        best.skills.add(canva)
        Job.objects.filter(pk=best.pk).update(created_at=timezone.now() - timedelta(days=20))
        student = User.objects.create_user('student', password='x', role=User.Role.STUDENT)
        profile = StudentProfile.objects.create(
            user=student, full_name='SV', school='DH', field_of_study='Marketing', preferred_location='Hà Nội',
        )
        profile.skills.add(canva)
        profile.interested_categories.add(marketing)
        self.client.force_login(student)

        response = self.client.get(reverse('jobs:job_list'), {'sort': 'match'})

        jobs = response.context['jobs']
        self.assertEqual(jobs[0].title, 'Tin hop nhat')
        self.assertGreater(jobs[0].match.percent, jobs[1].match.percent)
        self.assertEqual(response.context['page_obj'].paginator.count, 13)
        self.assertEqual(jobs[0].company.name, 'Cong ty')


class JobGroupTests(TestCase):
    def setUp(self):
        self.employer = User.objects.create_user('employer', password='Safe-password-2026', role=User.Role.EMPLOYER)
        self.company = Company.objects.create(employer=self.employer, name='Cong ty')

    def make_job(self, title, group_slug=None, **fields):
        from .models import JobGroup

        group = JobGroup.objects.get(slug=group_slug) if group_slug else None
        return Job.objects.create(
            company=self.company, title=title, description='x', requirements='x', location='Hà Nội',
            deadline=timezone.localdate() + timedelta(days=5), group=group,
            category=group.category if group else fields.pop('category', None), **fields,
        )

    def test_groups_are_created_from_the_catalog(self):
        from .job_groups import JOB_GROUPS
        from .models import JobGroup

        self.assertEqual(JobGroup.objects.count(), len(JOB_GROUPS))
        self.assertEqual(JobGroup.objects.get(slug='ke-toan-thue').category.slug, 'ke-toan')

    def test_title_decides_group_and_fixes_wrong_dataset_category(self):
        from .classification import match_group

        # Bộ dữ liệu gán tin bán phần mềm vào CNTT: tiêu đề cho thấy đây là việc kinh doanh.
        self.assertEqual(
            match_group('Nhân Viên Kinh Doanh Phần Mềm', 'cong-nghe-thong-tin'),
            ('nhan-vien-kinh-doanh', 'kinh-doanh'),
        )
        self.assertEqual(match_group('Kế Toán Bán Hàng', 'ke-toan'), ('ke-toan-ban-hang', 'ke-toan'))
        self.assertEqual(match_group('Lập Trình Máy CNC'), ('co-khi', 'san-xuat-ky-thuat'))
        self.assertEqual(match_group('Thực Tập Sinh Tester'), ('tester-qa', 'cong-nghe-thong-tin'))
        # Ghi chú trong ngoặc không quyết định nhóm; "ít" bỏ dấu không bị hiểu là "IT".
        self.assertEqual(
            match_group('Content Creator (Biết Tiếng Trung)'), ('content-marketing', 'marketing'),
        )
        self.assertEqual(match_group('Nhân Viên Văn Phòng Ít Kinh Nghiệm')[0], 'hanh-chinh-van-phong')
        self.assertEqual(match_group('Thực Tập Sinh'), (None, None))

    def test_job_list_filters_by_group_and_search_matches_group_name(self):
        self.make_job('Ke toan thue A', 'ke-toan-thue')
        self.make_job('Ke toan kho B', 'ke-toan-kho')

        response = self.client.get(reverse('jobs:job_list'), {'group': 'ke-toan-thue'})
        self.assertContains(response, 'Ke toan thue A')
        self.assertNotContains(response, 'Ke toan kho B')
        self.assertContains(response, 'name="group"')
        self.assertContains(response, '<optgroup label="Kế toán">', html=False)

        search = self.client.get(reverse('jobs:job_list'), {'q': 'Kế toán kho'})
        self.assertContains(search, 'Ke toan kho B')

    def test_detail_shows_group_and_similar_jobs(self):
        job = self.make_job('Tester A', 'tester-qa')
        self.make_job('Tester B', 'tester-qa')
        self.make_job('Backend C', 'lap-trinh-backend')

        response = self.client.get(reverse('jobs:job_detail', args=[job.pk]))

        self.assertContains(response, 'Việc làm tương tự')
        self.assertContains(response, 'Tester B')
        self.assertNotContains(response, 'Backend C')
        self.assertEqual([other.title for other in response.context['similar_jobs']], ['Tester B'])
        self.assertContains(response, '?group=tester-qa')

    def test_employer_form_suggests_group_and_rejects_group_of_other_category(self):
        from .forms import JobForm
        from .models import JobGroup

        data = {
            'title': 'Thực tập sinh Kế toán thuế',
            'category': Category.objects.get(slug='ke-toan').pk,
            'job_type': Job.JobType.INTERNSHIP,
            'work_mode': Job.WorkMode.ONSITE,
            'experience': Job.Experience.NONE,
            'education': Job.Education.NONE,
            'description': 'x',
            'requirements': 'x',
            'location': 'Hà Nội',
            'deadline': (timezone.localdate() + timedelta(days=5)).isoformat(),
        }
        form = JobForm(data)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['group'].slug, 'ke-toan-thue')

        wrong = JobForm({**data, 'group': JobGroup.objects.get(slug='tester-qa').pk})
        self.assertFalse(wrong.is_valid())
        self.assertIn('group', wrong.errors)

    def test_classify_jobs_regroups_imported_jobs_but_keeps_admin_edits(self):
        imported = self.make_job(
            'Nhân Viên Kinh Doanh Phần Mềm', category=Category.objects.get(slug='cong-nghe-thong-tin'),
            source='vietjobs', source_id='1', classified_by='rule',
            raw_data={'category': 'công_nghệ_thông_tin_kỹ_thuật_số', 'technical_skills': ['Excel']},
        )
        edited = self.make_job(
            'Nhân Viên Kinh Doanh', 'tester-qa', source='vietjobs', source_id='2', classified_by='admin',
        )
        manual = self.make_job('Kế Toán Kho', category=Category.objects.get(slug='ke-toan'))

        call_command('classify_jobs', stdout=StringIO())

        imported.refresh_from_db()
        edited.refresh_from_db()
        manual.refresh_from_db()
        self.assertEqual((imported.category.slug, imported.group.slug), ('kinh-doanh', 'nhan-vien-kinh-doanh'))
        self.assertEqual(list(imported.skills.values_list('name', flat=True)), ['Excel'])
        self.assertEqual(edited.group.slug, 'tester-qa')
        self.assertEqual(manual.group.slug, 'ke-toan-kho')
