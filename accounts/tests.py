import zipfile
from io import BytesIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from .forms import StudentProfileForm
from .models import StudentProfile
from jobs.models import Category, Company, Skill

User = get_user_model()


def student_registration_data(**overrides):
    data = {
        'username': 'student1',
        'email': 'student@example.com',
        'role': User.Role.STUDENT,
        'full_name': 'Nguyen Van A',
        'school': 'Dai hoc A',
        'field_of_study': 'Cong nghe thong tin',
        'interested_categories': [Category.objects.get(slug='marketing').pk],
        'password1': 'Safe-password-2026',
        'password2': 'Safe-password-2026',
    }
    data.update(overrides)
    return data


class RegistrationTests(TestCase):
    def test_student_registration_creates_profile(self):
        response = self.client.post(
            reverse('accounts:register'),
            student_registration_data(),
        )

        self.assertRedirects(response, reverse('accounts:onboarding'))
        user = User.objects.get(username='student1')
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertEqual(user.student_profile.full_name, 'Nguyen Van A')
        self.assertEqual(user.student_profile.field_of_study, 'Cong nghe thong tin')
        self.assertQuerySetEqual(
            user.student_profile.interested_categories.all(),
            [Category.objects.get(slug='marketing')],
        )

    def test_student_registration_requires_one_to_three_fields_of_interest(self):
        slugs = ['marketing', 'ke-toan', 'thiet-ke', 'kinh-doanh']
        cases = (
            ([], 'Vui lòng chọn ít nhất 1 lĩnh vực.'),
            (slugs, 'Chỉ chọn tối đa 3 lĩnh vực.'),
        )
        for selected, message in cases:
            with self.subTest(count=len(selected)):
                response = self.client.post(
                    reverse('accounts:register'),
                    student_registration_data(
                        interested_categories=[
                            Category.objects.get(slug=slug).pk for slug in selected
                        ],
                    ),
                )
                self.assertContains(response, message)
                self.assertFalse(User.objects.filter(username='student1').exists())

    def test_registration_page_asks_for_fields_of_interest_not_skills(self):
        response = self.client.get(reverse('accounts:register'))

        self.assertContains(response, 'Lĩnh vực muốn làm việc')
        self.assertContains(response, 'name="interested_categories"')
        self.assertNotContains(response, 'name="skills"')

    def test_school_and_major_inputs_offer_suggestions_but_accept_free_text(self):
        response = self.client.get(reverse('accounts:register'))
        self.assertContains(response, 'portal/data/universities.json')
        self.assertContains(response, 'portal/data/majors.json')

        response = self.client.post(
            reverse('accounts:register'),
            student_registration_data(school='Trường Cao đẳng ABC', field_of_study='Ngành tự nhập'),
        )
        self.assertRedirects(response, reverse('accounts:onboarding'))
        profile = User.objects.get(username='student1').student_profile
        self.assertEqual(profile.school, 'Trường Cao đẳng ABC')

    def test_employer_registration_requires_company_industry(self):
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'employer1',
                'email': 'employer@example.com',
                'role': User.Role.EMPLOYER,
                'company_name': 'Cong ty A',
                'password1': 'Safe-password-2026',
                'password2': 'Safe-password-2026',
            },
        )

        self.assertContains(response, 'Vui lòng chọn ít nhất 1 lĩnh vực hoạt động.')
        self.assertFalse(User.objects.filter(username='employer1').exists())

    def test_employer_registration_creates_company(self):
        industry = Category.objects.get(slug='tai-chinh-ngan-hang')
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'employer1',
                'email': 'employer@example.com',
                'role': User.Role.EMPLOYER,
                'company_name': 'Cong ty A',
                'company_industries': [industry.pk],
                'password1': 'Safe-password-2026',
                'password2': 'Safe-password-2026',
            },
        )

        self.assertRedirects(response, reverse('accounts:onboarding'))
        user = User.objects.get(username='employer1')
        self.assertEqual(user.role, User.Role.EMPLOYER)
        self.assertEqual(user.company.name, 'Cong ty A')
        self.assertEqual(user.company.location, '')
        self.assertQuerySetEqual(user.company.industries.all(), [industry])

    def test_registration_cannot_create_admin_role(self):
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'admin2',
                'email': 'admin2@example.com',
                'role': User.Role.ADMIN,
                'password1': 'Safe-password-2026',
                'password2': 'Safe-password-2026',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='admin2').exists())

    def test_registration_requires_role_specific_fields(self):
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'incomplete',
                'email': 'incomplete@example.com',
                'role': User.Role.STUDENT,
                'password1': 'Safe-password-2026',
                'password2': 'Safe-password-2026',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Trường này là bắt buộc với sinh viên.')
        self.assertFalse(User.objects.filter(username='incomplete').exists())


class RoleAccessTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username='student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        StudentProfile.objects.create(
            user=self.student,
            full_name='Sinh vien',
            school='Dai hoc A',
            field_of_study='Cong nghe thong tin',
        )
        self.employer = User.objects.create_user(
            username='employer',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        Company.objects.create(employer=self.employer, name='Cong ty A')

    def test_login_redirects_by_role(self):
        response = self.client.post(
            reverse('accounts:login'),
            {
                'username': 'student',
                'password': 'Safe-password-2026',
                'next': reverse('jobs:employer_dashboard'),
            },
        )
        self.assertRedirects(response, reverse('jobs:job_list'))

        self.client.logout()
        response = self.client.post(
            reverse('accounts:login'),
            {'username': 'employer', 'password': 'Safe-password-2026'},
        )
        self.assertRedirects(response, reverse('jobs:employer_dashboard'))

    def test_base_menu_shows_links_for_current_authentication_state(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertContains(response, reverse('accounts:login'))
        self.assertContains(response, reverse('accounts:register'))
        self.assertNotContains(response, 'Đăng xuất')

        self.client.force_login(self.student)
        response = self.client.get(reverse('jobs:job_list'))
        self.assertContains(response, 'student')
        self.assertContains(response, reverse('accounts:logout'))
        self.assertNotContains(response, reverse('accounts:register'))

    def test_role_pages_reject_other_roles(self):
        self.client.force_login(self.student)
        student_page = self.client.get(reverse('jobs:job_list'))
        employer_page = self.client.get(reverse('jobs:employer_dashboard'))

        self.assertEqual(student_page.status_code, 200)
        self.assertContains(student_page, 'Danh sách việc làm')
        self.assertEqual(employer_page.status_code, 403)

        self.client.force_login(self.employer)
        employer_page = self.client.get(reverse('jobs:employer_dashboard'))
        student_page = self.client.get(reverse('jobs:job_list'))

        self.assertEqual(employer_page.status_code, 200)
        self.assertContains(employer_page, 'Quản lý tin tuyển dụng')
        self.assertEqual(student_page.status_code, 200)
        self.assertEqual(
            self.client.get(reverse('applications:my_applications')).status_code,
            403,
        )

    def test_role_pages_require_login(self):
        url = reverse('applications:my_applications')
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_login_returns_to_allowed_next_page(self):
        response = self.client.post(
            reverse('accounts:login'),
            {
                'username': 'student',
                'password': 'Safe-password-2026',
                'next': reverse('applications:my_applications'),
            },
        )
        self.assertRedirects(response, reverse('applications:my_applications'))

        self.client.logout()
        response = self.client.post(
            reverse('accounts:login'),
            {
                'username': 'student',
                'password': 'Safe-password-2026',
                'next': 'https://evil.example/phish',
            },
        )
        self.assertRedirects(response, reverse('jobs:job_list'))

    def test_logout_uses_post_and_clears_session(self):
        self.client.force_login(self.student)
        response = self.client.post(reverse('accounts:logout'))

        self.assertRedirects(response, reverse('accounts:login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_student_can_update_profile_skills_and_interested_categories(self):
        skill = Skill.objects.get(name='Python')
        categories = list(Category.objects.filter(slug__in=['cong-nghe-thong-tin', 'marketing']))
        self.client.force_login(self.student)

        response = self.client.post(
            reverse('accounts:student_profile'),
            {
                'full_name': 'Sinh vien',
                'school': 'Dai hoc A',
                'field_of_study': 'Cong nghe thong tin',
                'skills': [skill.pk],
                'new_skills': 'Sơ cứu',
                'interested_categories': [category.pk for category in categories],
            },
        )

        self.assertRedirects(response, reverse('accounts:student_profile'))
        profile = self.student.student_profile
        self.assertEqual(
            sorted(profile.skills.values_list('name', flat=True)),
            ['Python', 'Sơ cứu'],
        )
        self.assertEqual(
            set(profile.interested_categories.all()),
            set(categories),
        )

    def test_profile_rejects_more_than_three_fields_of_interest(self):
        self.client.force_login(self.student)

        response = self.client.post(
            reverse('accounts:student_profile'),
            {
                'full_name': 'Sinh vien',
                'school': 'Dai hoc A',
                'field_of_study': 'Cong nghe thong tin',
                'interested_categories': list(
                    Category.objects.values_list('pk', flat=True)[:4],
                ),
            },
        )

        self.assertContains(response, 'Chỉ chọn tối đa 3 lĩnh vực.')
        self.assertFalse(self.student.student_profile.interested_categories.exists())

    def test_student_profile_accepts_pdf_upload(self):
        self.client.force_login(self.student)
        response = self.client.post(
            reverse('accounts:student_profile'),
            {
                'full_name': 'Sinh vien',
                'school': 'Dai hoc A',
                'field_of_study': 'Cong nghe thong tin',
                'skills': [],
                'interested_category': '',
                'resume': SimpleUploadedFile(
                    'resume.PDF',
                    b'%PDF-1.4\nvalid resume',
                    content_type='application/pdf',
                ),
            },
        )

        self.assertRedirects(response, reverse('accounts:student_profile'))
        profile = self.student.student_profile
        profile.refresh_from_db()
        self.assertTrue(profile.resume.name.lower().endswith('.pdf'))
        profile.resume.delete(save=False)

    def test_student_profile_rejects_unsupported_and_oversized_files(self):
        self.client.force_login(self.student)
        base_data = {
            'full_name': 'Sinh vien',
            'school': 'Dai hoc A',
            'field_of_study': 'Cong nghe thong tin',
            'skills': [],
            'interested_category': '',
        }
        unsupported = StudentProfileForm(
            base_data,
            files={
                'resume': SimpleUploadedFile(
                    'resume.txt',
                    b'plain text',
                    content_type='text/plain',
                ),
            },
            instance=self.student.student_profile,
        )
        self.assertFalse(unsupported.is_valid())
        self.assertIn('resume', unsupported.errors)

        oversized = StudentProfileForm(
            base_data,
            files={
                'resume': SimpleUploadedFile(
                    'resume.pdf',
                    b'%PDF-' + b'x' * (5 * 1024 * 1024),
                    content_type='application/pdf',
                ),
            },
            instance=self.student.student_profile,
        )
        self.assertFalse(oversized.is_valid())
        self.assertIn('resume', oversized.errors)

    def test_profile_can_be_updated_without_reuploading_existing_resume(self):
        self.client.force_login(self.student)
        profile = self.student.student_profile
        profile.resume.save(
            'existing.pdf',
            ContentFile(b'%PDF-1.4\nexisting'),
        )

        response = self.client.post(
            reverse('accounts:student_profile'),
            {
                'full_name': 'Updated Student',
                'school': 'Dai hoc A',
                'field_of_study': 'Cong nghe thong tin',
                'skills': [],
                'interested_category': '',
            },
        )

        self.assertRedirects(response, reverse('accounts:student_profile'))
        profile.refresh_from_db()
        self.assertEqual(profile.full_name, 'Updated Student')
        profile.resume.delete(save=False)

    def test_cv_is_saved_with_random_filename_and_old_file_is_deleted(self):
        self.client.force_login(self.student)
        first_upload = SimpleUploadedFile(
            'my-private-name.pdf',
            b'%PDF-1.4\nfirst resume',
            content_type='application/pdf',
        )
        self.student.student_profile.resume.save(
            first_upload.name,
            first_upload,
        )
        profile = self.student.student_profile
        profile.refresh_from_db()
        old_name = profile.resume.name
        old_path = profile.resume.path
        self.assertRegex(
            old_name.rsplit('/', 1)[-1],
            r'^[0-9a-f]{32}\.pdf$',
        )
        self.assertNotIn('my-private-name', old_name)

        response = self.client.post(
            reverse('accounts:student_profile'),
            {
                'full_name': 'Updated Student',
                'school': 'Dai hoc A',
                'field_of_study': 'Cong nghe thong tin',
                'skills': [],
                'interested_category': '',
                'resume': SimpleUploadedFile(
                    'new-private-name.pdf',
                    b'%PDF-1.7\nsecond resume',
                    content_type='application/pdf',
                ),
            },
        )

        self.assertRedirects(response, reverse('accounts:student_profile'))
        profile.refresh_from_db()
        self.assertNotEqual(profile.resume.name, old_name)
        self.assertFalse(Path(old_path).exists())
        self.assertRegex(
            profile.resume.name.rsplit('/', 1)[-1],
            r'^[0-9a-f]{32}\.pdf$',
        )
        profile.resume.delete(save=False)

    def test_cv_upload_rejects_mismatched_file_signatures(self):
        base_data = {
            'full_name': 'Sinh vien',
            'school': 'Dai hoc A',
            'field_of_study': 'Cong nghe thong tin',
            'skills': [],
            'interested_category': '',
        }
        for filename, content in (
            ('fake.pdf', b'not a PDF'),
            ('fake.doc', b'not an OLE document'),
            ('fake.docx', b'PK\x03\x04not a Word document'),
        ):
            with self.subTest(filename=filename):
                form = StudentProfileForm(
                    base_data,
                    files={
                        'resume': SimpleUploadedFile(
                            filename,
                            content,
                            content_type='application/octet-stream',
                        ),
                    },
                    instance=self.student.student_profile,
                )
                self.assertFalse(form.is_valid())
                self.assertIn('resume', form.errors)

    def test_valid_docx_zip_is_accepted(self):
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('[Content_Types].xml', '<Types/>')
            archive.writestr('word/document.xml', '<document/>')

        form = StudentProfileForm(
            {
                'full_name': 'Sinh vien',
                'school': 'Dai hoc A',
                'field_of_study': 'Cong nghe thong tin',
                'skills': [],
                'interested_category': '',
            },
            files={
                'resume': SimpleUploadedFile(
                    'resume.docx',
                    buffer.getvalue(),
                    content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                ),
            },
            instance=self.student.student_profile,
        )
        self.assertTrue(form.is_valid(), form.errors)


class OnboardingTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username='student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        self.profile = StudentProfile.objects.create(
            user=self.student,
            full_name='Sinh vien',
            school='Dai hoc A',
            field_of_study='Cong nghe thong tin',
        )
        self.employer = User.objects.create_user(
            username='employer',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.company = Company.objects.create(employer=self.employer, name='Cong ty A')

    def test_registration_logs_user_in_and_starts_onboarding(self):
        response = self.client.post(
            reverse('accounts:register'),
            student_registration_data(username='new_student'),
            follow=True,
        )

        self.assertEqual(response.wsgi_request.user.username, 'new_student')
        self.assertContains(response, 'Mong muốn công việc')
        self.assertContains(response, 'Bước 1/3')

    def test_student_preferences_step_saves_and_moves_on(self):
        self.client.force_login(self.student)
        response = self.client.post(
            reverse('accounts:onboarding_step', args=[1]),
            {
                'academic_year': StudentProfile.AcademicYear.YEAR_3,
                'preferred_job_type': 'internship',
                'preferred_work_mode': 'hybrid',
                'preferred_location': 'Hà Nội',
                'expected_salary': '4000000',
                'available_from': '2026-12-01',
            },
        )

        self.assertRedirects(response, reverse('accounts:onboarding_step', args=[2]))
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.academic_year, 'year_3')
        self.assertEqual(self.profile.preferred_work_mode, 'hybrid')
        self.assertEqual(self.profile.expected_salary, 4_000_000)
        self.assertEqual(str(self.profile.available_from), '2026-12-01')

    def test_student_skills_step_adds_new_skills(self):
        self.client.force_login(self.student)
        response = self.client.post(
            reverse('accounts:onboarding_step', args=[2]),
            {'skills': [], 'new_skills': 'Kỹ năng đàm phán'},
        )

        self.assertRedirects(response, reverse('accounts:onboarding_step', args=[3]))
        self.assertTrue(self.profile.skills.filter(name='Kỹ năng đàm phán').exists())

    def test_final_step_shows_completion_and_skip_links_work(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse('accounts:onboarding_step', args=[3]))

        self.assertContains(response, 'Tuyệt vời, bạn đã sẵn sàng!')
        self.assertContains(response, f'{self.profile.completion_percent()}%')
        self.assertContains(response, reverse('jobs:job_list'))

    def test_out_of_range_step_redirects_to_first_step(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse('accounts:onboarding_step', args=[9]))

        self.assertRedirects(response, reverse('accounts:onboarding'))

    def test_employer_onboarding_updates_company(self):
        self.client.force_login(self.employer)
        response = self.client.post(
            reverse('accounts:onboarding'),
            {
                'description': 'Công ty công nghệ',
                'website': 'https://example.com',
                'company_size': Company.Size.UNDER_50,
                'location': 'Đà Nẵng',
                'address': '',
            },
        )

        self.assertRedirects(response, reverse('accounts:onboarding_step', args=[2]))
        self.company.refresh_from_db()
        self.assertEqual(self.company.location, 'Đà Nẵng')
        self.assertEqual(self.company.company_size, Company.Size.UNDER_50)

        done = self.client.get(reverse('accounts:onboarding_step', args=[2]))
        self.assertContains(done, reverse('jobs:job_create'))

    def test_admin_cannot_open_onboarding(self):
        admin = User.objects.create_user(
            username='admin_user',
            password='Safe-password-2026',
            role=User.Role.ADMIN,
        )
        self.client.force_login(admin)

        response = self.client.get(reverse('accounts:onboarding'))
        self.assertEqual(response.status_code, 403)

    def test_completion_percent_counts_filled_items(self):
        self.assertEqual(self.profile.completion_percent(), 38)  # 3/8 mục

        self.profile.academic_year = StudentProfile.AcademicYear.YEAR_2
        self.profile.preferred_location = 'Hà Nội'
        self.profile.save()
        self.profile.interested_categories.add(Category.objects.first())
        self.assertEqual(self.profile.completion_percent(), 75)

    def test_incomplete_profile_shows_banner_on_job_list(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse('jobs:job_list'))

        self.assertContains(response, 'Hồ sơ của bạn mới hoàn thiện 38%')
        self.assertContains(response, reverse('accounts:onboarding'))

    def test_employer_dashboard_shows_company_completion(self):
        self.client.force_login(self.employer)
        response = self.client.get(reverse('jobs:employer_dashboard'))

        self.assertContains(response, 'Hồ sơ của bạn mới hoàn thiện 14%')


class CsrfFailureTests(TestCase):
    def test_stale_admin_login_form_shows_vietnamese_retry_page(self):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse('admin:login'))

        response = client.post(
            f"{reverse('admin:login')}?next=/admin/",
            {'username': 'x', 'password': 'y', 'csrfmiddlewaretoken': 'stale-token'},
        )

        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'Trang đã cũ, vui lòng tải lại', status_code=403)
        self.assertContains(response, 'href="/admin/login/?next=/admin/"', status_code=403)
