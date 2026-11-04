"""Chuẩn hóa chữ tiếng Việt và tên tỉnh/thành dùng cho tìm kiếm, gợi ý việc làm."""
import json
import unicodedata
from functools import lru_cache

from django.contrib.staticfiles import finders

# Cách gõ tắt / không dấu phổ biến cho các thành phố lớn.
LOCATION_ALIASES = {
    'hn': 'Hà Nội',
    'hcm': 'TP. Hồ Chí Minh',
    'tphcm': 'TP. Hồ Chí Minh',
    'tp hcm': 'TP. Hồ Chí Minh',
    'sai gon': 'TP. Hồ Chí Minh',
    'saigon': 'TP. Hồ Chí Minh',
    'sg': 'TP. Hồ Chí Minh',
    'dn': 'Đà Nẵng',
    'hp': 'Hải Phòng',
    'ct': 'Cần Thơ',
}

# Tỉnh cũ (trước sáp nhập 2025) -> tỉnh/thành mới.
OLD_PROVINCES = {
    'Hà Giang': 'Tuyên Quang',
    'Yên Bái': 'Lào Cai',
    'Bắc Kạn': 'Thái Nguyên',
    'Vĩnh Phúc': 'Phú Thọ',
    'Hòa Bình': 'Phú Thọ',
    'Bắc Giang': 'Bắc Ninh',
    'Thái Bình': 'Hưng Yên',
    'Hải Dương': 'Hải Phòng',
    'Hà Nam': 'Ninh Bình',
    'Nam Định': 'Ninh Bình',
    'Quảng Bình': 'Quảng Trị',
    'Thừa Thiên Huế': 'Huế',
    'Quảng Nam': 'Đà Nẵng',
    'Kon Tum': 'Quảng Ngãi',
    'Bình Định': 'Gia Lai',
    'Phú Yên': 'Đắk Lắk',
    'Ninh Thuận': 'Khánh Hòa',
    'Đắk Nông': 'Lâm Đồng',
    'Bình Thuận': 'Lâm Đồng',
    'Bình Phước': 'Đồng Nai',
    'Bình Dương': 'TP. Hồ Chí Minh',
    'Bà Rịa - Vũng Tàu': 'TP. Hồ Chí Minh',
    'Long An': 'Tây Ninh',
    'Tiền Giang': 'Đồng Tháp',
    'Bến Tre': 'Vĩnh Long',
    'Trà Vinh': 'Vĩnh Long',
    'Sóc Trăng': 'Cần Thơ',
    'Hậu Giang': 'Cần Thơ',
    'Bạc Liêu': 'Cà Mau',
    'Kiên Giang': 'An Giang',
}

# Quận/huyện/thành phố trực thuộc hay gặp trong tin tuyển dụng -> tỉnh/thành.
# So khớp sau normalize_text nên không cần liệt kê các biến thể dấu (Hoà/Hòa).
DISTRICT_PROVINCES = {
    'Hà Nội': (
        'Hà Đông', 'Cầu Giấy', 'Nam Từ Liêm', 'Bắc Từ Liêm', 'Từ Liêm', 'Đống Đa', 'Hoàng Mai',
        'Thanh Xuân', 'Hai Bà Trưng', 'Hoàn Kiếm', 'Ba Đình', 'Tây Hồ', 'Long Biên', 'Gia Lâm',
        'Đông Anh', 'Sóc Sơn', 'Thanh Trì', 'Hoài Đức', 'Đan Phượng', 'Thường Tín', 'Chương Mỹ',
        'Quốc Oai', 'Thạch Thất', 'Mê Linh', 'Sơn Tây', 'Ba Vì', 'Phú Xuyên', 'Ứng Hòa',
        'Mỹ Đức', 'Thanh Oai', 'Phúc Thọ', 'Linh Đàm', 'Mỹ Đình',
    ),
    'TP. Hồ Chí Minh': (
        'Thủ Đức', 'Bình Thạnh', 'Gò Vấp', 'Phú Nhuận', 'Tân Bình', 'Tân Phú', 'Bình Tân',
        'Nhà Bè', 'Củ Chi', 'Hóc Môn', 'Bình Chánh', 'Cần Giờ', 'Sài Gòn', 'Thủ Dầu Một', 'Dĩ An',
        'Thuận An', 'Bến Cát', 'Tân Uyên', 'Bàu Bàng', 'Vũng Tàu', 'Bà Rịa', 'Phú Mỹ', 'Châu Đức',
        'Xuyên Mộc', 'District 7',
        *(f'Quận {number}' for number in range(1, 13)),
    ),
    'Nghệ An': ('Vinh', 'Cửa Lò', 'Hưng Nguyên', 'Nghi Lộc', 'Nghĩa Đàn'),
    'Khánh Hòa': ('Nha Trang', 'Cam Ranh', 'Phan Rang', 'Phan Rang - Tháp Chàm', 'Diên Khánh'),
    'Đồng Nai': ('Biên Hòa', 'Long Thành', 'Nhơn Trạch', 'Đồng Xoài', 'Long Khánh', 'Xuân Lộc', 'Định Quán'),
    'Quảng Ninh': ('Hạ Long', 'Cẩm Phả', 'Móng Cái', 'Uông Bí', 'Đông Triều', 'Quảng Yên', 'Bãi Cháy'),
    'Đắk Lắk': ('Buôn Ma Thuột', 'Tuy Hòa', 'Cư Kuin'),
    'Gia Lai': ('Pleiku', 'Quy Nhơn', 'An Khê', 'Hoài Nhơn'),
    'Lâm Đồng': ('Đà Lạt', 'Bảo Lộc', 'Phan Thiết', 'Gia Nghĩa', 'Đắc Nông', 'Đơn Dương', 'Đức Trọng', 'Lâm Hà'),
    'An Giang': ('Long Xuyên', 'Châu Đốc', 'Rạch Giá', 'Phú Quốc', 'Hà Tiên'),
    'Đồng Tháp': ('Mỹ Tho', 'Cao Lãnh', 'Sa Đéc', 'Chợ Gạo', 'Cái Bè', 'Cai Lậy'),
    'Phú Thọ': ('Việt Trì', 'Vĩnh Yên', 'Phúc Yên', 'Bình Xuyên', 'Tam Đảo', 'Lương Sơn'),
    'Bắc Ninh': ('Từ Sơn', 'Yên Phong', 'Quế Võ', 'Tiên Du', 'Lạng Giang'),
    'Hải Phòng': ('Thủy Nguyên', 'An Dương', 'Kiến An', 'Chí Linh', 'Kinh Môn', 'Cẩm Giàng', 'Hồng Bàng', 'Lê Chân',
        'Hải An', 'Tiên Lãng',
    ),
    'Hưng Yên': ('Văn Lâm', 'Mỹ Hào', 'Yên Mỹ', 'Văn Giang', 'Ân Thi'),
    'Ninh Bình': ('Phủ Lý', 'Tam Điệp', 'Duy Tiên'),
    'Đà Nẵng': ('Hội An', 'Tam Kỳ', 'Hải Châu', 'Thanh Khê', 'Sơn Trà', 'Liên Chiểu', 'Ngũ Hành Sơn', 'Cẩm Lệ',
        'Điện Bàn', 'Núi Thành', 'Thăng Bình', 'Duy Xuyên',
    ),
    'Quảng Trị': ('Đồng Hới', 'Đông Hà'),
    'Tây Ninh': ('Tân An', 'Đức Hòa', 'Bến Lức', 'Cần Giuộc', 'Trảng Bàng'),
    'Vĩnh Long': ('Bến Tre', 'Trà Vinh'),
    'Cần Thơ': ('Ninh Kiều', 'Vị Thanh', 'Cái Răng'),
    'Thái Nguyên': ('Sông Công', 'Phổ Yên'),
    'Thanh Hóa': ('Sầm Sơn', 'Bỉm Sơn', 'Ngọc Lặc', 'Nghi Sơn'),
    'Huế': ('Hương Trà', 'Phú Lộc'),
    'Lào Cai': ('Sa Pa', 'Sapa'),
}


# Ký tự ASCII không phải chữ thường/số -> khoảng trắng (translate nhanh hơn regex trên văn bản dài).
NON_ALNUM = str.maketrans({chr(code): ' ' for code in range(128) if not chr(code).isdigit() and not 'a' <= chr(code) <= 'z'})


def normalize_text(text):
    """Chữ thường, bỏ dấu tiếng Việt và dấu câu: 'TP. Hồ Chí Minh' -> 'tp ho chi minh'.

    Ký tự ngoài bảng chữ Latin (VD: chữ Hán) bị bỏ đi; chạy trên toàn bộ mô tả tin nên cần nhanh.
    """
    text = unicodedata.normalize('NFD', text.lower().replace('đ', 'd'))
    text = text.encode('ascii', 'ignore').decode('ascii')
    return ' '.join(text.translate(NON_ALNUM).split())


@lru_cache(maxsize=1)
def province_names():
    path = finders.find('portal/data/provinces.json')
    if not path:
        return ()
    with open(path, encoding='utf-8') as file:
        return tuple(row[0] for row in json.load(file))


# Tiền tố hành chính được bỏ qua khi so khớp ("tp vinh", "tỉnh bắc ninh").
ADMIN_PREFIXES = ('thanh pho ', 'tp ', 'tinh ', 'thi xa ', 'tx ', 'huyen ', 'quan ', 'thi tran ')


@lru_cache(maxsize=1)
def location_lookup():
    """Tên đã chuẩn hóa -> tỉnh/thành mới: tên tỉnh, viết tắt, tỉnh cũ và quận/huyện."""
    lookup = {}
    for province, districts in DISTRICT_PROVINCES.items():
        for district in districts:
            lookup[normalize_text(district)] = province
    for old, new in OLD_PROVINCES.items():
        lookup[normalize_text(old)] = new
    lookup.update(LOCATION_ALIASES)
    for name in province_names():
        name_key = normalize_text(name)
        lookup[name_key] = name
        lookup[name_key.removeprefix('tp ')] = name
    return lookup


def find_province(key):
    """Tỉnh/thành mới cho một tên đã chuẩn hóa, hoặc None."""
    lookup = location_lookup()
    if key in lookup:
        return lookup[key]
    for prefix in ADMIN_PREFIXES:
        if key.startswith(prefix) and key.removeprefix(prefix) in lookup:
            return lookup[key.removeprefix(prefix)]
    return None


def resolve_location(location):
    """Đổi địa điểm gõ không dấu / viết tắt / tên cũ ("ha noi", "hcm", "Bình Dương", "Cầu Giấy")
    thành tên tỉnh/thành chuẩn; không nhận ra thì giữ nguyên."""
    key = normalize_text(location)
    if not key:
        return location
    return find_province(key) or location


def split_provinces(text):
    """Tách chuỗi nhiều địa điểm ("hà đông, hồ chí minh") thành các tỉnh/thành mới, bỏ trùng.

    Trả về (danh sách tỉnh, danh sách phần không nhận ra).
    """
    provinces, unknown = [], []
    keys = sorted(location_lookup(), key=len, reverse=True)
    for part in text.replace(';', ',').split(','):
        key = normalize_text(part)
        if not key:
            continue
        province = find_province(key)
        if not province:
            padded = f' {key} '
            province = next(
                (location_lookup()[name] for name in keys if len(name) > 3 and f' {name} ' in padded),
                None,
            )
        if not province:
            unknown.append(part.strip())
        elif province not in provinces:
            provinces.append(province)
    return provinces, unknown
