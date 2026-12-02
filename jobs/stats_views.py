"""Trang Thống kê thị trường (/thong-ke/) và file CSV cho báo cáo. Ai cũng xem được, không cần đăng nhập."""
import csv

from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from accounts.models import StudentProfile, User

from . import stats
from .models import Category


def stats_filters(request):
    """(lĩnh vực, tỉnh/thành) từ query string; giá trị lạ thì bỏ qua."""
    category = Category.objects.filter(slug=request.GET.get('category', '').strip()).first()
    province = request.GET.get('location', '').strip()
    if province not in stats.province_choices():
        province = ''
    return category, province


def market_stats(request):
    category, province = stats_filters(request)
    data = stats.market_stats(category, province)
    gaps = stats.applicant_gaps(category, province)
    profile = None
    if request.user.is_authenticated and request.user.role == User.Role.STUDENT:
        profile = StudentProfile.objects.filter(user=request.user).first()
    charts = {
        'categories': [[row['name'], row['count'], row['slug']] for row in data['categories']],
        'salaryBuckets': [[row['label'], row['count']] for row in data['salary_buckets']],
        'locations': [[row['name'], row['count']] for row in data['locations']],
        'experience': [[row['label'], row['count']] for row in data['experience']],
        'education': [[row['label'], row['count']] for row in data['education']],
        'jobTypes': [[row['label'], row['count']] for row in data['job_types']],
    }
    return render(request, 'jobs/market_stats.html', {
        'stats': data,
        'gaps': gaps,
        'charts': charts,
        'personal': stats.personal_comparison(profile, category) if profile else None,
        'is_student': request.user.is_authenticated and request.user.role == User.Role.STUDENT,
        'categories': Category.objects.order_by('name'),
        'provinces': stats.province_choices(),
        'selected_category': category,
        'selected_province': province,
        'query': request.GET.urlencode(),
    })


def market_stats_csv(request):
    category, province = stats_filters(request)
    data = stats.market_stats(category, province)
    gaps = stats.applicant_gaps(category, province)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="thong-ke-thi-truong.csv"'
    response.write('﻿')  # BOM để Excel nhận đúng tiếng Việt
    writer = csv.writer(response)
    scope = f'{category.name if category else "Mọi lĩnh vực"} · {province or "Toàn quốc"}'
    writer.writerow(['Thống kê thị trường thực tập - Internship Portal', scope, timezone.localdate().strftime('%d/%m/%Y')])
    writer.writerow([])
    writer.writerow(['Mục', 'Tên', 'Số lượng', 'Tỉ lệ (%)', 'Ghi chú'])

    real = 'Dữ liệu thật'
    overview = data['overview']
    for label, value in (
        ('Tổng số tin', overview['total']), ('Tin còn hạn nộp', overview['open']),
        ('Số công ty', overview['companies']), ('Tin thực tập', overview['internships']),
        ('Tin có ghi lương', overview['with_salary']), ('Tin yêu cầu chứng chỉ', overview['with_certificate']),
    ):
        writer.writerow(['Tổng quan', label, value, '', real])
    for row in data['categories']:
        writer.writerow(['Ngành tuyển nhiều nhất', row['name'], row['count'], row['share'], real])
    for row in data['salary_by_category']:
        writer.writerow([
            'Lương theo ngành (triệu/tháng)', row['name'], row['count'], '',
            f'Trung vị {row["median"]}; một nửa số tin trong khoảng {row["p25"]} - {row["p75"]}',
        ])
    for row in data['salary_buckets']:
        writer.writerow(['Phân bố lương', row['label'], row['count'], row['share'], real])
    for row in data['locations']:
        writer.writerow(['Địa điểm', row['name'], row['count'], row['share'], real])
    for row in data['skills']:
        writer.writerow(['Kỹ năng được yêu cầu', row['name'], row['count'], row['share'], row['group']])
    for row in data['certificates']:
        note = f'Mức hay yêu cầu: {row["common_level"]}' if row['common_level'] else ''
        writer.writerow(['Chứng chỉ được yêu cầu', row['label'], row['count'], row['share'], note])
    for key, label in (('experience', 'Kinh nghiệm'), ('education', 'Trình độ'), ('job_types', 'Hình thức')):
        for row in data[key]:
            writer.writerow([f'Yêu cầu: {label}', row['label'], row['count'], row['share'], real])

    overall = gaps['overall']
    source = f'{overall["sample"]}/{overall["applications"]} đơn từ CV mô phỏng'
    writer.writerow([])
    writer.writerow(['Ứng viên thường thiếu gì', 'Số đơn được phân tích', overall['applications'], '', source])
    writer.writerow(['Ứng viên thường thiếu gì', 'Mức đáp ứng yêu cầu trung bình', '', overall['coverage'], source])
    for row in overall['skills'] + overall['soft_skills']:
        writer.writerow([
            'Kỹ năng ứng viên thiếu', row['name'], f'{row["missing"]}/{row["required"]} đơn', row['rate'], source,
        ])
    for row in overall['certificates']:
        writer.writerow([
            'Chứng chỉ ứng viên thiếu', row['label'], f'{row["missing"] + row["low"]}/{row["required"]} đơn',
            row['rate'], f'{row["low"]} đơn có chứng chỉ nhưng chưa đủ mức; {source}',
        ])
    for row in gaps['categories']:
        top = ', '.join(f'{item["name"]} ({item["rate"]}%)' for item in row['skills'][:3])
        writer.writerow([
            'Thiếu theo ngành', row['name'], f'{row["applications"]} đơn', row['coverage'],
            f'Mức đáp ứng trung bình; hay thiếu: {top}',
        ])
    return response
