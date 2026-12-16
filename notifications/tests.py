from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import StudentProfile
from applications.models import Application
from jobs.models import Company, Job, SavedJob

from . import services
from .models import Notification

User = get_user_model()
PASSWORD = 'Safe-password-2026'


@override_settings(SITE_URL='http://portal.test')
class NotificationFlowTests(TestCase):
    def setUp(self):
        self.employer = User.objects.create_user(
            username='employer', email='hr@example.com', password=PASSWORD,
            role=User.Role.EMPLOYER,
        )
        self.company = Company.objects.create(employer=self.employer, name='Example Company')
        self.job = Job.objects.create(
            company=self.company,
            title='Django Intern',
            description='Build web applications',
            requirements='Python',
            location='Ha Noi',
            deadline=timezone.localdate() + timedelta(days=7),
        )
        self.student = User.objects.create_user(
            username='student', email='student@example.com', password=PASSWORD,
            role=User.Role.STUDENT,
        )
        self.profile = StudentProfile.objects.create(
            user=self.student, full_name='Nguyễn Văn A', school='University',
            field_of_study='Computer Science',
        )
        self.profile.resume.save('student.pdf', ContentFile(b'%PDF-1.4\nstudent resume'))

    def tearDown(self):
        if self.profile.resume:
            self.profile.resume.delete(save=False)

    def apply(self):
        self.client.force_login(self.student)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('jobs:apply', args=[self.job.pk]))
        return Application.objects.get(student=self.student, job=self.job)

    def set_status(self, application, status, note=''):
        self.client.force_login(self.employer)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                reverse('jobs:employer_application_detail', args=[application.pk]),
                {'status': status, 'internal_note': note},
            )

    def test_new_application_notifies_employer_in_web_and_by_email(self):
        application = self.apply()

        notification = Notification.objects.get(recipient=self.employer)
        self.assertEqual(notification.kind, Notification.Kind.APPLICATION_SUBMITTED)
        self.assertIn('Nguyễn Văn A', notification.message)
        self.assertEqual(
            notification.link,
            reverse('jobs:employer_application_detail', args=[application.pk]),
        )
        self.assertIsNotNone(notification.emailed_at)
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ['hr@example.com'])
        self.assertIn('Django Intern', email.subject)
        self.assertIn(f'http://portal.test{notification.link}', email.body)
        self.assertFalse(Notification.objects.filter(recipient=self.student).exists())

    def test_status_change_notifies_student_without_internal_note(self):
        application = self.apply()
        mail.outbox.clear()

        self.set_status(application, Application.Status.ACCEPTED, note='Lương thỏa thuận thấp')

        notification = Notification.objects.get(recipient=self.student)
        self.assertEqual(notification.tone, Notification.Tone.SUCCESS)
        self.assertIn('Example Company', notification.message)
        self.assertNotIn('Lương thỏa thuận thấp', notification.message)
        self.assertEqual(mail.outbox[0].to, ['student@example.com'])
        self.assertNotIn('Lương thỏa thuận thấp', mail.outbox[0].body)

    def test_each_status_has_its_own_message(self):
        application = self.apply()
        self.set_status(application, Application.Status.REVIEWING)
        self.set_status(application, Application.Status.REJECTED)

        tones = list(
            Notification.objects.filter(recipient=self.student)
            .order_by('pk').values_list('tone', flat=True),
        )
        self.assertEqual(tones, [Notification.Tone.INFO, Notification.Tone.DANGER])

    def test_saving_only_the_note_does_not_notify(self):
        application = self.apply()
        self.set_status(application, Application.Status.REVIEWING)
        before = Notification.objects.filter(recipient=self.student).count()

        self.set_status(application, Application.Status.REVIEWING, note='Hẹn phỏng vấn')
        self.assertEqual(Notification.objects.filter(recipient=self.student).count(), before)

    def test_withdraw_notifies_employer(self):
        application = self.apply()
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('applications:withdraw', args=[application.pk]))

        kinds = set(Notification.objects.filter(recipient=self.employer).values_list('kind', flat=True))
        self.assertIn(Notification.Kind.APPLICATION_WITHDRAWN, kinds)

    def test_email_opt_out_keeps_web_notification(self):
        self.employer.email_notifications = False
        self.employer.save()

        self.apply()
        self.assertTrue(Notification.objects.filter(recipient=self.employer).exists())
        self.assertEqual(mail.outbox, [])

    def test_accounts_without_usable_password_get_no_email(self):
        self.employer.set_unusable_password()
        self.employer.save()

        self.apply()
        self.assertEqual(mail.outbox, [])

    def test_email_failure_does_not_break_applying(self):
        with mock.patch('notifications.services.send_mail', side_effect=OSError('SMTP down')):
            with self.assertLogs('notifications.services', level='ERROR'):
                application = self.apply()

        self.assertEqual(application.status, Application.Status.SUBMITTED)
        self.assertIsNone(Notification.objects.get(recipient=self.employer).emailed_at)

    def test_bell_shows_unread_count(self):
        self.apply()
        self.client.force_login(self.employer)
        response = self.client.get(reverse('notifications:list'))
        self.assertContains(response, 'portal-bell-count">1<')

    def test_opening_notification_marks_it_read_and_redirects(self):
        application = self.apply()
        notification = Notification.objects.get(recipient=self.employer)
        self.client.force_login(self.employer)

        response = self.client.get(reverse('notifications:open', args=[notification.pk]))
        self.assertRedirects(
            response,
            reverse('jobs:employer_application_detail', args=[application.pk]),
        )
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_cannot_open_someone_elses_notification(self):
        self.apply()
        notification = Notification.objects.get(recipient=self.employer)
        self.client.force_login(self.student)

        response = self.client.get(reverse('notifications:open', args=[notification.pk]))
        self.assertEqual(response.status_code, 404)

    def test_viewing_my_applications_marks_status_notifications_read(self):
        application = self.apply()
        self.set_status(application, Application.Status.REVIEWING)

        self.client.force_login(self.student)
        self.client.get(reverse('applications:my_applications'))
        self.assertFalse(Notification.objects.filter(recipient=self.student, is_read=False).exists())

    def test_mark_all_read_and_email_preference(self):
        self.apply()
        self.client.force_login(self.employer)

        self.client.post(reverse('notifications:mark_all_read'))
        self.assertFalse(Notification.objects.filter(recipient=self.employer, is_read=False).exists())

        self.client.post(reverse('notifications:email_preference'), {})
        self.employer.refresh_from_db()
        self.assertFalse(self.employer.email_notifications)

        self.client.post(reverse('notifications:email_preference'), {'email_notifications': 'on'})
        self.employer.refresh_from_db()
        self.assertTrue(self.employer.email_notifications)

    def test_list_page_requires_login(self):
        response = self.client.get(reverse('notifications:list'))
        self.assertEqual(response.status_code, 302)

    def test_email_is_sent_only_once(self):
        self.apply()
        notification = Notification.objects.get(recipient=self.employer)
        self.assertFalse(services.send_notification_email(notification.pk))
        self.assertEqual(len(mail.outbox), 1)


@override_settings(SITE_URL='http://portal.test')
class SavedJobReminderTests(TestCase):
    def setUp(self):
        employer = User.objects.create_user(
            username='employer', email='hr@example.com', password=PASSWORD, role=User.Role.EMPLOYER,
        )
        company = Company.objects.create(employer=employer, name='Example Company')
        self.today = timezone.localdate()
        self.job = Job.objects.create(
            company=company, title='Django Intern', description='Build', requirements='Python',
            location='Ha Noi', deadline=self.today + timedelta(days=3),
        )
        self.student = User.objects.create_user(
            username='student', email='student@example.com', password=PASSWORD, role=User.Role.STUDENT,
        )
        self.saved = SavedJob.objects.create(student=self.student, job=self.job)

    def remind(self, **options):
        with self.captureOnCommitCallbacks(execute=True):
            call_command('remind_saved_jobs', stdout=StringIO(), **options)
        return Notification.objects.filter(
            recipient=self.student, kind=Notification.Kind.SAVED_JOB_DEADLINE,
        )

    def set_deadline(self, days):
        self.job.deadline = self.today + timedelta(days=days)
        self.job.save()

    def test_reminds_in_web_and_by_email_with_link_to_job(self):
        notification = self.remind().get()

        link = reverse('jobs:job_detail', args=[self.job.pk])
        self.assertEqual(notification.link, link)
        self.assertIn('còn 3 ngày', notification.message)
        self.assertEqual(mail.outbox[0].to, ['student@example.com'])
        self.assertIn(f'http://portal.test{link}', mail.outbox[0].body)

    def test_running_again_does_not_remind_twice(self):
        self.remind()
        self.assertEqual(self.remind().count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_extended_deadline_is_reminded_again(self):
        self.remind()
        self.set_deadline(2)
        self.assertEqual(self.remind().count(), 2)

    def test_only_deadlines_inside_the_window(self):
        for days, expected in ((4, 0), (-1, 0), (0, 1)):
            with self.subTest(days=days):
                self.set_deadline(days)
                self.assertEqual(self.remind().count(), expected)
        self.assertIn('hết hạn hôm nay', self.remind().get().message)

    def test_skips_applied_and_hidden_jobs(self):
        application = Application.objects.create(student=self.student, job=self.job)
        self.assertFalse(self.remind().exists())

        application.delete()
        self.job.is_active = False
        self.job.save()
        self.assertFalse(self.remind().exists())

    def test_email_opt_out_keeps_web_reminder(self):
        self.student.email_notifications = False
        self.student.save()
        self.assertEqual(self.remind().count(), 1)
        self.assertEqual(mail.outbox, [])

    def test_dry_run_changes_nothing(self):
        self.assertFalse(self.remind(dry_run=True).exists())
        self.saved.refresh_from_db()
        self.assertIsNone(self.saved.reminded_deadline)

    def test_saved_page_marks_deadline_for_badge(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse('jobs:saved_jobs'))
        self.assertContains(response, f'data-deadline="{self.job.deadline:%Y-%m-%d}"')
