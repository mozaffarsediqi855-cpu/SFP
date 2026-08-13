# views/dashboard.py
# داشبورد اصلی برنامه - نسخه Premium Finance Pro
# طراحی شده برای سیستم صرافی با CustomTkinter

import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox, filedialog, Canvas
from datetime import datetime
from decimal import Decimal, getcontext
from typing import Optional, Dict, Any, Callable
import traceback
import sys
import ctypes
import requests
from pathlib import Path
from PIL import Image, ImageOps, ImageTk, ImageDraw
from utils.image_tools import cover_ctk_image

try:
    import jdatetime
except ImportError:
    jdatetime = None

if str(Path(__file__).parent.parent) not in sys.path:
    sys.path.append(str(Path(__file__).parent.parent))

from db.database import close_db, get_db
from db.models import Currency, Customer, Exchanger, Transfer, Treasury
from services.dashboard_analytics import DashboardAnalytics

getcontext().prec = 28
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def _resource_path(*parts: str) -> Path:
    """مسیر فایل را هم در اجرای معمولی و هم داخل PyInstaller پیدا می‌کند."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def _set_windows_app_id() -> None:
    """AppUserModelID اختصاصی برای Taskbar ویندوز."""
    if not sys.platform.startswith("win"):
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "SFP.SEDIQI.FinancePro.1"
        )
    except Exception:
        pass


# ============================================================
# Premium Theme
# ============================================================

COLORS = {
    "app_bg": "#06101f",
    "bg": "#08111f",
    "bg2": "#0b1426",
    "panel": "#0c182b",
    "panel2": "#101d34",
    "card": "#0e1a2e",
    "card2": "#111d33",
    "soft": "#16213e",
    "gold": "#ffd700",
    "gold2": "#d4af37",
    "gold_dark": "#7c5f00",
    "blue": "#2563eb",
    "blue2": "#1d4ed8",
    "cyan": "#38bdf8",
    "green": "#22c55e",
    "green2": "#16a34a",
    "red": "#ef4444",
    "purple": "#a855f7",
    "orange": "#f59e0b",
    "muted": "#9ca3af",
    "muted2": "#64748b",
    "text": "#ffffff",
    "border": "#24314f",
    "border2": "#344365",
}


def log_error(message: str, error: Exception = None):
    print(f"❌ ERROR: {message}")
    if error:
        print(f"   {type(error).__name__}: {error}")
        traceback.print_exc()


def to_decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except Exception as e:
        log_error(f"خطا در تبدیل به Decimal: {value}", e)
        return Decimal("0")


def format_number(value: Any) -> str:
    try:
        d = to_decimal(value)
        rounded = d.quantize(Decimal("0.01"))
        return f"{rounded:,.2f}"
    except Exception as e:
        log_error(f"خطا در فرمت عدد: {value}", e)
        return "0.00"


def count_safe(model_func: Callable, default: int = 0) -> int:
    try:
        data = model_func()
        return len(data) if data is not None else default
    except Exception:
        return default


def make_panel(parent, fg=None, radius=18, border=None, width=None, height=None, **kwargs):
    args = {
        "fg_color": fg or COLORS["panel"],
        "corner_radius": radius,
        "border_width": 1,
        "border_color": border or COLORS["border"],
    }
    if width is not None:
        args["width"] = width
    if height is not None:
        args["height"] = height
    args.update(kwargs)
    return ctk.CTkFrame(parent, **args)


def get_company_name():
    try:
        from config import SETTINGS
        return SETTINGS.get("company_name") or SETTINGS.get("name_company") or "صدیقی"
    except Exception:
        return "صدیقی"


def get_brand_name():
    try:
        from config import SETTINGS
        return SETTINGS.get("brand_name") or SETTINGS.get("company_english_name") or "SEDIQI Finance Pro"
    except Exception:
        return "SEDIQI Finance Pro"


def get_company_logo_path():
    """
    لوگو اول از تنظیمات خوانده می‌شود.
    اگر لوگویی انتخاب نشده باشد، لوگوی رسمی SFP داخل assets/sfp_logo.png استفاده می‌شود.
    اگر هیچ تصویری نبود، متن SFP نمایش داده می‌شود.
    """
    # مسیر پایه پروژه
    try:
        from config import BASE_DIR
        base = Path(BASE_DIR)
    except Exception:
        base = Path(__file__).resolve().parent.parent

    try:
        from config import SETTINGS
        logo = str(SETTINGS.get("company_logo", "") or "").strip()
        if logo and Path(logo).exists():
            return Path(logo)
    except Exception:
        pass

    # ✅ مسیرهای جدید: ابتدا sfp_logo.png سپس default_logo.png
    candidates = [
        base / "assets" / "sfp_logo.png",
        base / "assets" / "images" / "sfp_logo.png",
        base / "assets" / "images" / "default_logo.png",
        base / "assets" / "default_logo.png",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def get_system_subtitle():
    return "Smart Finance Management System"


def get_persian_date():
    if jdatetime:
        now = jdatetime.datetime.now()
        days = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]
        day_name = days[now.weekday()]
        return f"{day_name}  {now.year}/{now.month:02d}/{now.day:02d}"
    return ""


def get_english_date():
    now = datetime.now()
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    day_name = days[now.weekday()]
    return f"{day_name}  {now.strftime('%Y-%m-%d')}"


# ============================================================
# Exchange Rate Manager
# ============================================================

class ExchangeRateManager:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        self.base_currency = self._get_base_currency()
        self.rates = {}
        self.last_update = None
        self._load_rates()

    def _get_base_currency(self):
        try:
            from config import SETTINGS
            return SETTINGS.get("default_currency", "USD")
        except Exception:
            return "USD"

    def _load_rates(self):
        try:
            db = get_db()
            rows = db.fetch_all("""
                SELECT c.code, er.rate, er.is_manual, er.updated_at
                FROM exchange_rates er
                JOIN currencies c ON c.id = er.currency_id
            """)
            for row in rows:
                if row:
                    self.rates[row["code"]] = {
                        "rate": float(row["rate"]) if row["rate"] else 1.0,
                        "is_manual": bool(row["is_manual"]),
                        "updated_at": row["updated_at"],
                    }
            self.last_update = datetime.now()
        except Exception as e:
            log_error("خطا در بارگذاری نرخ ارز", e)

    def fetch_from_api(self):
        try:
            url = f"https://api.exchangerate-api.com/v4/latest/{self.base_currency}"
            response = requests.get(url, timeout=7)
            if response.status_code == 200:
                data = response.json()
                rates = data.get("rates", {})
                db = get_db()
                for code, rate in rates.items():
                    db.execute("""
                        INSERT OR REPLACE INTO exchange_rates (currency_id, rate, is_manual)
                        SELECT id, ?, 0 FROM currencies WHERE code = ?
                    """, (float(rate), code))
                try:
                    db.commit()
                except Exception:
                    pass
                self._load_rates()
                return True
        except Exception as e:
            log_error("خطا در دریافت نرخ ارز از API", e)
        return False

    def set_manual_rate(self, currency_code: str, rate: float):
        try:
            db = get_db()
            db.execute("""
                INSERT OR REPLACE INTO exchange_rates (currency_id, rate, is_manual)
                SELECT id, ?, 1 FROM currencies WHERE code = ?
            """, (rate, currency_code))
            try:
                db.commit()
            except Exception:
                pass
            self._load_rates()
            return True
        except Exception as e:
            log_error("خطا در تنظیم نرخ ارز", e)
            return False

    def get_rate(self, currency_code: str) -> float:
        if currency_code == self.base_currency:
            return 1.0
        if currency_code in self.rates:
            return self.rates[currency_code]["rate"]
        return 0.0


# ============================================================
# Main Window
# ============================================================

class Dashboard(ctk.CTk):
    MENU_ITEMS = [
        ("🏠", "داشبورد", "show_dashboard"),
        ("👥", "مشتریان", "show_customers"),
        ("💼", "صرافان", "show_exchangers"),
        ("↔", "حواله‌ها", "show_transfers"),
        ("💰", "صندوق", "show_treasury"),
        ("📊", "گزارشات", "show_reports"),
        ("📒", "روزنامچه هوشمند", "show_journal"),
        ("📝", "یادداشت سریع", "show_notes"),
        ("⚙️", "تنظیمات", "show_settings"),
    ]

    def __init__(self, current_role='admin', current_user='Admin', permissions=None):
        _set_windows_app_id()
        super().__init__()

        company_name = get_company_name()
        self.title(f"{company_name} - {get_brand_name()} | Admin + Scroll Fix")

        self.geometry("1366x768")
        self.minsize(1180, 680)
        self.configure(fg_color=COLORS["app_bg"])

        # CustomTkinter آیکون پیش‌فرض خود را با کمی تأخیر تنظیم می‌کند؛
        # بنابراین آیکون SFP را پس از آن دوباره و چندبار اعمال می‌کنیم.
        self.after(350, self._apply_window_icon)
        self.after(1200, self._apply_window_icon)

        self._current_page: Optional[str] = None
        self._after_id: Optional[str] = None
        self._is_closing: bool = False
        self.current_role = current_role or "admin"
        self.current_user = current_user or ("Admin" if self.current_role == "admin" else "کارمند")
        self.permissions = permissions or {"all": True}
        self._logo_photo_ref = None
        self.logo_label = None
        self.brand_name_label = None

        self.selected_customer = None
        self.selected_exchanger = None

        self._page_cache = {}
        self._visible_page_widget = None

        self._create_widgets()
        self.after(900, self._preload_customers_page)
        self._setup_close_handler()
        try:
            self.bind("<<SettingsChanged>>", lambda _e: self.refresh_branding())
        except Exception:
            pass

    def _apply_window_icon(self) -> None:
        """آیکون پنجره، Taskbar و Alt+Tab را به‌صورت اجباری تنظیم می‌کند."""
        icon_path = _resource_path("assets", "icons", "sfp.ico")
        if not icon_path.exists():
            return

        try:
            self.update_idletasks()
        except Exception:
            pass

        # روش استاندارد Tk.
        try:
            self.iconbitmap(default=str(icon_path))
        except Exception:
            try:
                self.iconbitmap(str(icon_path))
            except Exception:
                pass

        # روش تکمیلی Tk برای Alt+Tab.
        try:
            icon_image = Image.open(icon_path).convert("RGBA")
            self._window_icon_photo = ImageTk.PhotoImage(icon_image)
            self.iconphoto(True, self._window_icon_photo)
        except Exception:
            self._window_icon_photo = None

        # روش مستقیم Win32؛ برای غلبه بر آیکون پیش‌فرض CustomTkinter.
        if sys.platform.startswith("win"):
            try:
                IMAGE_ICON = 1
                LR_LOADFROMFILE = 0x0010
                WM_SETICON = 0x0080
                ICON_SMALL = 0
                ICON_BIG = 1

                user32 = ctypes.windll.user32
                hicon_big = user32.LoadImageW(
                    None, str(icon_path), IMAGE_ICON, 256, 256, LR_LOADFROMFILE
                )
                hicon_small = user32.LoadImageW(
                    None, str(icon_path), IMAGE_ICON, 32, 32, LR_LOADFROMFILE
                )

                hwnd = int(self.winfo_id())
                parent_hwnd = user32.GetParent(hwnd)
                target_hwnd = parent_hwnd or hwnd

                if hicon_big:
                    user32.SendMessageW(target_hwnd, WM_SETICON, ICON_BIG, hicon_big)
                if hicon_small:
                    user32.SendMessageW(target_hwnd, WM_SETICON, ICON_SMALL, hicon_small)
            except Exception:
                pass

    # --------------------------------------------------------
    # UI Shell
    # --------------------------------------------------------

    def has_permission(self, key: str) -> bool:
        """مدیر همه‌کاره است؛ کارمند فقط طبق مجوز."""
        if getattr(self, "current_role", "admin") == "admin":
            return True
        permissions = getattr(self, "permissions", {}) or {}
        if permissions.get("all"):
            return True
        return bool(permissions.get(key, False))

    def _allowed_menu_items(self):
        menu_permission_map = {
            "show_dashboard": "dashboard",
            "show_customers": "customers",
            "show_exchangers": "exchangers",
            "show_transfers": "transfers",
            "show_treasury": "treasury",
            "show_reports": "reports",
            "show_journal": "journal",
            "show_notes": "notes",
            "show_settings": "settings",
        }

        allowed = []
        for icon, text, method_name in self.MENU_ITEMS:
            key = menu_permission_map.get(method_name, "dashboard")
            if self.has_permission(key):
                allowed.append((icon, text, method_name))
        return allowed


    def _create_widgets(self):
        # Header
        self.header_frame = make_panel(
            self,
            fg="#07111f",
            radius=22,
            border="#2b3b5f",
            height=132,
        )
        self.header_frame.pack(fill="x", padx=10, pady=(8, 6))
        self.header_frame.pack_propagate(False)

        self._create_brand_area()
        self._create_top_actions()
        self._create_clock_card()

        # Body
        self.main_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.main_frame.pack(fill="both", expand=True, padx=10, pady=(4, 6))

        self._create_sidebar()

        self.content_frame = ctk.CTkFrame(
            self.main_frame,
            fg_color="#07111f",
            corner_radius=22,
            border_width=1,
            border_color="#1d2c4a",
        )
        self.content_frame.pack(side="right", fill="both", expand=True)

        # Footer
        self.footer_frame = make_panel(
            self,
            fg="#07111f",
            radius=14,
            border="#26365e",
            height=38,
        )
        self.footer_frame.pack(fill="x", padx=10, pady=(0, 8))
        self.footer_frame.pack_propagate(False)

        self.footer_left = ctk.CTkLabel(
            self.footer_frame,
            text="🛡 سیستم امنیتی: فعال",
            font=("Arial", 12, "bold"),
            text_color=COLORS["green"],
        )
        self.footer_left.pack(side="left", padx=20)

        self.footer_mid = ctk.CTkLabel(
            self.footer_frame,
            text="🗄 وضعیت دیتابیس: متصل",
            font=("Arial", 12, "bold"),
            text_color=COLORS["green"],
        )
        self.footer_mid.pack(side="left", padx=180)

        self.footer_right = ctk.CTkLabel(
            self.footer_frame,
            text="💎 نسخه سیستم: 1.0.0",
            font=("Arial", 12, "bold"),
            text_color=COLORS["muted"],
        )
        self.footer_right.pack(side="right", padx=20)

        self.show_dashboard()
        self._start_clock()

    def _create_brand_area(self):
        brand = ctk.CTkFrame(self.header_frame, fg_color="transparent")
        brand.pack(side="left", padx=22, pady=12)

        # ✅ Container for logo — label will be created inside _build_logo_label()
        self.logo_wrap = ctk.CTkFrame(
            brand,
            width=96,
            height=96,
            fg_color="transparent",
            corner_radius=0,
            border_width=0,
        )
        self.logo_wrap.pack(side="left", padx=(0, 18))
        self.logo_wrap.pack_propagate(False)

        # Build logo label (with image or text fallback)
        self._build_logo_label()

        text_box = ctk.CTkFrame(brand, fg_color="transparent")
        text_box.pack(side="left")

        self.company_label = ctk.CTkLabel(
            text_box,
            text=get_company_name(),
            font=("Arial", 31, "bold"),
            text_color=COLORS["gold"],
        )
        self.company_label.pack(anchor="w")

        self.brand_name_label = ctk.CTkLabel(
            text_box,
            text=get_brand_name(),
            font=("Arial", 18, "bold"),
            text_color=COLORS["text"],
        )
        self.brand_name_label.pack(anchor="w", pady=(2, 0))

        ctk.CTkLabel(
            text_box,
            text=get_system_subtitle(),
            font=("Arial", 12),
            text_color=COLORS["muted"],
        ).pack(anchor="w", pady=(4, 0))

    def _create_rounded_photo(self, path: str, size: tuple = (84, 84), radius: int = 18):
        """Open, cover-fit resize, round corners, and return a PhotoImage.
        The returned PhotoImage MUST be kept alive by the caller to prevent
        Tcl/Tk 'pyimage doesn't exist' errors."""
        img = Image.open(str(path)).convert("RGBA")

        # Cover-fit resize: fill the entire box, cropping excess
        img_ratio = img.width / img.height
        target_w, target_h = size
        target_ratio = target_w / target_h

        if img_ratio > target_ratio:
            new_height = target_h
            new_width = int(new_height * img_ratio)
        else:
            new_width = target_w
            new_height = int(new_width / img_ratio)

        img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

        # Center-crop to exact target size
        left = (img.width - target_w) // 2
        top = (img.height - target_h) // 2
        img = img.crop((left, top, left + target_w, top + target_h))

        # Build rounded-corner mask
        mask = Image.new("L", size, 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle((0, 0, target_w, target_h), radius=radius, fill=255)

        # Composite onto transparent background using the mask
        result = Image.new("RGBA", size, (0, 0, 0, 0))
        result.paste(img, (0, 0), mask)

        return ImageTk.PhotoImage(result)

    def _build_logo_label(self):
        """Build logo label using PIL ImageTk for maximum reliability.
        Avoids CTkImage lifecycle bugs that cause 'pyimage doesn't exist'."""
        # Destroy previous widget to free Tk resources
        if hasattr(self, "logo_label") and self.logo_label:
            try:
                self.logo_label.destroy()
            except Exception:
                pass
        self.logo_label = None

        # Release old PhotoImage reference before creating a new one
        self._logo_photo_ref = None

        try:
            logo_path = get_company_logo_path()
            print(f"[LOGO] path={logo_path}, exists={logo_path.exists() if logo_path else False}")
            if logo_path and logo_path.exists():
                self._logo_photo_ref = self._create_rounded_photo(
                    str(logo_path), size=(84, 84), radius=18
                )
                # tk.Label is used instead of CTkLabel because it has rock-solid
                # PhotoImage support and avoids CTkImage garbage-collection bugs.
                self.logo_label = tk.Label(
                    self.logo_wrap,
                    image=self._logo_photo_ref,
                    bg="#07111f",
                    bd=0,
                    highlightthickness=0,
                )
                self.logo_label.pack(expand=True)
                self.logo_wrap.update_idletasks()
                print("[LOGO] Loaded OK")
                return
        except Exception as e:
            print(f"[LOGO] ERROR: {e}")

        # Fallback: متن SFP
        self._logo_photo_ref = None
        self.logo_label = ctk.CTkLabel(
            self.logo_wrap,
            text="SFP",
            font=("Arial", 27, "bold"),
            text_color=COLORS["gold"],
            width=84,
            height=84,
        )
        self.logo_label.pack(expand=True)
        print("[LOGO] Fallback text shown")
    def refresh_branding(self):
        """بعد از ثبت تنظیمات، نام و لوگو در هدر تازه می‌شود."""
        try:
            from config import reload_settings
            reload_settings()
        except Exception:
            pass

        try:
            company_name = get_company_name()
            self.title(f"{company_name} - {get_brand_name()}")
            if hasattr(self, "company_label") and self.company_label:
                self.company_label.configure(text=company_name)
            if hasattr(self, "brand_name_label") and self.brand_name_label:
                self.brand_name_label.configure(text=get_brand_name())
            self._build_logo_label()
        except Exception as e:
            log_error("خطا در تازه‌سازی برندینگ", e)


    def _create_top_actions(self):
        """کارت کاربر عریض و خوانا؛ نام Admin دیگر بریده نمی‌شود."""
        actions = ctk.CTkFrame(self.header_frame, fg_color="transparent")
        actions.pack(side="right", padx=(0, 16), pady=12)

        user_card = make_panel(
            actions,
            fg="#071224",
            radius=16,
            border="#3a4b72",
            width=250,
            height=64,
        )
        user_card.pack(side="right", padx=7)
        user_card.pack_propagate(False)

        avatar = ctk.CTkFrame(
            user_card,
            width=46,
            height=46,
            fg_color="#050b18",
            corner_radius=23,
            border_width=1,
            border_color=COLORS["gold2"],
        )
        avatar.pack(side="left", padx=(11, 9), pady=9)
        avatar.pack_propagate(False)

        ctk.CTkLabel(
            avatar,
            text="👤",
            font=("Arial", 21, "bold"),
            text_color=COLORS["gold"],
        ).pack(expand=True)

        ubox = ctk.CTkFrame(user_card, fg_color="transparent")
        ubox.pack(side="left", fill="both", expand=True, pady=9, padx=(0, 8))

        role_text = "مدیر سیستم" if self.current_role == "admin" else "کارمند سیستم"
        user_text = str(self.current_user or "Admin").strip() or "Admin"

        ctk.CTkLabel(
            ubox,
            text=role_text,
            font=("Arial", 11, "bold"),
            text_color=COLORS["muted"],
            anchor="w",
        ).pack(fill="x", anchor="w")

        ctk.CTkLabel(
            ubox,
            text=user_text,
            font=("Arial", 15, "bold"),
            text_color=COLORS["gold"],
            anchor="w",
        ).pack(fill="x", anchor="w", pady=(3, 0))

        self._small_top_button(
            actions,
            "⚙",
            COLORS["gold"],
            lambda: self._navigate_to("show_settings"),
        )
        self._small_top_button(
            actions,
            "🔔",
            COLORS["gold"],
            self._show_notifications_dialog,
        )

    def _small_top_button(self, parent, icon, color, command=None, badge=None):
        box = ctk.CTkFrame(parent, fg_color="transparent", width=54, height=52)
        box.pack(side="right", padx=6)
        box.pack_propagate(False)

        btn = ctk.CTkButton(
            box,
            text=icon,
            command=command if command else (lambda: None),
            width=54,
            height=52,
            corner_radius=12,
            fg_color="#0b1426",
            hover_color="#16213e",
            border_width=1,
            border_color="#38445f",
            font=("Arial", 22, "bold"),
            text_color=color,
        )
        btn.pack(fill="both", expand=True)

        if badge:
            badge_label = ctk.CTkLabel(
                box,
                text=badge,
                font=("Arial", 9, "bold"),
                text_color="#111111",
                fg_color=COLORS["gold"],
                corner_radius=8,
                width=18,
                height=18,
            )
            badge_label.place(x=34, y=3)

    def _create_clock_card(self):
        self.clock_frame = ctk.CTkFrame(
            self.header_frame,
            fg_color="#050814",
            corner_radius=20,
            border_width=2,
            border_color=COLORS["gold2"],
            width=345,
            height=110,
        )
        self.clock_frame.pack(side="right", padx=12, pady=10)
        self.clock_frame.pack_propagate(False)

        top = ctk.CTkFrame(self.clock_frame, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(10, 0))

        self.persian_date_label = ctk.CTkLabel(
            top,
            text=f"📅 {get_persian_date()}",
            font=("Arial", 12, "bold"),
            text_color=COLORS["gold"],
        )
        self.persian_date_label.pack(side="right")

        self.english_date_label = ctk.CTkLabel(
            top,
            text=f"🌐 {get_english_date()}",
            font=("Arial", 11, "bold"),
            text_color=COLORS["muted"],
        )
        self.english_date_label.pack(side="left")

        self.datetime_label = ctk.CTkLabel(
            self.clock_frame,
            text=self._get_datetime(),
            font=("Consolas", 40, "bold"),
            text_color=COLORS["gold"],
        )
        self.datetime_label.pack(pady=(3, 0))

        self.clock_sub_label = ctk.CTkLabel(
            self.clock_frame,
            text="● LIVE ●",
            font=("Arial", 11, "bold"),
            text_color=COLORS["green"],
        )
        self.clock_sub_label.pack(pady=(0, 5))

    def _create_sidebar(self):
        self.sidebar_frame = make_panel(
            self.main_frame,
            fg="#071421",
            radius=18,
            border="#29395d",
            width=220,
        )
        self.sidebar_frame.pack(side="left", fill="y", padx=(0, 12))
        self.sidebar_frame.pack_propagate(False)

        # عنوان ثابت منو
        ctk.CTkLabel(
            self.sidebar_frame,
            text="▦ منوی اصلی",
            font=("Arial", 15, "bold"),
            text_color=COLORS["gold"],
        ).pack(pady=(16, 10))

        # فقط لیست منو اسکرول می‌شود
        menu_area = ctk.CTkScrollableFrame(
            self.sidebar_frame,
            fg_color="transparent",
            label_text="",
            scrollbar_button_color="#334155",
            scrollbar_button_hover_color=COLORS["gold2"],
        )
        menu_area.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        for index, (icon, text, method_name) in enumerate(self._allowed_menu_items()):
            active = index == 0
            btn = ctk.CTkButton(
                menu_area,
                text=f"{icon}   {text}",
                font=("Arial", 11, "bold"),
                height=40,
                anchor="w",
                corner_radius=12,
                fg_color="#2b2207" if active else "#0e1a2e",
                hover_color="#2b2207",
                border_width=1,
                border_color=COLORS["gold"] if active else "#1f304f",
                text_color=COLORS["gold"] if active else COLORS["text"],
                command=lambda m=method_name: self._navigate_to(m),
            )
            btn.pack(fill="x", pady=4)

        # کارت Admin پایین منو حذف شد؛ Admin فقط در هدر بالا نمایش داده می‌شود.
        # خروج ثابت پایین
        ctk.CTkButton(
            self.sidebar_frame,
            text="↪ خروج از سیستم",
            font=("Arial", 11, "bold"),
            height=44,
            fg_color="#0b1426",
            hover_color="#182033",
            border_width=1,
            border_color="#4a3a12",
            corner_radius=12,
            command=self._on_closing,
        ).pack(fill="x", padx=10, pady=(0, 12))


    def _show_notifications_dialog(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("اعلان‌ها و پیام‌ها")
        dialog.geometry("520x560")
        dialog.grab_set()
        dialog.focus_force()
        dialog.configure(fg_color=COLORS["bg"])

        ctk.CTkLabel(
            dialog,
            text="🔔 اعلان‌ها و پیام‌ها",
            font=("Arial", 24, "bold"),
            text_color=COLORS["gold"],
        ).pack(pady=(18, 8))

        body = ctk.CTkScrollableFrame(dialog, fg_color=COLORS["panel"], corner_radius=16, label_text="")
        body.pack(fill="both", expand=True, padx=18, pady=(6, 12))

        try:
            customers_count = count_safe(Customer.get_all)
            exchangers_count = count_safe(Exchanger.get_all)
            transfers_count = count_safe(lambda: Transfer.get_all(limit=10000))
        except Exception:
            customers_count = exchangers_count = transfers_count = 0

        items = [
            ("✅", "سیستم آماده است", "داشبورد بدون خطا بارگذاری شد.", datetime.now().strftime("%H:%M")),
            ("👥", "تعداد مشتریان", f"مجموع مشتریان ثبت شده: {customers_count}", str(customers_count)),
            ("💼", "تعداد صرافان", f"مجموع صرافان ثبت شده: {exchangers_count}", str(exchangers_count)),
            ("↔", "تعداد حواله‌ها", f"کل حواله‌های ثبت شده: {transfers_count}", str(transfers_count)),
            ("🗄", "دیتابیس", "اتصال دیتابیس فعال است.", "OK"),
        ]

        for icon, title, subtitle, side in items:
            row = make_panel(body, fg="#0b1426", radius=12, border="#26365e", height=68)
            row.pack(fill="x", padx=8, pady=6)
            row.pack_propagate(False)

            ctk.CTkLabel(
                row,
                text=icon,
                font=("Arial", 22, "bold"),
                text_color=COLORS["gold"],
                width=50,
            ).pack(side="left", padx=8)

            txt = ctk.CTkFrame(row, fg_color="transparent")
            txt.pack(side="left", fill="both", expand=True, pady=9)

            ctk.CTkLabel(
                txt,
                text=title,
                font=("Arial", 13, "bold"),
                text_color=COLORS["text"],
            ).pack(anchor="e")

            ctk.CTkLabel(
                txt,
                text=subtitle,
                font=("Arial", 11),
                text_color=COLORS["muted"],
            ).pack(anchor="e")

            ctk.CTkLabel(
                row,
                text=side,
                font=("Arial", 12, "bold"),
                text_color=COLORS["muted"],
                width=55,
            ).pack(side="right", padx=8)

        ctk.CTkButton(
            dialog,
            text="بستن",
            command=dialog.destroy,
            height=40,
            fg_color="#334155",
            hover_color="#475569",
            font=("Arial", 14, "bold"),
            corner_radius=12,
        ).pack(fill="x", padx=18, pady=(0, 16))


    # --------------------------------------------------------
    # Window Logic
    # --------------------------------------------------------

    def _setup_close_handler(self):
        self.protocol("WM_DELETE_WINDOW", self._on_closing)

    def _get_datetime(self) -> str:
        return datetime.now().strftime("%H:%M:%S")

    def _start_clock(self):
        self._update_clock()

    def _update_clock(self):
        if self._is_closing:
            return
        try:
            now = datetime.now()
            self.datetime_label.configure(text=self._get_datetime())
            self.persian_date_label.configure(text=f"📅 {get_persian_date()}")
            self.english_date_label.configure(text=f"🌐 {get_english_date()}")
            pulse = "● LIVE ●" if now.second % 2 == 0 else "● LIVE"
            self.clock_sub_label.configure(text=pulse)
            self._after_id = self.after(1000, self._update_clock)
        except Exception as e:
            log_error("خطا در به‌روزرسانی ساعت", e)

    def _navigate_to(self, method_name: str):
        permission_map = {
            "show_dashboard": "dashboard",
            "show_customers": "customers",
            "show_exchangers": "exchangers",
            "show_transfers": "transfers",
            "show_treasury": "treasury",
            "show_reports": "reports",
            "show_journal": "journal",
            "show_notes": "notes",
            "show_settings": "settings",
        }

        key = permission_map.get(method_name, "dashboard")
        if not self.has_permission(key):
            messagebox.showwarning("دسترسی محدود", "شما اجازه دسترسی به این بخش را ندارید.")
            return

        if self._current_page == method_name:
            return
        self._current_page = method_name
        method = getattr(self, method_name, None)
        if method and callable(method):
            try:
                method()
            except Exception as e:
                log_error(f"خطا در ناوبری به {method_name}", e)
                self._show_error_page(f"خطا در بارگذاری صفحه: {str(e)}")

    def _clear_content(self, destroy=False):
        for widget in self.content_frame.winfo_children():
            try:
                if destroy:
                    widget.destroy()
                else:
                    widget.pack_forget()
            except Exception:
                pass

    def _preload_customers_page(self):
        """صفحه مشتریان پس از بازشدن داشبورد در حافظه آماده می‌شود."""
        try:
            if "customers" in self._page_cache:
                return
            from views.customers import CustomersPage
            page = CustomersPage(self.content_frame)
            page.pack_forget()
            self._page_cache["customers"] = page
        except Exception:
            pass

    def _show_cached_page(self, key, factory):
        self._clear_content(destroy=False)

        page = self._page_cache.get(key)
        try:
            valid = page is not None and page.winfo_exists()
        except Exception:
            valid = False

        if not valid:
            page = factory()
            self._page_cache[key] = page

        page.pack(fill="both", expand=True)
        self._visible_page_widget = page

        # مشتریان و صرافان هنگام هر کلیک از صفر Reload نمی‌شوند.
        if key not in {"customers", "exchangers"}:
            try:
                if hasattr(page, "refresh_data"):
                    page.after_idle(page.refresh_data)
                elif hasattr(page, "_refresh"):
                    page.after_idle(page._refresh)
            except Exception:
                pass

    def _show_error_page(self, message):
        self._clear_content(destroy=False)
        label = ctk.CTkLabel(
            self.content_frame,
            text=f"❌ {message}",
            font=("Arial", 18),
            text_color=COLORS["red"],
        )
        label.pack(pady=50)

    def show_dashboard(self):
        try:
            self._show_cached_page("dashboard", lambda: DashboardPage(self.content_frame))
        except Exception as e:
            self._show_error_page(str(e))

    def show_customers(self):
        try:
            from views.customers import CustomersPage
            self._show_cached_page("customers", lambda: CustomersPage(self.content_frame))
        except Exception as e:
            self._show_error_page(str(e))

    def show_exchangers(self):
        try:
            from views.exchangers import ExchangersPage
            self._show_cached_page("exchangers", lambda: ExchangersPage(self.content_frame))
        except Exception as e:
            self._show_error_page(str(e))

    def show_transfers(self):
        try:
            from views.transfers import TransfersPage
            self._show_cached_page("transfers", lambda: TransfersPage(self.content_frame))
        except Exception as e:
            self._show_error_page(str(e))

    def show_treasury(self):
        try:
            from views.treasury import TreasuryPage
            self._show_cached_page("treasury", lambda: TreasuryPage(self.content_frame))
        except Exception as e:
            self._show_error_page(str(e))

    def show_reports(self):
        try:
            from views.reports import ReportsPage
            self._show_cached_page("reports", lambda: ReportsPage(self.content_frame))
        except Exception as e:
            self._show_error_page(str(e))

    def show_journal(self):
        try:
            from views.journal import JournalPage
            self._show_cached_page("journal", lambda: JournalPage(self.content_frame))
        except Exception as e:
            self._show_error_page(str(e))

    def show_notes(self):
        try:
            from views.quick_notes import QuickNotesPage
            self._show_cached_page("notes", lambda: QuickNotesPage(self.content_frame))
        except Exception as e:
            self._show_error_page(str(e))

    def show_settings(self):
        try:
            from views.settings import SettingsPage
            self._show_cached_page("settings", lambda: SettingsPage(self.content_frame))
        except Exception as e:
            self._show_error_page(str(e))

    def _cancel_after_jobs_recursive(self, widget=None):
        """تا حد ممکن afterهای فعال را قبل از بستن پنجره لغو می‌کند."""
        if widget is None:
            widget = self
        try:
            for job in widget.tk.call("after", "info"):
                try:
                    widget.after_cancel(job)
                except Exception:
                    pass
        except Exception:
            pass

        try:
            for child in widget.winfo_children():
                self._cancel_after_jobs_recursive(child)
        except Exception:
            pass

    def _on_closing(self):
        if self._is_closing:
            return
        if not messagebox.askyesno("خروج", "آیا مطمئن هستید که می‌خواهید خارج شوید؟"):
            return
        self._is_closing = True

        try:
            if self._after_id:
                self.after_cancel(self._after_id)
                self._after_id = None
        except Exception:
            pass

        try:
            self._cancel_after_jobs_recursive()
        except Exception:
            pass

        try:
            close_db()
        except Exception:
            pass

        try:
            self.quit()
        except Exception:
            pass

        try:
            self.destroy()
        except Exception:
            pass


# ============================================================
# Dashboard Main Page
# ============================================================

class DashboardPage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color="#07111f")
        self.parent = parent
        self.rate_manager = ExchangeRateManager()
        self._is_refreshing = False
        self._banner_resize_after_id = None
        self._chart_resize_after_id = None
        self._chart_data = None
        self._alive = True

        self._create_widgets()
        self.refresh_data()

    def destroy(self):
        """قبل از حذف صفحه، تمام callbackهای بنر متوقف می‌شوند."""
        self._alive = False

        try:
            if self._banner_resize_after_id:
                self.after_cancel(self._banner_resize_after_id)
        except Exception:
            pass
        self._banner_resize_after_id = None

        try:
            if self._chart_resize_after_id:
                self.after_cancel(self._chart_resize_after_id)
        except Exception:
            pass
        self._chart_resize_after_id = None

        try:
            chart_canvas = getattr(self, "chart_canvas", None)
            if chart_canvas is not None and chart_canvas.winfo_exists():
                chart_canvas.delete("all")
        except Exception:
            pass


        try:
            super().destroy()
        except Exception:
            pass

    def _page_has_permission(self, key: str) -> bool:
        root = self.winfo_toplevel()
        if hasattr(root, "has_permission"):
            return root.has_permission(key)
        return True

    def _guarded_action(self, key: str, callback):
        if not self._page_has_permission(key):
            messagebox.showwarning("دسترسی محدود", "شما اجازه انجام این کار را ندارید.")
            return
        callback()

    def _create_widgets(self):
        # کل محتوای داشبورد اسکرول عمودی دارد تا گراف و کارت‌های پایین
        # در نمایشگرهای کوتاه یا با Scale بزرگ ویندوز بریده نشوند.
        self.outer = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            label_text="",
            corner_radius=0,
            scrollbar_button_color="#334155",
            scrollbar_button_hover_color=COLORS["gold2"],
        )
        self.outer.pack(fill="both", expand=True, padx=8, pady=(0, 6))

        # طرح جدید:
        # ردیف اول = آمارها
        # ردیف دوم = نرخ‌ها / تنظیم نرخ / تازه‌سازی / عکس روز
        # ردیف سوم = دریافت نرخ از اینترنت + جدول نرخ‌ها + عکس روز
        self._create_top_stats()
        self._create_middle_buttons()
        self._create_management_area()

    # ============================================================
    # ردیف آمار بالا
    # ============================================================

    def _create_top_stats(self):
        self.stats_frame = ctk.CTkFrame(self.outer, fg_color="transparent")
        self.stats_frame.pack(fill="x", pady=(0, 10))

        self.stat_cards = []
        stats = [
            ("👥", "مشتریان", "0", COLORS["blue"]),
            ("💼", "صرافان", "0", COLORS["green"]),
            ("↔", "حواله‌ها امروز", "0", COLORS["purple"]),
            ("💳", "ارزها", "0", COLORS["orange"]),
        ]

        for index, (icon, title, value, color) in enumerate(stats):
            self.stats_frame.grid_columnconfigure(index, weight=1, uniform="stats")
            card = self._stat_card(
                self.stats_frame,
                icon,
                title,
                value,
                color,
            )
            card.grid(
                row=0,
                column=index,
                sticky="nsew",
                padx=5,
            )
            self.stat_cards.append(card)

    def _stat_card(self, parent, icon, title, value, color):
        """
        کارت آماری بدون بریدگی متن.
        ارتفاع و Padding ثابت نیستند تا نوشته‌ها زیر کادر نروند.
        """
        card = ctk.CTkFrame(
            parent,
            fg_color="#0c182b",
            corner_radius=16,
            border_width=1,
            border_color="#24314f",
        )

        card.grid_columnconfigure(0, weight=0)
        card.grid_columnconfigure(1, weight=1)
        card.grid_rowconfigure(0, weight=1)

        icon_box = ctk.CTkFrame(
            card,
            fg_color="#101827",
            corner_radius=14,
            border_width=1,
            border_color=color,
            width=72,
            height=72,
        )
        icon_box.grid(
            row=0,
            column=0,
            sticky="w",
            padx=(18, 12),
            pady=20,
        )
        icon_box.grid_propagate(False)

        ctk.CTkLabel(
            icon_box,
            text=icon,
            font=("Arial", 28, "bold"),
            text_color=color,
        ).place(relx=0.5, rely=0.5, anchor="center")

        info = ctk.CTkFrame(card, fg_color="transparent")
        info.grid(
            row=0,
            column=1,
            sticky="nsew",
            padx=(4, 18),
            pady=14,
        )
        info.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            info,
            text=title,
            font=("Arial", 15, "bold"),
            text_color=COLORS["text"],
            anchor="e",
        ).grid(row=0, column=0, sticky="ew", pady=(0, 5))

        value_label = ctk.CTkLabel(
            info,
            text=value,
            font=("Arial", 31, "bold"),
            text_color=COLORS["text"],
            anchor="e",
        )
        value_label.grid(row=1, column=0, sticky="ew", pady=(0, 3))

        sub_label = ctk.CTkLabel(
            info,
            text="ثبت شده",
            font=("Arial", 11),
            text_color=COLORS["muted"],
            anchor="e",
        )
        sub_label.grid(row=2, column=0, sticky="ew", pady=(0, 2))

        card.value_label = value_label
        card.sub_label = sub_label
        return card

    # ============================================================
    # دکمه‌های وسط، هم‌اندازه و کوچک‌تر
    # ============================================================

    def _create_middle_buttons(self):
        self.button_frame = ctk.CTkFrame(self.outer, fg_color="transparent")
        self.button_frame.pack(fill="x", pady=(0, 10))

        right_wrap = ctk.CTkFrame(
            self.button_frame,
            fg_color="transparent",
        )
        right_wrap.pack(side="right")

        ctk.CTkButton(
            right_wrap,
            text="⚙  تنظیم نرخ",
            command=lambda: self._guarded_action(
                "rates",
                self._edit_rates_manually,
            ),
            width=210,
            height=46,
            corner_radius=11,
            fg_color="#16447d",
            hover_color="#1d5f99",
            border_width=1,
            border_color="#2d64a2",
            font=("Arial", 13, "bold"),
            text_color=COLORS["text"],
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            right_wrap,
            text="🌐  نرخ جهانی",
            command=lambda: self._guarded_action(
                "rates",
                self._fetch_rates_from_api,
            ),
            width=210,
            height=46,
            corner_radius=11,
            fg_color="#14532d",
            hover_color="#166534",
            border_width=1,
            border_color="#24834c",
            font=("Arial", 13, "bold"),
            text_color=COLORS["text"],
        ).pack(side="left", padx=5)

    # ============================================================
    # نمودار مدیریتی قابل انتخاب
    # ============================================================

    def _create_chart_panel(self, parent):
        self.chart_frame = ctk.CTkFrame(
            parent,
            fg_color="#071421",
            corner_radius=18,
            border_width=1,
            border_color="#24314f",
        )
        self.chart_frame.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=(0, 8),
            pady=0,
        )
        self.chart_frame.grid_columnconfigure(0, weight=1)
        self.chart_frame.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(
            self.chart_frame,
            fg_color="transparent",
            height=72,
        )
        header.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=18,
            pady=(10, 0),
        )
        header.grid_propagate(False)

        title_wrap = ctk.CTkFrame(header, fg_color="transparent")
        title_wrap.pack(side="left", fill="y")

        self.chart_title_label = ctk.CTkLabel(
            title_wrap,
            text="📈 سود و زیان امروز",
            font=("Arial", 19, "bold"),
            text_color=COLORS["text"],
        )
        self.chart_title_label.pack(anchor="w")

        self.chart_subtitle_label = ctk.CTkLabel(
            title_wrap,
            text="نمایش زنده درآمد، هزینه و سود خالص امروز به ارز پایه",
            font=("Arial", 11),
            text_color=COLORS["muted"],
        )
        self.chart_subtitle_label.pack(anchor="w", pady=(3, 0))

        controls = ctk.CTkFrame(header, fg_color="transparent")
        controls.pack(side="right", pady=8)

        self._chart_period_label_to_days = {
            "امروز": 1,
            "۷ روز": 7,
            "۳۰ روز": 30,
            "۹۰ روز": 90,
        }
        self.chart_period_var = ctk.StringVar(value="امروز")
        self.chart_period_menu = ctk.CTkOptionMenu(
            controls,
            values=list(self._chart_period_label_to_days.keys()),
            variable=self.chart_period_var,
            command=lambda _value: self._refresh_chart(),
            width=120,
            height=38,
            fg_color="#6b217f",
            button_color="#a855f7",
            button_hover_color="#9333ea",
            dropdown_fg_color="#0b1426",
            font=("Arial", 11, "bold"),
        )
        self.chart_period_menu.pack(side="right", padx=4)

        metric_names = DashboardAnalytics.available_metrics()
        self._chart_metric_label_to_key = {
            label: key for key, label in metric_names.items()
        }
        self.chart_metric_var = ctk.StringVar(value="سود و زیان امروز")
        self.chart_metric_menu = ctk.CTkOptionMenu(
            controls,
            values=list(self._chart_metric_label_to_key.keys()),
            variable=self.chart_metric_var,
            command=lambda _value: self._refresh_chart(),
            width=180,
            height=38,
            fg_color="#16447d",
            button_color=COLORS["blue"],
            button_hover_color=COLORS["blue2"],
            dropdown_fg_color="#0b1426",
            font=("Arial", 11, "bold"),
        )
        self.chart_metric_menu.pack(side="right", padx=4)

        ctk.CTkButton(
            controls,
            text="↻",
            command=self._refresh_chart,
            width=44,
            height=38,
            fg_color="#334155",
            hover_color="#475569",
            font=("Arial", 15, "bold"),
        ).pack(side="right", padx=4)

        canvas_wrap = ctk.CTkFrame(
            self.chart_frame,
            fg_color="#050b18",
            corner_radius=13,
            border_width=1,
            border_color="#263a61",
        )
        canvas_wrap.grid(
            row=1,
            column=0,
            sticky="nsew",
            padx=18,
            pady=(8, 18),
        )
        canvas_wrap.grid_columnconfigure(0, weight=1)
        canvas_wrap.grid_rowconfigure(0, weight=1)

        self.chart_canvas = Canvas(
            canvas_wrap,
            bg="#050b18",
            bd=0,
            highlightthickness=0,
            relief="flat",
        )
        self.chart_canvas.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=8,
            pady=8,
        )
        self.chart_canvas.bind(
            "<Configure>",
            self._schedule_chart_render,
        )

        self.profit_summary_frame = ctk.CTkFrame(
            self.chart_frame,
            fg_color="transparent",
            height=86,
        )
        self.profit_summary_frame.grid(
            row=2,
            column=0,
            sticky="ew",
            padx=18,
            pady=(0, 14),
        )

        self.profit_income_label = self._profit_summary_card(
            self.profit_summary_frame,
            "درآمد امروز",
            "0.00 USD",
            COLORS["green"],
        )
        self.profit_expense_label = self._profit_summary_card(
            self.profit_summary_frame,
            "هزینه امروز",
            "0.00 USD",
            COLORS["red"],
        )
        self.profit_net_label = self._profit_summary_card(
            self.profit_summary_frame,
            "سود خالص",
            "0.00 USD",
            COLORS["gold"],
        )

        self.after(120, self._refresh_chart)

    def _profit_summary_card(self, parent, title, value, accent):
        card = ctk.CTkFrame(
            parent,
            fg_color="#081329",
            corner_radius=12,
            border_width=1,
            border_color=accent,
        )
        card.pack(side="left", fill="x", expand=True, padx=5)

        ctk.CTkLabel(
            card,
            text=title,
            font=("Arial", 10, "bold"),
            text_color=COLORS["muted"],
        ).pack(pady=(7, 1))

        value_label = ctk.CTkLabel(
            card,
            text=value,
            font=("Consolas", 15, "bold"),
            text_color=accent,
        )
        value_label.pack(pady=(0, 7))
        return value_label

    def _schedule_chart_render(self, _event=None):
        if not getattr(self, "_alive", True):
            return
        try:
            if self._chart_resize_after_id:
                self.after_cancel(self._chart_resize_after_id)
        except Exception:
            pass

        try:
            self._chart_resize_after_id = self.after(70, self._render_chart)
        except Exception:
            self._chart_resize_after_id = None

    def _refresh_chart(self):
        if not getattr(self, "_alive", True):
            return

        try:
            metric_label = self.chart_metric_var.get()
            metric = self._chart_metric_label_to_key.get(
                metric_label,
                "transfer_turnover",
            )
            period_label = self.chart_period_var.get()
            period_days = self._chart_period_label_to_days.get(period_label, 30)

            self._chart_data = DashboardAnalytics.get_chart_data(
                metric=metric,
                period_days=period_days,
            )

            title = self._chart_data.get("title", "نمودار مدیریتی")
            self.chart_title_label.configure(text=f"📈 {title}")

            if metric in ("treasury", "daily_profit_loss"):
                self.chart_period_menu.configure(state="disabled")
            else:
                self.chart_period_menu.configure(state="normal")

            summary = self._chart_data.get("summary") or {}
            currency = self._chart_data.get("currency") or ""
            income = float(summary.get("income") or 0)
            expense = float(summary.get("expense") or 0)
            net = float(summary.get("net") or 0)

            if hasattr(self, "profit_income_label"):
                self.profit_income_label.configure(
                    text=f"{income:,.2f} {currency}",
                    text_color=COLORS["green"],
                )
                self.profit_expense_label.configure(
                    text=f"{expense:,.2f} {currency}",
                    text_color=COLORS["red"],
                )
                self.profit_net_label.configure(
                    text=f"{net:,.2f} {currency}",
                    text_color=COLORS["green"] if net >= 0 else COLORS["red"],
                )

            if metric == "daily_profit_loss":
                self.chart_subtitle_label.configure(
                    text=f"آخرین تازه‌سازی: {datetime.now().strftime('%H:%M:%S')}  •  ارز پایه: {currency}"
                )
            else:
                self.chart_subtitle_label.configure(
                    text="نمودار مدیریتی بر اساس اطلاعات ثبت‌شده سیستم"
                )

            self._schedule_chart_render()
        except Exception as e:
            log_error("خطا در بارگذاری داده نمودار", e)
            self._chart_data = {
                "title": "نمودار مدیریتی",
                "chart_type": "bar",
                "data": [],
            }
            self._schedule_chart_render()

    def _render_chart(self):
        self._chart_resize_after_id = None

        try:
            if not getattr(self, "_alive", True):
                return
            canvas = getattr(self, "chart_canvas", None)
            if canvas is None or not canvas.winfo_exists():
                return

            canvas.delete("all")
            width = max(320, int(canvas.winfo_width()))
            height = max(140, int(canvas.winfo_height()))

            canvas.create_rectangle(
                1,
                1,
                width - 1,
                height - 1,
                fill="#050b18",
                outline="#050b18",
                width=0,
            )

            data_pack = self._chart_data or {}
            rows = list(data_pack.get("data") or [])
            chart_type = str(data_pack.get("chart_type") or "bar")

            if not rows:
                canvas.create_text(
                    width // 2,
                    height // 2,
                    text="هنوز داده‌ای برای نمایش وجود ندارد",
                    fill=COLORS["muted"],
                    font=("Arial", 13, "bold"),
                )
                return

            if chart_type == "profit_loss":
                self._draw_profit_loss_chart(canvas, width, height, rows)
            elif chart_type == "pie":
                self._draw_pie_chart(canvas, width, height, rows)
            elif chart_type == "line":
                self._draw_line_chart(canvas, width, height, rows)
            else:
                self._draw_bar_chart(canvas, width, height, rows)

        except Exception as e:
            log_error("خطا در رسم نمودار", e)

    @staticmethod
    def _chart_value_text(value):
        try:
            value = float(value)
            if abs(value) >= 1_000_000:
                return f"{value / 1_000_000:.1f}M"
            if abs(value) >= 1_000:
                return f"{value / 1_000:.1f}K"
            if value.is_integer():
                return str(int(value))
            return f"{value:,.2f}"
        except Exception:
            return "0"

    def _draw_profit_loss_chart(self, canvas, width, height, rows):
        """نمودار ساعتی سود و زیان امروز با محور صفر واقعی."""
        rows = rows[-24:]
        values = [float(row.get("value") or 0) for row in rows]

        left = 58
        right = width - 24
        top = 26
        bottom = height - 42
        chart_h = max(40, bottom - top)
        chart_w = max(40, right - left)

        max_abs = max([abs(v) for v in values] + [1.0])
        max_value = max_abs
        min_value = -max_abs
        span = max_value - min_value

        zero_y = bottom - ((0 - min_value) / span) * chart_h

        # Decorative dashboard background
        for step in range(6):
            gy = top + (chart_h * step / 5)
            canvas.create_line(
                left, gy, right, gy,
                fill="#17294b",
                width=1,
                dash=(4, 5),
            )

        canvas.create_line(
            left, zero_y, right, zero_y,
            fill="#64748b",
            width=2,
        )
        canvas.create_text(
            left - 8, zero_y,
            text="0",
            fill="#94a3b8",
            anchor="e",
            font=("Consolas", 9, "bold"),
        )

        count = len(rows)
        points = []
        for index, row in enumerate(rows):
            value = float(row.get("value") or 0)
            x = left if count == 1 else left + (index / (count - 1)) * chart_w
            y = bottom - ((value - min_value) / span) * chart_h
            points.extend([x, y])

        # Area columns show hourly income/expense
        slot = chart_w / max(count, 1)
        for index, row in enumerate(rows):
            x = left + index * slot
            income = float(row.get("income") or 0)
            expense = float(row.get("expense") or 0)
            activity = income - expense
            bar_h = min(chart_h * 0.28, (abs(activity) / max_abs) * chart_h * 0.35)
            if activity >= 0:
                canvas.create_rectangle(
                    x - 3, zero_y - bar_h, x + 3, zero_y,
                    fill="#16a34a",
                    outline="",
                )
            else:
                canvas.create_rectangle(
                    x - 3, zero_y, x + 3, zero_y + bar_h,
                    fill="#dc2626",
                    outline="",
                )

        if len(points) >= 4:
            canvas.create_line(
                *points,
                fill="#f59e0b",
                width=4,
                smooth=True,
                splinesteps=18,
            )

        show_every = max(1, count // 7)
        for index, row in enumerate(rows):
            x, y = points[index * 2], points[index * 2 + 1]
            value = float(row.get("value") or 0)
            point_color = "#22c55e" if value >= 0 else "#ef4444"
            canvas.create_oval(
                x - 4, y - 4, x + 4, y + 4,
                fill=point_color,
                outline="#ffffff",
                width=1,
            )
            if index % show_every == 0 or index == count - 1:
                canvas.create_text(
                    x,
                    bottom + 17,
                    text=str(row.get("label") or ""),
                    fill="#94a3b8",
                    font=("Consolas", 8, "bold"),
                )

        latest = values[-1] if values else 0
        status_text = "سود" if latest >= 0 else "زیان"
        status_color = "#22c55e" if latest >= 0 else "#ef4444"
        canvas.create_text(
            right - 4,
            top + 4,
            text=f"{status_text} فعلی: {abs(latest):,.2f} USD",
            fill=status_color,
            anchor="ne",
            font=("Arial", 12, "bold"),
        )

        canvas.create_text(
            left,
            top + 4,
            text="▰ درآمد   ▰ هزینه   ━ سود خالص",
            fill="#cbd5e1",
            anchor="nw",
            font=("Arial", 10, "bold"),
        )

    def _draw_bar_chart(self, canvas, width, height, rows):
        rows = rows[:12]
        values = [float(row.get("value") or 0) for row in rows]
        max_value = max(max(abs(v) for v in values), 1)

        left = 48
        right = width - 22
        top = 18
        bottom = height - 38
        chart_h = max(20, bottom - top)
        chart_w = max(20, right - left)

        canvas.create_line(left, bottom, right, bottom, fill="#94a3b8", width=1)
        canvas.create_line(left, top, left, bottom, fill="#94a3b8", width=1)

        for step in range(1, 5):
            gy = top + (chart_h * step / 5)
            canvas.create_line(
                left,
                gy,
                right,
                gy,
                fill="#e2e8f0",
                width=1,
                dash=(4, 4),
            )

        count = max(len(rows), 1)
        slot = chart_w / count
        bar_width = max(12, min(52, slot * 0.56))

        for i, row in enumerate(rows):
            value = float(row.get("value") or 0)
            bar_h = (abs(value) / max_value) * (chart_h - 22)
            x1 = left + i * slot + (slot - bar_width) / 2
            x2 = x1 + bar_width
            y2 = bottom
            y1 = bottom - bar_h

            canvas.create_rectangle(
                x1, y1, x2, y2,
                fill="#2563eb",
                outline="#38bdf8",
                width=1,
            )
            canvas.create_text(
                (x1 + x2) / 2,
                max(top + 8, y1 - 9),
                text=self._chart_value_text(value),
                fill="#0f172a",
                font=("Arial", 9, "bold"),
            )
            label = str(row.get("label") or "")
            if len(label) > 10:
                label = label[:9] + "…"
            canvas.create_text(
                (x1 + x2) / 2,
                bottom + 15,
                text=label,
                fill="#475569",
                font=("Arial", 9, "bold"),
            )

    def _draw_line_chart(self, canvas, width, height, rows):
        rows = rows[-31:]
        values = [float(row.get("value") or 0) for row in rows]
        max_value = max(max(values), 1)
        min_value = min(min(values), 0)

        left = 52
        right = width - 22
        top = 18
        bottom = height - 38
        chart_h = max(20, bottom - top)
        chart_w = max(20, right - left)

        canvas.create_line(left, bottom, right, bottom, fill="#94a3b8", width=1)
        canvas.create_line(left, top, left, bottom, fill="#94a3b8", width=1)

        for step in range(1, 5):
            gy = top + (chart_h * step / 5)
            canvas.create_line(
                left,
                gy,
                right,
                gy,
                fill="#e2e8f0",
                width=1,
                dash=(4, 4),
            )

        span = max(max_value - min_value, 1)
        points = []
        count = len(rows)

        for i, row in enumerate(rows):
            value = float(row.get("value") or 0)
            x = left if count == 1 else left + (i / (count - 1)) * chart_w
            y = bottom - ((value - min_value) / span) * (chart_h - 12)
            points.extend([x, y])

        if len(points) >= 4:
            canvas.create_line(
                *points,
                fill="#d97706",
                width=3,
                smooth=True,
                splinesteps=16,
            )

        show_every = max(1, count // 7)
        for i, row in enumerate(rows):
            x, y = points[i * 2], points[i * 2 + 1]
            canvas.create_oval(
                x - 3, y - 3, x + 3, y + 3,
                fill="#d97706",
                outline="#f59e0b",
            )
            if i % show_every == 0 or i == count - 1:
                label = str(row.get("label") or "")
                if len(label) >= 10:
                    label = label[5:]
                canvas.create_text(
                    x,
                    bottom + 15,
                    text=label,
                    fill="#475569",
                    font=("Arial", 8, "bold"),
                )

        latest = values[-1] if values else 0
        canvas.create_text(
            right - 4,
            top + 6,
            text=f"آخرین مقدار: {self._chart_value_text(latest)}",
            fill="#0f172a",
            anchor="ne",
            font=("Arial", 10, "bold"),
        )

    def _draw_pie_chart(self, canvas, width, height, rows):
        positive_rows = [
            row for row in rows if float(row.get("value") or 0) > 0
        ]
        if not positive_rows:
            canvas.create_text(
                width // 2,
                height // 2,
                text="داده‌ای برای نمودار دایره‌ای وجود ندارد",
                fill="#475569",
                font=("Arial", 13, "bold"),
            )
            return

        palette = [
            COLORS["blue"],
            COLORS["green"],
            COLORS["purple"],
            COLORS["orange"],
            COLORS["red"],
            COLORS["cyan"],
        ]

        total = sum(float(row.get("value") or 0) for row in positive_rows)
        size = min(height - 30, 170)
        x1 = 28
        y1 = (height - size) / 2
        x2 = x1 + size
        y2 = y1 + size
        start = 90

        for i, row in enumerate(positive_rows):
            value = float(row.get("value") or 0)
            extent = -(value / total) * 360
            color = palette[i % len(palette)]
            canvas.create_arc(
                x1, y1, x2, y2,
                start=start,
                extent=extent,
                fill=color,
                outline="#050814",
                width=2,
            )
            start += extent

        legend_x = x2 + 34
        legend_y = max(18, (height - len(positive_rows) * 29) / 2)

        for i, row in enumerate(positive_rows):
            value = float(row.get("value") or 0)
            color = palette[i % len(palette)]
            y = legend_y + i * 29
            canvas.create_rectangle(
                legend_x, y, legend_x + 14, y + 14,
                fill=color,
                outline="",
            )
            percent = (value / total) * 100
            canvas.create_text(
                legend_x + 24,
                y + 7,
                text=f"{row.get('label', '')}: {self._chart_value_text(value)} ({percent:.1f}%)",
                fill="#0f172a",
                anchor="w",
                font=("Arial", 10, "bold"),
            )

    # ============================================================
    # ناحیه مدیریتی: نمودار بزرگ، نرخ فشرده و آخرین عملیات
    # ============================================================

    def _create_management_area(self):
        self.management_grid = ctk.CTkFrame(
            self.outer,
            fg_color="transparent",
        )
        self.management_grid.pack(
            fill="both",
            expand=True,
            pady=(0, 0),
        )

        self.management_grid.grid_columnconfigure(
            0,
            weight=4,
            minsize=760,
        )
        self.management_grid.grid_columnconfigure(
            1,
            weight=1,
            minsize=330,
        )
        self.management_grid.grid_rowconfigure(
            0,
            weight=1,
            minsize=510,
        )

        self._create_chart_panel(self.management_grid)
        self._create_compact_rates_panel()

    def _create_compact_rates_panel(self):
        self.compact_rates_frame = ctk.CTkFrame(
            self.management_grid,
            fg_color="#071421",
            corner_radius=18,
            border_width=1,
            border_color="#24314f",
        )
        self.compact_rates_frame.grid(
            row=0,
            column=1,
            sticky="nsew",
            padx=(8, 0),
            pady=0,
        )
        self.compact_rates_frame.grid_columnconfigure(0, weight=1)
        self.compact_rates_frame.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(
            self.compact_rates_frame,
            fg_color="transparent",
            height=62,
        )
        header.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=16,
            pady=(10, 0),
        )
        header.grid_propagate(False)

        ctk.CTkLabel(
            header,
            text="🔄  نرخ ارزها",
            font=("Arial", 19, "bold"),
            text_color=COLORS["gold"],
        ).pack(side="left", pady=9)

        self.last_update_label = ctk.CTkLabel(
            header,
            text="آخرین بروزرسانی: ---",
            font=("Arial", 9, "bold"),
            text_color=COLORS["muted"],
        )
        self.last_update_label.pack(side="right", pady=12)

        self.rate_table_body = ctk.CTkScrollableFrame(
            self.compact_rates_frame,
            fg_color="#050814",
            corner_radius=14,
            label_text="",
            scrollbar_button_color="#d4af37",
            scrollbar_button_hover_color="#ffd700",
            scrollbar_fg_color="#111827",
        )
        self.rate_table_body.grid(
            row=1,
            column=0,
            sticky="nsew",
            padx=14,
            pady=(5, 14),
        )

    def _add_rate_row(self, currency, rate, base_currency):
        code = currency["code"]
        name = currency["name"]
        symbol = currency["symbol"] or ""
        is_base = code == base_currency

        row = ctk.CTkFrame(
            self.rate_table_body,
            fg_color="#0b1426",
            corner_radius=12,
            border_width=1,
            border_color=COLORS["gold"] if is_base else "#26365e",
            height=66,
        )
        row.pack(fill="x", pady=5)
        row.pack_propagate(False)

        identity = ctk.CTkFrame(row, fg_color="transparent")
        identity.pack(
            side="left",
            fill="both",
            expand=True,
            padx=12,
            pady=8,
        )

        ctk.CTkLabel(
            identity,
            text=f"{symbol}  {code}",
            font=("Arial", 15, "bold"),
            text_color=COLORS["text"],
        ).pack(anchor="w")

        ctk.CTkLabel(
            identity,
            text=str(name),
            font=("Arial", 10),
            text_color=COLORS["muted"],
        ).pack(anchor="w", pady=(2, 0))

        rate_text = "1.0000" if is_base else f"{rate:,.4f}"
        ctk.CTkLabel(
            row,
            text=rate_text,
            font=("Consolas", 15, "bold"),
            text_color=COLORS["green"] if rate > 0 or is_base else COLORS["red"],
            width=145,
            anchor="e",
        ).pack(side="right", padx=14)

    # --------------------------------------------------------
    # Data / Actions
    # --------------------------------------------------------

    def _fetch_rates_from_api(self):
        try:
            if self.rate_manager.fetch_from_api():
                messagebox.showinfo("موفقیت", "✅ نرخ ارز با موفقیت از اینترنت دریافت شد!")
                self.refresh_data()
            else:
                messagebox.showerror("خطا", "❌ خطا در دریافت نرخ ارز از اینترنت!")
        except Exception as e:
            messagebox.showerror("خطا", f"❌ خطا: {str(e)}")

    def _edit_rates_manually(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("✏️ ویرایش نرخ ارز")
        dialog.geometry("520x520")
        dialog.grab_set()
        dialog.configure(fg_color=COLORS["bg"])

        ctk.CTkLabel(
            dialog,
            text="✏️ ویرایش نرخ ارز",
            font=("Arial", 22, "bold"),
            text_color=COLORS["gold"],
        ).pack(pady=(18, 10))

        scroll = ctk.CTkScrollableFrame(dialog, fg_color=COLORS["panel"], corner_radius=14)
        scroll.pack(fill="both", expand=True, padx=18, pady=10)

        currencies = Currency.get_all()
        entries = {}

        for currency in currencies:
            code = currency["code"]
            if code == self.rate_manager.base_currency:
                continue

            frame = make_panel(scroll, fg="#0b1426", radius=10, border="#26365e")
            frame.pack(fill="x", pady=5, padx=5)

            ctk.CTkLabel(
                frame,
                text=f"{code} - {currency['name']}",
                font=("Arial", 14, "bold"),
                text_color=COLORS["text"],
                width=160,
            ).pack(side="left", padx=10, pady=8)

            current_rate = self.rate_manager.get_rate(code)
            entry = ctk.CTkEntry(
                frame,
                width=160,
                font=("Arial", 14),
                justify="right",
                placeholder_text=f"نرخ به {self.rate_manager.base_currency}",
            )
            entry.insert(0, str(current_rate))
            entry.pack(side="right", padx=10, pady=8)
            entries[code] = entry

        def save_rates():
            try:
                for code, entry in entries.items():
                    value = entry.get().strip()
                    if value:
                        rate = float(value)
                        if rate > 0:
                            self.rate_manager.set_manual_rate(code, rate)
                dialog.destroy()
                self.refresh_data()
                messagebox.showinfo("موفقیت", "✅ نرخ ارز با موفقیت ذخیره شد!")
            except ValueError:
                messagebox.showerror("خطا", "❌ لطفاً اعداد معتبر وارد کنید!")
            except Exception as e:
                messagebox.showerror("خطا", f"❌ خطا: {str(e)}")

        bottom = ctk.CTkFrame(dialog, fg_color="transparent")
        bottom.pack(fill="x", padx=18, pady=(0, 16))

        ctk.CTkButton(
            bottom,
            text="لغو",
            command=dialog.destroy,
            font=("Arial", 14, "bold"),
            height=42,
            corner_radius=12,
            fg_color="#475569",
            hover_color="#334155",
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            bottom,
            text="💾 ذخیره",
            command=save_rates,
            font=("Arial", 14, "bold"),
            height=42,
            corner_radius=12,
            fg_color=COLORS["green"],
            hover_color=COLORS["green2"],
        ).pack(side="left", fill="x", expand=True, padx=(8, 0))

    def refresh_data(self):
        if self._is_refreshing:
            return
        self._is_refreshing = True
        try:
            self._update_stats()
            self._update_rates()
            self._refresh_chart()
        except Exception as e:
            log_error("خطا در ریفرش داشبورد", e)
        finally:
            self._is_refreshing = False

    def _transfer_counts(self):
        """تعداد واقعی حواله‌های امروز و مجموع کل حواله‌ها."""
        total = 0
        today = 0
        db = get_db()

        try:
            row = db.fetch_one("SELECT COUNT(*) AS count_value FROM transfers")
            if row:
                total = int(row["count_value"] or 0)
        except Exception:
            total = count_safe(lambda: Transfer.get_all(limit=100000))

        for date_column in ("created_at", "transfer_date", "date", "registered_at"):
            try:
                row = db.fetch_one(
                    f"SELECT COUNT(*) AS count_value FROM transfers "
                    f"WHERE DATE({date_column}) = DATE('now', 'localtime')"
                )
                if row is not None:
                    today = int(row["count_value"] or 0)
                    break
            except Exception:
                continue

        return today, total

    def _update_stats(self):
        customers_count = count_safe(Customer.get_all)
        exchangers_count = count_safe(Exchanger.get_all)
        transfers_today, transfers_total = self._transfer_counts()
        currencies_count = count_safe(lambda: Currency.get_all(active_only=True))

        values = [customers_count, exchangers_count, transfers_today, currencies_count]
        subs = [
            "کل مشتریان",
            "کل صرافان",
            f"کل حواله‌ها: {transfers_total}",
            "ارز فعال",
        ]

        for card, value, sub in zip(self.stat_cards, values, subs):
            try:
                card.value_label.configure(text=str(value))
                card.sub_label.configure(text=sub)
            except Exception:
                pass

    def _update_rates(self):
        for widget in self.rate_table_body.winfo_children():
            widget.destroy()

        try:
            self.last_update_label.configure(
                text=f"آخرین بروزرسانی: {datetime.now().strftime('%H:%M:%S')}"
            )
        except Exception:
            pass

        currencies = Currency.get_all()
        base_currency = self.rate_manager.base_currency

        for currency in currencies:
            code = currency["code"]
            rate = self.rate_manager.get_rate(code)
            self._add_rate_row(currency, rate, base_currency)




if __name__ == "__main__":
    try:
        app = Dashboard()
        app.mainloop()
    except Exception as e:
        log_error("خطا در اجرای برنامه", e)
        