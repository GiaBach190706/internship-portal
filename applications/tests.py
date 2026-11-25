from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import StudentProfile
from jobs.models import Company, Job, Skill

from .models import Application

User = get_user_model()


class StudentApplicationTests(TestCase):
    def setUp(self):
        self.employer = User.objects.create_user(
            username='employer',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.company = Company.objects.create(
            employer=self.employer,
            name='Example Company',
        )
        self.job = Job.objects.create(
            company=self.company,
            title='Django Intern',
            description='Build web applications',
            requirements='Python',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=7),
        )
        self.student = User.objects.create_user(
            username='student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        self.profile = StudentProfile.objects.create(
            user=self.student,
            full_name='Student Name',
            school='University',
            field_of_study='Computer Science',
        )
        self.profile.resume.save(
            'student.pdf',
            ContentFile(b'%PDF-1.4\nstudent resume'),
        )
        self.client.force_login(self.student)

    def tearDown(self):
        if self.profile.resume:
            self.profile.resume.delete(save=False)

    def test_application_succeeds_and_saves_cover_letter(self):
        response = self.client.post(
            reverse('jobs:apply', args=[self.job.pk]),
            {'cover_letter': 'I am interested in this role.'},
        )

        self.assertRedirects(
            response,
            reverse('jobs:job_detail', args=[self.job.pk]),
        )
        application = Application.objects.get(student=self.student, job=self.job)
        self.assertEqual(application.status, Application.Status.SUBMITTED)
        self.assertEqual(application.cover_letter, 'I am interested in this role.')

    def test_duplicate_application_is_not_created(self):
        Application.objects.create(student=self.student, job=self.job)

        response = self.client.post(
            reverse('jobs:apply', args=[self.job.pk]),
            {'cover_letter': 'Second attempt'},
        )

        self.assertRedirects(
            response,
            reverse('jobs:job_detail', args=[self.job.pk]),
        )
        self.assertEqual(
            Application.objects.filter(student=self.student, job=self.job).count(),
            1,
        )

    def test_expired_job_cannot_be_applied_to(self):
        self.job.deadline = timezone.localdate() - timedelta(days=1)
        self.job.save(update_fields=['deadline'])

        response = self.client.post(
            reverse('jobs:apply', args=[self.job.pk]),
            {'cover_letter': ''},
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(Application.objects.filter(student=self.student).exists())

    def test_hidden_job_cannot_be_applied_to(self):
        self.job.is_active = False
        self.job.save(update_fields=['is_active'])

        response = self.client.post(
            reverse('jobs:apply', args=[self.job.pk]),
            {'cover_letter': ''},
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(Application.objects.filter(student=self.student).exists())

    def test_application_requires_resume(self):
        self.profile.resume.delete(save=False)
        self.profile.resume = ''
        self.profile.save(update_fields=['resume'])

        response = self.client.post(
            reverse('jobs:apply', args=[self.job.pk]),
            {'cover_letter': ''},
        )

        self.assertRedirects(response, reverse('accounts:student_profile'))
        self.assertFalse(Application.objects.filter(student=self.student).exists())

    def test_student_cannot_view_another_students_application(self):
        another_student = User.objects.create_user(
            username='another_student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        Application.objects.create(student=another_student, job=self.job)

        response = self.client.get(reverse('applications:my_applications'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.job.title)

    def test_student_can_withdraw_only_submitted_application(self):
        application = Application.objects.create(
            student=self.student,
            job=self.job,
        )
        response = self.client.post(
            reverse('applications:withdraw', args=[application.pk]),
        )

        self.assertRedirects(response, reverse('applications:my_applications'))
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.WITHDRAWN)

    def test_student_cannot_withdraw_another_students_application(self):
        another_student = User.objects.create_user(
            username='another_student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        application = Application.objects.create(
            student=another_student,
            job=self.job,
        )

        response = self.client.post(
            reverse('applications:withdraw', args=[application.pk]),
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(Application.objects.filter(pk=application.pk).exists())

    def test_application_pages_are_student_only(self):
        self.client.force_login(self.employer)

        response = self.client.get(reverse('applications:my_applications'))

        self.assertEqual(response.status_code, 403)

    def test_student_application_page_redirects_anonymous_user_to_login(self):
        self.client.logout()
        protected_urls = (
            reverse('applications:my_applications'),
            reverse('applications:withdraw', args=[1]),
            reverse('jobs:apply', args=[self.job.pk]),
        )

        for url in protected_urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(
                    response,
                    f"{reverse('accounts:login')}?next={url}",
                )

    def test_student_application_list_query_count_is_constant(self):
        Application.objects.create(student=self.student, job=self.job)
        with CaptureQueriesContext(connection) as initial_queries:
            self.client.get(reverse('applications:my_applications'))

        for index in range(10):
            job = Job.objects.create(
                company=self.company,
                title=f'Application list query job {index}',
                description='Description',
                requirements='Requirements',
                location='Ha Noi',
                deadline=timezone.localdate() + timedelta(days=5),
            )
            Application.objects.create(student=self.student, job=job)

        with CaptureQueriesContext(connection) as expanded_queries:
            self.client.get(reverse('applications:my_applications'))

        self.assertEqual(len(initial_queries), len(expanded_queries))


class EmployerApplicationReviewTests(TestCase):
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
        self.employer_b = User.objects.create_user(
            username='employer_b',
            password='Safe-password-2026',
            role=User.Role.EMPLOYER,
        )
        self.company_b = Company.objects.create(
            employer=self.employer_b,
            name='Company B',
        )
        self.job_a = Job.objects.create(
            company=self.company_a,
            title='Job A',
            description='Description',
            requirements='Requirements',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=5),
        )
        self.job_b = Job.objects.create(
            company=self.company_b,
            title='Job B',
            description='Description',
            requirements='Requirements',
            location='Da Nang',
            deadline=timezone.localdate() + timedelta(days=5),
        )
        self.student = User.objects.create_user(
            username='review_student',
            password='Safe-password-2026',
            role=User.Role.STUDENT,
        )
        self.profile = StudentProfile.objects.create(
            user=self.student,
            full_name='Review Student',
            school='Example University',
            field_of_study='Computer Science',
        )
        self.profile.resume.save(
            'review-student.pdf',
            ContentFile(b'%PDF-1.4\nprivate resume'),
        )
        self.application = Application.objects.create(
            student=self.student,
            job=self.job_a,
            cover_letter='My cover letter',
            internal_note='Confidential recruiter note',
        )
        self.other_application = Application.objects.create(
            student=self.student,
            job=self.job_b,
        )
        self.client.force_login(self.employer_a)

    def tearDown(self):
        if self.profile.resume:
            self.profile.resume.delete(save=False)

    def test_pdf_resume_opens_inline_with_original_name_or_downloads(self):
        self.profile.resume_original_name = 'CV Nguyen Van A.pdf'
        self.profile.save(update_fields=['resume_original_name'])
        url = reverse('jobs:application_resume', args=[self.application.pk])

        response = self.client.get(url)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response['Content-Disposition'].startswith('inline'))
        self.assertIn('CV Nguyen Van A.pdf', response['Content-Disposition'])
        response.close()

        response = self.client.get(url + '?download=1')
        self.assertTrue(response['Content-Disposition'].startswith('attachment'))
        response.close()

    def test_docx_resume_is_always_downloaded(self):
        self.profile.resume.delete(save=False)
        self.profile.resume.save('cv.docx', ContentFile(b'PK\x03\x04 word'))
        response = self.client.get(reverse('jobs:application_resume', args=[self.application.pk]))
        self.assertTrue(response['Content-Disposition'].startswith('attachment'))
        response.close()

        detail = self.client.get(reverse('jobs:employer_application_detail', args=[self.application.pk]))
        self.assertContains(detail, 'Tải CV')
        self.assertNotContains(detail, 'Xem CV')

    def test_detail_and_list_offer_view_cv_in_new_tab(self):
        resume_url = reverse('jobs:application_resume', args=[self.application.pk])
        detail = self.client.get(reverse('jobs:employer_application_detail', args=[self.application.pk]))
        self.assertContains(detail, f'href="{resume_url}" target="_blank"')
        self.assertContains(detail, f'{resume_url}?download=1')

        listing = self.client.get(reverse('jobs:employer_job_applications', args=[self.job_a.pk]))
        self.assertContains(listing, f'href="{resume_url}" target="_blank"')

    def test_employer_dashboard_links_to_job_applications(self):
        response = self.client.get(reverse('jobs:employer_dashboard'))

        self.assertContains(
            response,
            reverse('jobs:employer_job_applications', args=[self.job_a.pk]),
        )

    def test_filter_applications_by_status(self):
        reviewing = Application.objects.create(
            student=User.objects.create_user(
                username='reviewing_student',
                password='Safe-password-2026',
                role=User.Role.STUDENT,
            ),
            job=self.job_a,
            status=Application.Status.REVIEWING,
        )
        response = self.client.get(
            reverse('jobs:employer_job_applications', args=[self.job_a.pk]),
            {'status': Application.Status.REVIEWING},
        )

        self.assertContains(response, reviewing.student.username)
        self.assertNotContains(response, self.student.username)

    def test_application_list_paginates_ten_rows(self):
        for index in range(10):
            applicant = User.objects.create_user(
                username=f'applicant_{index}',
                password='Safe-password-2026',
                role=User.Role.STUDENT,
            )
            Application.objects.create(student=applicant, job=self.job_a)

        response = self.client.get(
            reverse('jobs:employer_job_applications', args=[self.job_a.pk]),
        )

        self.assertEqual(len(response.context['applications']), 10)
        self.assertTrue(response.context['page_obj'].has_next())

    def test_employer_application_list_query_count_is_constant(self):
        with CaptureQueriesContext(connection) as initial_queries:
            self.client.get(
                reverse('jobs:employer_job_applications', args=[self.job_a.pk]),
            )

        for index in range(10):
            student = User.objects.create_user(
                username=f'query_applicant_{index}',
                password='Safe-password-2026',
                role=User.Role.STUDENT,
            )
            profile = StudentProfile.objects.create(
                user=student,
                full_name=f'Query Applicant {index}',
                school='University',
                field_of_study='Computer Science',
            )
            profile.skills.add(Skill.objects.first())
            Application.objects.create(student=student, job=self.job_a)

        with CaptureQueriesContext(connection) as expanded_queries:
            self.client.get(
                reverse('jobs:employer_job_applications', args=[self.job_a.pk]),
            )

        self.assertEqual(len(initial_queries), len(expanded_queries))

    def test_update_status_and_internal_note(self):
        original_updated_at = timezone.now() - timedelta(days=1)
        Application.objects.filter(pk=self.application.pk).update(
            status_updated_at=original_updated_at,
        )

        response = self.client.post(
            reverse(
                'jobs:employer_application_detail',
                args=[self.application.pk],
            ),
            {
                'status': Application.Status.REVIEWING,
                'internal_note': 'Review started',
            },
        )

        self.assertRedirects(
            response,
            reverse(
                'jobs:employer_application_detail',
                args=[self.application.pk],
            ),
        )
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.REVIEWING)
        self.assertEqual(self.application.internal_note, 'Review started')
        self.assertGreater(self.application.status_updated_at, original_updated_at)

    def test_valid_transition_from_reviewing_to_accepted(self):
        self.application.status = Application.Status.REVIEWING
        self.application.save(update_fields=['status'])

        response = self.client.post(
            reverse(
                'jobs:employer_application_detail',
                args=[self.application.pk],
            ),
            {
                'status': Application.Status.ACCEPTED,
                'internal_note': '',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.ACCEPTED)

    def test_invalid_terminal_status_transition_is_blocked(self):
        self.application.status = Application.Status.ACCEPTED
        self.application.save(update_fields=['status'])

        response = self.client.post(
            reverse(
                'jobs:employer_application_detail',
                args=[self.application.pk],
            ),
            {
                'status': Application.Status.REJECTED,
                'internal_note': 'Attempt to change terminal state',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.ACCEPTED)
        self.assertEqual(self.application.internal_note, 'Confidential recruiter note')

    def test_invalid_transition_from_submitted_to_withdrawn_is_blocked(self):
        response = self.client.post(
            reverse(
                'jobs:employer_application_detail',
                args=[self.application.pk],
            ),
            {
                'status': Application.Status.WITHDRAWN,
                'internal_note': '',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.SUBMITTED)

    def test_withdrawn_application_status_cannot_be_changed(self):
        self.application.status = Application.Status.WITHDRAWN
        self.application.save(update_fields=['status'])

        response = self.client.post(
            reverse(
                'jobs:employer_application_detail',
                args=[self.application.pk],
            ),
            {
                'status': Application.Status.REVIEWING,
                'internal_note': 'Should not be saved',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.WITHDRAWN)
        self.assertEqual(self.application.internal_note, 'Confidential recruiter note')

    def test_employer_cannot_view_another_company_application(self):
        response = self.client.get(
            reverse(
                'jobs:employer_application_detail',
                args=[self.other_application.pk],
            ),
        )

        self.assertEqual(response.status_code, 404)

    def test_employer_cannot_list_another_company_applications(self):
        response = self.client.get(
            reverse('jobs:employer_job_applications', args=[self.job_b.pk]),
        )

        self.assertEqual(response.status_code, 404)

    def test_student_view_does_not_show_internal_note(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse('applications:my_applications'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Confidential recruiter note')
        self.assertContains(response, 'Cập nhật trạng thái')

    def test_only_owning_employer_or_admin_can_download_resume(self):
        resume_url = reverse(
            'jobs:application_resume',
            args=[self.application.pk],
        )

        self.client.force_login(self.employer_b)
        self.assertEqual(self.client.get(resume_url).status_code, 404)

        self.client.force_login(self.student)
        self.assertEqual(self.client.get(resume_url).status_code, 403)

        self.client.force_login(self.employer_a)
        response = self.client.get(resume_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Disposition'].startswith('inline'))
        response.close()

        admin_role_user = User.objects.create_user(
            username='admin_role',
            password='Safe-password-2026',
            role=User.Role.ADMIN,
        )
        self.client.force_login(admin_role_user)
        response = self.client.get(resume_url)
        self.assertEqual(response.status_code, 200)
        response.close()

        admin = User.objects.create_superuser(
            username='site_admin',
            email='admin@example.com',
            password='Safe-password-2026',
        )
        self.client.force_login(admin)
        response = self.client.get(resume_url)
        self.assertEqual(response.status_code, 200)
        response.close()

    def test_resume_media_url_is_not_publicly_served(self):
        self.client.logout()

        response = self.client.get(
            f'/media/{self.profile.resume.name}',
        )

        self.assertEqual(response.status_code, 404)

    def test_cv_storage_url_is_not_exposed_in_student_pages(self):
        self.client.force_login(self.student)
        profile_response = self.client.get(reverse('accounts:student_profile'))
        detail_response = self.client.get(
            reverse('jobs:job_detail', args=[self.job_a.pk]),
        )

        self.assertNotContains(profile_response, '/media/resumes/')
        self.assertNotContains(detail_response, '/media/resumes/')

    def test_anonymous_user_cannot_download_resume(self):
        self.client.logout()
        response = self.client.get(
            reverse('jobs:application_resume', args=[self.application.pk]),
        )
        self.assertEqual(response.status_code, 302)

    def test_employer_review_pages_redirect_anonymous_and_forbid_students(self):
        detail_url = reverse(
            'jobs:employer_application_detail',
            args=[self.application.pk],
        )
        list_url = reverse(
            'jobs:employer_job_applications',
            args=[self.job_a.pk],
        )
        self.client.logout()
        response = self.client.get(detail_url)
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={detail_url}",
        )

        self.client.force_login(self.student)
        self.assertEqual(self.client.get(detail_url).status_code, 403)
        self.assertEqual(self.client.get(list_url).status_code, 403)
        self.assertEqual(
            self.client.get(
                reverse('jobs:application_resume', args=[self.application.pk]),
            ).status_code,
            403,
        )
# Create your tests here.

    def test_employer_sees_applicant_summary_and_required_skill_check(self):
        excel, misa = Skill.objects.get(name='Excel'), Skill.objects.get(name='Phần mềm MISA')
        self.job_a.skills.add(excel, misa)
        self.profile.skills.add(excel)
        self.profile.academic_year = StudentProfile.AcademicYear.YEAR_4
        self.profile.certificates = 'IELTS 6.5'
        self.profile.phone = '0912345678'
        self.profile.experience = 'Cộng tác viên kế toán'
        self.profile.save()

        listing = self.client.get(reverse('jobs:employer_job_applications', args=[self.job_a.pk]))
        self.assertContains(listing, 'Năm 4 · IELTS 6.5')

        detail = self.client.get(reverse('jobs:employer_application_detail', args=[self.application.pk]))
        self.assertContains(detail, 'Năm 4 · Computer Science · Example University · IELTS 6.5')
        self.assertContains(detail, '0912345678')
        self.assertContains(detail, 'Cộng tác viên kế toán')
        self.assertEqual(detail.context['matched_skills'], [excel])
        self.assertEqual(detail.context['missing_skills'], [misa])
        self.assertNotContains(detail, 'Phù hợp')
