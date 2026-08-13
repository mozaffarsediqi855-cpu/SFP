# views/transfers.py
# ============================================================
# حواله‌ها - نسخه بازنویسی کامل
# صفحه اول: مشتریان / صرافان / همه حواله‌ها
# ثبت سریع برای شخص مشخص
# دکمه‌ها: ثبت، ثبت بعدی، لغو
# ============================================================

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox
from datetime import datetime
import shutil
from typing import Any, List, Optional

import customtkinter as ctk

if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.append(str(Path(__file__).resolve().parent.parent))

from db.database import get_db
from db.models import Customer, Exchanger, Currency, Transfer
from components.searchable_dropdown import SearchableDropdown
from services.balance_engine import BalanceEngine


COLORS = {
    "bg": "#1a1a2e",
    "panel": "#0f3460",
    "panel2": "#10172a",
    "card": "#16213e",
    "gold": "#ffd700",
    "green": "#2ecc71",
    "red": "#e74c3c",
    "blue": "#3498db",
    "orange": "#f1c40f",
    "text": "#ffffff",
    "muted": "#b8b8d1",
    "border": "#273c75",
}


def format_number(value: Any) -> str:
    try:
        if value is None:
            return "0.00"
        if isinstance(value, Decimal):
            value = float(value)
        return f"{float(value):,.2f}"
    except Exception:
        return "0.00"


def parse_number(text: str) -> float:
    try:
        text = str(text or "").replace(",", "").strip()
        return float(text) if text else 0.0
    except Exception:
        return 0.0


def safe_get(row: Any, key: str, default: Any = "") -> Any:
    try:
        return row[key]
    except Exception:
        try:
            return row.get(key, default)
        except Exception:
            return default


def combo_id(text: str) -> Optional[int]:
    text = str(text or "").strip()
    if not text or text.startswith("انتخاب"):
        return None
    try:
        return int(text.split(" | ")[0].strip())
    except Exception:
        return None


def short_text(value: Any, max_len: int = 18) -> str:
    text = str(value or "").strip()
    return text[: max_len - 2] + "…" if len(text) > max_len else text


def status_to_fa(status: str) -> str:
    status = str(status or "").lower()
    return {
        "pending": "در حال اجرا",
        "passed": "اجرا شده",
        "completed": "اجرا شده",
        "cancelled": "کنسل شده",
    }.get(status, status or "-")


def status_from_fa(text: str) -> str:
    text = str(text or "").strip()
    if text in ["در حال اجرا", "درحال اجرا", "در انتظار"]:
        return "pending"
    if text in ["اجرا شده", "پاس شده", "تکمیل شده"]:
        return "passed"
    if text in ["کنسل شده", "لغو شده"]:
        return "cancelled"
    return "pending"


class TransfersPage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS["bg"])
        self.parent = parent

        self.customers: List[Any] = []
        self.exchangers: List[Any] = []
        self.currencies: List[Any] = []

        self.columns = [
            ("شماره", 1.25, "center"),
            ("نوع", 0.75, "center"),
            ("وضعیت", 0.95, "center"),
            ("مشتری", 1.2, "center"),
            ("صراف", 1.2, "center"),
            ("ارز", 0.65, "center"),
            ("مبلغ", 1.05, "e"),
            ("کمیشن", 0.95, "e"),
            ("عملیات", 1.15, "center"),
        ]

        self._transfers_cache: List[Any] = []
        self._render_index = 0
        self._render_batch_size = 40
        self._render_after_id = None
        self.current_section = "home"

        self._create_widgets()
        self._ensure_execution_details_table()
        self.after(80, self._load_data)

    def destroy(self):
        self._cancel_pending_render()
        try:
            super().destroy()
        except Exception:
            pass

    # ========================================================
    # UI
    # ========================================================

    def _create_widgets(self):
        """صفحه حواله‌ها را به شکل بخش‌بندی‌شده می‌سازد؛ بدون TabView."""
        self.header = ctk.CTkFrame(
            self, fg_color=COLORS["card"], corner_radius=16,
            border_width=1, border_color=COLORS["border"], height=82
        )
        self.header.pack(fill="x", padx=20, pady=(16, 8))
        self.header.pack_propagate(False)

        title_box = ctk.CTkFrame(self.header, fg_color="transparent")
        title_box.pack(side="left", padx=18, pady=12)
        ctk.CTkLabel(
            title_box, text="مدیریت حواله‌ها", font=("Arial", 26, "bold"),
            text_color=COLORS["gold"]
        ).pack(anchor="w")
        self.info_label = ctk.CTkLabel(
            title_box, text="ثبت، اجرای حواله‌های در حال اجرا و مشاهده سوابق",
            font=("Arial", 12), text_color=COLORS["muted"]
        )
        self.info_label.pack(anchor="w", pady=(3, 0))

        ctk.CTkButton(
            self.header, text="تازه‌سازی", command=self._load_data,
            font=("Arial", 13, "bold"), height=40, width=115,
            fg_color="#34495e", hover_color="#2c3e50", corner_radius=10
        ).pack(side="right", padx=18)

        # قاب اصلی تمام صفحه اسکرول‌دار است؛ بنابراین صفحه خانه، کارت‌ها،
        # فهرست مشتریان/صرافان و جدول حواله‌ها همگی با چرخ ماوس بالا و پایین می‌شوند.
        self.page_host = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=0,
            label_text="",
            scrollbar_button_color=COLORS["gold"],
            scrollbar_button_hover_color="#e6c84f",
        )
        self.page_host.pack(fill="both", expand=True, padx=(20, 10), pady=(4, 18))
        self._show_home()

    def _clear_page(self):
        self._cancel_pending_render()
        self._clear_container(self.page_host)

    def _section_top(self, title: str, subtitle: str):
        top = ctk.CTkFrame(self.page_host, fg_color="transparent")
        top.pack(fill="x", pady=(0, 10))
        ctk.CTkButton(
            top, text="بازگشت", command=self._show_home, width=105, height=38,
            fg_color="#7f1d1d", hover_color="#991b1b",
            font=("Arial", 12, "bold"), corner_radius=10
        ).pack(side="left")
        text_box = ctk.CTkFrame(top, fg_color="transparent")
        text_box.pack(side="left", padx=14)
        ctk.CTkLabel(text_box, text=title, font=("Arial", 22, "bold"), text_color=COLORS["gold"]).pack(anchor="w")
        ctk.CTkLabel(text_box, text=subtitle, font=("Arial", 11), text_color=COLORS["muted"]).pack(anchor="w", pady=(3, 0))

    def _menu_card(self, parent, number, title, description, color, command, row, column):
        card = ctk.CTkFrame(parent, fg_color=COLORS["card"], corner_radius=16, border_width=1, border_color=COLORS["border"])
        card.grid(row=row, column=column, sticky="nsew", padx=8, pady=8)
        card.configure(height=190)
        card.grid_propagate(False)
        card.grid_columnconfigure(1, weight=1)

        badge = ctk.CTkLabel(card, text=number, width=70, height=62, corner_radius=13,
                             fg_color=COLORS["panel2"], text_color=color,
                             font=("Consolas", 20, "bold"))
        badge.grid(row=0, column=0, rowspan=2, padx=16, pady=(18, 10), sticky="n")
        ctk.CTkLabel(card, text=title, font=("Arial", 19, "bold"), text_color=COLORS["text"], anchor="w").grid(row=0, column=1, sticky="ew", padx=(0, 16), pady=(20, 4))
        ctk.CTkLabel(card, text=description, font=("Arial", 11), text_color=COLORS["muted"], anchor="w", justify="left", wraplength=380).grid(row=1, column=1, sticky="new", padx=(0, 16), pady=(0, 8))
        ctk.CTkButton(card, text="ورود به بخش", command=command, height=38,
                      fg_color=color, hover_color=color, font=("Arial", 12, "bold"),
                      corner_radius=10).grid(row=2, column=0, columnspan=2, sticky="ew", padx=16, pady=(4, 16))

        for widget in (card, badge):
            widget.bind("<Button-1>", lambda _e, cmd=command: cmd())

    def _show_home(self):
        self.current_section = "home"
        self._clear_page()
        intro = ctk.CTkFrame(self.page_host, fg_color=COLORS["panel2"], corner_radius=16, border_width=1, border_color=COLORS["border"])
        intro.pack(fill="x", pady=(2, 10))
        ctk.CTkLabel(intro, text="بخش‌های حواله", font=("Arial", 22, "bold"), text_color=COLORS["gold"]).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(intro, text="برای ثبت یا اجرای حواله، بخش موردنظر را انتخاب کن.", font=("Arial", 12), text_color=COLORS["muted"]).pack(anchor="w", padx=18, pady=(0, 16))

        grid = ctk.CTkFrame(self.page_host, fg_color="transparent")
        grid.pack(fill="x", expand=True)
        grid.grid_columnconfigure(0, weight=1, uniform="transfer_sections")
        grid.grid_columnconfigure(1, weight=1, uniform="transfer_sections")
        grid.grid_rowconfigure(0, weight=1)
        grid.grid_rowconfigure(1, weight=1)

        self._menu_card(grid, "01", "ثبت حواله مشتریان", "مشتری را انتخاب و حواله جدید را مستقیم ثبت کن.", COLORS["green"], self._show_customers, 0, 0)
        self._menu_card(grid, "02", "ثبت حواله صرافان", "صراف را انتخاب و حواله جدید را مستقیم ثبت کن.", COLORS["blue"], self._show_exchangers, 0, 1)
        self._menu_card(grid, "03", "حواله‌های در حال اجرا", "محل اختصاصی اجرای حواله‌ها و ثبت سند هویت، تماس، آدرس و توضیحات.", COLORS["orange"], self._show_pending, 1, 0)
        self._menu_card(grid, "04", "همه حواله‌ها", "مشاهده حواله‌های اجراشده، در حال اجرا و کنسل‌شده.", "#9b59b6", self._show_all, 1, 1)

    def _show_customers(self):
        self.current_section = "customers"
        self._clear_page()
        self._section_top("ثبت حواله مشتریان", "یک مشتری را انتخاب کن و حواله را ثبت کن")
        # اسکرول اصلی توسط page_host انجام می‌شود تا اسکرول‌های تو‌در‌تو گیر نکنند.
        self.customer_scroll = ctk.CTkFrame(self.page_host, fg_color=COLORS["panel"], corner_radius=14)
        self.customer_scroll.pack(fill="x", expand=True)
        self._load_customer_cards()

    def _show_exchangers(self):
        self.current_section = "exchangers"
        self._clear_page()
        self._section_top("ثبت حواله صرافان", "یک صراف را انتخاب کن و حواله را ثبت کن")
        self.exchanger_scroll = ctk.CTkFrame(self.page_host, fg_color=COLORS["panel"], corner_radius=14)
        self.exchanger_scroll.pack(fill="x", expand=True)
        self._load_exchanger_cards()

    def _show_pending(self):
        self.current_section = "pending"
        self._clear_page()
        self._section_top("حواله‌های در حال اجرا", "این بخش فقط برای تکمیل اطلاعات و اجرای حواله‌های ثبت‌شده است")
        self.list_frame = ctk.CTkFrame(self.page_host, fg_color=COLORS["panel"], corner_radius=14)
        self.list_frame.pack(fill="x", expand=True)
        self._load_transfers(status_filter="pending")

    def _show_all(self):
        self.current_section = "all"
        self._clear_page()
        self._section_top("همه حواله‌ها", "سوابق کامل حواله‌ها در همه وضعیت‌ها")
        self.list_frame = ctk.CTkFrame(self.page_host, fg_color=COLORS["panel"], corner_radius=14)
        self.list_frame.pack(fill="x", expand=True)
        self._load_transfers(status_filter=None)

    # ========================================================
    # Load
    # ========================================================

    def _load_data(self):
        try:
            self.customers = Customer.get_all(active_only=True)
            self.exchangers = Exchanger.get_all(active_only=True)
            self.currencies = Currency.get_all(active_only=True)

            if self.current_section == "customers":
                self._show_customers()
            elif self.current_section == "exchangers":
                self._show_exchangers()
            elif self.current_section == "pending":
                self._show_pending()
            elif self.current_section == "all":
                self._show_all()
            else:
                self._show_home()
        except Exception as exc:
            messagebox.showerror("خطا", f"خطا در بارگذاری حواله‌ها:\n{exc}")

    def _clear_container(self, container):
        try:
            for w in container.winfo_children():
                w.destroy()
        except Exception:
            pass

    def _person_balance_line(self, person_type: str, person_id: int) -> str:
        try:
            balances = Customer.get_all_balances(person_id) if person_type == "customer" else Exchanger.get_all_balances(person_id)
            parts = []
            for b in balances:
                amount = safe_get(b, "balance", 0)
                try:
                    amount_f = float(amount or 0)
                except Exception:
                    amount_f = 0.0
                if abs(amount_f) > 0:
                    parts.append(f"{format_number(amount_f)} {safe_get(b, 'code', '')}")
            return " | ".join(parts[:3]) if parts else "بیلانس ندارد"
        except Exception:
            return "بیلانس نامشخص"

    def _person_card(self, parent, person: Any, person_type: str):
        p = dict(person)
        is_customer = person_type == "customer"

        card = ctk.CTkFrame(
            parent,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
        )
        card.pack(fill="x", padx=8, pady=6)

        left = ctk.CTkFrame(card, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True, padx=16, pady=12)

        icon = "👤" if is_customer else "💼"
        code = p.get("customer_code") if is_customer else p.get("exchanger_code")
        name = p.get("full_name", "")

        ctk.CTkLabel(left, text=f"{icon} {name}", font=("Arial", 18, "bold"), text_color=COLORS["text"], anchor="w").pack(anchor="w")
        ctk.CTkLabel(left, text=f"کد: {code or '-'}   |   تلفن: {p.get('phone') or '-'}", font=("Arial", 12, "bold"), text_color=COLORS["muted"], anchor="w").pack(anchor="w", pady=(5, 0))
        ctk.CTkLabel(left, text=f"بیلانس: {self._person_balance_line(person_type, p.get('id'))}", font=("Arial", 12, "bold"), text_color=COLORS["gold"], anchor="w").pack(anchor="w", pady=(5, 0))

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(side="right", padx=14, pady=12)

        ctk.CTkButton(
            btns,
            text="ثبت حواله",
            command=lambda person=p, typ=person_type: self._open_person_transfer_dialog(person, typ),
            width=130,
            height=42,
            font=("Arial", 14, "bold"),
            fg_color=COLORS["green"],
            hover_color="#27ae60",
            corner_radius=12,
        ).pack()

    def _load_customer_cards(self):
        self._clear_container(self.customer_scroll)

        ctk.CTkLabel(
            self.customer_scroll,
            text="👥 مشتری را انتخاب کن و مستقیم حواله ثبت کن",
            font=("Arial", 20, "bold"),
            text_color=COLORS["gold"],
        ).pack(anchor="w", padx=10, pady=(8, 12))

        if not self.customers:
            ctk.CTkLabel(self.customer_scroll, text="مشتری فعالی ثبت نشده است.", font=("Arial", 15), text_color=COLORS["muted"]).pack(pady=30)
            return

        for customer in self.customers:
            self._person_card(self.customer_scroll, customer, "customer")

    def _load_exchanger_cards(self):
        self._clear_container(self.exchanger_scroll)

        ctk.CTkLabel(
            self.exchanger_scroll,
            text="💼 صراف را انتخاب کن و مستقیم حواله ثبت کن",
            font=("Arial", 20, "bold"),
            text_color=COLORS["gold"],
        ).pack(anchor="w", padx=10, pady=(8, 12))

        if not self.exchangers:
            ctk.CTkLabel(self.exchanger_scroll, text="صراف فعالی ثبت نشده است.", font=("Arial", 15), text_color=COLORS["muted"]).pack(pady=30)
            return

        for exchanger in self.exchangers:
            self._person_card(self.exchanger_scroll, exchanger, "exchanger")

    # ========================================================
    # All transfers table
    # ========================================================

    def _cancel_pending_render(self):
        try:
            if self._render_after_id:
                self.after_cancel(self._render_after_id)
        except Exception:
            pass
        self._render_after_id = None

    def _clear_list_fast(self):
        self._cancel_pending_render()
        self._clear_container(self.list_frame)

    def _load_transfers(self, status_filter=None):
        self._clear_list_fast()

        try:
            all_rows = list(Transfer.get_all(limit=500) or [])
            if status_filter:
                self._transfers_cache = [r for r in all_rows if str(safe_get(r, "status", "")).lower() == status_filter]
            else:
                self._transfers_cache = all_rows
            self._render_index = 0

            self.info_label.configure(text=f"تعداد حواله‌ها: {len(self._transfers_cache)}")

            if not self._transfers_cache:
                ctk.CTkLabel(self.list_frame, text="هیچ حواله‌ای ثبت نشده است.", font=("Arial", 16), text_color=COLORS["muted"]).pack(pady=35)
                return

            self._table_header()
            self._render_transfer_batch()

        except Exception as exc:
            ctk.CTkLabel(self.list_frame, text=f"خطا در نمایش حواله‌ها: {exc}", font=("Arial", 14), text_color="#ff7675").pack(pady=20)

    def _render_transfer_batch(self):
        try:
            total = len(self._transfers_cache)
            if self._render_index >= total:
                self._render_after_id = None
                return

            start = self._render_index
            end = min(start + self._render_batch_size, total)

            for transfer in self._transfers_cache[start:end]:
                self._transfer_row(transfer)

            self._render_index = end

            if self._render_index < total:
                self.info_label.configure(text=f"تعداد حواله‌ها: {total}  |  نمایش: {self._render_index}/{total}")
                self._render_after_id = self.after(8, self._render_transfer_batch)
            else:
                self.info_label.configure(text=f"تعداد حواله‌ها: {total}")
                self._render_after_id = None
        except Exception as exc:
            self._render_after_id = None
            self.info_label.configure(text=f"خطا در نمایش مرحله‌ای حواله‌ها: {exc}")

    def _configure_row_grid(self, row):
        for index, (_, weight, _) in enumerate(self.columns):
            row.grid_columnconfigure(index, weight=int(weight * 100), uniform="transfer_table")

    def _create_grid_row(self, bg_color: str, height: int = 54):
        row = ctk.CTkFrame(self.list_frame, fg_color=bg_color, corner_radius=6, height=height)
        row.pack(fill="x", padx=6, pady=2)
        row.pack_propagate(False)
        row.grid_propagate(False)
        self._configure_row_grid(row)
        return row

    def _table_header(self):
        row = self._create_grid_row("#2c3e50", height=52)
        for index, (title, _, anchor) in enumerate(self.columns):
            ctk.CTkLabel(row, text=title, font=("Arial", 13, "bold"), text_color=COLORS["text"], anchor=anchor).grid(row=0, column=index, sticky="nsew", padx=2, pady=8)

    def _transfer_row(self, transfer: Any):
        status = safe_get(transfer, "status", "")
        transfer_type = safe_get(transfer, "transfer_type", "")

        status_fa = status_to_fa(status)
        type_fa = {"incoming": "ورودی", "outgoing": "خروجی"}.get(transfer_type, transfer_type)

        if status in ["passed", "completed"]:
            status_color = COLORS["green"]
        elif status == "pending":
            status_color = COLORS["orange"]
        else:
            status_color = COLORS["red"]

        row_color = COLORS["card"] if status != "cancelled" else "#1f2a44"
        row = self._create_grid_row(row_color, height=62)

        values = [
            short_text(safe_get(transfer, "transfer_number", ""), 14),
            type_fa,
            status_fa,
            short_text(safe_get(transfer, "customer_name", "") or "-", 13),
            short_text(safe_get(transfer, "exchanger_name", "") or "-", 13),
            safe_get(transfer, "code", ""),
            format_number(safe_get(transfer, "amount", 0)),
            format_number(safe_get(transfer, "commission", 0)),
        ]

        for index, value in enumerate(values):
            _, _, anchor = self.columns[index]
            color = status_color if index == 2 else COLORS["text"]
            font = ("Arial", 11, "bold") if index in [2, 6, 7] else ("Arial", 11)
            ctk.CTkLabel(row, text=value, font=font, text_color=color, anchor=anchor).grid(row=0, column=index, sticky="nsew", padx=2, pady=8)

        action_frame = ctk.CTkFrame(row, fg_color="transparent")
        action_frame.grid(row=0, column=8, sticky="nsew", padx=2, pady=5)

        transfer_id = safe_get(transfer, "id")

        if status == "pending":
            ctk.CTkButton(
                action_frame,
                text="اجرا",
                command=lambda tid=transfer_id, rw=row: self._open_execution_dialog(tid, rw),
                font=("Arial", 10, "bold"),
                height=24,
                fg_color=COLORS["green"],
                hover_color="#27ae60",
                corner_radius=7,
            ).pack(fill="x", expand=True, padx=5, pady=(2, 1))

            ctk.CTkButton(
                action_frame,
                text="کنسل",
                command=lambda tid=transfer_id, rw=row: self._cancel_transfer(tid, rw),
                font=("Arial", 10, "bold"),
                height=24,
                fg_color=COLORS["red"],
                hover_color="#c0392b",
                corner_radius=7,
            ).pack(fill="x", expand=True, padx=5, pady=(1, 2))

        elif status not in ["cancelled"]:
            ctk.CTkButton(
                action_frame,
                text="کنسل",
                command=lambda tid=transfer_id, rw=row: self._cancel_transfer(tid, rw),
                font=("Arial", 11, "bold"),
                height=32,
                fg_color=COLORS["red"],
                hover_color="#c0392b",
                corner_radius=8,
            ).pack(fill="x", expand=True, padx=5, pady=4)
        else:
            ctk.CTkLabel(action_frame, text="—", font=("Arial", 16, "bold"), text_color=COLORS["muted"]).pack(expand=True)

    def _refresh_reference_data_only(self):
        """فقط داده‌های مرجع را تازه می‌کند؛ بدون بازسازی کامل صفحه."""
        try:
            self.customers = Customer.get_all(active_only=True)
            self.exchangers = Exchanger.get_all(active_only=True)
            self.currencies = Currency.get_all(active_only=True)
        except Exception:
            pass

    def _remove_transfer_from_current_view(self, transfer_id: int, row_widget=None):
        """حذف سبک یک حواله از نمای فعلی، بدون ساخت دوباره تمام صفحه."""
        try:
            self._transfers_cache = [
                row for row in self._transfers_cache
                if safe_get(row, "id") != transfer_id
            ]
            if row_widget is not None and row_widget.winfo_exists():
                row_widget.destroy()
            self.info_label.configure(text=f"تعداد حواله‌ها: {len(self._transfers_cache)}")
        except Exception:
            pass

    # ========================================================
    # Dialog
    # ========================================================

    def _combo_grid(self, parent, label, values, row, column):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=row, column=column, sticky="ew", padx=8, pady=6)

        ctk.CTkLabel(box, text=label, font=("Arial", 13, "bold"), text_color=COLORS["text"], anchor="e").pack(fill="x", pady=(0, 4))

        # فهرست‌های بلند با Popup جستجویی مشترک باز می‌شوند؛
        # فهرست‌های کوتاه مثل ارز و وضعیت همان ComboBox عادی می‌مانند.
        if len(values) > 20:
            combo = SearchableDropdown(
                box,
                values=values,
                height=38,
                max_visible=8,
                placeholder_text="نام یا کد را جستجو کنید...",
            )
        else:
            combo = ctk.CTkComboBox(
                box,
                values=values,
                height=38,
                font=("Arial", 13),
                justify="right",
            )
        combo.pack(fill="x")
        if values:
            combo.set(values[0])
        return combo

    def _entry_grid(self, parent, label, row, column, center=False):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=row, column=column, sticky="ew", padx=8, pady=6)

        ctk.CTkLabel(box, text=label, font=("Arial", 13, "bold"), text_color=COLORS["text"], anchor="e").pack(fill="x", pady=(0, 4))

        entry = ctk.CTkEntry(box, height=38, font=("Arial", 13), justify="center" if center else "right")
        entry.pack(fill="x")
        return entry

    def _open_person_transfer_dialog(self, person: Any, person_type: str):
        person = dict(person)
        is_customer = person_type == "customer"

        dialog = ctk.CTkToplevel(self)
        dialog.title(f"ثبت حواله برای {person.get('full_name', '')}")
        dialog.geometry("760x650")
        dialog.minsize(720, 610)
        dialog.resizable(False, False)
        dialog.grab_set()
        dialog.focus_force()
        dialog.configure(fg_color=COLORS["bg"])

        header = ctk.CTkFrame(dialog, fg_color="transparent", height=86)
        header.pack(fill="x", padx=20, pady=(14, 6))
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text=f"➕ ثبت حواله برای {'مشتری' if is_customer else 'صراف'}",
            font=("Arial", 25, "bold"),
            text_color=COLORS["gold"],
        ).pack(side="left", padx=8)

        ctk.CTkLabel(
            header,
            text=f"{person.get('full_name','')}  |  {person.get('customer_code') if is_customer else person.get('exchanger_code')}",
            font=("Arial", 14, "bold"),
            text_color=COLORS["green"],
        ).pack(side="right", padx=8)

        form = ctk.CTkScrollableFrame(dialog, fg_color=COLORS["card"], corner_radius=16, label_text="")
        form.pack(fill="both", expand=True, padx=22, pady=(0, 10))

        currency_values = [f"{c['id']} | {c['code']} | {c['name']}" for c in self.currencies]
        type_values = ["ورودی", "خروجی"]
        status_values = ["در حال اجرا", "اجرا شده", "کنسل شده"]

        main_box = ctk.CTkFrame(form, fg_color=COLORS["panel2"], corner_radius=14)
        main_box.pack(fill="x", padx=14, pady=(14, 10))

        ctk.CTkLabel(main_box, text="اطلاعات حواله", font=("Arial", 17, "bold"), text_color=COLORS["gold"]).pack(anchor="e", padx=16, pady=(12, 6))

        grid = ctk.CTkFrame(main_box, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=(0, 12))
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)

        currency_combo = self._combo_grid(grid, "ارز", currency_values, row=0, column=0)
        type_combo = self._combo_grid(grid, "نوع حواله", type_values, row=0, column=1)
        type_combo.set("ورودی")

        status_combo = self._combo_grid(grid, "وضعیت حواله", status_values, row=1, column=0)
        status_combo.set("در حال اجرا")

        transfer_no_entry = self._entry_grid(grid, "شماره حواله اختیاری", row=1, column=1)

        money_box = ctk.CTkFrame(form, fg_color=COLORS["panel2"], corner_radius=14)
        money_box.pack(fill="x", padx=14, pady=10)

        ctk.CTkLabel(money_box, text="مبلغ و کمیشن", font=("Arial", 17, "bold"), text_color=COLORS["gold"]).pack(anchor="e", padx=16, pady=(12, 6))

        money_grid = ctk.CTkFrame(money_box, fg_color="transparent")
        money_grid.pack(fill="x", padx=12, pady=(0, 12))
        money_grid.grid_columnconfigure(0, weight=1)
        money_grid.grid_columnconfigure(1, weight=1)

        amount_entry = self._entry_grid(money_grid, "مبلغ حواله", row=0, column=0, center=True)
        commission_entry = self._entry_grid(money_grid, "کمیشن", row=0, column=1, center=True)
        commission_entry.insert(0, "0")

        people_box = ctk.CTkFrame(form, fg_color=COLORS["panel2"], corner_radius=14)
        people_box.pack(fill="x", padx=14, pady=10)

        ctk.CTkLabel(people_box, text="مشخصات حواله", font=("Arial", 17, "bold"), text_color=COLORS["gold"]).pack(anchor="e", padx=16, pady=(12, 6))

        people_grid = ctk.CTkFrame(people_box, fg_color="transparent")
        people_grid.pack(fill="x", padx=12, pady=(0, 12))
        people_grid.grid_columnconfigure(0, weight=1)
        people_grid.grid_columnconfigure(1, weight=1)

        sender_entry = self._entry_grid(people_grid, "فرستنده", row=0, column=0)
        receiver_entry = self._entry_grid(people_grid, "گیرنده", row=0, column=1)
        destination_entry = self._entry_grid(people_grid, "مقصد", row=1, column=0)

        note_box = ctk.CTkFrame(form, fg_color=COLORS["panel2"], corner_radius=14)
        note_box.pack(fill="x", padx=14, pady=(10, 14))

        ctk.CTkLabel(note_box, text="یادداشت", font=("Arial", 14, "bold"), text_color=COLORS["text"], anchor="e").pack(fill="x", padx=16, pady=(12, 5))

        notes_box = ctk.CTkTextbox(note_box, height=65, font=("Arial", 13), fg_color="#0b1224", text_color=COLORS["text"], corner_radius=10)
        notes_box.pack(fill="x", padx=16, pady=(0, 10))

        footer = ctk.CTkFrame(dialog, fg_color=COLORS["panel2"], height=82)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        def clear_fields_for_next():
            amount_entry.delete(0, "end")
            commission_entry.delete(0, "end")
            commission_entry.insert(0, "0")
            sender_entry.delete(0, "end")
            receiver_entry.delete(0, "end")
            destination_entry.delete(0, "end")
            transfer_no_entry.delete(0, "end")
            notes_box.delete("1.0", "end")
            amount_entry.focus_set()

        def submit(close_after: bool):
            success = self._submit_transfer_for_person(
                customer_id=person.get("id") if is_customer else None,
                exchanger_id=person.get("id") if not is_customer else None,
                currency_text=currency_combo.get(),
                type_text=type_combo.get(),
                status_text=status_combo.get(),
                amount_text=amount_entry.get(),
                commission_text=commission_entry.get(),
                sender=sender_entry.get(),
                receiver=receiver_entry.get(),
                destination=destination_entry.get(),
                transfer_number=transfer_no_entry.get(),
                notes=notes_box.get("1.0", "end").strip(),
            )
            if not success:
                return

            if close_after:
                dialog.destroy()
                messagebox.showinfo("موفقیت", "حواله با موفقیت ثبت شد.")
            else:
                clear_fields_for_next()
                try:
                    dialog.lift()
                    dialog.focus_force()
                except Exception:
                    pass
                self.info_label.configure(
                    text="✅ حواله ثبت شد؛ فرم برای ثبت بعدی آماده است."
                )

        ctk.CTkButton(footer, text="لغو", command=dialog.destroy, font=("Arial", 14, "bold"), height=44, fg_color="#7f8c8d", hover_color="#636e72", corner_radius=12).pack(side="left", fill="x", expand=True, padx=(22, 6), pady=18)

        ctk.CTkButton(footer, text="✅ ثبت بعدی", command=lambda: submit(False), font=("Arial", 14, "bold"), height=44, fg_color=COLORS["blue"], hover_color="#2980b9", corner_radius=12).pack(side="left", fill="x", expand=True, padx=6, pady=18)

        ctk.CTkButton(footer, text="✅ ثبت", command=lambda: submit(True), font=("Arial", 14, "bold"), height=44, fg_color=COLORS["green"], hover_color="#27ae60", corner_radius=12).pack(side="left", fill="x", expand=True, padx=(6, 22), pady=18)

        amount_entry.focus_set()

    def _submit_transfer_for_person(
        self,
        customer_id,
        exchanger_id,
        currency_text: str,
        type_text: str,
        status_text: str,
        amount_text: str,
        commission_text: str,
        sender: str,
        receiver: str,
        destination: str,
        transfer_number: str,
        notes: str,
    ) -> bool:
        try:
            currency_id = combo_id(currency_text)
            if currency_id is None:
                messagebox.showerror("خطا", "ارز را انتخاب کن.")
                return False

            amount = parse_number(amount_text)
            commission = parse_number(commission_text)

            if amount <= 0:
                messagebox.showerror("خطا", "مبلغ حواله باید بزرگتر از صفر باشد.")
                return False

            transfer_type = "incoming" if type_text == "ورودی" else "outgoing"
            status = status_from_fa(status_text)

            if hasattr(BalanceEngine, "create_transfer"):
                BalanceEngine.create_transfer(
                    customer_id=customer_id,
                    exchanger_id=exchanger_id,
                    currency_id=currency_id,
                    amount=amount,
                    commission=commission,
                    transfer_type=transfer_type,
                    status=status,
                    transfer_number=transfer_number,
                    sender=sender,
                    receiver=receiver,
                    destination=destination,
                    notes=notes,
                )
            else:
                if status == "passed":
                    BalanceEngine.create_passed_transfer(
                        customer_id=customer_id,
                        exchanger_id=exchanger_id,
                        currency_id=currency_id,
                        amount=amount,
                        commission=commission,
                        transfer_type=transfer_type,
                        transfer_number=transfer_number,
                        sender=sender,
                        receiver=receiver,
                        destination=destination,
                        notes=notes,
                    )
                else:
                    messagebox.showerror("فایل ناقص", "برای حواله در حال اجرا، فایل services/balance_engine.py نسخه جدید را جایگزین کن.")
                    return False

            self.after_idle(self._refresh_reference_data_only)
            return True

        except Exception as exc:
            messagebox.showerror("خطا", f"خطا در ثبت حواله:\n{exc}")
            return False

    # ========================================================
    # Actions
    # ========================================================

    def _db_execute(self, sql, params=()):
        """اجرای سازگار کوئری‌های نوشتنی در نسخه‌های مختلف Database پروژه."""
        db = get_db()
        if hasattr(db, "execute"):
            result = db.execute(sql, params)
            try:
                if hasattr(db, "commit"):
                    db.commit()
            except Exception:
                pass
            return result
        conn = getattr(db, "connection", None) or getattr(db, "conn", None)
        if conn is not None:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur
        raise RuntimeError("متد اجرای دیتابیس پیدا نشد.")

    def _ensure_execution_details_table(self):
        """جدول جدا برای اسناد و مشخصات اجرای حواله؛ بدون تغییر جدول اصلی حواله‌ها."""
        try:
            self._db_execute(
                """
                CREATE TABLE IF NOT EXISTS transfer_execution_details (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transfer_id INTEGER NOT NULL UNIQUE,
                    identity_document_path TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    address TEXT NOT NULL,
                    execution_notes TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        except Exception as exc:
            messagebox.showerror("خطای دیتابیس", f"جدول مشخصات اجرای حواله ساخته نشد:\n{exc}")

    def _open_execution_dialog(self, transfer_id: int, row_widget=None):
        """قبل از اجرای حواله، مشخصات هویتی و تماس را دریافت می‌کند."""
        dialog = ctk.CTkToplevel(self)
        dialog.title("تکمیل و اجرای حواله")
        dialog.geometry("680x640")
        dialog.minsize(640, 600)
        dialog.resizable(False, False)
        dialog.configure(fg_color=COLORS["bg"])
        dialog.grab_set()
        dialog.focus_force()

        selected_file = {"path": ""}

        ctk.CTkLabel(
            dialog, text="تکمیل مشخصات اجرای حواله",
            font=("Arial", 24, "bold"), text_color=COLORS["gold"]
        ).pack(pady=(18, 4))
        ctk.CTkLabel(
            dialog, text="عکس، شماره تماس، آدرس و توضیحات اختیاری است؛ بدون آن‌ها هم حواله اجرا می‌شود.",
            font=("Arial", 12), text_color=COLORS["muted"]
        ).pack(pady=(0, 12))

        form = ctk.CTkScrollableFrame(
            dialog, fg_color=COLORS["card"], corner_radius=16, label_text=""
        )
        form.pack(fill="both", expand=True, padx=22, pady=(0, 10))

        doc_box = ctk.CTkFrame(form, fg_color=COLORS["panel2"], corner_radius=12)
        doc_box.pack(fill="x", padx=14, pady=(14, 8))
        ctk.CTkLabel(
            doc_box, text="۱- عکس تذکره یا سند تأیید هویت (اختیاری)",
            font=("Arial", 14, "bold"), text_color=COLORS["text"], anchor="e"
        ).pack(fill="x", padx=14, pady=(12, 6))

        file_label = ctk.CTkLabel(
            doc_box, text="هیچ فایلی انتخاب نشده است",
            font=("Arial", 11), text_color=COLORS["muted"], anchor="e", wraplength=500
        )
        file_label.pack(fill="x", padx=14, pady=(0, 6))

        def choose_file():
            path = filedialog.askopenfilename(
                parent=dialog,
                title="انتخاب عکس تذکره یا سند هویت",
                filetypes=[
                    ("تصویر و PDF", "*.jpg *.jpeg *.png *.webp *.bmp *.pdf"),
                    ("تصاویر", "*.jpg *.jpeg *.png *.webp *.bmp"),
                    ("PDF", "*.pdf"),
                    ("همه فایل‌ها", "*.*"),
                ],
            )
            if path:
                selected_file["path"] = path
                file_label.configure(text=Path(path).name, text_color=COLORS["green"])

        ctk.CTkButton(
            doc_box, text="انتخاب سند", command=choose_file,
            height=38, fg_color=COLORS["blue"], hover_color="#2980b9",
            font=("Arial", 13, "bold"), corner_radius=10
        ).pack(fill="x", padx=14, pady=(0, 12))

        def labeled_entry(label_text):
            box = ctk.CTkFrame(form, fg_color=COLORS["panel2"], corner_radius=12)
            box.pack(fill="x", padx=14, pady=8)
            ctk.CTkLabel(
                box, text=label_text, font=("Arial", 14, "bold"),
                text_color=COLORS["text"], anchor="e"
            ).pack(fill="x", padx=14, pady=(12, 5))
            entry = ctk.CTkEntry(box, height=40, font=("Arial", 13), justify="right")
            entry.pack(fill="x", padx=14, pady=(0, 12))
            return entry

        phone_entry = labeled_entry("۲- شماره تماس (اختیاری)")
        address_entry = labeled_entry("۳- آدرس (اختیاری)")

        notes_frame = ctk.CTkFrame(form, fg_color=COLORS["panel2"], corner_radius=12)
        notes_frame.pack(fill="x", padx=14, pady=(8, 14))
        ctk.CTkLabel(
            notes_frame, text="۴- توضیحات (اختیاری)", font=("Arial", 14, "bold"),
            text_color=COLORS["text"], anchor="e"
        ).pack(fill="x", padx=14, pady=(12, 5))
        notes_box = ctk.CTkTextbox(
            notes_frame, height=105, font=("Arial", 13),
            fg_color="#0b1224", text_color=COLORS["text"], corner_radius=10
        )
        notes_box.pack(fill="x", padx=14, pady=(0, 12))

        footer = ctk.CTkFrame(dialog, fg_color=COLORS["panel2"], height=78)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        def submit_execution():
            document_path = selected_file["path"].strip()
            phone = phone_entry.get().strip()
            address = address_entry.get().strip()
            notes = notes_box.get("1.0", "end").strip()

            confirm = messagebox.askyesno(
                "تأیید نهایی",
                "آیا حواله اجرا شود؟\nاطلاعات تکمیلی در صورت وارد شدن ذخیره می‌شود.",
                parent=dialog,
            )
            if not confirm:
                return

            if self._complete_transfer_execution(
                transfer_id=transfer_id,
                source_document=document_path,
                phone=phone,
                address=address,
                notes=notes,
                row_widget=row_widget,
            ):
                dialog.destroy()

        ctk.CTkButton(
            footer, text="لغو", command=dialog.destroy, height=42,
            fg_color="#7f8c8d", hover_color="#636e72",
            font=("Arial", 14, "bold"), corner_radius=11
        ).pack(side="left", fill="x", expand=True, padx=(22, 7), pady=17)
        ctk.CTkButton(
            footer, text="اجرای حواله", command=submit_execution, height=42,
            fg_color=COLORS["green"], hover_color="#27ae60",
            font=("Arial", 14, "bold"), corner_radius=11
        ).pack(side="left", fill="x", expand=True, padx=(7, 22), pady=17)

        phone_entry.focus_set()

    def _copy_identity_document(self, transfer_id: int, source_path: str) -> str:
        source = Path(source_path)
        if not source.exists() or not source.is_file():
            raise FileNotFoundError("فایل سند انتخاب‌شده پیدا نشد.")

        project_root = Path(__file__).resolve().parent.parent
        target_dir = project_root / "data" / "transfer_execution_documents"
        target_dir.mkdir(parents=True, exist_ok=True)

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        suffix = source.suffix.lower() or ".dat"
        target = target_dir / f"transfer_{transfer_id}_{stamp}{suffix}"
        shutil.copy2(source, target)
        return str(target.relative_to(project_root))

    def _complete_transfer_execution(self, transfer_id: int, source_document: str, phone: str, address: str, notes: str, row_widget=None) -> bool:
        """اطلاعات را ذخیره و سپس حواله را دقیقاً یک بار اجرا می‌کند."""
        copied_path = ""
        try:
            self._ensure_execution_details_table()

            existing = get_db().fetch_one(
                "SELECT transfer_id FROM transfer_execution_details WHERE transfer_id=?",
                (transfer_id,),
            )
            if existing:
                messagebox.showerror("تکراری", "مشخصات اجرای این حواله قبلاً ثبت شده است.")
                return False

            if source_document and source_document.strip():
                copied_path = self._copy_identity_document(transfer_id, source_document)

            self._db_execute(
                """
                INSERT INTO transfer_execution_details
                    (transfer_id, identity_document_path, phone, address, execution_notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (transfer_id, copied_path, phone, address, notes, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )

            if hasattr(BalanceEngine, "pass_transfer"):
                BalanceEngine.pass_transfer(transfer_id)
            else:
                raise RuntimeError("متد pass_transfer در services/balance_engine.py موجود نیست.")

            if self.current_section == "pending":
                self._remove_transfer_from_current_view(transfer_id, row_widget)
            else:
                self.after_idle(self._show_all)

            messagebox.showinfo(
                "موفقیت",
                "حواله با موفقیت اجرا شد؛ صندوق نیز به‌روزرسانی گردید."
            )
            return True

        except Exception as exc:
            try:
                self._db_execute("DELETE FROM transfer_execution_details WHERE transfer_id=?", (transfer_id,))
            except Exception:
                pass
            if copied_path:
                try:
                    project_root = Path(__file__).resolve().parent.parent
                    target = project_root / copied_path
                    if target.exists():
                        target.unlink()
                except Exception:
                    pass
            messagebox.showerror("خطا", f"حواله اجرا نشد و اطلاعات ذخیره نگردید:\n{exc}")
            return False

    def _pass_transfer(self, transfer_id: int, row_widget=None):
        """پنجره اجرای حواله را باز می‌کند؛ تمام اطلاعات تکمیلی اختیاری‌اند."""
        self._open_execution_dialog(transfer_id, row_widget)

    def _cancel_transfer(self, transfer_id: int, row_widget=None):
        confirm = messagebox.askyesno("تأیید کنسل", "آیا از کنسل کردن این حواله مطمئن هستی؟")
        if not confirm:
            return

        try:
            if hasattr(BalanceEngine, "mark_cancelled_without_effect"):
                BalanceEngine.mark_cancelled_without_effect(transfer_id)
            else:
                BalanceEngine.cancel_transfer(transfer_id)
            if self.current_section == "pending":
                self._remove_transfer_from_current_view(transfer_id, row_widget)
            else:
                self.after_idle(self._show_all)

            messagebox.showinfo("موفقیت", "حواله کنسل شد.")
        except Exception as exc:
            messagebox.showerror("خطا", f"خطا در کنسل حواله:\n{exc}")
