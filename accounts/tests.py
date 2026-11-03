import zipfile
from io import BytesIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .forms import StudentProfileForm
from .models import StudentProfile
from jobs.models import Category, Company, Skill

User = get_user_model()


class RegistrationTests(TestCase):
    def test_student_registration_creates_profile(self):
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'student1',
                'email': 'student@example.com',
                'role': User.Role.STUDENT,
                'full_name': 'Nguyen Van A',
                'school': 'Dai hoc A',
                'field_of_study': 'Cong nghe thong tin',
                'password1': 'Safe-password-2026',
                'password2': 'Safe-password-2026',
            },
        )

        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(username='student1')
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertEqual(user.student_profile.full_name, 'Nguyen Van A')
        self.assertEqual(user.student_profile.field_of_study, 'Cong nghe thong tin')

    def test_student_registration_can_select_skills(self):
        skill = Skill.objects.get(name='Django')
        response = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'skilled_student',
                'email': 'skilled@example.com',
                'role': User.Role.STUDENT,
                'full_name': 'Nguyen Van B',
                'school': 'Dai hoc B',
                'field_of_study': 'Cong nghe thong tin',
                'skills': [skill.pk],
                'password1': 'Safe-password-2026',
                'password2': 'Safe-password-2026',
            },
        )

        self.assertRedirects(response, reverse('accounts:login'))
        profile = User.objects.get(username='skilled_student').student_profile
        self.assertQuerySetEqual(profile.skills.all(), [skill])

    def test_employer_registration_creates_company(self):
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

        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(username='employer1')
        self.assertEqual(user.role, User.Role.EMPLOYER)
        self.assertEqual(user.company.name, 'Cong ty A')
        self.assertEqual(user.company.location, '')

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

    def test_student_can_update_profile_skills_and_interested_category(self):
        skill = Skill.objects.get(name='Python')
        category = Category.objects.get(slug='cong-nghe-thong-tin')
        self.client.force_login(self.student)

        response = self.client.post(
            reverse('accounts:student_profile'),
            {
                'full_name': 'Sinh vien',
                'school': 'Dai hoc A',
                'field_of_study': 'Cong nghe thong tin',
                'skills': [skill.pk],
                'interested_category': category.pk,
            },
        )

        self.assertRedirects(response, reverse('accounts:student_profile'))
        self.student.student_profile.refresh_from_db()
        self.assertQuerySetEqual(self.student.student_profile.skills.all(), [skill])
        self.assertEqual(
            self.student.student_profile.interested_category,
            category,
        )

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
