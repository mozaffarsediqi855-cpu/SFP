# config.py
# ============================================================
# تنظیمات اصلی برنامه صرافی
# همه مسیرها، تنظیمات عمومی، فایل settings.json و مسیر دیتابیس از اینجا کنترل می‌شود
# ============================================================

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict


# ============================================================
# تشخیص حالت اجرا: development یا فایل EXE ساخته‌شده با PyInstaller
# ============================================================

IS_FROZEN = getattr(sys, 'frozen', False)

# مسیر ریشه پروژه (جایی که فایل‌های برنامه هستند)
if IS_FROZEN:
    BASE_DIR = Path(getattr(sys, "_MEIPASS"))
else:
    BASE_DIR = Path(__file__).resolve().parent

# مسیر داده‌های کاربر (قابل نوشتن) — وقتی EXE است در AppData، وگرن در همان پوشه پروژه
if IS_FROZEN:
    # وقتی با نصب‌کننده نصب شده و در Program Files است
    USER_DATA_DIR = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData' / 'Local')) / 'SFP Finance Pro'
else:
    # وقتی در حال توسعه با python main.py اجرا می‌شود
    USER_DATA_DIR = BASE_DIR


# ============================================================
# مسیرهای اصلی پروژه
# ============================================================

# داده‌های قابل نوشتن (دیتابیس، تنظیمات، لاگ، بکاپ) → AppData
DATA_DIR = USER_DATA_DIR / "data"
DB_PATH = DATA_DIR / "sarafi.db"
BACKUP_DIR = DATA_DIR / "backups"
LOG_DIR = DATA_DIR / "logs"
REPORTS_DIR = USER_DATA_DIR / "reports"
SETTINGS_FILE = DATA_DIR / "settings.json"

# فایل‌های فقط‌خواندنی (عکس، آیکون، فونت، ترجمه) → پوشه نصب
ASSETS_DIR = BASE_DIR / "assets"
ICONS_DIR = ASSETS_DIR / "icons"
IMAGES_DIR = ASSETS_DIR / "images"
FONTS_DIR = ASSETS_DIR / "fonts"
TRANSLATIONS_DIR = BASE_DIR / "translations"


# ============================================================
# ساخت پوشه‌های مورد نیاز
# ============================================================

def ensure_directories() -> None:
    """
    اگر پوشه‌های لازم وجود نداشته باشند، خودکار ساخته می‌شوند.
    پوشه‌های قابل نوشتن در AppData و پوشه‌های فقط‌خواندنی در محل نصب.
    """
    # پوشه‌هایی که برنامه در آن‌ها می‌نویسد (حتماً باید ساخته شوند)
    writable_dirs = [DATA_DIR, BACKUP_DIR, LOG_DIR, REPORTS_DIR]
    for directory in writable_dirs:
        directory.mkdir(parents=True, exist_ok=True)

    # پوشه‌های فقط‌خواندنی (در حالت EXE قبلاً توسط PyInstaller ساخته شده‌اند)
    # در حالت توسعه اگر نباشند، ساخته می‌شوند
    readonly_dirs = [ASSETS_DIR, ICONS_DIR, IMAGES_DIR, FONTS_DIR, TRANSLATIONS_DIR]
    for directory in readonly_dirs:
        directory.mkdir(parents=True, exist_ok=True)


ensure_directories()


# ============================================================
# تنظیمات پیش‌فرض برنامه
# ============================================================

DEFAULT_SETTINGS: Dict[str, Any] = {
    # اطلاعات شرکت / صرافی
    "company_name": "SFP",
    "name_company": "SFP",  # برای سازگاری با کدهای قبلی
    "company_address": "",
    "company_phone": "",
    "company_email": "",
    "company_logo": "",
    "daily_image": "",

    # کاربران و سطح دسترسی
    "employee_name": "کارمند",
    "employee_password": "1234",
    "employee_password_hash": "",
    "employee_permissions": {
        "dashboard": True,
        "customers": True,
        "exchangers": True,
        "transfers": True,
        "treasury": True,
        "reports": False,
        "journal": False,
        "notes": True,
        "settings": False,
        "rates": False,
        "backup": False,
        "edit": True,
        "delete": False
    },


    # ظاهر و زبان
    "language": "fa",
    "theme": "dark",
    "date_format": "shamsi",

    # ارز و محاسبات
    "default_currency": "USD",
    "decimal_places": 2,
    "allow_negative_balance": True,
    "allow_negative_treasury": True,

    # بکاپ
    "auto_backup": True,
    "backup_path": str(BACKUP_DIR),
    "backup_local_path": str(BACKUP_DIR),
    "auto_backup_enabled": False,
    "auto_backup_frequency": "daily",
    "auto_backup_last": "",
    "backup_keep_last": 10,
    "network_backup_enabled": False,
    "network_backup_path": "",
    "cloud_backup_enabled": False,
    "cloud_backup_server": "",
    "cloud_backup_token": "",


    # گزارش و PDF
    "pdf_path": str(REPORTS_DIR),
    "show_logo": 1,
    "show_footer": 1,
    "footer_text": "تمامی حقوق محفوظ است",
    "page_size": "A4",

    # نرخ ارز
    "exchange_rate_mode": "manual",
    "api_service": "ExchangeRate-API (رایگان)",
    "api_key": "",
    "api_url": "https://api.exchangerate-api.com/v4/latest/USD",

    # امنیت فعلی برنامه
    # بعداً این بخش را حرفه‌ای‌تر می‌کنیم و رمز را هش‌شده داخل دیتابیس می‌بریم.
    "require_login": True,
    "admin_username": "admin",
    "admin_password": "9800",
    "admin_password_hash": "",

    # لاگ و فعالیت‌ها
    "enable_activity_log": True,

    # آینده آنلاین / چندکاربره
    # فعلاً استفاده نمی‌شود، اما برای رشد آینده ساختار را آماده نگه می‌دارد.
    "app_mode": "desktop",
    "server_url": "",
    "sync_enabled": False,
}


# ============================================================
# پاک‌سازی و کامل‌سازی تنظیمات
# ============================================================

def _to_bool(value: Any, default: bool = False) -> bool:
    """
    تبدیل مقدارهای مختلف به True/False.
    """
    if isinstance(value, bool):
        return value

    if isinstance(value, int):
        return value == 1

    if isinstance(value, str):
        return value.strip().lower() in ["1", "true", "yes", "on", "فعال"]

    return default


def _to_int(value: Any, default: int = 0) -> int:
    """
    تبدیل امن مقدار به عدد صحیح.
    """
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def normalize_settings(settings: Dict[str, Any] | None) -> Dict[str, Any]:
    """
    تنظیمات خوانده‌شده از فایل را با تنظیمات پیش‌فرض ترکیب می‌کند.
    اگر کلیدی کم باشد، خودکار مقدار پیش‌فرض می‌گیرد.
    """
    source = settings if isinstance(settings, dict) else {}

    normalized = DEFAULT_SETTINGS.copy()
    normalized.update(source)

    # سازگاری با نسخه قبلی که name_company داشت
    if source.get("name_company") and not source.get("company_name"):
        normalized["company_name"] = source.get("name_company")

    # هر دو کلید را هم‌ارزش نگه می‌داریم تا کدهای قدیمی و جدید خطا ندهند
    normalized["name_company"] = normalized.get("company_name", "SFP")

    # مسیرها اگر خالی بودند، دوباره مقدار درست بگیرند
    if not normalized.get("backup_path"):
        normalized["backup_path"] = str(BACKUP_DIR)

    if not normalized.get("pdf_path"):
        normalized["pdf_path"] = str(REPORTS_DIR)

    # پاک‌سازی متن‌های مهم
    for key in [
        "company_name",
        "name_company",
        "daily_image",
        "employee_name",
        "employee_password",
        "employee_password_hash",
        "backup_local_path",
        "network_backup_path",
        "cloud_backup_server",
        "cloud_backup_token",
        "language",
        "theme",
        "date_format",
        "default_currency",
        "exchange_rate_mode",
        "api_service",
        "api_key",
        "api_url",
        "admin_username",
        "admin_password",
        "admin_password_hash",
        "app_mode",
        "server_url",
    ]:
        if key in normalized and normalized[key] is not None:
            normalized[key] = str(normalized[key]).strip()

    # تبدیل مقدارهای عددی
    normalized["decimal_places"] = _to_int(normalized.get("decimal_places"), 2)
    normalized["show_logo"] = _to_int(normalized.get("show_logo"), 1)
    normalized["show_footer"] = _to_int(normalized.get("show_footer"), 1)

    # تبدیل مقدارهای True/False
    normalized["auto_backup"] = _to_bool(normalized.get("auto_backup"), True)
    normalized["require_login"] = _to_bool(normalized.get("require_login"), False)
    normalized["enable_activity_log"] = _to_bool(
        normalized.get("enable_activity_log"),
        True,
    )
    normalized["allow_negative_balance"] = _to_bool(
        normalized.get("allow_negative_balance"),
        True,
    )
    normalized["allow_negative_treasury"] = _to_bool(
        normalized.get("allow_negative_treasury"),
        True,
    )
    normalized["sync_enabled"] = _to_bool(normalized.get("sync_enabled"), False)

    # تکمیل تنظیمات کارمند و بکاپ
    if not normalized.get("employee_name"):
        normalized["employee_name"] = "کارمند"
    # فقط در نسخه‌های قدیمی که هنوز هش ندارند، رمز پیش‌فرض خام را نگه می‌داریم.
    # وقتی هش موجود است، رمز خام باید خالی بماند.
    if not normalized.get("employee_password_hash") and not normalized.get("employee_password"):
        normalized["employee_password"] = "1234"
    elif normalized.get("employee_password_hash"):
        normalized["employee_password"] = ""

    default_employee_permissions = DEFAULT_SETTINGS.get("employee_permissions", {})
    perms = normalized.get("employee_permissions")
    if not isinstance(perms, dict):
        perms = default_employee_permissions.copy()
    else:
        merged_perms = default_employee_permissions.copy()
        merged_perms.update(perms)
        perms = merged_perms
    normalized["employee_permissions"] = perms

    if not normalized.get("backup_local_path"):
        normalized["backup_local_path"] = normalized.get("backup_path") or str(BACKUP_DIR)
    normalized["auto_backup_enabled"] = _to_bool(normalized.get("auto_backup_enabled"), False)
    normalized["network_backup_enabled"] = _to_bool(normalized.get("network_backup_enabled"), False)
    normalized["cloud_backup_enabled"] = _to_bool(normalized.get("cloud_backup_enabled"), False)
    normalized["backup_keep_last"] = _to_int(normalized.get("backup_keep_last"), 10)

    # جلوگیری از مقدارهای خالی خطرناک
    if not normalized["company_name"]:
        normalized["company_name"] = "SFP"
        normalized["name_company"] = "SFP"

    if not normalized["language"]:
        normalized["language"] = "fa"

    if normalized["theme"] not in ["dark", "light", "system"]:
        normalized["theme"] = "dark"

    if not normalized["default_currency"]:
        normalized["default_currency"] = "USD"

    if normalized["decimal_places"] < 0:
        normalized["decimal_places"] = 2

    # همان منطق برای مدیر: بعد از مهاجرت، رمز خام دوباره ساخته نشود.
    if not normalized.get("admin_password_hash") and not normalized.get("admin_password"):
        normalized["admin_password"] = "9800"
    elif normalized.get("admin_password_hash"):
        normalized["admin_password"] = ""

    return normalized


# ============================================================
# خواندن و ذخیره settings.json
# ============================================================

def _write_settings_file(settings: Dict[str, Any]) -> None:
    """
    ذخیره مستقیم تنظیمات در فایل JSON.
    """
    ensure_directories()

    with open(SETTINGS_FILE, "w", encoding="utf-8") as file:
        json.dump(settings, file, indent=4, ensure_ascii=False)


def load_settings() -> Dict[str, Any]:
    """
    خواندن تنظیمات از data/settings.json.
    اگر فایل وجود نداشته باشد، خودش ساخته می‌شود.
    اگر فایل خراب باشد، نسخه خراب نگه‌داری شده و فایل تازه ساخته می‌شود.
    """
    ensure_directories()

    if not SETTINGS_FILE.exists():
        settings = normalize_settings(DEFAULT_SETTINGS.copy())
        _write_settings_file(settings)
        return settings

    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as file:
            loaded_settings = json.load(file)

        settings = normalize_settings(loaded_settings)
        _write_settings_file(settings)
        return settings

    except json.JSONDecodeError:
        # اگر settings.json خراب شده باشد، آن را کنار می‌گذاریم
        broken_file = DATA_DIR / "settings.broken.json"

        try:
            SETTINGS_FILE.replace(broken_file)
        except OSError:
            pass

        settings = normalize_settings(DEFAULT_SETTINGS.copy())
        _write_settings_file(settings)
        return settings

    except Exception:
        settings = normalize_settings(DEFAULT_SETTINGS.copy())
        _write_settings_file(settings)
        return settings


def save_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    """
    ذخیره تنظیمات و به‌روزرسانی SETTINGS عمومی.
    """
    normalized = normalize_settings(settings)
    _write_settings_file(normalized)

    try:
        SETTINGS.clear()
        SETTINGS.update(normalized)
    except NameError:
        pass

    return normalized


def reload_settings() -> Dict[str, Any]:
    """
    خواندن دوباره تنظیمات از فایل.
    """
    settings = load_settings()

    SETTINGS.clear()
    SETTINGS.update(settings)

    return SETTINGS


def get_setting(key: str, default: Any = None) -> Any:
    """
    گرفتن یک مقدار از تنظیمات.
    """
    return SETTINGS.get(key, default)


def set_setting(key: str, value: Any) -> Dict[str, Any]:
    """
    تغییر یک مقدار در تنظیمات و ذخیره آن.
    """
    SETTINGS[key] = value
    return save_settings(SETTINGS)


# ============================================================
# بارگذاری تنظیمات هنگام اجرای برنامه
# ============================================================

SETTINGS = load_settings()


# ============================================================
# تنظیمات دیتابیس
# ============================================================

DB_CONFIG: Dict[str, Any] = {
    "database": str(DB_PATH),
    "path": str(DB_PATH),
    "timeout": 30,
    "check_same_thread": False,
}


# ============================================================
# تنظیمات لاگ
# ============================================================

LOG_CONFIG: Dict[str, Any] = {
    "level": "INFO",
    "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    "file": str(LOG_DIR / "app.log"),
}


# ============================================================
# اطلاعات عمومی برنامه
# ============================================================

APP_NAME = "SARAF APP"
APP_TITLE = "سیستم مدیریت صرافی"
APP_VERSION = "1.2.0"
APP_AUTHOR = "SARAF APP"
