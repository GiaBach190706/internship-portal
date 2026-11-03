from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from applications.models import Application
from .models import Category, Company, Job, Skill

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

    def test_job_list_and_detail_redirect_anonymous_users_to_login(self):
        self.client.logout()
        urls = (
            reverse('jobs:job_list'),
            reverse('jobs:job_detail', args=[self.it_job.pk]),
        )

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(
                    response,
                    f"{reverse('accounts:login')}?next={url}",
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
            },
        )

        self.assertRedirects(response, reverse('company_edit'))
        self.company.refresh_from_db()
        self.assertEqual(self.company.name, 'Updated Company')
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
