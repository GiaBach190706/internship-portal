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


def normalize_text(text):
    """Chữ thường, bỏ dấu tiếng Việt và dấu câu: 'TP. Hồ Chí Minh' -> 'tp ho chi minh'."""
    text = unicodedata.normalize('NFD', text.lower().replace('đ', 'd'))
    text = ''.join(char for char in text if not unicodedata.combining(char))
    return ' '.join(''.join(char if char.isalnum() else ' ' for char in text).split())


@lru_cache(maxsize=1)
def province_names():
    path = finders.find('portal/data/provinces.json')
    if not path:
        return ()
    with open(path, encoding='utf-8') as file:
        return tuple(row[0] for row in json.load(file))


def resolve_location(location):
    """Đổi địa điểm gõ không dấu / viết tắt ("ha noi", "hcm") thành tên tỉnh/thành chuẩn."""
    key = normalize_text(location)
    if not key:
        return location
    if key in LOCATION_ALIASES:
        return LOCATION_ALIASES[key]
    for name in province_names():
        name_key = normalize_text(name)
        if key in (name_key, name_key.removeprefix('tp ')):
            return name
    return location
