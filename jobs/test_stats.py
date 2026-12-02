"""Test chứng chỉ trong tin, trang Thống kê thị trường, phân tích "ứng viên thiếu gì" và CV mẫu."""
import os
import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.cv_parser import RuleCVParser
from accounts.models import StudentProfile
from applications.models import Application

from . import stats
from .certificates import Certificate, find_certificates, meets
from .models import Category, Company, Job, JobCertificate, Skill
from .sample_cvs import build_samples, cv_sections

User = get_user_model()


def codes(text):
    return {(cert.code, cert.level) for cert in find_certificates(text)}


class CertificateDetectionTests(TestCase):
    def test_reads_scores_and_levels(self):
        self.assertEqual(codes('Tiếng Anh tốt (IELTS từ 6.0 hoặc tương đương)'), {('ielts', 6.0)})
        self.assertEqual(codes('TOEIC 650+'), {('toeic', 650)})
        self.assertEqual(codes('Có tiếng Nhật từ N3 trở lên'), {('jlpt', 3)})
        self.assertEqual(codes('Tiếng Trung HSK4'), {('hsk', 4)})
        self.assertEqual(codes('Có chứng chỉ tiếng Anh tương đương B2 trở lên'), {('english_cefr', 4)})
        self.assertEqual(codes('Ưu tiên IELTS/TOEIC'), {('ielts', None), ('toeic', None)})

    def test_keyword_certificates(self):
        self.assertEqual(codes('Có bằng lái xe máy'), {('driving', None)})
        self.assertEqual(codes('Ưu tiên có MOS Excel'), {('mos', None)})
        self.assertEqual(codes('Có chứng chỉ hành nghề kế toán (CPA Việt Nam)'), {('cpa', None)})

    def test_ignores_lookalikes(self):
        # CPA ở đây là chỉ số quảng cáo, 2026 không phải điểm IELTS.
        self.assertEqual(codes('Hiểu các chỉ số CPA, CTR, CPC của quảng cáo'), set())
        self.assertEqual(codes('IELTS năm 2026'), {('ielts', None)})
        self.assertEqual(codes('Ứng dụng công nghệ thông tin vào công việc'), set())

    def test_english_requirements_accept_equivalent_certificates(self):
        ielts_6 = Certificate('ielts', 6.0)
        self.assertEqual(meets(ielts_6, [Certificate('toeic', 800)]), 'ok')
        self.assertEqual(meets(ielts_6, [Certificate('ielts', 6.5)]), 'ok')
        self.assertEqual(meets(ielts_6, [Certificate('toeic', 500)]), 'low')
        self.assertEqual(meets(ielts_6, [Certificate('hsk', 5)]), 'missing')
        self.assertEqual(meets(Certificate('toeic', None), [Certificate('english_cefr', 3)]), 'ok')

    def test_other_levels(self):
        self.assertEqual(meets(Certificate('jlpt', 3), [Certificate('jlpt', 2)]), 'ok')
        self.assertEqual(meets(Certificate('jlpt', 3), [Certificate('jlpt', 4)]), 'low')
        self.assertEqual(meets(Certificate('hsk', 4), [Certificate('hsk', 3)]), 'low')
        self.assertEqual(meets(Certificate('driving'), [Certificate('driving')]), 'ok')
        self.assertEqual(meets(Certificate('driving'), []), 'missing')

    def test_cv_parser_reports_professional_certificates(self):
        data = RuleCVParser().parse(
            'Nguyễn Văn A\nHỌC VẤN\nĐại học Kinh tế Quốc dân\nKỸ NĂNG\nExcel\nCHỨNG CHỈ\n'
            'TOEIC 750\nACCA (F1 - F3)\nBằng lái xe máy A1\n'
        )
        self.assertIn('TOEIC 750', data.certificates)
        self.assertIn('ACCA', data.certificates)
        self.assertTrue(any(cert.startswith('Bằng lái xe') for cert in data.certificates))


class CVMajorTests(TestCase):
    def test_major_is_not_taken_from_school_name(self):
        data = RuleCVParser().parse(
            'Trần Thị B\nHỌC VẤN\nTrường Đại học Công nghệ Thông tin - ĐHQG TP.HCM (2022 - nay)\n'
            'Chuyên ngành: Thiết kế đồ họa\nSinh viên năm 4\n'
        )
        self.assertEqual(data.school, 'Trường Đại học Công nghệ Thông tin - ĐHQG TP.HCM')
        self.assertEqual(data.field_of_study, 'Thiết kế đồ họa')

    def test_major_without_label(self):
        data = RuleCVParser().parse('HỌC VẤN\nHọc viện Công nghệ Bưu chính Viễn thông\nKế toán, khóa 2022\n')
        self.assertEqual(data.field_of_study, 'Kế toán')


class StatsDataMixin:
    @classmethod
    def setUpTestData(cls):
        cls.employer = User.objects.create_user('employer_stats', password='x', role=User.Role.EMPLOYER)
        cls.company = Company.objects.create(employer=cls.employer, name='Công ty Thống kê')
        cls.marketing = Category.objects.get(slug='marketing')
        cls.it = Category.objects.get(slug='cong-nghe-thong-tin')
        cls.seo = Skill.objects.get(name='SEO')
        cls.canva = Skill.objects.get(name='Canva')
        cls.python = Skill.objects.get(name='Python')
        deadline = timezone.localdate() + timedelta(days=20)
        cls.jobs = []
        for index in range(4):
            job = Job.objects.create(
                company=cls.company, category=cls.marketing, title=f'Thực tập Marketing {index}',
                description='Mô tả', requirements='Biết SEO, Canva. IELTS 6.0 trở lên.',
                location='Hà Nội' if index < 3 else 'Hà Nội, TP. Hồ Chí Minh', deadline=deadline,
                salary_min=8_000_000, salary_max=12_000_000, job_type='internship',
            )
            job.skills.add(cls.seo, cls.canva)
            cls.jobs.append(job)
        cls.it_job = Job.objects.create(
            company=cls.company, category=cls.it, title='Thực tập Python', description='Mô tả',
            requirements='Python', location='Đà Nẵng', deadline=deadline,
        )
        cls.it_job.skills.add(cls.python)
        call_command('extract_job_certificates', stdout=open(tempfile.mktemp(), 'w', encoding='utf-8'))

        cls.student = User.objects.create_user('student_stats', password='x', role=User.Role.STUDENT)
        cls.profile = StudentProfile.objects.create(
            user=cls.student, full_name='Sinh viên A', school='ĐH A', field_of_study='Marketing',
            certificates='TOEIC 500',
        )
        cls.profile.skills.add(cls.canva)
        cls.profile.interested_categories.add(cls.marketing)
        for job in cls.jobs:
            Application.objects.create(student=cls.student, job=job)


class MarketStatsTests(StatsDataMixin, TestCase):
    def test_extract_command_stores_job_certificates(self):
        self.assertEqual(JobCertificate.objects.filter(code='ielts', level=6.0).count(), 4)
        self.assertFalse(JobCertificate.objects.filter(job=self.it_job).exists())

    def test_job_form_keeps_certificates_in_sync(self):
        self.client.force_login(self.employer)
        response = self.client.post(reverse('jobs:job_update', args=[self.it_job.pk]), {
            'title': 'Thực tập Python', 'description': 'Mô tả', 'requirements': 'Python, tiếng Nhật N2',
            'category': self.it.pk, 'job_type': 'internship', 'work_mode': 'onsite', 'location': 'Đà Nẵng',
            'deadline': (timezone.localdate() + timedelta(days=5)).isoformat(),
            'experience': 'none', 'education': 'none',
        })
        self.assertEqual(response.status_code, 302, getattr(response, 'context', None) and response.context['form'].errors)
        self.assertEqual(
            list(JobCertificate.objects.filter(job=self.it_job).values_list('code', 'level')), [('jlpt', 2.0)],
        )

    def test_market_numbers(self):
        data = stats.compute_market_stats()
        overview = data['overview']
        self.assertEqual(overview['total'], Job.objects.filter(is_active=True).count())
        self.assertGreaterEqual(overview['internships'], 4)
        names = {row['name']: row for row in data['locations']}
        self.assertGreaterEqual(names['TP. Hồ Chí Minh']['count'], 1)  # tin nhiều nơi được đếm cho từng nơi
        ielts = next(row for row in data['certificates'] if row['code'] == 'ielts')
        self.assertEqual(ielts['common_level'], '6.0')

    def test_filters(self):
        data = stats.compute_market_stats(self.marketing, 'Hà Nội')
        self.assertEqual(data['overview']['total'], Job.objects.filter(
            is_active=True, category=self.marketing, location__icontains='Hà Nội').count())
        self.assertEqual(data['skills'][0]['share'], 100)

    def test_page_is_public(self):
        response = self.client.get(reverse('market_stats'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Thống kê thị trường thực tập')
        self.assertContains(response, 'Ứng viên thường thiếu gì?')
        self.assertContains(response, 'Đăng nhập</a> bằng tài khoản sinh viên')
        self.assertNotContains(response, 'So sánh hồ sơ của bạn')

    def test_unknown_filters_are_ignored(self):
        response = self.client.get(reverse('market_stats'), {'category': 'khong-co', 'location': '<script>'})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context['selected_category'])
        self.assertEqual(response.context['selected_province'], '')

    def test_student_sees_personal_comparison(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse('market_stats'))
        self.assertContains(response, 'So sánh hồ sơ của bạn với ngành Marketing')
        personal = response.context['personal']
        skills = {skill['name']: skill['has'] for skill in personal['skills']}
        self.assertEqual(skills, {'SEO': False, 'Canva': True})
        ielts = next(cert for cert in personal['certificates'] if cert['code'] == 'ielts')
        self.assertEqual(ielts['status'], 'low')  # TOEIC 500 chưa tương đương IELTS 6.0

    def test_employer_gets_no_personal_box(self):
        self.client.force_login(self.employer)
        response = self.client.get(reverse('market_stats'))
        self.assertIsNone(response.context['personal'])

    def test_csv_export(self):
        response = self.client.get(reverse('market_stats_csv'), {'category': 'marketing'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment', response['Content-Disposition'])
        content = response.content.decode('utf-8')
        self.assertTrue(content.startswith('﻿'))
        self.assertIn('Kỹ năng ứng viên thiếu', content)
        self.assertIn('Marketing', content)


class ApplicantGapTests(StatsDataMixin, TestCase):
    def test_gap_rates(self):
        gaps = stats.compute_applicant_gaps()
        overall = gaps['overall']
        self.assertEqual(overall['applications'], 4)
        self.assertEqual(overall['sample'], 0)
        seo = next(row for row in overall['skills'] if row['name'] == 'SEO')
        self.assertEqual((seo['missing'], seo['required'], seo['rate']), (4, 4, 100))
        self.assertFalse(any(row['name'] == 'Canva' for row in overall['skills']))
        ielts = next(row for row in overall['certificates'] if row['code'] == 'ielts')
        self.assertEqual((ielts['required'], ielts['missing'], ielts['low']), (4, 0, 4))
        # 3 yêu cầu mỗi đơn (SEO, Canva, IELTS), đáp ứng 1 -> 33%.
        self.assertEqual(overall['coverage'], 33)
        self.assertEqual(gaps['categories'], [])  # dưới MIN_GAP_APPLICATIONS đơn thì chưa kết luận theo ngành

    def test_withdrawn_applications_are_excluded(self):
        Application.objects.filter(job=self.jobs[0]).update(status=Application.Status.WITHDRAWN)
        self.assertEqual(stats.compute_applicant_gaps()['overall']['applications'], 3)


class SampleCVTests(TestCase):
    def test_samples_are_deterministic_and_balanced(self):
        first, second = build_samples(16), build_samples(16)
        self.assertEqual([sample.full_name for sample in first], [sample.full_name for sample in second])
        self.assertEqual(len({sample.category_slug for sample in first}), 8)
        self.assertTrue(all(sample.email.endswith('@example.com') for sample in first))
        titles = [title for title, _ in cv_sections(first[0])]
        self.assertIn('HỌC VẤN', titles)

    def test_seed_and_delete_command(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        output = open(tempfile.mktemp(), 'w', encoding='utf-8')
        self.addCleanup(output.close)
        with override_settings(MEDIA_ROOT=media):
            company = Company.objects.create(
                employer=User.objects.create_user('employer_seed', role=User.Role.EMPLOYER), name='Công ty',
            )
            deadline = timezone.localdate() + timedelta(days=10)
            for category in Category.objects.all():
                for index in range(6):
                    Job.objects.create(
                        company=company, category=category, title=f'Tin {index}', description='-',
                        requirements='Excel', location='Hà Nội', deadline=deadline,
                    )
            call_command('seed_sample_cvs', count=8, stdout=output)
            users = User.objects.filter(username__startswith=stats.SAMPLE_STUDENT_PREFIX)
            self.assertEqual(users.count(), 8)
            self.assertFalse(any(user.has_usable_password() for user in users))
            profiles = StudentProfile.objects.filter(user__in=users)
            self.assertTrue(all(profile.resume for profile in profiles))
            self.assertTrue(all(profile.cv_analysis.status == 'ok' for profile in profiles))
            applications = Application.objects.filter(student__in=users)
            self.assertTrue(24 <= applications.count() <= 40)
            self.assertEqual(stats.compute_applicant_gaps()['overall']['sample'], applications.count())
            stored = [profile.resume.path for profile in profiles]

            export = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, export, ignore_errors=True)
            call_command('export_sample_cvs', export, stdout=output)
            with open(os.path.join(export, 'danh_sach_cv_mau.csv'), encoding='utf-8-sig') as file:
                self.assertEqual(len(file.read().strip().splitlines()), 9)  # tiêu đề + 8 CV
            exported = [name for _, _, files in os.walk(export) for name in files if name.startswith('00')]
            self.assertEqual(len(exported), 8)

            call_command('seed_sample_cvs', delete=True, stdout=output)
            self.assertFalse(User.objects.filter(username__startswith=stats.SAMPLE_STUDENT_PREFIX).exists())
            self.assertFalse(Application.objects.filter(pk__in=applications.values('pk')).exists())
            self.assertFalse(any(os.path.exists(path) for path in stored))
