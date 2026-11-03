# Internship Portal

Nền tảng quản lý tuyển dụng và thực tập cho sinh viên. Giao diện hiện tại dùng HTML thuần cho xác thực, tìm kiếm/lọc việc làm và quản lý tin của nhà tuyển dụng; Django Admin được dùng để quản lý dữ liệu.

## Yêu cầu

- Python 3.10 trở lên
- Windows PowerShell

## Cài đặt và chạy local

Mở PowerShell tại thư mục dự án và chạy:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Mở `http://127.0.0.1:8000/admin/` và đăng nhập bằng tài khoản superuser vừa tạo.

### Cấu hình môi trường

Project đọc `SECRET_KEY`, `DEBUG` và `ALLOWED_HOSTS` từ file `.env` ở thư mục gốc. Hãy sao chép `.env.example` thành `.env`; giá trị `DEBUG=True` và host local được dùng nếu chưa cấu hình. Trước khi triển khai, đặt secret ngẫu nhiên riêng, `DEBUG=False` và danh sách host thực tế. Không commit `.env`.

### Dữ liệu demo và kiểm thử

```powershell
python manage.py seed_demo_data
python manage.py seed_demo_data --employers 5 --students 30 --jobs 100 --applications 200
python manage.py test
```

`seed_demo_data` chỉ chạy khi `DEBUG=True`, có thể chạy lặp lại và in ra tài khoản mẫu cùng mật khẩu. Dữ liệu demo dùng các username `demo_employer_001`, `demo_student_001` và mật khẩu `DemoPass123!`.

## Đăng ký và xác thực

- Mở `http://127.0.0.1:8000/register/` để đăng ký vai trò sinh viên hoặc nhà tuyển dụng. Tài khoản admin chỉ được tạo bởi quản trị viên.
- Sinh viên nhập họ tên, trường và ngành; nhà tuyển dụng nhập tên công ty để tự tạo hồ sơ công ty.
- Đăng nhập tại `http://127.0.0.1:8000/login/`. Sinh viên được chuyển đến danh sách việc làm, nhà tuyển dụng đến trang quản lý tin của mình.
- Dùng nút Đăng xuất trên thanh menu. Trang theo vai trò khác sẽ trả về lỗi 403.

## Quản lý tin tuyển dụng

- Nhà tuyển dụng quản lý tin của công ty mình tại `http://127.0.0.1:8000/jobs/manage/`.
- Có thể thêm, sửa hoặc xóa tin; thao tác xóa yêu cầu xác nhận. Tin mới không nhận hạn nộp đã qua.
- Tại cùng trang, nhà tuyển dụng có thể ẩn/hiện tin của công ty mình; tin quá hạn cần được sửa hạn nộp trước khi hiện lại.
- Nhà tuyển dụng chỉ truy cập được tin thuộc công ty của mình; đường dẫn đến tin của công ty khác trả về 404.

## Hồ sơ công ty

- Nhà tuyển dụng cập nhật tên, mô tả, website, địa điểm, địa chỉ và quy mô tại `/company/edit/`.
- Trang công khai `/companies/<id>/` hiển thị thông tin công ty và các tin đang hiển thị, chưa quá hạn; trang cho phép khách chưa đăng nhập xem và phân trang 10 tin.
- Từ trang danh sách/chi tiết tin, chọn tên công ty để mở trang hồ sơ công khai.

### Tự động đóng tin hết hạn

Chạy lệnh thủ công:

```powershell
python manage.py close_expired_jobs
```

Lệnh chỉ đóng các tin đang hiển thị đã quá hạn; có thể chạy lặp lại an toàn và báo số tin đã đóng. Khi triển khai, có thể đặt lịch chạy định kỳ bằng cron, ví dụ mỗi ngày lúc 00:10: `10 0 * * * /path/to/venv/bin/python /path/to/project/manage.py close_expired_jobs`.

## Ngành nghề, kỹ năng và hồ sơ

- Tin tuyển dụng có ngành nghề, loại công việc, hình thức làm việc, mức phụ cấp/lương, kỹ năng yêu cầu và trạng thái hiển thị. Nhà tuyển dụng chọn các thông tin này trong form thêm/sửa tin.
- Sinh viên có thể chọn kỹ năng khi đăng ký hoặc cập nhật hồ sơ tại `/profile/`, đồng thời chọn ngành nghề quan tâm.
- Trang `/jobs/` hỗ trợ lọc theo ngành nghề, loại công việc và tìm kiếm theo tiêu đề, mô tả, yêu cầu, địa điểm hoặc công ty.
- Migration thêm sẵn ngành nghề Công nghệ thông tin, Marketing, Kế toán, Thiết kế, Kinh doanh cùng kỹ năng Python, Django, SQL, Excel và Tiếng Anh. Dữ liệu kỹ năng văn bản cũ của hồ sơ được chuyển thành quan hệ kỹ năng; ngành học cũ được giữ lại trong `field_of_study`.

## Tính năng dành cho sinh viên

- Hồ sơ tại `/profile/` cho phép cập nhật họ tên, trường, ngành học, kỹ năng, ngành nghề quan tâm và CV. CV chỉ nhận PDF/DOC/DOCX, tối đa 5 MB, lưu trong `media/resumes/`.
- Danh sách tại `/jobs/` chỉ hiển thị tin đang hoạt động và chưa hết hạn; hỗ trợ từ khóa, lọc kết hợp theo ngành, loại công việc, hình thức, địa điểm, kỹ năng, sắp xếp và phân trang 10 tin/trang.
- Mở `/jobs/<id>/` để xem chi tiết. Ứng tuyển yêu cầu CV đã có trong hồ sơ; một sinh viên chỉ có thể nộp một đơn cho mỗi tin.
- `/applications/` chỉ hiển thị đơn của sinh viên đang đăng nhập. Đơn ở trạng thái “Đã nộp” có thể rút; trạng thái được giữ lại là “Đã rút”.

## Quyền truy cập các trang

| Trang/view | Quyền truy cập |
|---|---|
| `/`, `/register/`, `/login/` | Khách và tài khoản đã đăng nhập (điều hướng phù hợp) |
| `/logout/` | POST; khách hoặc tài khoản đã đăng nhập |
| `/profile/`, `/jobs/`, `/jobs/<id>/`, `/jobs/<id>/apply/`, `/applications/`, `/applications/<id>/withdraw/` | Sinh viên |
| `/jobs/manage/` và thêm/sửa/xóa tin | Nhà tuyển dụng; chỉ thao tác tin của công ty mình |
| `/jobs/manage/<job_id>/applications/` | Nhà tuyển dụng sở hữu tin hoặc admin |
| `/jobs/manage/applications/<id>/` và tải CV | Nhà tuyển dụng sở hữu tin hoặc admin |
| `/admin/` | Tài khoản có quyền truy cập Django Admin (staff/superuser) |

## Quản lý đơn ứng tuyển cho nhà tuyển dụng

- Tại `/jobs/manage/`, chọn “Xem đơn” để xem ứng viên của từng tin; có thể lọc theo trạng thái, sắp xếp ngày nộp và chuyển trang.
- Trang chi tiết đơn hiển thị hồ sơ, kỹ năng và thư giới thiệu. Nhà tuyển dụng của tin hoặc quản trị viên có thể cập nhật ghi chú nội bộ và đổi trạng thái theo luồng: Đã nộp → Đang xét/Chấp nhận/Từ chối; Đang xét → Chấp nhận/Từ chối. Trạng thái kết thúc và đơn đã rút không thể đổi.
- Ghi chú nội bộ chỉ hiển thị cho người quản lý đơn, không hiển thị ở trang đơn của sinh viên. Sinh viên thấy thời điểm cập nhật trạng thái mới nhất.
- CV được tải qua endpoint có kiểm tra quyền: chỉ nhà tuyển dụng của tin hoặc quản trị viên (superuser hoặc vai trò “Quản trị viên”) được tải. Không phục vụ thư mục `media/` trực tiếp; `MEDIA_ROOT` vẫn lưu file CV trong `media/resumes/`.

### Sơ đồ quan hệ dữ liệu

```text
User (sinh viên) 1 ── 1 StudentProfile
StudentProfile   * ── * Skill
StudentProfile   * ── 0..1 Category (ngành nghề quan tâm)

User (nhà tuyển dụng) 1 ── 1 Company
Company          1 ── * Job
Category         1 ── * Job (tin cũ có thể chưa phân loại)
Job              * ── * Skill
Job              1 ── * Application
Student (User)   1 ── * Application
```

## Ứng dụng và dữ liệu

- `accounts`: tài khoản với vai trò sinh viên, nhà tuyển dụng hoặc quản trị viên; hồ sơ sinh viên và CV.
- `jobs`: công ty và tin tuyển dụng, gồm tiêu đề, mô tả, yêu cầu, địa điểm và hạn nộp.
- `applications`: đơn ứng tuyển, mặc định ở trạng thái “Đã nộp”; mỗi sinh viên chỉ có thể nộp một đơn cho mỗi tin tuyển dụng.

SQLite được cấu hình sẵn trong `settings.py`. CV tải lên được lưu trong thư mục `media/resumes/`.

## Vai trò quản trị

Tài khoản superuser có quyền truy cập Django Admin. Trường vai trò của tài khoản được quản lý riêng; chọn “Quản trị viên” để đánh dấu vai trò nghiệp vụ, hoặc tạo superuser để cấp quyền quản trị hệ thống.
