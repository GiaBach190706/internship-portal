"""Xác nhận email khi đăng ký, quên mật khẩu, đổi mật khẩu."""
import re
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from jobs.models import Category

from . import verification

User = get_user_model()
PASSWORD = 'Safe-password-2026'
NEW_PASSWORD = 'Another-safe-pass-2027'


def registration_data(**overrides):
    data = {
        'username': 'student1',
        'email': 'student1@example.com',
        'role': User.Role.STUDENT,
        'full_name': 'Nguyen Van A',
        'school': 'Dai hoc A',
        'field_of_study': 'Cong nghe thong tin',
        'interested_categories': [Category.objects.get(slug='marketing').pk],
        'password1': PASSWORD,
        'password2': PASSWORD,
    }
    data.update(overrides)
    return data


def link_in(message, pattern):
    return re.search(r'http://testserver(' + pattern + r')', message.body).group(1)


@override_settings(REQUIRE_EMAIL_VERIFICATION=True)
class EmailVerificationTests(TestCase):
    def register(self, **overrides):
        return self.client.post(reverse('accounts:register'), registration_data(**overrides))

    def test_registration_sends_verification_email_and_does_not_log_in(self):
        response = self.register()

        self.assertRedirects(response, reverse('accounts:verification_sent'))
        user = User.objects.get(username='student1')
        self.assertFalse(user.email_verified)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(mail.outbox[0].to, ['student1@example.com'])
        self.assertIn('Xác nhận email', mail.outbox[0].subject)

        page = self.client.get(reverse('accounts:verification_sent'))
        self.assertContains(page, 'student1@example.com')

    def test_unverified_user_cannot_log_in(self):
        self.register()
        response = self.client.post(
            reverse('accounts:login'),
            {'username': 'student1', 'password': PASSWORD},
        )
        self.assertContains(response, 'Tài khoản chưa được kích hoạt')
        self.assertContains(response, reverse('accounts:verification_sent'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_wrong_password_does_not_reveal_unverified_state(self):
        self.register()
        response = self.client.post(
            reverse('accounts:login'),
            {'username': 'student1', 'password': 'wrong-password'},
        )
        self.assertNotContains(response, 'chưa được kích hoạt')

    def test_link_activates_account_and_works_only_once(self):
        self.register()
        verify_url = link_in(mail.outbox[0], r'/verify-email/\S+/')

        response = self.client.get(verify_url)
        self.assertRedirects(response, reverse('accounts:onboarding'))
        self.assertTrue(User.objects.get(username='student1').email_verified)

        self.client.logout()
        response = self.client.get(verify_url)
        self.assertRedirects(response, reverse('accounts:login'))

        response = self.client.post(
            reverse('accounts:login'),
            {'username': 'student1', 'password': PASSWORD},
        )
        self.assertEqual(response.status_code, 302)

    def test_tampered_link_is_rejected(self):
        self.register()
        verify_url = link_in(mail.outbox[0], r'/verify-email/\S+/')
        response = self.client.get(verify_url.replace(':', 'x', 1))
        self.assertContains(response, 'Link xác nhận không hợp lệ', status_code=400)

    @override_settings(EMAIL_VERIFICATION_TIMEOUT=60)
    def test_expired_link_offers_a_new_one(self):
        self.register()
        verify_url = link_in(mail.outbox[0], r'/verify-email/\S+/')
        later = timezone.now() + timedelta(minutes=5)

        with mock.patch('django.core.signing.time.time', return_value=later.timestamp()):
            response = self.client.get(verify_url)

        self.assertContains(response, 'đã hết hạn', status_code=400)
        self.assertContains(response, 'Gửi link mới', status_code=400)
        self.assertFalse(User.objects.get(username='student1').email_verified)

    def test_resend_has_cooldown(self):
        self.register()
        self.client.post(reverse('accounts:resend_verification'))
        self.assertEqual(len(mail.outbox), 1)

        session = self.client.session
        session[verification.SESSION_SENT_AT] = timezone.now().timestamp() - 120
        session.save()
        self.client.post(reverse('accounts:resend_verification'))
        self.assertEqual(len(mail.outbox), 2)

    def test_email_failure_still_creates_account_and_allows_resend(self):
        with mock.patch('accounts.verification.send_mail', side_effect=OSError('SMTP down')):
            with self.assertLogs('accounts.verification', level='ERROR'):
                response = self.register()

        self.assertRedirects(response, reverse('accounts:verification_sent'))
        self.assertTrue(User.objects.filter(username='student1').exists())

    def test_duplicate_email_is_rejected_case_insensitively(self):
        User.objects.create_user('someone', email='Student1@Example.com', password=PASSWORD)
        response = self.register()
        self.assertContains(response, 'Email này đã được dùng')
        self.assertFalse(User.objects.filter(username='student1').exists())

    def test_stale_unverified_account_releases_its_email(self):
        stale = User.objects.create_user('squatter', email='student1@example.com', password=PASSWORD)
        stale.email_verified = False
        stale.date_joined = timezone.now() - timedelta(days=2)
        stale.save()

        response = self.register()
        self.assertRedirects(response, reverse('accounts:verification_sent'))
        self.assertFalse(User.objects.filter(username='squatter').exists())

    def test_recent_unverified_account_still_holds_its_email(self):
        pending = User.objects.create_user('pending', email='student1@example.com', password=PASSWORD)
        pending.email_verified = False
        pending.save()

        response = self.register()
        self.assertContains(response, 'Email này đã được dùng')

    def test_existing_and_admin_created_accounts_are_verified(self):
        user = User.objects.create_user('old', email='old@example.com', password=PASSWORD)
        self.assertTrue(user.email_verified)


class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('student', email='student@example.com', password=PASSWORD)

    def request_reset(self, email):
        return self.client.post(reverse('accounts:password_reset'), {'email': email})

    def test_login_page_links_to_password_reset(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertContains(response, reverse('accounts:password_reset'))

    def test_reset_flow_sets_new_password(self):
        response = self.request_reset('STUDENT@example.com')
        self.assertRedirects(response, reverse('accounts:password_reset_done'))
        self.assertEqual(mail.outbox[0].to, ['student@example.com'])
        self.assertIn('60 phút', mail.outbox[0].body)

        url = link_in(mail.outbox[0], r'/password/reset/\S+/\S+/')
        response = self.client.get(url, follow=True)
        form_url = response.redirect_chain[-1][0]
        self.assertContains(response, 'Đặt mật khẩu mới')

        response = self.client.post(
            form_url,
            {'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD},
        )
        self.assertRedirects(response, reverse('accounts:login'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))

        # Link chỉ dùng một lần.
        response = self.client.get(url, follow=True)
        self.assertContains(response, 'không còn hiệu lực')

    def test_unknown_email_gets_the_same_response_and_no_mail(self):
        response = self.request_reset('nobody@example.com')
        self.assertRedirects(response, reverse('accounts:password_reset_done'))
        self.assertEqual(mail.outbox, [])

    def test_accounts_without_usable_password_are_skipped(self):
        self.user.set_unusable_password()
        self.user.save()
        self.request_reset('student@example.com')
        self.assertEqual(mail.outbox, [])

    @override_settings(REQUIRE_EMAIL_VERIFICATION=False)
    def test_unverified_old_accounts_can_log_in_when_verification_is_off(self):
        self.user.email_verified = False
        self.user.save()
        response = self.client.post(
            reverse('accounts:login'), {'username': 'student', 'password': PASSWORD},
        )
        self.assertEqual(response.status_code, 302)

    def test_resetting_password_also_verifies_email(self):
        self.user.email_verified = False
        self.user.save()
        self.request_reset('student@example.com')
        url = link_in(mail.outbox[0], r'/password/reset/\S+/\S+/')
        response = self.client.get(url, follow=True)
        self.client.post(
            response.redirect_chain[-1][0],
            {'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD},
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.email_verified)

    def test_email_failure_is_logged_not_raised(self):
        # Django tự bắt lỗi gửi mail của PasswordResetForm và ghi log.
        with mock.patch('django.core.mail.EmailMultiAlternatives.send', side_effect=OSError('down')):
            with self.assertLogs('django.contrib.auth', level='ERROR'):
                response = self.request_reset('student@example.com')
        self.assertRedirects(response, reverse('accounts:password_reset_done'))


class PasswordChangeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('student', email='student@example.com', password=PASSWORD)

    def test_requires_login(self):
        response = self.client.get(reverse('accounts:password_change'))
        self.assertEqual(response.status_code, 302)

    def test_change_password_keeps_user_logged_in(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('accounts:password_change'), {
            'old_password': PASSWORD,
            'new_password1': NEW_PASSWORD,
            'new_password2': NEW_PASSWORD,
        })
        self.assertRedirects(response, reverse('accounts:password_change'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
        self.assertIn('_auth_user_id', self.client.session)

    def test_wrong_old_password_is_rejected(self):
        self.client.force_login(self.user)
        self.client.post(reverse('accounts:password_change'), {
            'old_password': 'wrong',
            'new_password1': NEW_PASSWORD,
            'new_password2': NEW_PASSWORD,
        })
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))
