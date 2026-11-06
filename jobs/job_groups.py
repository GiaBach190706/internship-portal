"""Danh sách nhóm công việc (cấp nhỏ hơn lĩnh vực) và từ khóa nhận diện theo tiêu đề tin.

Mỗi dòng: (slug lĩnh vực, slug nhóm, tên nhóm, từ khóa). Từ khóa viết không dấu, so khớp nguyên từ
trên tiêu đề đã chuẩn hóa; từ khóa dài (cụ thể) được ưu tiên hơn từ khóa ngắn (chung chung).
Sửa danh sách này rồi chạy `python manage.py classify_jobs` để phân loại lại.
"""

JOB_GROUPS = [
    # Công nghệ thông tin
    ('cong-nghe-thong-tin', 'lap-trinh-backend', 'Lập trình Backend', (
        'backend', 'back end', 'php', 'java', 'python', 'nodejs', 'node js', 'golang', 'net developer',
        'laravel', 'django', 'lap trinh vien backend',
    )),
    ('cong-nghe-thong-tin', 'lap-trinh-frontend', 'Lập trình Frontend', (
        'frontend', 'front end', 'reactjs', 'vuejs', 'angular', 'web developer', 'lap trinh web',
    )),
    ('cong-nghe-thong-tin', 'lap-trinh-mobile', 'Lập trình Mobile', (
        'mobile', 'android', 'ios', 'flutter', 'react native', 'lap trinh ung dung',
    )),
    ('cong-nghe-thong-tin', 'lap-trinh-vien', 'Lập trình viên / Kỹ sư phần mềm', (
        'lap trinh', 'lap trinh vien', 'developer', 'software engineer', 'ky su phan mem', 'fullstack',
        'full stack', 'dev', 'game developer', 'unity',
    )),
    ('cong-nghe-thong-tin', 'tester-qa', 'Tester / Kiểm thử phần mềm', (
        'tester', 'kiem thu', 'qa tester', 'qc phan mem', 'software tester', 'automation test',
    )),
    ('cong-nghe-thong-tin', 'du-lieu-ai', 'Dữ liệu / AI', (
        'data analyst', 'data engineer', 'phan tich du lieu', 'du lieu', 'data', 'ai engineer',
        'machine learning', 'tri tue nhan tao', 'bi analyst',
    )),
    ('cong-nghe-thong-tin', 'it-helpdesk', 'IT Helpdesk / Hỗ trợ kỹ thuật', (
        'cong nghe thong tin', 'cntt', 'thuc tap sinh nganh cong nghe thong tin',
        # Không dùng "it" trơn: bỏ dấu thì "ít kinh nghiệm" cũng thành "it".
        'it helpdesk', 'helpdesk', 'it support', 'ky thuat may tinh', 'nhan vien it', 'thuc tap sinh it',
        'thuc tap it', 'ky su it', 'ho tro ky thuat phan mem', 'sua chua may tinh',
    )),
    ('cong-nghe-thong-tin', 'he-thong-mang', 'Quản trị hệ thống / Mạng', (
        'quan tri mang', 'quan tri he thong', 'system admin', 'devops', 'network', 'bao mat', 'security',
        'cloud',
    )),
    ('cong-nghe-thong-tin', 'ba-quan-ly-du-an', 'BA / Quản lý dự án CNTT', (
        'business analyst', 'phan tich nghiep vu', 'product owner', 'product manager', 'quan ly du an phan mem',
        'project manager', 'scrum master',
    )),

    # Kinh doanh
    ('kinh-doanh', 'nhan-vien-kinh-doanh', 'Nhân viên kinh doanh / Sales', (
        'nhan vien thi truong', 'sport advisor',
        'kinh doanh', 'sale', 'sales', 'chuyen vien kinh doanh', 'kinh doanh thi truong', 'kinh doanh b2b',
        'kinh doanh phan mem', 'kinh doanh du lich', 'kinh doanh quoc te', 'account executive',
    )),
    ('kinh-doanh', 'ban-hang-cua-hang', 'Bán hàng tại cửa hàng / Thu ngân', (
        'ban hang', 'nhan vien ban hang', 'thu ngan', 'cua hang', 'ban le', 'showroom', 'sieu thi',
        'ban hang thoi trang', 'nhan vien quay',
    )),
    ('kinh-doanh', 'tu-van-ban-hang', 'Tư vấn bán hàng', (
        'tu van', 'tu van ban hang', 'tu van vien', 'nhan vien tu van', 'chuyen vien tu van',
    )),
    ('kinh-doanh', 'telesales', 'Telesales', ('telesale', 'telesales', 'tele sale')),
    ('kinh-doanh', 'phat-trien-kinh-doanh', 'Phát triển kinh doanh', (
        'phat trien doi tac', 'doi tac',
        'phat trien kinh doanh', 'business development', 'phat trien thi truong', 'mo rong thi truong',
        'dieu hanh phat trien kinh doanh',
    )),
    ('kinh-doanh', 'kinh-doanh-bat-dong-san', 'Kinh doanh bất động sản', (
        'kinh doanh bat dong san', 'moi gioi bat dong san', 'chuyen vien bat dong san', 'sale bat dong san',
        'tu van bat dong san',
    )),
    ('kinh-doanh', 'thuong-mai-dien-tu', 'Thương mại điện tử', (
        'thuong mai dien tu', 'ecommerce', 'e commerce', 'san tmdt', 'tmdt', 'van hanh san', 'shopee',
        'lazada', 'tiktok shop',
    )),

    # Chăm sóc khách hàng
    ('cham-soc-khach-hang', 'cham-soc-khach-hang', 'Chăm sóc khách hàng', (
        'truc page', 'dat lich hen', 'tiep nhan khach hang', 'cham soc hoc vien',
        'cham soc khach hang', 'cskh', 'customer service', 'customer success', 'ho tro khach hang',
        'dich vu khach hang',
    )),
    ('cham-soc-khach-hang', 'tong-dai-vien', 'Tổng đài viên', (
        'tong dai', 'tong dai vien', 'call center', 'hotline', 'truc tong dai',
    )),

    # Marketing
    ('marketing', 'content-marketing', 'Content / Copywriter', (
        'bien kich', 'kich ban',
        'content', 'content marketing', 'content creator', 'copywriter', 'viet bai', 'sang tao noi dung',
        'noi dung',
    )),
    ('marketing', 'digital-marketing', 'Digital Marketing / Quảng cáo', (
        'digital marketing', 'digital', 'performance marketing', 'chay quang cao', 'facebook ads', 'google ads',
        'ads', 'seo', 'sem', 'marketing online',
    )),
    ('marketing', 'social-livestream', 'Mạng xã hội / Livestream', (
        'youtube', 'kenh youtube', 'seeding', 'quan tri kenh',
        'social media', 'mang xa hoi', 'tiktok', 'fanpage', 'livestream', 'live stream', 'host livestream',
        'koc', 'kol', 'streamer',
    )),
    ('marketing', 'marketing-tong-hop', 'Marketing tổng hợp / Thương hiệu', (
        'marketing', 'thuong hieu', 'brand', 'trade marketing', 'marketing executive', 'nghien cuu thi truong',
    )),

    # Truyền thông - Báo chí
    ('truyen-thong-bao-chi', 'truyen-thong-pr', 'Truyền thông / PR', (
        'truyen thong', 'pr', 'quan he cong chung', 'truyen thong noi bo', 'communication',
    )),
    ('truyen-thong-bao-chi', 'bien-tap-bao-chi', 'Biên tập / Phóng viên', (
        'bien tap vien', 'bien tap', 'phong vien', 'nha bao', 'bao chi', 'bien tap noi dung',
    )),
    ('truyen-thong-bao-chi', 'su-kien-mc', 'Sự kiện / MC', (
        'su kien', 'event', 'mc', 'dan chuong trinh', 'to chuc su kien',
    )),

    # Thiết kế
    ('thiet-ke', 'thiet-ke-do-hoa', 'Thiết kế đồ họa', (
        'thiet ke do hoa', 'graphic designer', 'graphic design', 'designer', 'design', 'thiet ke',
        'thiet ke 2d', 'thiet ke banner',
    )),
    ('thiet-ke', 'ui-ux', 'Thiết kế UI/UX', ('ui ux', 'ui designer', 'ux designer', 'ui', 'ux')),
    ('thiet-ke', 'quay-dung-video', 'Quay dựng video / Nhiếp ảnh', (
        'edit', 'animation', 'hoat hinh',
        'video editor', 'editor', 'quay dung', 'dung video', 'quay phim', 'bien tap video', 'video',
        'nhiep anh', 'chup anh', 'photographer', 'media', 'motion graphic', 'dung phim',
    )),
    ('thiet-ke', 'thiet-ke-noi-that', 'Thiết kế nội thất / 3D', (
        'thiet ke noi that', 'noi that', 'interior', '3d', 'thiet ke 3d', 'dung hinh 3d',
    )),
    ('thiet-ke', 'thiet-ke-thoi-trang', 'Thiết kế thời trang', ('thiet ke thoi trang', 'fashion designer')),

    # Kế toán
    ('ke-toan', 'ke-toan-tong-hop', 'Kế toán tổng hợp', ('ke toan tong hop',)),
    ('ke-toan', 'ke-toan-thue', 'Kế toán thuế', ('ke toan thue', 'chuyen vien thue', 'bao cao thue')),
    ('ke-toan', 'ke-toan-kho', 'Kế toán kho', ('ke toan kho',)),
    ('ke-toan', 'ke-toan-cong-no', 'Kế toán công nợ / Thanh toán', (
        'ke toan cong no', 'cong no', 'ke toan thanh toan', 'ke toan ngan hang',
    )),
    ('ke-toan', 'ke-toan-ban-hang', 'Kế toán bán hàng', ('ke toan ban hang', 'ke toan doanh thu')),
    ('ke-toan', 'ke-toan-noi-bo', 'Kế toán nội bộ / Kế toán viên', (
        'ke toan', 'ke toan noi bo', 'ke toan vien', 'accountant', 'accounting', 'ke toan chi phi',
    )),
    ('ke-toan', 'kiem-toan', 'Kiểm toán', (
        'kiem soat noi bo','kiem toan', 'audit', 'auditor')),
    ('ke-toan', 'thu-quy', 'Thủ quỹ', ('thu quy',)),

    # Tài chính - Ngân hàng
    ('tai-chinh-ngan-hang', 'ngan-hang-tin-dung', 'Ngân hàng / Tín dụng', (
        'ngan hang', 'tin dung', 'giao dich vien', 'khach hang ca nhan', 'khach hang doanh nghiep',
        'quan he khach hang', 'teller', 'sme',
    )),
    ('tai-chinh-ngan-hang', 'bao-hiem', 'Bảo hiểm', ('bao hiem', 'tu van bao hiem', 'insurance')),
    ('tai-chinh-ngan-hang', 'dau-tu-chung-khoan', 'Đầu tư / Chứng khoán', (
        'chung khoan', 'dau tu', 'moi gioi chung khoan', 'investment', 'quan ly tai san',
    )),
    ('tai-chinh-ngan-hang', 'tai-chinh-doanh-nghiep', 'Tài chính doanh nghiệp', (
        'tai chinh', 'phan tich tai chinh', 'tu van tai chinh', 'finance',
    )),
    ('tai-chinh-ngan-hang', 'thu-hoi-no', 'Thu hồi nợ', ('thu hoi no', 'nhac no', 'xu ly no')),

    # Nhân sự - Hành chính
    ('nhan-su-hanh-chinh', 'tuyen-dung', 'Tuyển dụng', (
        'talent acquisition','tuyen dung', 'recruitment', 'recruiter', 'headhunter')),
    ('nhan-su-hanh-chinh', 'nhan-su-tong-hop', 'Nhân sự tổng hợp / C&B', (
        'dao tao', 'chuyen vien dao tao',
        'nhan su', 'hanh chinh nhan su', 'hr', 'c b', 'tinh luong', 'luong thuong', 'dao tao noi bo',
    )),
    ('nhan-su-hanh-chinh', 'hanh-chinh-van-phong', 'Hành chính văn phòng', (
        'ho so', 'luu tru',
        'hanh chinh', 'van phong', 'hanh chinh van phong', 'admin', 'office', 'nhap lieu', 'data entry',
    )),
    ('nhan-su-hanh-chinh', 'sales-admin', 'Sales Admin / Trợ lý kinh doanh', (
        'sale admin', 'sales admin', 'tro ly kinh doanh', 'sale support', 'sales support',
    )),
    ('nhan-su-hanh-chinh', 'tro-ly-thu-ky', 'Trợ lý / Thư ký', (
        'tro ly', 'thu ky', 'assistant', 'tro ly giam doc', 'secretary',
    )),
    ('nhan-su-hanh-chinh', 'le-tan-van-phong', 'Lễ tân văn phòng', (
        'tiep don','le tan', 'receptionist', 'le tan van phong')),

    # Luật - Pháp lý
    ('luat-phap-ly', 'phap-che', 'Pháp chế / Pháp lý', (
        'phap che', 'phap ly', 'luat', 'legal', 'luat su', 'tro ly luat su', 'tu van phap luat',
    )),

    # Sản xuất - Kỹ thuật
    ('san-xuat-ky-thuat', 'cong-nhan-van-hanh-may', 'Công nhân / Vận hành máy', (
        'cong nhan', 'van hanh may', 'lao dong pho thong', 'dung may', 'dong goi', 'phu kho', 'tho',
        'nhan vien san xuat', 'cong nhan san xuat',
    )),
    # Không dùng "han"/"tien" trơn: trùng "tiếng Hàn", "thu tiền" khi bỏ dấu.
    ('san-xuat-ky-thuat', 'co-khi', 'Cơ khí', (
        'lap trinh cnc', 'lap trinh may cnc', 'van hanh may cnc',
        'co khi', 'tho han', 'nhan vien han', 'tho tien', 'tho phay', 'cnc', 'gia cong', 'khuon',
    )),
    ('san-xuat-ky-thuat', 'qa-qc', 'QA/QC - Quản lý chất lượng', (
        'kcs', 'ipc',
        'qa', 'qc', 'quan ly chat luong', 'kiem tra chat luong', 'kiem soat chat luong', 'chat luong',
    )),
    ('san-xuat-ky-thuat', 'bao-tri', 'Bảo trì - Sửa chữa', (
        'bao tri', 'bao duong', 'sua chua', 'ky thuat bao tri', 'maintenance',
    )),
    ('san-xuat-ky-thuat', 'ky-thuat-san-xuat', 'Kỹ thuật / Quản lý sản xuất', (
        'ky thuat', 'ky thuat vien', 'nhan vien ky thuat', 'ky su', 'san xuat', 'quan ly san xuat',
        'ke hoach san xuat', 'van hanh', 'cong nghe thuc pham', 'hoa chat', 'ky su thiet ke',
        'thiet ke co khi',
    )),
    ('san-xuat-ky-thuat', 'an-toan-lao-dong', 'An toàn lao động', ('an toan lao dong', 'an toan', 'hse', 'atvsld')),

    # Xây dựng - Kiến trúc
    ('xay-dung-kien-truc', 'kien-truc', 'Kiến trúc', ('kien truc', 'kien truc su', 'architect')),
    ('xay-dung-kien-truc', 'ky-su-xay-dung', 'Kỹ sư xây dựng / Giám sát', (
        'xay dung', 'ky su xay dung', 'giam sat', 'giam sat thi cong', 'hien truong', 'cong trinh',
        'cau duong', 'ket cau', 'thi cong',
    )),
    ('xay-dung-kien-truc', 'du-toan', 'Dự toán / Kinh tế xây dựng', (
        'du toan', 'boc tach', 'kinh te xay dung', 'qs', 'dau thau',
    )),
    ('xay-dung-kien-truc', 'co-dien-mep', 'Cơ điện / MEP / Kỹ thuật tòa nhà', (
        'mep', 'co dien', 'ky thuat toa nha', 'dieu hoa', 'cap thoat nuoc',
    )),

    # Logistics - Xuất nhập khẩu
    ('logistics-xuat-nhap-khau', 'xuat-nhap-khau', 'Xuất nhập khẩu / Chứng từ', (
        'xuat nhap khau', 'xnk', 'import', 'export', 'chung tu', 'hai quan', 'chung tu xuat nhap khau',
    )),
    ('logistics-xuat-nhap-khau', 'kho-van', 'Kho vận', ('kho', 'thu kho', 'kho van', 'nhan vien kho', 'quan ly kho')),
    ('logistics-xuat-nhap-khau', 'giao-nhan-van-tai', 'Giao nhận / Vận tải', (
        'don hang', 'quan ly don hang', 'xu ly don hang', 'van don', 'buu cuc', 'van chuyen',
        'giao nhan', 'van tai', 'tai xe', 'lai xe', 'shipper', 'giao hang', 'dieu phoi', 'forwarder',
        'logistics',
    )),
    ('logistics-xuat-nhap-khau', 'mua-hang', 'Mua hàng / Cung ứng', (
        'mua hang', 'thu mua', 'purchasing', 'cung ung', 'supply chain', 'chuoi cung ung',
    )),

    # Du lịch - Nhà hàng - Khách sạn
    ('du-lich-nha-hang-khach-san', 'khach-san', 'Lễ tân / Buồng phòng khách sạn', (
        'khach san', 'le tan khach san', 'buong phong', 'housekeeping', 'resort', 'front office',
    )),
    ('du-lich-nha-hang-khach-san', 'nha-hang-pha-che', 'Phục vụ / Bếp / Pha chế', (
        'phuc vu', 'nha hang', 'bep', 'phu bep', 'dau bep', 'pha che', 'barista', 'bartender', 'quan ly nha hang',
    )),
    ('du-lich-nha-hang-khach-san', 'du-lich-tour', 'Điều hành / Hướng dẫn tour', (
        'tour', 'du lich', 'huong dan vien', 'dieu hanh tour', 'sale tour', 've may bay', 'booking',
    )),
    ('du-lich-nha-hang-khach-san', 'spa-lam-dep', 'Spa / Làm đẹp', (
        'spa', 'tham my', 'nail', 'lam dep', 'cham soc da', 'my pham', 'ky thuat vien spa',
    )),

    # Giáo dục - Đào tạo
    ('giao-duc-dao-tao', 'giao-vien', 'Giáo viên / Trợ giảng', (
        'giao vien', 'giang vien', 'tro giang', 'teacher', 'giang day', 'mam non', 'bao mau',
        'giao vien tieng anh', 'giao vien tieng trung', 'giao vien tieng nhat', 'giao vien tieng han',
        'giao vien tieng duc', 'tro giang tieng anh',
    )),
    ('giao-duc-dao-tao', 'tu-van-tuyen-sinh', 'Tư vấn tuyển sinh / Du học', (
        'tu van tuyen sinh', 'tuyen sinh', 'tu van giao duc', 'tu van khoa hoc', 'tu van du hoc', 'du hoc',
    )),
    ('giao-duc-dao-tao', 'gia-su', 'Gia sư', ('gia su', 'tutor')),
    ('giao-duc-dao-tao', 'giao-vu', 'Giáo vụ / Quản lý lớp học', (
        'giao vu', 'hoc vu', 'quan ly lop hoc', 'quan ly lop', 'chu nhiem lop', 'tro ly hoc vu',
    )),
    ('giao-duc-dao-tao', 'nghien-cuu', 'Nghiên cứu', (
        'r d', 'nghien cuu va phat trien', 'phat trien san pham','nghien cuu', 'research', 'nghien cuu vien')),

    # Y tế - Dược
    ('y-te-duoc', 'duoc', 'Dược / Trình dược viên', ('duoc', 'duoc si', 'trinh duoc vien', 'nha thuoc', 'quay thuoc')),
    ('y-te-duoc', 'dieu-duong', 'Điều dưỡng / Phụ tá nha khoa', (
        'dieu duong', 'y ta', 'ho ly', 'phu ta nha khoa', 'dieu duong nha khoa', 'nhan vien y te',
    )),
    ('y-te-duoc', 'bac-si', 'Bác sĩ', ('bac si', 'bac sy', 'doctor')),
    ('y-te-duoc', 'xet-nghiem-thiet-bi-y-te', 'Xét nghiệm / Thiết bị y tế', (
        'xet nghiem', 'phong lab', 'thiet bi y te', 'ky thuat vien y te', 'cong nghe sinh hoc', 'vi sinh',
    )),

    # Ngôn ngữ - Biên phiên dịch
    ('ngon-ngu-bien-phien-dich', 'phien-dich', 'Biên / Phiên dịch', (
        'phien dich', 'bien dich', 'thong dich', 'dich thuat', 'bien phien dich', 'comtor', 'translator',
        'interpreter', 'tieng trung', 'tieng han', 'tieng nhat', 'tieng duc',
    )),

    # Điện - Điện tử - Viễn thông
    ('dien-dien-tu-vien-thong', 'ky-thuat-dien', 'Kỹ thuật điện / Tự động hóa', (
        # Không dùng "dien" trơn: "đại diện" bỏ dấu cũng có "dien".
        'ky thuat dien', 'ky su dien', 'nhan vien dien', 'tho dien', 'dien nuoc', 'dien cong nghiep',
        'tu dong hoa', 'plc', 'dien lanh', 'ky thuat vien dien',
    )),
    ('dien-dien-tu-vien-thong', 'dien-tu', 'Điện tử', ('dien tu', 'vi mach', 'pcb', 'linh kien dien tu', 'ban dan')),
    ('dien-dien-tu-vien-thong', 'vien-thong', 'Viễn thông', ('vien thong', 'cap quang', 'ky thuat vien thong', 'bts')),

    # Nông nghiệp - Năng lượng - Môi trường
    ('nong-nghiep-moi-truong', 'nong-nghiep', 'Nông nghiệp / Chăn nuôi', (
        'nong nghiep', 'cay trong', 'chan nuoi', 'thu y', 'trong trot', 'lam vuon', 'trang trai', 'thuy san',
    )),
    ('nong-nghiep-moi-truong', 'moi-truong', 'Môi trường', (
        'moi truong', 'nuoc thai', 'quan trac', 'xu ly nuoc', 'ky thuat moi truong',
    )),
    ('nong-nghiep-moi-truong', 'nang-luong', 'Năng lượng', ('nang luong', 'dien mat troi', 'solar', 'nang luong tai tao')),
]
