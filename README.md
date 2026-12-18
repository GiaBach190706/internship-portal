# Internship Portal

Website tuyển dụng thực tập và việc làm cho sinh viên, viết bằng Django. Sinh viên tìm việc, lưu tin, xem mức độ phù hợp và nộp đơn kèm CV. Nhà tuyển dụng đăng tin và quản lý ứng viên. Quản trị viên quản lý dữ liệu trong Django Admin.

Dữ liệu việc làm lấy từ bộ dữ liệu thật **VietJobs** (khoảng 15.000 tin phù hợp với sinh viên). Xem mục [Dữ liệu việc làm](#dữ-liệu-việc-làm-vietjobs).

## Công nghệ

- Python 3.10 trở lên, Django 5.2, SQLite
- Giao diện: Bootstrap 5.3, Bootstrap Icons, font Be Vietnam Pro (tải qua CDN), JavaScript thuần (`jobs/static/portal/portal.js`)

## Cài đặt và chạy local

Mở PowerShell tại thư mục dự án:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Mở trang web tại `http://127.0.0.1:8000/`. Trang quản trị nằm ở `http://127.0.0.1:8000/admin/`, đăng nhập bằng tài khoản superuser vừa tạo.

### Cấu hình môi trường

Project đọc `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `SITE_URL` và cấu hình email (xem mục Thông báo và email) từ file `.env`. Nếu chưa cấu hình, project mặc định dùng `DEBUG=True` và host local. Trước khi triển khai, cần đặt secret ngẫu nhiên riêng, `DEBUG=False` và danh sách host thực tế. Không commit file `.env`.

### Chạy nhanh với dữ liệu thật

Các bước ở trên cho một website chạy được nhưng **chưa có tin tuyển dụng nào**: cơ sở dữ liệu (`db.sqlite3`) và file tải lên (`media/`) không nằm trong Git. Muốn có dữ liệu như khi demo (khoảng 15.000 tin thật, công ty mô phỏng, 120 CV mẫu), chạy thêm các lệnh sau sau `migrate` (cần mạng, mất vài phút):

```powershell
curl.exe -L -o VietJobs.csv https://huggingface.co/datasets/dinhieufam/VietJobs/resolve/main/VietJobs.csv
python manage.py import_vietjobs VietJobs.csv          # khoảng 15.000 tin phù hợp sinh viên
python manage.py extract_job_certificates              # dò chứng chỉ yêu cầu (trang Thống kê)
python manage.py seed_sample_cvs                       # 120 sinh viên + CV mẫu + đơn ứng tuyển (dữ liệu mô phỏng)
python manage.py createsuperuser                       # tài khoản quản trị
python manage.py runserver
```

- Hạn nộp của tin được sinh ngẫu nhiên, luôn còn ít nhất 8 tuần tính từ ngày nhập.
- Sinh viên mẫu có tên đăng nhập `sample_sv_001` … `sample_sv_120`, chưa có mật khẩu. Muốn đăng nhập thử bằng một sinh viên mẫu: `python manage.py changepassword sample_sv_008`.
- Email không gửi ra ngoài: thư được lưu thành file trong thư mục `sent_emails/` (xem mục Thông báo và email để gửi qua Gmail).
- Chạy lại `import_vietjobs ... --replace` khi muốn làm mới toàn bộ tin và hạn nộp.

### Chạy trên GitHub Codespaces

Codespaces đã có sẵn Python và tự cài `requirements.txt`. Không cần tạo `.env`: khi chạy trong Codespaces, project tự cho phép địa chỉ `*.app.github.dev` (kể cả gửi form). Gõ lần lượt trong Terminal (bash):

```bash
pip install -r requirements.txt            # chắc chắn đủ thư viện
python manage.py migrate                   # tạo cơ sở dữ liệu
curl -L -o VietJobs.csv https://huggingface.co/datasets/dinhieufam/VietJobs/resolve/main/VietJobs.csv
python manage.py import_vietjobs VietJobs.csv
python manage.py extract_job_certificates  # dò chứng chỉ trong tin (trang Thống kê)
python manage.py seed_sample_cvs           # 120 CV mẫu (dữ liệu mô phỏng) cho mục "Ứng viên thường thiếu gì?"
python manage.py createsuperuser           # tài khoản quản trị
python manage.py runserver 0.0.0.0:8000
```

Codespaces hiện thông báo "Open in Browser" (hoặc mở tab **Ports**, bấm biểu tượng quả địa cầu ở cổng 8000). Dừng server: `Ctrl + C`. Lần sau mở lại Codespace chỉ cần chạy dòng `runserver`; dữ liệu vẫn còn.

Không có font Unicode trên máy Linux thì `seed_sample_cvs` tạo toàn bộ CV dạng DOCX; muốn có PDF, chạy trước `sudo apt-get install -y fonts-dejavu-core` rồi `python manage.py seed_sample_cvs --reset`.

## Dữ liệu việc làm (VietJobs)

### Nguồn

- Bộ dữ liệu: **VietJobs: A Vietnamese Job Advertisement Dataset**, Hieu Pham Dinh, Hung Nguyen Huy, Mo El-Haj (VinUniversity), LREC 2026. [arXiv:2603.05262](https://arxiv.org/abs/2603.05262).
- Dữ liệu gồm 48.092 tin thu thập từ TopCV trong tháng 7/2025. Mã nguồn tại [github.com/VinNLP/VietJobs](https://github.com/VinNLP/VietJobs) (giấy phép MIT). File dữ liệu tại [huggingface.co/datasets/dinhieufam/VietJobs](https://huggingface.co/datasets/dinhieufam/VietJobs).
- Website chỉ dùng dữ liệu này cho mục đích học tập và demo. Tin đã cũ (7/2025), **không phải tin đang tuyển thật**, nên không đưa lên mạng công khai như một trang tuyển dụng thật.

### Nhập dữ liệu

1. Tải file `VietJobs.csv` (khoảng 103 MB) từ HuggingFace.
2. Chạy lệnh nhập:

```powershell
python manage.py import_vietjobs C:\duong-dan\VietJobs.csv
python manage.py import_vietjobs C:\duong-dan\VietJobs.csv --replace          # xóa bản đã nhập rồi nhập lại
python manage.py import_vietjobs C:\duong-dan\VietJobs.csv --limit 500        # nhập thử 500 tin
python manage.py import_vietjobs C:\duong-dan\VietJobs.csv --deadline-from 2026-11-05 --deadline-to 2026-12-31
```

Mất khoảng 15 giây. Lệnh làm những việc sau:

- **Chỉ lấy tin phù hợp sinh viên ở Việt Nam:**
  - tin thực tập (loại "Thực tập" hoặc tiêu đề có "thực tập/intern"),
  - tin bán thời gian / cộng tác viên / thời vụ,
  - tin toàn thời gian không yêu cầu kinh nghiệm hoặc yêu cầu dưới 1 năm.

  Tổng cộng khoảng 15.000 / 48.000 tin.
- **Chuẩn hóa dữ liệu:**
  - Lương được đổi từ "triệu" sang VNĐ; 0 nghĩa là "Thỏa thuận".
  - Địa điểm được quy về 34 tỉnh/thành mới. Quận/huyện và tỉnh cũ được đổi sang tỉnh mới, ví dụ "hà đông" → Hà Nội, "Bình Dương" → TP. Hồ Chí Minh. Tin tuyển ở nhiều nơi ghi đủ các tỉnh, ví dụ "Hà Nội, TP. Hồ Chí Minh".
  - Mô tả, yêu cầu và quyền lợi được tách thành từng dòng.
- **Phân loại** lĩnh vực, kỹ năng, loại công việc, kinh nghiệm và trình độ (xem [Phân loại tin](#phân-loại-tin-và-gắn-ai-sau-này)).
- **Tạo công ty mô phỏng:**
  - Bộ dữ liệu không có thông tin công ty, nên tin được gom theo lĩnh vực và tỉnh. Mỗi công ty có tối đa 25 tin, tên công ty là tên giả lập.
  - Mỗi công ty có một tài khoản `vj_company_xxxx` không đăng nhập được.
  - Trang tin và trang công ty đều ghi rõ là dữ liệu mô phỏng.
- **Sinh hạn nộp ngẫu nhiên:** bộ dữ liệu không có hạn nộp, nên hạn nộp được chọn ngẫu nhiên trong khoảng cho trước (mặc định 05/11 – 31/12/2026, không sớm hơn ngày mai; nhập muộn hơn thì kéo dài ít nhất 8 tuần tính từ ngày mai). Ngày đăng được chọn ngẫu nhiên trong 30 ngày gần nhất.
- **Lưu dữ liệu gốc** của từng tin (`source`, `source_id`, `raw_data`), để sau này phân loại lại mà không phải nhập lại.

### Dữ liệu mẫu và lệnh dọn dẹp

```powershell
python manage.py seed_demo_data                 # tài khoản mẫu demo_employer_001, demo_student_001 (mật khẩu DemoPass123!)
python manage.py clear_demo_data                # xóa tài khoản demo_* và dữ liệu của chúng (hỏi xác nhận)
python manage.py clear_demo_data --vietjobs     # xóa thêm toàn bộ tin và công ty nhập từ VietJobs
python manage.py clear_demo_data --yes          # không hỏi xác nhận
```

- `seed_demo_data` chỉ chạy khi `DEBUG=True`, chủ yếu dùng khi kiểm thử.
- `clear_demo_data` không xóa tài khoản admin và tài khoản người dùng tự đăng ký. Nếu tài khoản thật đã nộp đơn vào tin sắp bị xóa, lệnh sẽ cảnh báo trước khi xóa.

## Tính năng

### Khách và sinh viên

- **Trang chủ `/`** gồm:
  - Ô tìm kiếm theo từ khóa và địa điểm, có gợi ý khi gõ (hiểu cả cách gõ không dấu và viết tắt như "hcm", "ha noi").
  - Bộ lọc nhanh.
  - Số liệu tổng quan, ngành nghề nổi bật, việc làm mới nhất.
  - Với sinh viên: thêm mục **Việc làm phù hợp với bạn**.
- **Danh sách việc làm `/jobs/`:**
  - Lọc theo ngành nghề, **nhóm công việc**, loại công việc, hình thức, địa điểm, kỹ năng, mức lương và **kinh nghiệm**. Phân trang 10 tin/trang.
  - Sắp xếp theo mới nhất, hạn nộp gần nhất, hoặc **phù hợp nhất** (chỉ hiện với sinh viên).
- **Chi tiết tin `/jobs/<id>/`:** mô tả, yêu cầu, **quyền lợi**, kỹ năng, nhóm công việc, kinh nghiệm, trình độ, thời gian làm việc, và mục **Việc làm tương tự** (cùng nhóm công việc). Sinh viên thấy thêm % phù hợp và lý do.
- **Đăng ký `/register/`:** sau khi đăng ký, người dùng được đưa vào **onboarding** `/onboarding/` để điền hồ sơ theo từng bước. Menu tài khoản hiển thị "Hoàn thiện hồ sơ X%".
- **Hồ sơ `/profile/`:**
  - Thông tin cá nhân: trường, ngành học, năm học (trường và ngành chọn từ danh sách gợi ý).
  - Lĩnh vực quan tâm, kỹ năng (gợi ý theo lĩnh vực đã chọn), mong muốn công việc (loại, hình thức, nơi làm việc, mức lương, thời gian bắt đầu).
  - CV dạng PDF/DOC/DOCX, tối đa 5 MB.
- **Đọc CV tự động:** khi tải CV (PDF/DOCX) lên ở hồ sơ hoặc onboarding, hệ thống đọc CV và mở trang `/profile/cv/`, xem thêm [Đọc CV tự động](#đọc-cv-tự-động).
- **Gợi ý nâng cấp hồ sơ:** trang Hồ sơ liệt kê kỹ năng chuyên môn mà các tin bạn quan tâm hay yêu cầu nhưng hồ sơ chưa có (kèm % số tin yêu cầu và nút thêm nhanh), cùng kỹ năng mềm phổ biến. "Tin bạn quan tâm" gồm tin đã lưu, tin đã ứng tuyển và tin thuộc lĩnh vực đã chọn. Trang chi tiết tin cũng báo những kỹ năng tin yêu cầu mà hồ sơ chưa có.
- **Lưu tin ♡ `/jobs/saved/`.**
- **Ứng tuyển:**
  - Ứng tuyển yêu cầu đã có CV trong hồ sơ. Mỗi tin chỉ nộp được một đơn.
  - `/applications/` để theo dõi đơn. Đơn ở trạng thái "Đã nộp" có thể rút.

### Nhà tuyển dụng

- **Quản lý tin `/jobs/manage/`:** thêm, sửa, xóa, ẩn/hiện tin. Chỉ thao tác được với tin của công ty mình. Form đăng tin gồm:
  - ngành nghề, nhóm công việc (không bắt buộc; để trống thì hệ thống tự chọn theo tiêu đề), loại công việc (Thực tập / Bán thời gian / Toàn thời gian / Cộng tác viên/Thời vụ), hình thức,
  - kinh nghiệm, trình độ học vấn,
  - khoảng lương, địa điểm (nhiều tỉnh cách nhau bằng dấu phẩy), thời gian làm việc, hạn nộp,
  - mô tả, yêu cầu, quyền lợi, kỹ năng.
- **Hồ sơ công ty `/company/edit/`:** logo, mô tả, website, quy mô, địa điểm, địa chỉ, lĩnh vực hoạt động. Trang công khai ở `/companies/<id>/`.
- **Quản lý ứng viên:**
  - Xem đơn của từng tin, lọc theo trạng thái. Mỗi ứng viên có dòng tóm tắt: năm học, chứng chỉ, kỹ năng chính.
  - Trang chi tiết đơn có tóm tắt ứng viên (năm học, ngành, trường, chứng chỉ, số điện thoại, kinh nghiệm), cùng danh sách kỹ năng tin yêu cầu mà ứng viên đã có và chưa có. Nhà tuyển dụng không thấy % phù hợp.
  - Đổi trạng thái theo luồng: Đã nộp → Đang xét / Chấp nhận / Từ chối; Đang xét → Chấp nhận / Từ chối.
  - Ghi chú nội bộ (sinh viên không thấy).
  - Tải CV qua đường dẫn có kiểm tra quyền.

### Quản trị viên

- Django Admin quản lý toàn bộ dữ liệu.
- Danh sách tin lọc được theo nguồn dữ liệu, kinh nghiệm và "phân loại bởi".
- Khi admin sửa tay lĩnh vực hoặc kỹ năng của một tin, tin đó được đánh dấu "phân loại bởi: Quản trị viên".

## Cách tính % phù hợp

File `jobs/matching.py`. Mỗi tiêu chí có trọng số; tổng điểm được quy về thang 100.

| Tiêu chí | Điểm | Cách chấm |
|---|---|---|
| Kỹ năng | 25 | Trùng 3 kỹ năng (hoặc tất cả, nếu tin yêu cầu ít hơn 3) là đủ điểm. Tin không gắn kỹ năng thì dò kỹ năng của sinh viên trong nội dung tin. |
| Lĩnh vực | 20 | Tin thuộc lĩnh vực sinh viên quan tâm. |
| Nơi làm việc | 15 | Đúng tỉnh mong muốn. Tin làm từ xa luôn đạt. |
| Mức lương | 15 | Đạt mức mong muốn được đủ điểm. Thấp hơn không quá 20%, hoặc "thỏa thuận", được nửa điểm. |
| Ngành học | 10 | Ngành học liên quan đến lĩnh vực của tin. |
| Loại công việc | 10 | Đúng loại mong muốn. |
| Hình thức | 5 | Đúng hình thức mong muốn. "Kết hợp" được nửa điểm. |

- Tin không có thông tin cho một tiêu chí thì tiêu chí đó được bỏ khỏi phép tính.
- Sinh viên **chưa điền** một tiêu chí thì tiêu chí đó **tạm tính 50%**. Nhờ vậy hồ sơ sơ sài không đạt 100% chỉ nhờ một vài tiêu chí trùng. Trang chi tiết tin liệt kê các mục còn thiếu.
- Mức đánh giá: từ 80% là "Rất phù hợp", từ 60% là "Phù hợp", từ 40% là "Khá phù hợp".
- Sắp xếp "Phù hợp nhất" chấm điểm mọi tin đã lọc. Khi chấm chỉ tải các cột cần thiết, và kết quả được lưu cache 5 phút để chuyển trang nhanh.

## Phân loại tin và gắn AI sau này

File `jobs/classification.py`. Bộ phân loại mặc định `RuleClassifier` dùng luật từ khóa:

- **Nhóm công việc:** 84 nhóm nằm dưới 19 lĩnh vực, ví dụ Kế toán → Kế toán thuế, Kế toán kho; Công nghệ thông tin → Lập trình Backend, Tester. Danh sách nhóm và từ khóa nằm trong `jobs/job_groups.py`.
  - Nhóm được chọn theo **tiêu đề tin**: từ khóa khớp dài nhất (cụ thể nhất) thắng.
  - Phần trong ngoặc của tiêu đề, như "(Biết tiếng Trung)", được bỏ qua.
  - Lĩnh vực của tin đi theo nhóm. Nhờ vậy các tin bộ dữ liệu gán sai được sửa lại, ví dụ "Nhân viên kinh doanh phần mềm" bị xếp vào CNTT nay chuyển sang Kinh doanh.
  - Lĩnh vực gốc của bộ dữ liệu chỉ dùng để phân xử khi hai nhóm khớp gần ngang nhau.
  - Khoảng 94% tin nhập vào có nhóm công việc.
- **Lĩnh vực** (khi tin không khớp nhóm nào): quy 16 lĩnh vực của VietJobs về 19 lĩnh vực của web.
- **Kỹ năng:** dò theo nguyên từ, không phân biệt dấu, trong danh sách kỹ năng của tin.
- **Loại công việc, kinh nghiệm, trình độ:** đọc từ các cột tương ứng của dữ liệu.

Mỗi tin lưu `classified_by` (rule / ai / admin) và `classification_confidence` (độ tin cậy, 0–100).

Sau khi sửa từ khóa hoặc danh sách nhóm, chạy lệnh sau để phân loại lại mà không cần nhập lại dữ liệu:

```powershell
python manage.py classify_jobs
```

Lệnh đồng bộ danh sách nhóm và tính lại lĩnh vực, nhóm, kỹ năng của tin nhập từ VietJobs (dựa trên dữ liệu gốc). Với tin nhà tuyển dụng tự đăng, lệnh chỉ gán nhóm còn trống trong đúng ngành nghề đã chọn. Tin admin đã sửa tay được giữ nguyên.

Để dùng AI, viết một lớp có phương thức `classify(record) -> Classification` rồi đặt `JOB_CLASSIFIER = 'duong.dan.LopCuaBan'` trong settings. Lệnh nhập dữ liệu không cần sửa. Dữ liệu gốc trong `raw_data` cho phép phân loại lại bất cứ lúc nào.

## Đọc CV tự động

File `accounts/cv_parser.py`, dùng thư viện `pypdf` và `python-docx` (có trong `requirements.txt`).

1. **Lấy chữ** từ PDF (tối đa 5 trang đầu) hoặc DOCX (gồm cả chữ trong bảng). Ba trường hợp không đọc được:
   - File .doc cũ: vẫn tải lên được nhưng không đọc tự động.
   - CV dạng ảnh/scan hoặc PDF lỗi font: được phát hiện và báo cho sinh viên.
   - File hỏng: báo lỗi nhẹ nhàng, không làm hỏng trang.
2. **Trích thông tin** bằng luật:
   - email, số điện thoại;
   - trường và ngành (so với danh sách trong `jobs/static/portal/data/`);
   - năm học (từ "sinh viên năm 3" hoặc mốc thời gian học đại học);
   - kỹ năng (dùng lại bộ từ khóa kỹ năng của phần phân loại tin);
   - chứng chỉ (IELTS, TOEIC, TOEFL, JLPT, TOPIK, HSK, VSTEP, MOS, IC3);
   - kinh nghiệm (các mục Kinh nghiệm, Dự án, Hoạt động).
3. **Kiểm tra CV còn thiếu gì:**
   - thiếu email, số điện thoại, mục Học vấn, Kỹ năng hoặc Kinh nghiệm/Dự án/Hoạt động;
   - nên có Mục tiêu nghề nghiệp, chứng chỉ;
   - CV dài quá 2 trang, hoặc quá ngắn.
4. **Trang xem lại `/profile/cv/`:** sinh viên tick mục muốn đưa vào hồ sơ và có thể sửa trước khi lưu.
   - Ô đang trống được tick sẵn; ô đã có giá trị khác thì để sinh viên tự quyết.
   - Hồ sơ không bao giờ bị ghi đè khi chưa được xác nhận.
   - Nút "Đọc lại CV" ở trang Hồ sơ cho phép đọc lại.

Hệ thống chỉ lưu kết quả trích ra (model `CVAnalysis`), không lưu toàn văn CV. Để dùng AI đọc CV (đọc được cả CV dạng ảnh), viết một lớp có phương thức `parse(text) -> CVData` rồi đặt `CV_PARSER = 'duong.dan.LopCuaBan'` trong settings. Khi đó cần thêm bước xin sinh viên đồng ý gửi CV cho dịch vụ AI.

## Tài khoản: xác nhận email, quên và đổi mật khẩu

- **Đăng ký phải xác nhận email.** Sau khi đăng ký, hệ thống gửi link xác nhận (hiệu lực 24 giờ) và chưa cho đăng nhập. Bấm link thì tài khoản được kích hoạt, tự đăng nhập và chuyển tới các bước hoàn thiện hồ sơ. Nếu đăng nhập khi chưa xác nhận, trang đăng nhập báo lỗi kèm link "Gửi lại email xác nhận" (mỗi lần gửi lại cách nhau ít nhất 60 giây).
- **Mỗi email chỉ dùng cho một tài khoản** (không phân biệt hoa thường). Tài khoản chưa xác nhận quá 24 giờ được giải phóng email: người khác đăng ký bằng email đó thì tài khoản cũ bị xóa, tránh việc "giữ chỗ" email của người khác.
- Tài khoản tạo bằng `createsuperuser`, trang quản trị hoặc lệnh nhập dữ liệu được coi là đã xác nhận. Tài khoản có từ trước khi thêm tính năng này cũng vậy.
- **Quên mật khẩu:** trang đăng nhập có link "Quên mật khẩu?". Nhập email, hệ thống gửi link đặt mật khẩu mới, dùng được một lần, hiệu lực 1 giờ (`PASSWORD_RESET_TIMEOUT`). Trang luôn báo cùng một câu dù email có tồn tại hay không, để không lộ email nào đã đăng ký. Đặt lại mật khẩu qua email cũng đánh dấu email là đã xác nhận.
- **Đổi mật khẩu:** menu tài khoản → "Đổi mật khẩu" (`/password/change/`), cần nhập mật khẩu hiện tại; vẫn giữ trạng thái đăng nhập sau khi đổi.

Khi chưa cấu hình Gmail, các email này cũng được lưu trong `sent_emails/`. Trang "Kiểm tra hộp thư" sẽ nhắc điều đó; mở file mới nhất và copy link vào trình duyệt.

## Thông báo và email

Hệ thống tạo thông báo trong web (chuông 🔔 trên thanh menu, trang `/notifications/`) và gửi email kèm theo:

| Người nhận | Khi nào |
|---|---|
| Sinh viên | Nhà tuyển dụng chuyển đơn sang Đang xét, Chấp nhận hoặc Từ chối |
| Nhà tuyển dụng | Có đơn ứng tuyển mới; sinh viên rút đơn |

- Ghi chú nội bộ của nhà tuyển dụng không bao giờ xuất hiện trong thông báo gửi sinh viên. Chỉ sửa ghi chú mà không đổi trạng thái thì không tạo thông báo.
- Bấm vào thông báo để mở đơn liên quan; thông báo được đánh dấu đã đọc. Mở chi tiết đơn (nhà tuyển dụng) hoặc trang "Đơn ứng tuyển" (sinh viên) cũng đánh dấu đã đọc.
- Người dùng tắt/bật email ở trang Thông báo; tắt email vẫn nhận thông báo trong web. Công ty mô phỏng từ VietJobs (không đăng nhập được) không được gửi email.
- Email gửi sau khi lưu xong dữ liệu. Lỗi gửi email chỉ được ghi log, không làm hỏng thao tác ứng tuyển hay đổi trạng thái.

**Cách gửi email**

- Mặc định (không cấu hình gì): email được lưu thành file trong thư mục `sent_emails/` ở thư mục project. Mở file bằng Notepad để xem nội dung khi demo.
- Gửi email thật qua Gmail: bật xác minh 2 bước cho tài khoản Gmail, tạo "Mật khẩu ứng dụng" tại https://myaccount.google.com/apppasswords rồi thêm vào `.env`:

  ```text
  EMAIL_HOST_USER=ten.ban@gmail.com
  EMAIL_HOST_PASSWORD=mat-khau-ung-dung-16-ky-tu
  ```

  Khởi động lại server là email được gửi qua `smtp.gmail.com`. `SITE_URL` (mặc định `http://127.0.0.1:8000`) là địa chỉ dùng cho link trong email.

## Quyền truy cập các trang

| Trang | Quyền truy cập |
|---|---|
| `/`, `/jobs/`, `/jobs/<id>/`, `/companies/<id>/`, `/jobs/suggestions/` | Mọi người. Nhà tuyển dụng/admin vào `/` được chuyển tới trang quản lý của mình |
| `/register/`, `/login/` | Khách. Người đã đăng nhập được chuyển hướng |
| `/verify-email/...`, `/password/reset/...` | Mọi người (link trong email) |
| `/password/change/` | Người đã đăng nhập |
| `/logout/` | POST |
| `/onboarding/` | Sinh viên, nhà tuyển dụng |
| `/profile/`, `/profile/cv/`, `/jobs/saved/`, `/jobs/<id>/save/`, `/jobs/<id>/apply/`, `/applications/`, `/applications/<id>/withdraw/` | Sinh viên |
| `/jobs/manage/` (thêm/sửa/xóa/ẩn tin), `/company/edit/` | Nhà tuyển dụng, chỉ với dữ liệu của công ty mình |
| `/jobs/manage/<job_id>/applications/`, `/jobs/manage/applications/<id>/` và tải CV | Nhà tuyển dụng sở hữu tin hoặc admin |
| `/notifications/` | Người đã đăng nhập, chỉ thấy thông báo của mình |
| `/admin/` | Tài khoản staff/superuser |

Trang không đúng vai trò trả về lỗi 403. File CV không được phục vụ trực tiếp từ `media/`; chỉ logo công ty là công khai.

## Ứng dụng và dữ liệu

- `accounts`: tài khoản với vai trò sinh viên, nhà tuyển dụng hoặc quản trị viên; hồ sơ sinh viên; onboarding.
- `jobs`: lĩnh vực, nhóm công việc, kỹ năng, công ty, tin tuyển dụng, tin đã lưu, % phù hợp, nhập và phân loại dữ liệu.
- `applications`: đơn ứng tuyển và luồng trạng thái.
- `notifications`: thông báo trong web và email.

```text
User (sinh viên)       1 ── 1 StudentProfile 1 ── 0..1 CVAnalysis (kết quả đọc CV gần nhất)
StudentProfile         * ── * Skill
StudentProfile         * ── * Category (lĩnh vực quan tâm)
User (sinh viên)       1 ── * SavedJob * ── 1 Job
User (nhà tuyển dụng)  1 ── 1 Company
Company                * ── * Category (lĩnh vực hoạt động)
Company                1 ── * Job
Category               1 ── * Job (tin có thể chưa phân loại)
Category               1 ── * JobGroup 1 ── * Job (nhóm công việc, có thể trống)
Job                    * ── * Skill
Job                    1 ── * Application * ── 1 User (sinh viên)
User                   1 ── * Notification * ── 0..1 Application
```

## Lệnh định kỳ

```powershell
python manage.py close_expired_jobs
```

Lệnh ẩn các tin đang hiển thị đã quá hạn, chạy lặp lại an toàn. Khi triển khai, có thể đặt cron chạy hằng ngày, ví dụ: `10 0 * * * /path/to/venv/bin/python /path/to/project/manage.py close_expired_jobs`.

```powershell
python manage.py remind_saved_jobs
```

Lệnh nhắc sinh viên về việc đã lưu còn tối đa 3 ngày là hết hạn và chưa nộp đơn: tạo thông báo trong web, kèm email nếu tài khoản bật nhận email. Mỗi tin chỉ nhắc một lần cho mỗi hạn nộp nên chạy lặp lại an toàn. `--days 5` đổi số ngày, `--dry-run` chỉ đếm, không gửi. Nên đặt lịch chạy mỗi sáng (cron hoặc Task Scheduler trên Windows).

## Kiểm thử

```powershell
python manage.py test
```
