"""Generate Excel-ready UTF-8-SIG seed CSVs for a Persian tech store.

Run from repo root:
    .\\.venv\\Scripts\\python.exe data/seed/generate_seed_csvs.py
"""

import csv
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent

# 14 entangled categories (up to 3 levels deep). Parents MUST appear before children.
# (id_for_ref, name, description, parent_id)
CATEGORIES: list[tuple[int, str, str, int | None]] = [
    (1, "کالای دیجیتال", "محصولات و پکیج‌های ویژه دیجیتال از برندهای معتبر جهانی", None),
    (2, "موبایل و تبلت", "انواع گوشی، تبلت و پکیج‌های همراه", 1),
    (3, "گوشی هوشمند", "گوشی‌های هوشمند پرچم‌دار و میان‌رده", 2),
    (4, "تبلت", "تبلت‌های آموزشی، طراحی و حرفه‌ای", 2),
    (5, "لپ‌تاپ و کامپیوتر", "سیستم‌های آماده، All-in-One و Mini PC", 1),
    (6, "لپ‌تاپ", "لپ‌تاپ‌های گیمینگ، اداری و مهندسی", 5),
    (7, "مانیتور", "مانیتورهای گیمینگ، طراحی و اداری", 5),
    (8, "قطعات کامپیوتر", "پردازنده، کارت گرافیک، حافظه SSD و رم", 5),
    (9, "صوتی و تصویری", "ساندبار، پروژکتور و سیستم‌های صوتی خانگی", 1),
    (10, "هدفون و هندزفری", "هدفون‌های بی‌سیم، گیمینگ و TWS", 9),
    (11, "اسپیکر", "اسپیکرهای بلوتوثی و پرتابل ضدآب", 9),
    (12, "ساعت و گجت پوشیدنی", "ساعت هوشمند، مچ‌بند سلامت و ردیاب", 1),
    (13, "کیبورد و ماوس", "کیبورد مکانیکی و ماوس‌های بی‌سیم و گیمینگ", 1),
    (14, "پاوربانک و شارژر", "پاوربانک، شارژر GaN و کابل‌های فست‌شارژ", 1),
]

# (category_id, arg_name, data_type, is_required, is_filterable, unit, allowed_values)
ATTRIBUTES: list[tuple[int, str, str, bool, bool, str, str]] = [
    # 1: کالای دیجیتال
    (1, "brand", "string", True, True, "", ""),
    (1, "color", "string", True, True, "", "مشکی|سفید|نقره‌ای|آبی|طوسی"),
    (1, "warranty_months", "integer", False, True, "ماه", ""),
    (1, "weight_g", "integer", False, False, "گرم", ""),
    (1, "is_original", "boolean", True, True, "", ""),
    # 2: موبایل و تبلت
    (2, "brand", "string", True, True, "", ""),
    (2, "storage_gb", "integer", True, True, "GB", "64|128|256|512|1024"),
    (2, "color", "string", True, True, "", "مشکی|سفید|نقره‌ای|آبی|بنفش|تیتانیوم"),
    (2, "supports_5g", "boolean", False, True, "", ""),
    (2, "warranty_months", "integer", False, True, "ماه", ""),
    # 3: گوشی هوشمند
    (3, "brand", "string", True, True, "", "Apple|Samsung|Xiaomi|Google|OnePlus|Honor"),
    (3, "storage_gb", "integer", True, True, "GB", "128|256|512|1024"),
    (3, "ram_gb", "integer", True, True, "GB", "6|8|12|16"),
    (3, "screen_inch", "decimal", False, True, "اینچ", ""),
    (3, "supports_5g", "boolean", True, True, "", ""),
    (3, "color", "string", False, True, "", "مشکی|سفید|تیتانیوم|آبی|سبز|بنفش"),
    # 4: تبلت
    (4, "brand", "string", True, True, "", "Apple|Samsung|Xiaomi|Lenovo|Huawei"),
    (4, "screen_inch", "decimal", True, True, "اینچ", ""),
    (4, "storage_gb", "integer", True, True, "GB", "64|128|256|512|1024"),
    (4, "stylus_support", "boolean", True, True, "", ""),
    (4, "cellular", "boolean", False, True, "", ""),
    # 5: لپ‌تاپ و کامپیوتر
    (5, "brand", "string", True, True, "", ""),
    (5, "cpu", "string", True, True, "", ""),
    (5, "ram_gb", "integer", True, True, "GB", "8|16|32|64"),
    (5, "storage_gb", "integer", True, True, "GB", "256|512|1024|2048"),
    (5, "warranty_months", "integer", False, True, "ماه", ""),
    # 6: لپ‌تاپ
    (6, "brand", "string", True, True, "", "Apple|ASUS|Lenovo|HP|Dell|MSI|Acer"),
    (6, "cpu", "string", True, True, "", ""),
    (6, "ram_gb", "integer", True, True, "GB", "8|16|32|64"),
    (6, "storage_gb", "integer", True, True, "GB", "256|512|1024|2048"),
    (6, "gpu", "string", False, True, "", ""),
    (6, "screen_inch", "decimal", True, True, "اینچ", ""),
    # 7: مانیتور
    (7, "brand", "string", True, True, "", "LG|Samsung|ASUS|Dell|BenQ|MSI"),
    (7, "screen_inch", "decimal", True, True, "اینچ", ""),
    (7, "refresh_rate_hz", "integer", True, True, "Hz", "60|75|100|144|165|240"),
    (7, "panel_type", "string", True, True, "", "IPS|VA|OLED|TN"),
    (7, "resolution", "string", True, True, "", "FHD|QHD|4K"),
    # 8: قطعات کامپیوتر
    (8, "brand", "string", True, True, "", ""),
    (8, "part_type", "string", True, True, "", "CPU|GPU|SSD|RAM|Motherboard"),
    (8, "capacity_gb", "integer", False, True, "GB", ""),
    (8, "power_w", "integer", False, False, "W", ""),
    (8, "warranty_months", "integer", True, True, "ماه", ""),
    # 9: صوتی و تصویری
    (9, "brand", "string", True, True, "", ""),
    (9, "power_w", "integer", True, True, "W", ""),
    (9, "hdmi_earc", "boolean", False, True, "", ""),
    (9, "bluetooth", "boolean", True, True, "", ""),
    (9, "warranty_months", "integer", False, True, "ماه", ""),
    # 10: هدفون و هندزفری
    (10, "brand", "string", True, True, "", "Sony|Apple|Bose|Samsung|Sennheiser|JBL|Anker|HyperX"),
    (10, "wireless", "boolean", True, True, "", ""),
    (10, "noise_cancellation", "boolean", True, True, "", ""),
    (10, "battery_hours", "integer", False, True, "ساعت", ""),
    (10, "driver_mm", "integer", False, False, "mm", ""),
    (10, "color", "string", True, True, "", "مشکی|سفید|نقره‌ای|آبی|بژ"),
    # 11: اسپیکر
    (11, "brand", "string", True, True, "", "JBL|Marshall|Bose|Sony|Anker|Harman Kardon"),
    (11, "power_w", "integer", True, True, "W", ""),
    (11, "waterproof", "boolean", True, True, "", ""),
    (11, "battery_hours", "integer", True, True, "ساعت", ""),
    (11, "bluetooth", "boolean", True, True, "", ""),
    # 12: ساعت و گجت پوشیدنی
    (12, "brand", "string", True, True, "", "Apple|Samsung|Garmin|Huawei|Xiaomi|Amazfit"),
    (12, "screen_inch", "decimal", True, True, "اینچ", ""),
    (12, "waterproof", "boolean", True, True, "", ""),
    (12, "gps", "boolean", True, True, "", ""),
    (12, "battery_days", "integer", True, True, "روز", ""),
    # 13: کیبورد و ماوس
    (13, "brand", "string", True, True, "", "Logitech|Razer|Keychron|ASUS|HyperX|SteelSeries"),
    (13, "device_type", "string", True, True, "", "کیبورد|ماوس|ست کیبورد و ماوس"),
    (13, "wireless", "boolean", True, True, "", ""),
    (13, "rgb", "boolean", False, True, "", ""),
    (13, "switch_or_dpi", "string", False, False, "", ""),
    # 14: پاوربانک و شارژر
    (14, "brand", "string", True, True, "", "Anker|Ugreen|Xiaomi|Baseus|Samsung|Apple"),
    (14, "power_w", "integer", True, True, "W", ""),
    (14, "capacity_mah", "integer", False, True, "mAh", ""),
    (14, "fast_charge", "boolean", True, True, "", ""),
    (14, "ports_count", "integer", True, True, "پورت", ""),
]


def _p(
    cat_id: int,
    name: str,
    desc: str,
    price: int,
    inv: int,
    attrs: dict[str, str],
) -> dict[str, str]:
    row: dict[str, str] = {
        "id": "",
        "category_id": str(cat_id),
        "name": name,
        "description": desc,
        "price": str(price),
        "inventory": str(inv),
        "is_active": "true",
    }
    for k, v in attrs.items():
        row[f"attr:{k}"] = v
    return row


PRODUCTS: list[dict[str, str]] = [
    # 1: کالای دیجیتال (10)
    _p(1, "هاب USB-C مدل Anker 555", "هاب ۸ در ۱ با خروجی HDMI 4K و شارژ عبوری ۱۰۰ وات", 4200000, 18, {"brand": "Anker", "color": "طوسی", "warranty_months": "18", "weight_g": "115", "is_original": "true"}),
    _p(1, "درایو اکسترنال Samsung T7 Shield 1TB", "حافظه ضدضربه و ضدآب با سرعت انتقال بالا", 9800000, 12, {"brand": "Samsung", "color": "مشکی", "warranty_months": "24", "weight_g": "98", "is_original": "true"}),
    _p(1, "وب‌کم Logitech Brio 4K", "وب‌کم حرفه‌ای 4K HDR مناسب استریم و جلسات آنلاین", 14500000, 7, {"brand": "Logitech", "color": "مشکی", "warranty_months": "24", "weight_g": "63", "is_original": "true"}),
    _p(1, "میکروفون Blue Yeti X", "میکروفون کاندنسر USB مخصوص پادکست و تولید محتوا", 13200000, 6, {"brand": "Logitech", "color": "مشکی", "warranty_months": "18", "weight_g": "519", "is_original": "true"}),
    _p(1, "داک تاندربولت CalDigit TS4", "داک حرفه‌ای ۱۸ پورت برای مک و لپ‌تاپ‌های ویندوزی", 31500000, 4, {"brand": "CalDigit", "color": "نقره‌ای", "warranty_months": "24", "weight_g": "640", "is_original": "true"}),
    _p(1, "کارت کپچر Elgato HD60 X", "کارت کپچر استریم 4K60 با تاخیر صفر", 15900000, 9, {"brand": "Elgato", "color": "مشکی", "warranty_months": "18", "weight_g": "91", "is_original": "true"}),
    _p(1, "استریم دک Elgato Stream Deck MK.2", "کنترلر ۱۵ کلیدی LCD برای استریمرها و تدوینگران", 12800000, 8, {"brand": "Elgato", "color": "سفید", "warranty_months": "18", "weight_g": "145", "is_original": "true"}),
    _p(1, "روتر وای‌فای ASUS RT-AX86U Pro", "روتر گیمینگ Wi-Fi 6 دو بانده پرسرعت", 19200000, 5, {"brand": "ASUS", "color": "مشکی", "warranty_months": "36", "weight_g": "814", "is_original": "true"}),
    _p(1, "کتابخوان Kindle Paperwhite 2024", "صفحه‌نمایش ۷ اینچ ضدآب با نور گرم قابل تنظیم", 16400000, 10, {"brand": "Amazon", "color": "مشکی", "warranty_months": "12", "weight_g": "211", "is_original": "true"}),
    _p(1, "ردیاب Apple AirTag پک ۴ عددی", "ردیاب دقیق برای کلید، کیف و وسایل شخصی", 8600000, 20, {"brand": "Apple", "color": "سفید", "warranty_months": "12", "weight_g": "44", "is_original": "true"}),

    # 2: موبایل و تبلت (10)
    _p(2, "پک Apple iPhone 16 به همراه قاب MagSafe", "پکیج آماده استفاده شامل گوشی و قاب اصلی", 76500000, 5, {"brand": "Apple", "storage_gb": "128", "color": "مشکی", "supports_5g": "true", "warranty_months": "18"}),
    _p(2, "پک Samsung Galaxy S24 FE و ایرباد", "گوشی میان‌رده پرچم‌دار همراه با هندزفری بی‌سیم", 42500000, 9, {"brand": "Samsung", "storage_gb": "256", "color": "آبی", "supports_5g": "true", "warranty_months": "18"}),
    _p(2, "پک دانشجویی Samsung Tab S9 FE", "تبلت به همراه قلم S Pen و کاور کیبورد", 28900000, 7, {"brand": "Samsung", "storage_gb": "128", "color": "نقره‌ای", "supports_5g": "false", "warranty_months": "18"}),
    _p(2, "پک Xiaomi 14T همراه با ساعت", "پکیج اقتصادی پرقدرت با دوربین Leica", 39800000, 11, {"brand": "Xiaomi", "storage_gb": "256", "color": "مشکی", "supports_5g": "true", "warranty_months": "18"}),
    _p(2, "پک Apple iPad Air M2 و Apple Pencil", "انتخاب عالی برای طراحان و دانشجویان", 58500000, 6, {"brand": "Apple", "storage_gb": "256", "color": "بنفش", "supports_5g": "false", "warranty_months": "18"}),
    _p(2, "گوشی Honor Magic6 Pro پک هدیه", "دوربین تله‌فوتو حرفه‌ای و شارژر اصلی داخل جعبه", 64000000, 4, {"brand": "Honor", "storage_gb": "512", "color": "مشکی", "supports_5g": "true", "warranty_months": "18"}),
    _p(2, "پک کاری Xiaomi Pad 6 Pro", "تبلت پرسرعت با کیبورد بلوتوثی و قلم", 24500000, 10, {"brand": "Xiaomi", "storage_gb": "256", "color": "سفید", "supports_5g": "false", "warranty_months": "18"}),
    _p(2, "پک اقتصادی Redmi Note 13 Pro 5G", "گوشی محبوب میان‌رده به همراه گلس و قاب", 19800000, 22, {"brand": "Xiaomi", "storage_gb": "256", "color": "آبی", "supports_5g": "true", "warranty_months": "18"}),
    _p(2, "پک OnePlus 12 با شارژر ۱۰۰ وات", "عملکرد سریع و شارژ کامل در کمتر از ۳۰ دقیقه", 56000000, 5, {"brand": "OnePlus", "storage_gb": "512", "color": "مشکی", "supports_5g": "true", "warranty_months": "18"}),
    _p(2, "پک Google Pixel 9 با کاور اصلی", "تجربه اندروید خالص و دوربین هوش مصنوعی", 54500000, 6, {"brand": "Google", "storage_gb": "128", "color": "تیتانیوم", "supports_5g": "true", "warranty_months": "12"}),

    # 3: گوشی هوشمند (12)
    _p(3, "Apple iPhone 16 Pro Max", "پرچم‌دار اپل با بدنه تیتانیوم و تراشه A18 Pro", 118000000, 6, {"brand": "Apple", "storage_gb": "256", "ram_gb": "8", "screen_inch": "6.9", "supports_5g": "true", "color": "تیتانیوم"}),
    _p(3, "Apple iPhone 16 Pro", "دوربین سه‌گانه حرفه‌ای و دکمه Camera Control", 99500000, 8, {"brand": "Apple", "storage_gb": "256", "ram_gb": "8", "screen_inch": "6.3", "supports_5g": "true", "color": "مشکی"}),
    _p(3, "Apple iPhone 15", "صفحه Super Retina XDR و پورت USB-C", 61500000, 14, {"brand": "Apple", "storage_gb": "128", "ram_gb": "6", "screen_inch": "6.1", "supports_5g": "true", "color": "آبی"}),
    _p(3, "Samsung Galaxy S24 Ultra", "مجهز به قلم S Pen و قابلیت‌های Galaxy AI", 89000000, 9, {"brand": "Samsung", "storage_gb": "512", "ram_gb": "12", "screen_inch": "6.8", "supports_5g": "true", "color": "تیتانیوم"}),
    _p(3, "Samsung Galaxy S24", "پرچم‌دار خوش‌دست با نمایشگر ۱۲۰ هرتز", 52500000, 12, {"brand": "Samsung", "storage_gb": "256", "ram_gb": "8", "screen_inch": "6.2", "supports_5g": "true", "color": "مشکی"}),
    _p(3, "Samsung Galaxy A55 5G", "میان‌رده محبوب با بدنه فلزی و ضدآب IP67", 23800000, 28, {"brand": "Samsung", "storage_gb": "256", "ram_gb": "8", "screen_inch": "6.6", "supports_5g": "true", "color": "آبی"}),
    _p(3, "Samsung Galaxy A35 5G", "نمایشگر AMOLED روشن و باتری ۵۰۰۰ میلی‌آمپر", 17900000, 30, {"brand": "Samsung", "storage_gb": "128", "ram_gb": "8", "screen_inch": "6.6", "supports_5g": "true", "color": "سفید"}),
    _p(3, "Xiaomi 14 Ultra", "دوربین حرفه‌ای Leica با سنسور ۱ اینچی", 78500000, 4, {"brand": "Xiaomi", "storage_gb": "512", "ram_gb": "16", "screen_inch": "6.73", "supports_5g": "true", "color": "مشکی"}),
    _p(3, "Xiaomi Poco F6 Pro", "قاتل پرچم‌دار با نمایشگر 2K و شارژ ۱۲۰ وات", 32500000, 16, {"brand": "Xiaomi", "storage_gb": "512", "ram_gb": "12", "screen_inch": "6.67", "supports_5g": "true", "color": "سفید"}),
    _p(3, "Google Pixel 9 Pro", "بهترین عکاسی شب و آپدیت مستقیم ۷ ساله گوگل", 76000000, 5, {"brand": "Google", "storage_gb": "256", "ram_gb": "16", "screen_inch": "6.3", "supports_5g": "true", "color": "سبز"}),
    _p(3, "OnePlus 13", "باتری بزرگ و پردازنده Snapdragon نسل جدید", 66500000, 7, {"brand": "OnePlus", "storage_gb": "512", "ram_gb": "16", "screen_inch": "6.82", "supports_5g": "true", "color": "آبی"}),
    _p(3, "Honor 200 Pro", "تخصصی عکاسی پرتره با لنزهای Studio", 34900000, 11, {"brand": "Honor", "storage_gb": "512", "ram_gb": "12", "screen_inch": "6.78", "supports_5g": "true", "color": "سفید"}),

    # 4: تبلت (10)
    _p(4, "Apple iPad Pro M4 13", "نمایشگر OLED دوبل و نازک‌ترین بدنه اپل", 98000000, 5, {"brand": "Apple", "screen_inch": "13", "storage_gb": "256", "stylus_support": "true", "cellular": "false"}),
    _p(4, "Apple iPad Air M2 11", "قدرتمند و سبک مناسب طراحی و مطالعه", 46500000, 9, {"brand": "Apple", "screen_inch": "11", "storage_gb": "128", "stylus_support": "true", "cellular": "false"}),
    _p(4, "Apple iPad 10th Gen", "تبلت اقتصادی و محبوب اپل با پورت USB-C", 25900000, 15, {"brand": "Apple", "screen_inch": "10.9", "storage_gb": "64", "stylus_support": "true", "cellular": "false"}),
    _p(4, "Samsung Galaxy Tab S9 Ultra", "نمایشگر غول‌پیکر AMOLED با قلم S Pen ضدآب", 72000000, 4, {"brand": "Samsung", "screen_inch": "14.6", "storage_gb": "512", "stylus_support": "true", "cellular": "true"}),
    _p(4, "Samsung Galaxy Tab S9", "تبلت پرچم‌دار خوش‌دست مناسب کار و سرگرمی", 49500000, 8, {"brand": "Samsung", "screen_inch": "11", "storage_gb": "256", "stylus_support": "true", "cellular": "false"}),
    _p(4, "Samsung Galaxy Tab A9+", "گزینه اقتصادی مناسب تماشای فیلم و کلاس آنلاین", 14200000, 20, {"brand": "Samsung", "screen_inch": "11", "storage_gb": "128", "stylus_support": "false", "cellular": "true"}),
    _p(4, "Xiaomi Pad 6", "نمایشگر ۱۴۴ هرتز با چهار اسپیکر Dolby Atmos", 19900000, 13, {"brand": "Xiaomi", "screen_inch": "11", "storage_gb": "256", "stylus_support": "true", "cellular": "false"}),
    _p(4, "Xiaomi Redmi Pad SE", "ارزش خرید عالی برای وب‌گردی و آموزش", 11800000, 24, {"brand": "Xiaomi", "screen_inch": "11", "storage_gb": "128", "stylus_support": "false", "cellular": "false"}),
    _p(4, "Lenovo Tab P12", "تبلت ۱۲.۷ اینچی مناسب یادداشت‌برداری و مطالعه", 21500000, 10, {"brand": "Lenovo", "screen_inch": "12.7", "storage_gb": "128", "stylus_support": "true", "cellular": "false"}),
    _p(4, "Huawei MatePad 11.5S", "صفحه مات PaperMatte ضدبازتاب برای مطالعه طولانی", 23900000, 7, {"brand": "Huawei", "screen_inch": "11.5", "storage_gb": "256", "stylus_support": "true", "cellular": "false"}),

    # 5: لپ‌تاپ و کامپیوتر (10)
    _p(5, "Apple Mac mini M4", "کامپیوتر رومیزی فوق‌کم‌حجم و قدرتمند اپل", 52500000, 8, {"brand": "Apple", "cpu": "Apple M4", "ram_gb": "16", "storage_gb": "256", "warranty_months": "18"}),
    _p(5, "Apple Mac Studio M2 Max", "ورک‌استیشن حرفه‌ای برای تدوین و هوش مصنوعی", 148000000, 3, {"brand": "Apple", "cpu": "Apple M2 Max", "ram_gb": "32", "storage_gb": "512", "warranty_months": "18"}),
    _p(5, "Apple iMac 24 M4", "آل‌این‌وان شیک با نمایشگر 4.5K Retina", 104000000, 4, {"brand": "Apple", "cpu": "Apple M4", "ram_gb": "16", "storage_gb": "512", "warranty_months": "18"}),
    _p(5, "ASUS NUC 14 Pro", "مینی‌پی‌سی صنعتی و اداری با پردازنده Core Ultra", 46000000, 7, {"brand": "ASUS", "cpu": "Core Ultra 7", "ram_gb": "16", "storage_gb": "512", "warranty_months": "24"}),
    _p(5, "Lenovo ThinkCentre M70q", "مینی‌پی‌سی جمع‌وجور مناسب شرکت‌ها و دفاتر", 34500000, 10, {"brand": "Lenovo", "cpu": "Core i5-13400T", "ram_gb": "16", "storage_gb": "512", "warranty_months": "24"}),
    _p(5, "HP Pavilion All-in-One 27", "سیستم یکپارچه ۲۷ اینچ مناسب کارهای اداری", 62000000, 5, {"brand": "HP", "cpu": "Core i7-13700T", "ram_gb": "16", "storage_gb": "1024", "warranty_months": "18"}),
    _p(5, "Dell OptiPlex Micro 7010", "کیس کوچک کم‌مصرف و قابل اعتماد سازمانی", 38000000, 9, {"brand": "Dell", "cpu": "Core i5-13500T", "ram_gb": "16", "storage_gb": "512", "warranty_months": "24"}),
    _p(5, "ASUS ExpertCenter AIO E5402", "آل‌این‌وان ۲۴ اینچ با صفحه‌نمایش IPS دقیق", 55000000, 6, {"brand": "ASUS", "cpu": "Core i7-1260P", "ram_gb": "16", "storage_gb": "512", "warranty_months": "24"}),
    _p(5, "Minisforum UM790 Pro", "مینی‌پی‌سی گیمینگ با پردازنده Ryzen 9", 44500000, 6, {"brand": "Minisforum", "cpu": "Ryzen 9 7940HS", "ram_gb": "32", "storage_gb": "1024", "warranty_months": "12"}),
    _p(5, "کیس آماده گیمینگ CartPilot Pro", "اسمبل حرفه‌ای با خنک‌کننده مایع و رم DDR5", 88000000, 4, {"brand": "ASUS", "cpu": "Core i7-14700K", "ram_gb": "32", "storage_gb": "1024", "warranty_months": "24"}),

    # 6: لپ‌تاپ (12)
    _p(6, "Apple MacBook Air 13 M3", "سبک، بی‌صدا با شارژدهی ۱۸ ساعته باتری", 84000000, 9, {"brand": "Apple", "cpu": "Apple M3", "ram_gb": "16", "storage_gb": "512", "gpu": "10-core GPU", "screen_inch": "13.6"}),
    _p(6, "Apple MacBook Pro 14 M4", "نمایشگر Liquid Retina XDR مناسب کارهای سنگین", 142000000, 5, {"brand": "Apple", "cpu": "Apple M4", "ram_gb": "16", "storage_gb": "512", "gpu": "10-core GPU", "screen_inch": "14.2"}),
    _p(6, "ASUS ROG Zephyrus G14", "لپ‌تاپ گیمینگ سبک با نمایشگر OLED و RTX 4070", 136000000, 4, {"brand": "ASUS", "cpu": "Ryzen 9 8945HS", "ram_gb": "32", "storage_gb": "1024", "gpu": "RTX 4070", "screen_inch": "14"}),
    _p(6, "ASUS TUF Gaming F15", "لپ‌تاپ گیمینگ بادوام مناسب بازی و مهندسی", 72500000, 10, {"brand": "ASUS", "cpu": "Core i7-13620H", "ram_gb": "16", "storage_gb": "1024", "gpu": "RTX 4060", "screen_inch": "15.6"}),
    _p(6, "ASUS Vivobook 15", "لپ‌تاپ روزمره خوش‌قیمت مناسب دانشجویان", 34500000, 16, {"brand": "ASUS", "cpu": "Core i5-1335U", "ram_gb": "16", "storage_gb": "512", "gpu": "Intel Iris Xe", "screen_inch": "15.6"}),
    _p(6, "Lenovo Legion 5 Pro", "سیستم خنک‌کننده عالی و نمایشگر 240Hz", 112000000, 6, {"brand": "Lenovo", "cpu": "Core i9-14900HX", "ram_gb": "32", "storage_gb": "1024", "gpu": "RTX 4070", "screen_inch": "16"}),
    _p(6, "Lenovo ThinkPad X1 Carbon", "بیزنس‌لپ‌تاپ فوق‌سبک با کیبورد بی‌نظیر", 119000000, 4, {"brand": "Lenovo", "cpu": "Core Ultra 7", "ram_gb": "16", "storage_gb": "1024", "gpu": "Intel Arc", "screen_inch": "14"}),
    _p(6, "Lenovo LOQ 15IRX9", "ارزش خرید عالی در رده گیمینگ اقتصادی", 58500000, 11, {"brand": "Lenovo", "cpu": "Core i5-13450HX", "ram_gb": "16", "storage_gb": "512", "gpu": "RTX 4050", "screen_inch": "15.6"}),
    _p(6, "HP Spectre x360 14", "لپ‌تاپ لمسی ۲ در ۱ با طراحی لوکس", 108000000, 3, {"brand": "HP", "cpu": "Core Ultra 7", "ram_gb": "16", "storage_gb": "1024", "gpu": "Intel Arc", "screen_inch": "14"}),
    _p(6, "Dell XPS 15 9530", "حاشیه‌های باریک و کیفیت ساخت ممتاز", 128000000, 4, {"brand": "Dell", "cpu": "Core i7-13700H", "ram_gb": "32", "storage_gb": "1024", "gpu": "RTX 4060", "screen_inch": "15.6"}),
    _p(6, "MSI Cyborg 15", "طراحی نیمه‌شفاف و مناسب گیمرهای تازه‌کار", 54500000, 12, {"brand": "MSI", "cpu": "Core i7-13620H", "ram_gb": "16", "storage_gb": "512", "gpu": "RTX 4050", "screen_inch": "15.6"}),
    _p(6, "Acer Swift Go 14", "الترابوک سبک با صفحه‌نمایش OLED باکیفیت", 49000000, 8, {"brand": "Acer", "cpu": "Core Ultra 5", "ram_gb": "16", "storage_gb": "512", "gpu": "Intel Arc", "screen_inch": "14"}),

    # 7: مانیتور (10)
    _p(7, "LG UltraGear 27GP850", "مانیتور گیمینگ Nano IPS با زمان پاسخ ۱ میلی‌ثانیه", 24500000, 8, {"brand": "LG", "screen_inch": "27", "refresh_rate_hz": "165", "panel_type": "IPS", "resolution": "QHD"}),
    _p(7, "LG UltraFine 27UP850", "مناسب طراحی و تدوین با پوشش 95% DCI-P3", 28900000, 6, {"brand": "LG", "screen_inch": "27", "refresh_rate_hz": "60", "panel_type": "IPS", "resolution": "4K"}),
    _p(7, "Samsung Odyssey G7 32", "مانیتور خمیده سریع ۲۴۰ هرتز برای گیمرها", 35500000, 5, {"brand": "Samsung", "screen_inch": "32", "refresh_rate_hz": "240", "panel_type": "VA", "resolution": "QHD"}),
    _p(7, "Samsung Odyssey OLED G8", "کنتراست بی‌نهایت OLED با طراحی فوق‌باریک", 68000000, 3, {"brand": "Samsung", "screen_inch": "34", "refresh_rate_hz": "165", "panel_type": "OLED", "resolution": "QHD"}),
    _p(7, "ASUS ProArt PA278QV", "کالیبره کارخانه‌ای برای طراحان گرافیک", 21500000, 10, {"brand": "ASUS", "screen_inch": "27", "refresh_rate_hz": "75", "panel_type": "IPS", "resolution": "QHD"}),
    _p(7, "ASUS ROG Strix XG27ACS", "مانیتور گیمینگ ۲۷ اینچ سریع با پورت Type-C", 22900000, 9, {"brand": "ASUS", "screen_inch": "27", "refresh_rate_hz": "165", "panel_type": "IPS", "resolution": "QHD"}),
    _p(7, "Dell UltraSharp U2723QE", "پنل IPS Black با رنگ‌های عمیق و هاب USB-C", 39500000, 4, {"brand": "Dell", "screen_inch": "27", "refresh_rate_hz": "60", "panel_type": "IPS", "resolution": "4K"}),
    _p(7, "BenQ PD2705U", "مانیتور تخصصی برنامه‌نویسان و عکاسان", 33500000, 5, {"brand": "BenQ", "screen_inch": "27", "refresh_rate_hz": "60", "panel_type": "IPS", "resolution": "4K"}),
    _p(7, "MSI G244F", "مانیتور گیمینگ اقتصادی Rapid IPS", 11200000, 15, {"brand": "MSI", "screen_inch": "24", "refresh_rate_hz": "165", "panel_type": "IPS", "resolution": "FHD"}),
    _p(7, "LG 24MR400", "مانیتور اداری و دانشجویی ۱۰۰ هرتز خوش‌قیمت", 6900000, 22, {"brand": "LG", "screen_inch": "24", "refresh_rate_hz": "100", "panel_type": "IPS", "resolution": "FHD"}),

    # 8: قطعات کامپیوتر (12)
    _p(8, "AMD Ryzen 7 7800X3D", "بهترین پردازنده گیمینگ با کش 3D V-Cache", 28500000, 10, {"brand": "AMD", "part_type": "CPU", "power_w": "120", "warranty_months": "24"}),
    _p(8, "Intel Core i7-14700K", "۲۰ هسته قدرتمند مناسب رندرینگ و گیم", 26800000, 8, {"brand": "Intel", "part_type": "CPU", "power_w": "125", "warranty_months": "24"}),
    _p(8, "Intel Core i5-14400F", "انتخاب اقتصادی عالی برای سیستم‌های میان‌رده", 12200000, 18, {"brand": "Intel", "part_type": "CPU", "power_w": "65", "warranty_months": "24"}),
    _p(8, "ASUS TUF RTX 4070 Ti Super", "کارت گرافیک ۱۶ گیگابایت مناسب بازی 4K و AI", 64500000, 5, {"brand": "ASUS", "part_type": "GPU", "capacity_gb": "16", "power_w": "285", "warranty_months": "36"}),
    _p(8, "MSI Ventus RTX 4060 Ti", "کارت گرافیک کم‌مصرف و خنک مناسب 1440p", 29500000, 9, {"brand": "MSI", "part_type": "GPU", "capacity_gb": "8", "power_w": "160", "warranty_months": "36"}),
    _p(8, "Gigabyte RX 7800 XT Gaming OC", "۱۶ گیگ VRAM و عملکرد عالی در رزولوشن 2K", 36500000, 6, {"brand": "Gigabyte", "part_type": "GPU", "capacity_gb": "16", "power_w": "263", "warranty_months": "36"}),
    _p(8, "Samsung 990 Pro 2TB NVMe", "اس‌اس‌دی PCIe 4.0 با سرعت خواندن ۷۴۵۰ MB/s", 12900000, 14, {"brand": "Samsung", "part_type": "SSD", "capacity_gb": "2000", "warranty_months": "36"}),
    _p(8, "WD Black SN850X 1TB", "اس‌اس‌دی گیمینگ پرسرعت سازگار با PS5 و PC", 6800000, 20, {"brand": "Western Digital", "part_type": "SSD", "capacity_gb": "1000", "warranty_months": "36"}),
    _p(8, "Crucial P3 Plus 1TB", "اس‌اس‌دی NVMe اقتصادی با کارایی مطمئن", 4900000, 25, {"brand": "Crucial", "part_type": "SSD", "capacity_gb": "1000", "warranty_months": "24"}),
    _p(8, "Corsair Vengeance DDR5 32GB 6000", "کیت رم ۲×۱۶ گیگابایت مناسب پلتفرم‌های جدید", 8900000, 16, {"brand": "Corsair", "part_type": "RAM", "capacity_gb": "32", "warranty_months": "36"}),
    _p(8, "G.Skill Trident Z5 RGB 64GB", "کیت رم حرفه‌ای با نورپردازی و تاخیر پایین", 17500000, 7, {"brand": "G.Skill", "part_type": "RAM", "capacity_gb": "64", "warranty_months": "36"}),
    _p(8, "ASUS ROG Strix B650E-F", "مادربرد AM5 با پشتیبانی PCIe 5.0 و Wi-Fi 6E", 21800000, 6, {"brand": "ASUS", "part_type": "Motherboard", "warranty_months": "36"}),

    # 9: صوتی و تصویری (10)
    _p(9, "ساندبار Samsung HW-Q990D", "سیستم صوتی ۱۱.۱.۴ کاناله Dolby Atmos", 68000000, 3, {"brand": "Samsung", "power_w": "656", "hdmi_earc": "true", "bluetooth": "true", "warranty_months": "18"}),
    _p(9, "ساندبار Sony HT-S400", "ساندبار ۲.۱ کاناله با ساب‌ووفر بی‌سیم", 16800000, 8, {"brand": "Sony", "power_w": "330", "hdmi_earc": "true", "bluetooth": "true", "warranty_months": "18"}),
    _p(9, "ساندبار JBL Bar 500", "صدای فراگیر و بیس عمیق برای سینمای خانگی", 29500000, 5, {"brand": "JBL", "power_w": "590", "hdmi_earc": "true", "bluetooth": "true", "warranty_months": "18"}),
    _p(9, "ویدیو پروژکتور Samsung Freestyle 2", "پروژکتور پرتابل هوشمند با چرخش ۱۸۰ درجه", 42000000, 4, {"brand": "Samsung", "power_w": "50", "hdmi_earc": "false", "bluetooth": "true", "warranty_months": "18"}),
    _p(9, "پروژکتور XGIMI MoGo 2 Pro", "پروژکتور اندروید تی‌وی FHD با فوکوس خودکار", 31000000, 6, {"brand": "XGIMI", "power_w": "65", "hdmi_earc": "false", "bluetooth": "true", "warranty_months": "12"}),
    _p(9, "ساندبار Bose Smart Soundbar 600", "جمع‌وجور با صدای بسیار شفاف و Dolby Atmos", 34500000, 4, {"brand": "Bose", "power_w": "120", "hdmi_earc": "true", "bluetooth": "true", "warranty_months": "18"}),
    _p(9, "ساب‌ووفر Sonos Sub Mini", "بیس دقیق و بدون لرزش مناسب اتاق نشیمن", 27800000, 5, {"brand": "Sonos", "power_w": "100", "hdmi_earc": "false", "bluetooth": "false", "warranty_months": "18"}),
    _p(9, "سیستم صوتی LG S75Q", "ساندبار ۳.۱.۲ کاناله Meridian با eARC", 21900000, 7, {"brand": "LG", "power_w": "380", "hdmi_earc": "true", "bluetooth": "true", "warranty_months": "18"}),
    _p(9, "مدیا پلیر Apple TV 4K 128GB", "پخش‌کننده 4K HDR با Dolby Vision و Ethernet", 12500000, 12, {"brand": "Apple", "power_w": "10", "hdmi_earc": "true", "bluetooth": "true", "warranty_months": "12"}),
    _p(9, "پخش‌کننده Xiaomi TV Box S 2nd Gen", "اندروید باکس 4K اقتصادی با ریموت صوتی", 4400000, 20, {"brand": "Xiaomi", "power_w": "10", "hdmi_earc": "false", "bluetooth": "true", "warranty_months": "12"}),

    # 10: هدفون و هندزفری (12)
    _p(10, "Sony WH-1000XM5", "برترین نویزکنسلینگ دورگوش با شارژدهی ۳۰ ساعته", 22500000, 11, {"brand": "Sony", "wireless": "true", "noise_cancellation": "true", "battery_hours": "30", "driver_mm": "30", "color": "مشکی"}),
    _p(10, "Sony WF-1000XM5", "ایرباد پرچم‌دار سونی با کیفیت صدای Hi-Res", 16900000, 10, {"brand": "Sony", "wireless": "true", "noise_cancellation": "true", "battery_hours": "24", "driver_mm": "8", "color": "مشکی"}),
    _p(10, "Apple AirPods Pro 2 USB-C", "نویزکنسلینگ تطبیقی و صدای فضایی اپل", 16200000, 18, {"brand": "Apple", "wireless": "true", "noise_cancellation": "true", "battery_hours": "30", "driver_mm": "11", "color": "سفید"}),
    _p(10, "Apple AirPods Max USB-C", "هدفون لوکس آلومینیومی با کیفیت صدای بی‌نظیر", 39500000, 4, {"brand": "Apple", "wireless": "true", "noise_cancellation": "true", "battery_hours": "20", "driver_mm": "40", "color": "نقره‌ای"}),
    _p(10, "Bose QuietComfort Ultra", "راحتی فوق‌العاده در استفاده طولانی و ANC عالی", 27800000, 6, {"brand": "Bose", "wireless": "true", "noise_cancellation": "true", "battery_hours": "24", "driver_mm": "35", "color": "مشکی"}),
    _p(10, "Samsung Galaxy Buds3 Pro", "طراحی جدید و حذف نویز هوشمند Galaxy AI", 13900000, 14, {"brand": "Samsung", "wireless": "true", "noise_cancellation": "true", "battery_hours": "26", "driver_mm": "10", "color": "نقره‌ای"}),
    _p(10, "Sennheiser Momentum 4", "شارژدهی ۶۰ ساعته و امضای صوتی حرفه‌ای", 23200000, 7, {"brand": "Sennheiser", "wireless": "true", "noise_cancellation": "true", "battery_hours": "60", "driver_mm": "42", "color": "بژ"}),
    _p(10, "Anker Soundcore Space Q45", "بهترین ارزش خرید نویزکنسلینگ زیر ۱۰ میلیون", 6400000, 22, {"brand": "Anker", "wireless": "true", "noise_cancellation": "true", "battery_hours": "50", "driver_mm": "40", "color": "آبی"}),
    _p(10, "Anker Soundcore Liberty 4 NC", "ایرباد خوش‌قیمت با حذف نویز قدرتمند", 5200000, 25, {"brand": "Anker", "wireless": "true", "noise_cancellation": "true", "battery_hours": "50", "driver_mm": "11", "color": "مشکی"}),
    _p(10, "JBL Tune 720BT", "هدفون سبک روزمره با باتری ۷۶ ساعته", 3900000, 30, {"brand": "JBL", "wireless": "true", "noise_cancellation": "false", "battery_hours": "76", "driver_mm": "40", "color": "مشکی"}),
    _p(10, "HyperX Cloud III Wireless", "هدست گیمینگ بی‌سیم با میکروفون فوق‌شفاف", 9800000, 12, {"brand": "HyperX", "wireless": "true", "noise_cancellation": "false", "battery_hours": "120", "driver_mm": "53", "color": "مشکی"}),
    _p(10, "HyperX Cloud II باسیم", "هدست افسانه‌ای گیمینگ با صدای ۷.۱", 5600000, 15, {"brand": "HyperX", "wireless": "false", "noise_cancellation": "false", "driver_mm": "53", "color": "مشکی"}),

    # 11: اسپیکر (10)
    _p(11, "JBL Flip 6", "اسپیکر پرتابل ضدآب IP67 با صدای شفاف", 7200000, 18, {"brand": "JBL", "power_w": "30", "waterproof": "true", "battery_hours": "12", "bluetooth": "true"}),
    _p(11, "JBL Charge 5", "مجهز به پاوربانک داخلی و بیس قدرتمند", 10900000, 14, {"brand": "JBL", "power_w": "40", "waterproof": "true", "battery_hours": "20", "bluetooth": "true"}),
    _p(11, "JBL Xtreme 4", "اسپیکر فضای باز با بند دوشی و باتری تعویض‌پذیر", 21500000, 6, {"brand": "JBL", "power_w": "100", "waterproof": "true", "battery_hours": "24", "bluetooth": "true"}),
    _p(11, "Marshall Emberton III", "طراحی کلاسیک راک با صدای ۳۶۰ درجه", 11800000, 9, {"brand": "Marshall", "power_w": "38", "waterproof": "true", "battery_hours": "32", "bluetooth": "true"}),
    _p(11, "Marshall Acton III", "اسپیکر رومیزی شیک با صدای گرم و پرجزئیات", 19200000, 5, {"brand": "Marshall", "power_w": "60", "waterproof": "false", "battery_hours": "0", "bluetooth": "true"}),
    _p(11, "Bose SoundLink Flex 2", "فوق‌العاده مقاوم و شناور روی آب", 10400000, 11, {"brand": "Bose", "power_w": "20", "waterproof": "true", "battery_hours": "12", "bluetooth": "true"}),
    _p(11, "Sony ULT Field 1", "دکمه ULT برای تقویت بیس در مهمانی‌های کوچک", 8100000, 12, {"brand": "Sony", "power_w": "25", "waterproof": "true", "battery_hours": "12", "bluetooth": "true"}),
    _p(11, "Anker Soundcore Motion+", "صدای Hi-Res با توان ۳۰ وات و ارزش خرید بالا", 6200000, 17, {"brand": "Anker", "power_w": "30", "waterproof": "true", "battery_hours": "12", "bluetooth": "true"}),
    _p(11, "Harman Kardon Aura Studio 4", "طراحی شفاف نمادین با نورپردازی محیطی", 22900000, 4, {"brand": "Harman Kardon", "power_w": "130", "waterproof": "false", "battery_hours": "0", "bluetooth": "true"}),
    _p(11, "Harman Kardon Onyx Studio 8", "اسپیکر خانگی پرقدرت با بیس عمیق", 18500000, 6, {"brand": "Harman Kardon", "power_w": "50", "waterproof": "false", "battery_hours": "8", "bluetooth": "true"}),

    # 12: ساعت و گجت پوشیدنی (10)
    _p(12, "Apple Watch Ultra 2", "بدنه تیتانیوم مقاوم مناسب غواصی و کوهنوردی", 54500000, 5, {"brand": "Apple", "screen_inch": "1.92", "waterproof": "true", "gps": "true", "battery_days": "3"}),
    _p(12, "Apple Watch Series 10 46mm", "نمایشگر بزرگ و نازک‌ترین ساعت اپل", 28900000, 10, {"brand": "Apple", "screen_inch": "1.96", "waterproof": "true", "gps": "true", "battery_days": "2"}),
    _p(12, "Apple Watch SE 2 44mm", "ساعت هوشمند اقتصادی با امکانات کامل ورزشی", 16800000, 14, {"brand": "Apple", "screen_inch": "1.78", "waterproof": "true", "gps": "true", "battery_days": "2"}),
    _p(12, "Samsung Galaxy Watch Ultra", "ساعت حرفه‌ای ضدضربه با GPS دو فرکانسه", 38500000, 6, {"brand": "Samsung", "screen_inch": "1.5", "waterproof": "true", "gps": "true", "battery_days": "4"}),
    _p(12, "Samsung Galaxy Watch 7 44mm", "پایش دقیق خواب و ضربان قلب با Wear OS", 18500000, 12, {"brand": "Samsung", "screen_inch": "1.47", "waterproof": "true", "gps": "true", "battery_days": "2"}),
    _p(12, "Garmin Fenix 8", "ساعت تخصصی ورزشکاران حرفه‌ای با باتری عالی", 72000000, 3, {"brand": "Garmin", "screen_inch": "1.4", "waterproof": "true", "gps": "true", "battery_days": "16"}),
    _p(12, "Garmin Forerunner 265", "بهترین انتخاب برای دوندگان با صفحه AMOLED", 29500000, 7, {"brand": "Garmin", "screen_inch": "1.3", "waterproof": "true", "gps": "true", "battery_days": "13"}),
    _p(12, "Huawei Watch GT 5 Pro", "باتری ۲ هفته‌ای و طراحی کلاسیک تیتانیومی", 19800000, 9, {"brand": "Huawei", "screen_inch": "1.43", "waterproof": "true", "gps": "true", "battery_days": "14"}),
    _p(12, "Amazfit Balance", "ساعت سبک با تحلیل ترکیب بدن و GPS دقیق", 12900000, 11, {"brand": "Amazfit", "screen_inch": "1.5", "waterproof": "true", "gps": "true", "battery_days": "14"}),
    _p(12, "Xiaomi Smart Band 9", "مچ‌بند سلامت اقتصادی با صفحه روشن AMOLED", 2450000, 35, {"brand": "Xiaomi", "screen_inch": "1.62", "waterproof": "true", "gps": "false", "battery_days": "21"}),

    # 13: کیبورد و ماوس (12)
    _p(13, "Logitech MX Master 3S", "بهترین ماوس ارگونومیک برای برنامه‌نویسان و طراحان", 7400000, 16, {"brand": "Logitech", "device_type": "ماوس", "wireless": "true", "rgb": "false", "switch_or_dpi": "8000 DPI"}),
    _p(13, "Logitech G Pro X Superlight 2", "ماوس گیمینگ فوق‌سبک ۶۰ گرمی ورزش‌های الکترونیک", 10900000, 9, {"brand": "Logitech", "device_type": "ماوس", "wireless": "true", "rgb": "false", "switch_or_dpi": "44000 DPI"}),
    _p(13, "Logitech MX Keys S", "کیبورد بی‌سیم بی‌صدا با نور پس‌زمینه هوشمند", 7900000, 12, {"brand": "Logitech", "device_type": "کیبورد", "wireless": "true", "rgb": "false", "switch_or_dpi": "Low-profile"}),
    _p(13, "Keychron K2 Pro", "کیبورد مکانیکی ۷۵٪ سازگار با Mac و Windows", 8500000, 11, {"brand": "Keychron", "device_type": "کیبورد", "wireless": "true", "rgb": "true", "switch_or_dpi": "Brown Switch"}),
    _p(13, "Keychron Q1 Max", "کیبورد کاستوم تمام‌آلومینیومی با صدای تایپ بی‌نظیر", 14800000, 5, {"brand": "Keychron", "device_type": "کیبورد", "wireless": "true", "rgb": "true", "switch_or_dpi": "Banana Switch"}),
    _p(13, "Razer DeathAdder V3 Pro", "ماوس ارگونومیک گیمینگ بی‌سیم ۶۳ گرمی", 9600000, 8, {"brand": "Razer", "device_type": "ماوس", "wireless": "true", "rgb": "false", "switch_or_dpi": "30000 DPI"}),
    _p(13, "Razer BlackWidow V4 Pro", "کیبورد گیمینگ فول‌سایز با ولوم کنترل و استراحتگاه", 15200000, 4, {"brand": "Razer", "device_type": "کیبورد", "wireless": "false", "rgb": "true", "switch_or_dpi": "Green Switch"}),
    _p(13, "ASUS ROG Azoth", "کیبورد مکانیکی گیمینگ با نمایشگر OLED", 17900000, 5, {"brand": "ASUS", "device_type": "کیبورد", "wireless": "true", "rgb": "true", "switch_or_dpi": "NX Red Switch"}),
    _p(13, "HyperX Alloy Origins Core", "کیبورد مکانیکی TKL مقاوم با بدنه آلومینیومی", 5800000, 14, {"brand": "HyperX", "device_type": "کیبورد", "wireless": "false", "rgb": "true", "switch_or_dpi": "Red Switch"}),
    _p(13, "SteelSeries Aerox 3 Wireless", "ماوس فوق‌سبک لانه زنبوری مقاوم در برابر پاشش آب", 5400000, 13, {"brand": "SteelSeries", "device_type": "ماوس", "wireless": "true", "rgb": "true", "switch_or_dpi": "18000 DPI"}),
    _p(13, "Logitech MK295 Silent", "ست کیبورد و ماوس بی‌سیم کاملا بی‌صدا برای دفتر", 2650000, 26, {"brand": "Logitech", "device_type": "ست کیبورد و ماوس", "wireless": "true", "rgb": "false", "switch_or_dpi": "Membrane"}),
    _p(13, "Logitech G305 Lightspeed", "ماوس گیمینگ بی‌سیم اقتصادی با باتری بادوام", 2950000, 24, {"brand": "Logitech", "device_type": "ماوس", "wireless": "true", "rgb": "false", "switch_or_dpi": "12000 DPI"}),

    # 14: پاوربانک و شارژر (10)
    _p(14, "Anker Prime 20000mAh 200W", "پاوربانک قدرتمند مناسب شارژ هم‌زمان دو لپ‌تاپ", 9200000, 9, {"brand": "Anker", "power_w": "200", "capacity_mah": "20000", "fast_charge": "true", "ports_count": "3"}),
    _p(14, "Anker 735 GaNPrime 65W", "شارژر ۳ پورت کوچک با تکنولوژی GaN", 3900000, 22, {"brand": "Anker", "power_w": "65", "fast_charge": "true", "ports_count": "3"}),
    _p(14, "Anker MagGo 10000mAh Qi2", "پاوربانک مگ‌سیف با استند تاشو و شارژ ۱۵ وات", 5400000, 15, {"brand": "Anker", "power_w": "15", "capacity_mah": "10000", "fast_charge": "true", "ports_count": "2"}),
    _p(14, "Ugreen Nexode 100W GaN", "آداپتور دیواری ۴ پورت مناسب مک‌بوک و گوشی", 4600000, 18, {"brand": "Ugreen", "power_w": "100", "fast_charge": "true", "ports_count": "4"}),
    _p(14, "Ugreen Nexode 140W GaN", "فست‌شارژ پرقدرت با کابل 240W در جعبه", 6400000, 10, {"brand": "Ugreen", "power_w": "140", "fast_charge": "true", "ports_count": "3"}),
    _p(14, "Baseus Blade 20000mAh 100W", "پاوربانک باریک کتابی مخصوص کیف لپ‌تاپ", 5800000, 12, {"brand": "Baseus", "power_w": "100", "capacity_mah": "20000", "fast_charge": "true", "ports_count": "4"}),
    _p(14, "Xiaomi Power Bank 20000mAh 33W", "پاوربانک اقتصادی با دو خروجی USB و Type-C", 2450000, 28, {"brand": "Xiaomi", "power_w": "33", "capacity_mah": "20000", "fast_charge": "true", "ports_count": "3"}),
    _p(14, "Samsung 45W Super Fast Charger", "آداپتور اصلی ۴۵ وات مناسب سری S Ultra", 2300000, 25, {"brand": "Samsung", "power_w": "45", "fast_charge": "true", "ports_count": "1"}),
    _p(14, "Apple 20W USB-C Power Adapter", "شارژر اصلی اپل مناسب آیفون و آیپد", 1950000, 30, {"brand": "Apple", "power_w": "20", "fast_charge": "true", "ports_count": "1"}),
    _p(14, "Baseus GaN5 Pro 65W", "شارژر کوچک مسافرتی با ۲ پورت Type-C و ۱ USB", 2850000, 20, {"brand": "Baseus", "power_w": "65", "fast_charge": "true", "ports_count": "3"}),
]


def write_categories() -> None:
    path = OUT_DIR / "categories.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "name", "description", "parent_id"])
        writer.writeheader()
        for _ref_id, name, desc, parent_id in CATEGORIES:
            writer.writerow(
                {
                    "id": "",
                    "name": name,
                    "description": desc,
                    "parent_id": "" if parent_id is None else str(parent_id),
                }
            )


def write_attributes() -> None:
    path = OUT_DIR / "category_attributes.csv"
    fieldnames = [
        "id",
        "category_id",
        "arg_name",
        "data_type",
        "is_required",
        "is_filterable",
        "unit",
        "allowed_values",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for cat_id, arg_name, dtype, req, filt, unit, allowed in ATTRIBUTES:
            writer.writerow(
                {
                    "id": "",
                    "category_id": str(cat_id),
                    "arg_name": arg_name,
                    "data_type": dtype,
                    "is_required": "true" if req else "false",
                    "is_filterable": "true" if filt else "false",
                    "unit": unit,
                    "allowed_values": allowed,
                }
            )


def write_products() -> None:
    path = OUT_DIR / "products.csv"
    attr_cols = sorted({k for row in PRODUCTS for k in row if k.startswith("attr:")})
    fieldnames = [
        "id",
        "category_id",
        "name",
        "description",
        "price",
        "inventory",
        "is_active",
        *attr_cols,
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in PRODUCTS:
            writer.writerow({col: row.get(col, "") for col in fieldnames})


if __name__ == "__main__":
    write_categories()
    write_attributes()
    write_products()
    print(
        f"Generated {len(CATEGORIES)} categories, "
        f"{len(ATTRIBUTES)} attributes, "
        f"{len(PRODUCTS)} products in {OUT_DIR}"
    )
