from pathlib import Path

from django.core.management import BaseCommand, CommandError

from jobs.models import Job
from jobs.vietjobs import SOURCE, Importer, default_deadline_range, delete_imported, parse_date


class Command(BaseCommand):
    help = (
        'Nhập các tin phù hợp sinh viên (thực tập, bán thời gian/CTV/thời vụ, không cần hoặc dưới 1 năm '
        'kinh nghiệm) từ file VietJobs.csv: https://huggingface.co/datasets/dinhieufam/VietJobs'
    )

    def add_arguments(self, parser):
        start, end = default_deadline_range()
        parser.add_argument('csv_path', help='Đường dẫn tới VietJobs.csv')
        parser.add_argument('--replace', action='store_true', help='Xóa dữ liệu VietJobs đã nhập trước đó rồi nhập lại.')
        parser.add_argument('--limit', type=int, default=None, help='Chỉ nhập tối đa N tin (để thử).')
        parser.add_argument('--deadline-from', default=start.isoformat(), help='Hạn nộp sớm nhất (YYYY-MM-DD).')
        parser.add_argument('--deadline-to', default=end.isoformat(), help='Hạn nộp muộn nhất (YYYY-MM-DD).')
        parser.add_argument('--seed', type=int, default=2026, help='Hạt giống ngẫu nhiên (hạn nộp, tên công ty).')

    def handle(self, *args, **options):
        path = Path(options['csv_path'])
        if not path.is_file():
            raise CommandError(f'Không tìm thấy file: {path}')
        try:
            deadline_from = parse_date(options['deadline_from'])
            deadline_to = parse_date(options['deadline_to'])
        except ValueError:
            raise CommandError('Ngày phải có dạng YYYY-MM-DD.')
        if deadline_from > deadline_to:
            raise CommandError('--deadline-from phải trước --deadline-to.')

        if Job.objects.filter(source=SOURCE).exists():
            if not options['replace']:
                raise CommandError('Đã có dữ liệu VietJobs. Thêm --replace để xóa và nhập lại.')
            deleted = delete_imported()
            self.stdout.write(f'Đã xóa {deleted} tin VietJobs cũ.')

        importer = Importer(deadline_from, deadline_to, seed=options['seed'], limit=options['limit'])
        stats = importer.run(path)

        self.stdout.write(self.style.SUCCESS('Đã nhập dữ liệu VietJobs.'))
        self.stdout.write(f'Số dòng đã đọc: {stats["rows"]}')
        self.stdout.write(f'Tin phù hợp sinh viên đã nhập: {stats["jobs"]}')
        self.stdout.write(f'Công ty mô phỏng: {stats["companies"]}')
        self.stdout.write(f'Liên kết kỹ năng: {stats["skill_links"]}')
        self.stdout.write(f'Tin chưa phân loại lĩnh vực: {stats["uncategorized"]}')
        self.stdout.write(f'Hạn nộp: {deadline_from:%d/%m/%Y} - {deadline_to:%d/%m/%Y}')
