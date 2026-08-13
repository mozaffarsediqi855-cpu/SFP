# views/settings.py
# ============================================================
# تنظیمات برنامه - نسخه تمیز (بدون عکس روز، لوگو سالم)
# ============================================================

from __future__ import annotations

import sys
import shutil
from pathlib import Path
from tkinter import messagebox, filedialog

import customtkinter as ctk

if str(Path(__file__).parent.parent) not in sys.path:
    sys.path.append(str(Path(__file__).parent.parent))

from db.models import Currency
from config import SETTINGS, DEFAULT_SETTINGS, BASE_DIR, save_settings, reload_settings
from security import hash_password, verify_password, migrate_password_fields

try:
    from utils.backup_manager import create_local_backup, restore_backup
except Exception:
    def create_local_backup(*args, **kwargs):
        return False, "بخش بکاپ در دسترس نیست."

    def restore_backup(*args, **kwargs):
        return False, "بخش بازیابی در دسترس نیست."


COLORS = {
    "bg": "#07111f",
    "panel": "#0b1426",
    "card": "#0e1a2e",
    "gold": "#ffd700",
    "green": "#22c55e",
    "green2": "#16a34a",
    "red": "#ef4444",
    "red2": "#dc2626",
    "blue": "#2563eb",
    "blue2": "#1d4ed8",
    "purple": "#8e44ad",
    "purple2": "#71368a",
    "orange": "#f59e0b",
    "orange2": "#d97706",
    "text": "#ffffff",
    "muted": "#b8b8d1",
    "border": "#2a2a4e",
}


def _bool_value(value, default=False):
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value == 1
    if isinstance(value, str):
        return value.strip().lower() in ["1", "true", "yes", "on", "فعال"]
    return default


def _safe_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


class SettingsPage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS["bg"])
        self.parent = parent
        self.settings = reload_settings().copy()

        self.permission_vars = {}
        self._create_widgets()
        self._load_settings()

    # ============================================================
    # UI
    # ============================================================

    def _create_widgets(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(18, 10))

        ctk.CTkLabel(
            header,
            text="⚙️ تنظیمات حرفه‌ای",
            font=("Arial", 28, "bold"),
            text_color=COLORS["gold"],
        ).pack(side="left")

        btns = ctk.CTkFrame(header, fg_color="transparent")
        btns.pack(side="right")

        ctk.CTkButton(
            btns,
            text="💾 ثبت تنظیمات",
            command=self._save_settings,
            width=160,
            height=44,
            font=("Arial", 14, "bold"),
            fg_color=COLORS["green"],
            hover_color=COLORS["green2"],
            corner_radius=12,
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            btns,
            text="🔄 بازنشانی",
            command=self._reset_settings,
            width=130,
            height=44,
            font=("Arial", 14, "bold"),
            fg_color=COLORS["red"],
            hover_color=COLORS["red2"],
            corner_radius=12,
        ).pack(side="left", padx=5)

        self.tab_view = ctk.CTkTabview(
            self,
            fg_color="#16213e",
            segmented_button_fg_color="#1a1a2e",
            segmented_button_selected_color="#2a2a4e",
            segmented_button_selected_hover_color="#363659",
        )
        self.tab_view.pack(fill="both", expand=True, padx=24, pady=(0, 18))

        tabs = ["🏢 عمومی", "👤 امنیت", "💰 مالی", "📁 بکاپ", "🌐 API", "📄 چاپ", "👥 کاربران"]
        for tab in tabs:
            self.tab_view.add(tab)

        self._create_general_tab(self.tab_view.tab("🏢 عمومی"))
        self._create_security_tab(self.tab_view.tab("👤 امنیت"))
        self._create_financial_tab(self.tab_view.tab("💰 مالی"))
        self._create_backup_tab(self.tab_view.tab("📁 بکاپ"))
        self._create_api_tab(self.tab_view.tab("🌐 API"))
        self._create_print_tab(self.tab_view.tab("📄 چاپ"))
        self._create_users_tab(self.tab_view.tab("👥 کاربران"))

    def _make_scroll(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent", label_text="")
        scroll.pack(fill="both", expand=True, padx=12, pady=12)
        return scroll

    def _section_title(self, parent, text):
        ctk.CTkLabel(
            parent,
            text=text,
            font=("Arial", 18, "bold"),
            text_color=COLORS["gold"],
        ).pack(anchor="w", pady=(8, 8))

    def _label(self, parent, text):
        ctk.CTkLabel(
            parent,
            text=text,
            font=("Arial", 13, "bold"),
            text_color=COLORS["muted"],
        ).pack(anchor="w", pady=(6, 3))

    def _entry(self, parent, width=430, show=None, placeholder=""):
        entry = ctk.CTkEntry(
            parent,
            width=width,
            height=40,
            font=("Arial", 13),
            corner_radius=10,
            border_color=COLORS["border"],
            fg_color="#0b1426",
            text_color=COLORS["text"],
            show=show,
            placeholder_text=placeholder,
        )
        entry.pack(anchor="w", pady=(0, 8))
        return entry

    def _separator(self, parent):
        ctk.CTkFrame(parent, height=1, fg_color=COLORS["border"]).pack(fill="x", pady=12)

    # ============================================================
    # Tabs
    # ============================================================

    def _create_general_tab(self, parent):
        scroll = self._make_scroll(parent)

        self._section_title(scroll, "🏢 اطلاعات صرافی")
        self._label(scroll, "نام صرافی:")
        self.company_name_entry = self._entry(scroll)

        self._label(scroll, "آدرس:")
        self.address_entry = self._entry(scroll)

        self._label(scroll, "تلفن:")
        self.phone_entry = self._entry(scroll)

        self._label(scroll, "ایمیل:")
        self.email_entry = self._entry(scroll)

        self._label(scroll, "لوگو:")
        logo_row = ctk.CTkFrame(scroll, fg_color="transparent")
        logo_row.pack(anchor="w", pady=(0, 8))
        self.logo_path_entry = ctk.CTkEntry(logo_row, width=330, height=40, font=("Arial", 13), corner_radius=10, border_color=COLORS["border"])
        self.logo_path_entry.pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            logo_row,
            text="📂 انتخاب",
            command=self._select_logo,
            width=100,
            height=40,
            font=("Arial", 12, "bold"),
            fg_color=COLORS["blue"],
            hover_color=COLORS["blue2"],
            corner_radius=10,
        ).pack(side="left")

        self._separator(scroll)

        self._section_title(scroll, "🌐 زبان و ظاهر")
        self.language_var = ctk.StringVar(value="fa")
        lang_row = ctk.CTkFrame(scroll, fg_color="transparent")
        lang_row.pack(anchor="w", pady=(0, 10))
        ctk.CTkRadioButton(lang_row, text="فارسی", variable=self.language_var, value="fa", font=("Arial", 13), fg_color=COLORS["green"]).pack(side="left", padx=10)
        ctk.CTkRadioButton(lang_row, text="English", variable=self.language_var, value="en", font=("Arial", 13), fg_color=COLORS["green"]).pack(side="left", padx=10)

        self.theme_var = ctk.StringVar(value="dark")
        theme_row = ctk.CTkFrame(scroll, fg_color="transparent")
        theme_row.pack(anchor="w", pady=(0, 10))
        ctk.CTkRadioButton(theme_row, text="تیره", variable=self.theme_var, value="dark", font=("Arial", 13), fg_color=COLORS["blue"]).pack(side="left", padx=10)
        ctk.CTkRadioButton(theme_row, text="روشن", variable=self.theme_var, value="light", font=("Arial", 13), fg_color=COLORS["blue"]).pack(side="left", padx=10)

        self.date_format_var = ctk.StringVar(value="shamsi")
        date_row = ctk.CTkFrame(scroll, fg_color="transparent")
        date_row.pack(anchor="w", pady=(0, 10))
        ctk.CTkRadioButton(date_row, text="شمسی", variable=self.date_format_var, value="shamsi", font=("Arial", 13), fg_color=COLORS["green"]).pack(side="left", padx=10)
        ctk.CTkRadioButton(date_row, text="میلادی", variable=self.date_format_var, value="miladi", font=("Arial", 13), fg_color=COLORS["green"]).pack(side="left", padx=10)

    def _create_security_tab(self, parent):
        scroll = self._make_scroll(parent)
        self._section_title(scroll, "🔒 تغییر رمز مدیر")

        self._label(scroll, "رمز فعلی:")
        self.current_password = self._entry(scroll, width=350, show="•")

        self._label(scroll, "رمز جدید:")
        self.new_password = self._entry(scroll, width=350, show="•")

        self._label(scroll, "تکرار رمز جدید:")
        self.confirm_password = self._entry(scroll, width=350, show="•")

        ctk.CTkButton(
            scroll,
            text="🔄 تغییر رمز مدیر",
            command=self._change_password,
            width=200,
            height=42,
            font=("Arial", 14, "bold"),
            fg_color=COLORS["orange"],
            hover_color=COLORS["orange2"],
            corner_radius=12,
        ).pack(anchor="w", pady=12)

    def _create_financial_tab(self, parent):
        scroll = self._make_scroll(parent)
        self._section_title(scroll, "💰 تنظیمات مالی")

        self._label(scroll, "ارز مبنا:")
        try:
            currencies = Currency.get_all()
            currency_codes = [c["code"] for c in currencies] if currencies else ["USD", "AFN", "EUR", "PKR", "IRR", "TRY"]
        except Exception:
            currency_codes = ["USD", "AFN", "EUR", "PKR", "IRR", "TRY"]

        self.currency_combo = ctk.CTkComboBox(scroll, values=currency_codes, width=250, height=40, font=("Arial", 13), state="readonly")
        self.currency_combo.pack(anchor="w", pady=(0, 12))

        self._label(scroll, "تعداد ارقام اعشار:")
        self.decimal_places_var = ctk.StringVar(value="4")
        dec_row = ctk.CTkFrame(scroll, fg_color="transparent")
        dec_row.pack(anchor="w", pady=(0, 12))
        for value in ["2", "4", "6", "8"]:
            ctk.CTkRadioButton(dec_row, text=value, variable=self.decimal_places_var, value=value, font=("Arial", 13), fg_color=COLORS["orange"]).pack(side="left", padx=10)

    def _create_backup_tab(self, parent):
        scroll = self._make_scroll(parent)
        self._section_title(scroll, "📦 بکاپ و بازیابی")

        local_box = ctk.CTkFrame(scroll, fg_color=COLORS["panel"], corner_radius=14, border_width=1, border_color=COLORS["border"])
        local_box.pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(local_box, text="✅ بکاپ محلی فعال", font=("Arial", 16, "bold"), text_color=COLORS["green"]).pack(anchor="w", padx=14, pady=(12, 6))

        ctk.CTkLabel(local_box, text="مسیر ذخیره بکاپ:", font=("Arial", 13, "bold"), text_color=COLORS["muted"]).pack(anchor="w", padx=14, pady=(4, 2))
        path_row = ctk.CTkFrame(local_box, fg_color="transparent")
        path_row.pack(fill="x", padx=14, pady=(0, 10))

        self.backup_path_entry = ctk.CTkEntry(path_row, height=40, font=("Arial", 13), corner_radius=10, border_color=COLORS["border"])
        self.backup_path_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(path_row, text="📁 انتخاب", command=self._select_backup_path, width=105, height=40, font=("Arial", 12, "bold"), fg_color=COLORS["blue"], hover_color=COLORS["blue2"], corner_radius=10).pack(side="right")

        self.auto_backup_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            local_box,
            text="بکاپ خودکار فعال باشد",
            variable=self.auto_backup_var,
            font=("Arial", 13, "bold"),
            text_color=COLORS["text"],
            fg_color=COLORS["green"],
            hover_color=COLORS["green2"],
        ).pack(anchor="w", padx=14, pady=(0, 10))

        row = ctk.CTkFrame(local_box, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(row, text="زمان‌بندی:", font=("Arial", 13), text_color=COLORS["muted"]).pack(side="left", padx=(0, 8))
        self.backup_frequency_combo = ctk.CTkComboBox(row, values=["daily", "weekly", "monthly"], width=130, height=38, font=("Arial", 12), state="readonly")
        self.backup_frequency_combo.pack(side="left", padx=(0, 16))

        ctk.CTkLabel(row, text="نگهداری آخرین:", font=("Arial", 13), text_color=COLORS["muted"]).pack(side="left", padx=(0, 8))
        self.backup_keep_entry = ctk.CTkEntry(row, width=80, height=38, font=("Arial", 12), corner_radius=10)
        self.backup_keep_entry.pack(side="left")

        btn_row = ctk.CTkFrame(local_box, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=(0, 14))

        ctk.CTkButton(btn_row, text="📦 ایجاد بکاپ حالا", command=self._create_backup_now, height=44, font=("Arial", 13, "bold"), fg_color=COLORS["green"], hover_color=COLORS["green2"], corner_radius=12).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(btn_row, text="♻️ بازیابی بکاپ", command=self._restore_backup_now, height=44, font=("Arial", 13, "bold"), fg_color=COLORS["orange"], hover_color=COLORS["orange2"], corner_radius=12).pack(side="left", fill="x", expand=True, padx=(6, 0))

        self._section_title(scroll, "🌐 شبکه و آنلاین برای آینده")

        self.network_path_entry = self._entry(scroll, placeholder="مسیر شبکه: \\\\SERVER\\Backup")
        self.cloud_server_entry = self._entry(scroll, placeholder="آدرس سرور آنلاین")
        self.cloud_token_entry = self._entry(scroll, show="•", placeholder="Token / API Key")

        ctk.CTkLabel(
            scroll,
            text="فعلاً بکاپ محلی فعال است؛ شبکه و آنلاین فقط برای توسعه بعدی آماده شده‌اند.",
            font=("Arial", 12, "bold"),
            text_color=COLORS["muted"],
        ).pack(anchor="w", pady=10)

    def _create_api_tab(self, parent):
        scroll = self._make_scroll(parent)
        self._section_title(scroll, "🌐 تنظیمات API نرخ ارز")

        self._label(scroll, "سرویس API:")
        self.api_service_combo = ctk.CTkComboBox(scroll, values=["ExchangeRate-API (رایگان)", "Fixer.io", "CurrencyAPI"], width=300, height=40, font=("Arial", 13), state="readonly")
        self.api_service_combo.pack(anchor="w", pady=(0, 10))

        self._label(scroll, "کلید API:")
        self.api_key_entry = self._entry(scroll, placeholder="API Key")

        self._label(scroll, "URL API:")
        self.api_url_entry = self._entry(scroll, placeholder="https://api.example.com")

        ctk.CTkButton(scroll, text="🔍 تست اتصال", command=self._test_api_connection, width=180, height=42, font=("Arial", 14, "bold"), fg_color=COLORS["blue"], hover_color=COLORS["blue2"], corner_radius=12).pack(anchor="w", pady=10)

    def _create_print_tab(self, parent):
        scroll = self._make_scroll(parent)
        self._section_title(scroll, "📄 تنظیمات چاپ")

        self._label(scroll, "مسیر ذخیره PDF:")
        pdf_row = ctk.CTkFrame(scroll, fg_color="transparent")
        pdf_row.pack(anchor="w", pady=(0, 8))
        self.pdf_path_entry = ctk.CTkEntry(pdf_row, width=330, height=40, font=("Arial", 13), corner_radius=10, border_color=COLORS["border"])
        self.pdf_path_entry.pack(side="left", padx=(0, 8))
        ctk.CTkButton(pdf_row, text="📂 انتخاب", command=self._select_pdf_path, width=100, height=40, font=("Arial", 12, "bold"), fg_color=COLORS["blue"], hover_color=COLORS["blue2"], corner_radius=10).pack(side="left")

        self.show_logo_var = ctk.StringVar(value="1")
        self.show_footer_var = ctk.StringVar(value="1")

        ctk.CTkCheckBox(scroll, text="نمایش لوگو در چاپ", variable=self.show_logo_var, onvalue="1", offvalue="0", font=("Arial", 13), fg_color=COLORS["green"]).pack(anchor="w", pady=6)
        ctk.CTkCheckBox(scroll, text="نمایش پاورقی", variable=self.show_footer_var, onvalue="1", offvalue="0", font=("Arial", 13), fg_color=COLORS["green"]).pack(anchor="w", pady=6)

        self._label(scroll, "متن پاورقی:")
        self.footer_text_entry = self._entry(scroll)

        self._label(scroll, "اندازه صفحه:")
        self.page_size_combo = ctk.CTkComboBox(scroll, values=["A4", "A5", "Letter", "Legal"], width=150, height=40, font=("Arial", 13), state="readonly")
        self.page_size_combo.pack(anchor="w", pady=(0, 12))

    def _create_users_tab(self, parent):
        scroll = self._make_scroll(parent)

        self._section_title(scroll, "👑 مدیر سیستم")
        ctk.CTkLabel(scroll, text="مدیر همه‌کاره است و هیچ محدودیتی ندارد.", font=("Arial", 13, "bold"), text_color=COLORS["text"]).pack(anchor="w", pady=(0, 10))

        self._label(scroll, "رمز مدیر:")
        self.admin_password_entry = self._entry(scroll, width=340, show="•")

        self._separator(scroll)

        self._section_title(scroll, "👤 کارمند")
        self._label(scroll, "نام کارمند:")
        self.employee_name_entry = self._entry(scroll, width=340)

        self._label(scroll, "رمز کارمند:")
        self.employee_password_entry = self._entry(scroll, width=340, show="•")

        self._section_title(scroll, "🔐 سطح دسترسی کارمند")
        perm_box = ctk.CTkFrame(scroll, fg_color=COLORS["panel"], corner_radius=14, border_width=1, border_color=COLORS["border"])
        perm_box.pack(fill="x", pady=(0, 14))

        permissions = [
            ("dashboard", "داشبورد"),
            ("customers", "مشتریان"),
            ("exchangers", "صرافان"),
            ("transfers", "حواله‌ها"),
            ("treasury", "صندوق"),
            ("reports", "گزارشات"),
            ("journal", "روزنامچه هوشمند"),
            ("notes", "یادداشت سریع"),
            ("settings", "تنظیمات"),
            ("rates", "ویرایش/دریافت نرخ ارز"),
            ("backup", "بکاپ"),
            ("edit", "ویرایش اطلاعات"),
            ("delete", "حذف اطلاعات"),
        ]

        grid = ctk.CTkFrame(perm_box, fg_color="transparent")
        grid.pack(fill="x", padx=14, pady=14)

        self.permission_vars = {}
        for i, (key, label) in enumerate(permissions):
            var = ctk.BooleanVar(value=False)
            self.permission_vars[key] = var
            ctk.CTkCheckBox(
                grid,
                text=label,
                variable=var,
                font=("Arial", 13, "bold"),
                text_color=COLORS["text"],
                fg_color=COLORS["green"],
                hover_color=COLORS["green2"],
            ).grid(row=i // 2, column=i % 2, sticky="w", padx=18, pady=8)

        ctk.CTkLabel(scroll, text="بعد از تغییر دسترسی‌ها، کارمند باید خارج و دوباره وارد شود.", font=("Arial", 12, "bold"), text_color=COLORS["muted"]).pack(anchor="w", pady=10)

    # ============================================================
    # Load / Save
    # ============================================================

    def _load_settings(self):
        s = self.settings

        self.company_name_entry.insert(0, s.get("company_name", "صدیقی"))
        self.address_entry.insert(0, s.get("company_address", ""))
        self.phone_entry.insert(0, s.get("company_phone", ""))
        self.email_entry.insert(0, s.get("company_email", ""))
        self.logo_path_entry.insert(0, s.get("company_logo", ""))

        self.language_var.set(s.get("language", "fa"))
        self.theme_var.set(s.get("theme", "dark"))
        self.date_format_var.set(s.get("date_format", "shamsi"))

        self.currency_combo.set(s.get("default_currency", "USD"))
        self.decimal_places_var.set(str(s.get("decimal_places", 4)))

        self.backup_path_entry.insert(0, s.get("backup_path", s.get("backup_local_path", "")))
        self.auto_backup_var.set(_bool_value(s.get("auto_backup_enabled", s.get("auto_backup", False))))
        self.backup_frequency_combo.set(s.get("auto_backup_frequency", "daily"))
        self.backup_keep_entry.insert(0, str(s.get("backup_keep_last", 10)))
        self.network_path_entry.insert(0, s.get("network_backup_path", ""))
        self.cloud_server_entry.insert(0, s.get("cloud_backup_server", ""))
        self.cloud_token_entry.insert(0, s.get("cloud_backup_token", ""))

        self.api_service_combo.set(s.get("api_service", "ExchangeRate-API (رایگان)"))
        self.api_key_entry.insert(0, s.get("api_key", ""))
        self.api_url_entry.insert(0, s.get("api_url", ""))

        self.pdf_path_entry.insert(0, s.get("pdf_path", ""))
        self.show_logo_var.set(str(s.get("show_logo", 1)))
        self.show_footer_var.set(str(s.get("show_footer", 1)))
        self.footer_text_entry.insert(0, s.get("footer_text", "تمامی حقوق محفوظ است"))
        self.page_size_combo.set(s.get("page_size", "A4"))

        self.admin_password_entry.insert(0, "")
        self.employee_name_entry.insert(0, str(s.get("employee_name", "کارمند")))
        self.employee_password_entry.insert(0, "")

        default_perms = DEFAULT_SETTINGS.get("employee_permissions", {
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
            "delete": False,
        })
        perms = s.get("employee_permissions")
        if not isinstance(perms, dict):
            perms = default_perms

        for key, var in self.permission_vars.items():
            var.set(bool(perms.get(key, default_perms.get(key, False))))

    def _save_settings(self):
        try:
            self.settings["company_name"] = self.company_name_entry.get().strip() or "صدیقی"
            self.settings["name_company"] = self.settings["company_name"]
            self.settings["company_address"] = self.address_entry.get().strip()
            self.settings["company_phone"] = self.phone_entry.get().strip()
            self.settings["company_email"] = self.email_entry.get().strip()
            self.settings["company_logo"] = self._copy_image_to_assets(self.logo_path_entry.get().strip(), "company_logo")

            self.settings["language"] = self.language_var.get()
            self.settings["theme"] = self.theme_var.get()
            self.settings["date_format"] = self.date_format_var.get()
            self.settings["default_currency"] = self.currency_combo.get()
            self.settings["decimal_places"] = _safe_int(self.decimal_places_var.get(), 4)

            self.settings["backup_path"] = self.backup_path_entry.get().strip()
            self.settings["backup_local_path"] = self.backup_path_entry.get().strip()
            self.settings["auto_backup_enabled"] = bool(self.auto_backup_var.get())
            self.settings["auto_backup"] = bool(self.auto_backup_var.get())
            self.settings["auto_backup_frequency"] = self.backup_frequency_combo.get()
            self.settings["backup_keep_last"] = _safe_int(self.backup_keep_entry.get(), 10)
            self.settings["network_backup_path"] = self.network_path_entry.get().strip()
            self.settings["cloud_backup_server"] = self.cloud_server_entry.get().strip()
            self.settings["cloud_backup_token"] = self.cloud_token_entry.get().strip()

            self.settings["api_service"] = self.api_service_combo.get()
            self.settings["api_key"] = self.api_key_entry.get().strip()
            self.settings["api_url"] = self.api_url_entry.get().strip()

            self.settings["pdf_path"] = self.pdf_path_entry.get().strip()
            self.settings["show_logo"] = _safe_int(self.show_logo_var.get(), 1)
            self.settings["show_footer"] = _safe_int(self.show_footer_var.get(), 1)
            self.settings["footer_text"] = self.footer_text_entry.get().strip()
            self.settings["page_size"] = self.page_size_combo.get()

            admin_new = self.admin_password_entry.get().strip()
            if admin_new:
                self.settings["admin_password_hash"] = hash_password(admin_new)
                self.settings["admin_password"] = ""
            self.settings["employee_name"] = self.employee_name_entry.get().strip() or "کارمند"
            employee_new = self.employee_password_entry.get().strip()
            if employee_new:
                self.settings["employee_password_hash"] = hash_password(employee_new)
                self.settings["employee_password"] = ""
            self.settings["employee_permissions"] = {key: bool(var.get()) for key, var in self.permission_vars.items()}

            saved = save_settings(self.settings)
            self.settings.update(saved)

            self.logo_path_entry.delete(0, "end")
            self.logo_path_entry.insert(0, self.settings.get("company_logo", ""))

            try:
                ctk.set_appearance_mode(self.settings.get("theme", "dark"))
            except Exception:
                pass

            self._apply_live_settings()
            messagebox.showinfo("موفقیت", "✅ تنظیمات با موفقیت ثبت شد.")

        except Exception as e:
            messagebox.showerror("خطا", f"❌ خطا در ثبت تنظیمات: {e}")

    def _reset_settings(self):
        if not messagebox.askyesno("تأیید", "آیا از بازنشانی تنظیمات مطمئن هستید؟"):
            return
        try:
            self.settings = DEFAULT_SETTINGS.copy()
            save_settings(self.settings)
            messagebox.showinfo("موفقیت", "✅ تنظیمات بازنشانی شد. لطفاً صفحه تنظیمات را دوباره باز کن.")
            self._apply_live_settings()
        except Exception as e:
            messagebox.showerror("خطا", f"❌ خطا در بازنشانی: {e}")

    # ============================================================
    # Actions
    # ============================================================

    def _apply_live_settings(self):
        try:
            reload_settings()
            root = self.winfo_toplevel()
            if root and root.winfo_exists():
                if hasattr(root, "refresh_branding"):
                    root.refresh_branding()
                root.after(120, lambda: root.event_generate("<<SettingsChanged>>", when="tail"))
        except Exception:
            pass

    def _copy_image_to_assets(self, source_path: str, name: str) -> str:
        try:
            if not source_path:
                return ""
            src = Path(source_path)
            if not src.exists() or not src.is_file():
                return source_path

            images_dir = Path(BASE_DIR) / "assets" / "images"
            images_dir.mkdir(parents=True, exist_ok=True)

            ext = src.suffix.lower() or ".png"
            dest = images_dir / f"{name}{ext}"

            if src.resolve() != dest.resolve():
                shutil.copy2(src, dest)

            return str(dest)
        except Exception:
            return source_path

    def _select_logo(self):
        path = filedialog.askopenfilename(
            title="انتخاب لوگو",
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All files", "*.*")]
        )
        if path:
            self.logo_path_entry.delete(0, "end")
            self.logo_path_entry.insert(0, path)

    def _select_backup_path(self):
        path = filedialog.askdirectory(title="انتخاب مسیر بکاپ")
        if path:
            self.backup_path_entry.delete(0, "end")
            self.backup_path_entry.insert(0, path)

    def _select_pdf_path(self):
        path = filedialog.askdirectory(title="انتخاب مسیر PDF")
        if path:
            self.pdf_path_entry.delete(0, "end")
            self.pdf_path_entry.insert(0, path)

    def _create_backup_now(self):
        try:
            path = self.backup_path_entry.get().strip()
            keep = _safe_int(self.backup_keep_entry.get(), 10)
            ok, msg = create_local_backup(path, keep_last=keep)
            if ok:
                messagebox.showinfo("بکاپ موفق", f"✅ بکاپ ذخیره شد:\n{msg}")
            else:
                messagebox.showerror("خطا", msg)
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در ایجاد بکاپ: {e}")

    def _restore_backup_now(self):
        try:
            file_path = filedialog.askopenfilename(title="انتخاب فایل بکاپ", filetypes=[("Backup files", "*.zip"), ("All files", "*.*")])
            if not file_path:
                return

            if not messagebox.askyesno(
                "تأیید بازیابی",
                "با بازیابی بکاپ، اطلاعات فعلی جایگزین می‌شود.\nقبل از بازیابی، یک بکاپ از وضعیت فعلی گرفته می‌شود.\n\nادامه می‌دهی؟",
            ):
                return

            ok, msg = restore_backup(file_path, make_pre_restore_backup=True)
            if ok:
                messagebox.showinfo("بازیابی موفق", f"✅ {msg}")
            else:
                messagebox.showerror("خطا", msg)
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در بازیابی بکاپ: {e}")

    def _change_password(self):
        current = self.current_password.get().strip()
        new = self.new_password.get().strip()
        confirm = self.confirm_password.get().strip()

        if not current or not new or not confirm:
            messagebox.showerror("خطا", "لطفاً همه فیلدها را پر کن.")
            return

        self.settings, _ = migrate_password_fields(self.settings)
        saved = str(self.settings.get("admin_password_hash") or self.settings.get("admin_password") or "9800")

        if not verify_password(current, saved):
            messagebox.showerror("خطا", "رمز فعلی اشتباه است.")
            return

        if new != confirm:
            messagebox.showerror("خطا", "رمز جدید و تکرار آن یکی نیست.")
            return

        self.admin_password_entry.delete(0, "end")
        self.settings["admin_password_hash"] = hash_password(new)
        self.settings["admin_password"] = ""
        save_settings(self.settings)

        self.current_password.delete(0, "end")
        self.new_password.delete(0, "end")
        self.confirm_password.delete(0, "end")

        messagebox.showinfo("موفقیت", "✅ رمز مدیر تغییر کرد.")

    def _test_api_connection(self):
        messagebox.showinfo("تست API", "این بخش آماده است؛ اتصال API در داشبورد انجام می‌شود.")
        