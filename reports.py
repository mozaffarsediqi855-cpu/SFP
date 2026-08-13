# views/reports.py
# ============================================================
# گزارشات جامع صرافی - نسخه اصلاح‌شده با PDF/HTML برای همه گزارش‌ها
# ============================================================

from __future__ import annotations

import csv
import os
import sys
import webbrowser
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import customtkinter as ctk

if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.append(str(Path(__file__).resolve().parent.parent))

from db.database import get_db
from db.models import Treasury
from components.searchable_dropdown import SearchableDropdown
from services.account_statement_service import AccountStatementService, _tx_label


COLORS = {
    "bg": "#07111f", "surface": "#0b1426", "surface2": "#101a2f",
    "panel": "#0f1c33", "panel2": "#152238", "row": "#0d1830",
    "row_alt": "#111e35", "line": "#26365e", "gold": "#d4af37",
    "text": "#ffffff", "muted": "#9ca3af", "green": "#22c55e",
    "red": "#ef4444", "blue": "#38bdf8", "orange": "#f59e0b",
    "purple": "#a855f7",
}


def rowdict(row: Any) -> Dict[str, Any]:
    try:
        return dict(row)
    except Exception:
        return row or {}


def dec(value: Any) -> Decimal:
    try:
        if isinstance(value, Decimal):
            return value
        return Decimal(str(value or 0))
    except Exception:
        return Decimal("0")


def cents(value: Any) -> Decimal:
    try:
        return Decimal(str(int(value or 0))) / Decimal("100")
    except Exception:
        return Decimal("0")


def money(value: Any) -> str:
    try:
        return f"{float(value or 0):,.2f}"
    except Exception:
        return "0.00"


def short_date(value: Any) -> str:
    text = str(value or "")
    return text[:16] if len(text) > 16 else text


def current_report_datetime() -> Dict[str, str]:
    now = datetime.now()
    weekday_fa = {
        "Saturday": "شنبه", "Sunday": "یکشنبه", "Monday": "دوشنبه",
        "Tuesday": "سه‌شنبه", "Wednesday": "چهارشنبه",
        "Thursday": "پنجشنبه", "Friday": "جمعه",
    }.get(now.strftime("%A"), now.strftime("%A"))
    jalali_date = now.strftime("%Y/%m/%d")
    try:
        import jdatetime
        jnow = jdatetime.datetime.fromgregorian(datetime=now)
        jalali_date = jnow.strftime("%Y/%m/%d")
    except Exception:
        pass
    return {
        "jalali": jalali_date, "gregorian": now.strftime("%Y-%m-%d"),
        "weekday": weekday_fa, "time": now.strftime("%H:%M:%S"),
    }


def fa_transfer_type(value: Any) -> str:
    text = str(value or "").lower()
    return "ورودی" if text in ("incoming", "in", "received") else "خروجی"


def fa_status(value: Any) -> str:
    text = str(value or "").lower()
    mapping = {
        "passed": "پاس شده", "completed": "پاس شده", "done": "پاس شده",
        "pending": "در حال اجرا", "running": "در حال اجرا",
        "cancelled": "کنسل شده", "canceled": "کنسل شده", "cancel": "کنسل شده",
    }
    return mapping.get(text, text or "-")


class ReportsPage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS["bg"])
        self.parent = parent
        self.current_loader: Optional[Callable[[], None]] = None
        self.report_title = ""
        self.headers: List[str] = []
        self.rows: List[List[Any]] = []
        self._columns_cache: Dict[str, set] = {}
        self._entity_maps: Dict[str, Dict[str, int]] = {"customer": {}, "exchanger": {}}
        self.statement_service = AccountStatementService()
        self.statement_context: Optional[Dict[str, Any]] = None
        self._build_shell()
        self._show_main_menu()

    def _build_shell(self):
        header = ctk.CTkFrame(
            self, fg_color=COLORS["surface"], corner_radius=18,
            border_width=1, border_color=COLORS["line"], height=116
        )
        header.pack(fill="x", padx=18, pady=(16, 8))
        header.pack_propagate(False)

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left", padx=20, pady=13)
        ctk.CTkLabel(title_box, text="مرکز گزارشات", font=("Arial", 25, "bold"), text_color=COLORS["gold"]).pack(anchor="w")
        ctk.CTkLabel(title_box, text="گزارشات مشتریان، صرافان، حواله‌ها و صندوق", font=("Arial", 12, "bold"), text_color=COLORS["muted"]).pack(anchor="w", pady=(4, 0))

        date_info = current_report_datetime()
        date_box = ctk.CTkFrame(header, fg_color="transparent")
        date_box.pack(side="left", padx=18, pady=12)
        for title, value in (
            ("تاریخ شمسی", date_info["jalali"]), ("تاریخ میلادی", date_info["gregorian"]),
            ("روز", date_info["weekday"]), ("ساعت", date_info["time"]),
        ):
            item = ctk.CTkFrame(date_box, fg_color=COLORS["surface2"], corner_radius=10, border_width=1, border_color=COLORS["line"])
            item.pack(side="left", padx=4)
            ctk.CTkLabel(item, text=title, font=("Arial", 9, "bold"), text_color=COLORS["muted"]).pack(padx=10, pady=(6, 1))
            ctk.CTkLabel(item, text=value, font=("Arial", 11, "bold"), text_color=COLORS["text"]).pack(padx=10, pady=(0, 6))

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.pack(side="right", padx=18)
        ctk.CTkButton(actions, text="خروجی CSV", command=self._export_csv, width=112, height=38,
                      fg_color="transparent", hover_color=COLORS["surface2"], text_color=COLORS["gold"],
                      border_width=1, border_color=COLORS["gold"], font=("Arial", 12, "bold")).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="PDF", command=self._export_pdf, width=82, height=38,
                      fg_color="#b91c1c", hover_color="#991b1b", font=("Arial", 12, "bold")).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="HTML / چاپ", command=self._export_html, width=112, height=38,
                      fg_color="#1d4ed8", hover_color="#1e40af", font=("Arial", 12, "bold")).pack(side="left", padx=4)
        ctk.CTkButton(actions, text="تازه‌سازی", command=self._refresh, width=104, height=38,
                      fg_color="#334155", hover_color="#475569", font=("Arial", 12, "bold")).pack(side="left", padx=4)

        self.main = ctk.CTkFrame(self, fg_color="transparent")
        self.main.pack(fill="both", expand=True, padx=18, pady=(6, 18))

    def _clear_main(self):
        for widget in self.main.winfo_children():
            try:
                widget.destroy()
            except Exception:
                pass

    def _card(self, parent, **kwargs):
        return ctk.CTkFrame(parent, fg_color=kwargs.get("fg", COLORS["surface"]),
                            corner_radius=kwargs.get("radius", 16), border_width=1,
                            border_color=kwargs.get("border", COLORS["line"]))

    def _scroll_body(self):
        body = ctk.CTkScrollableFrame(self.main, fg_color="transparent", corner_radius=0,
                                      scrollbar_button_color=COLORS["gold"], scrollbar_button_hover_color="#f0c84b")
        body.pack(fill="both", expand=True)
        return body

    # ---------------------------- menus ----------------------------
    def _show_main_menu(self):
        self.current_loader = self._show_main_menu
        self.report_title = ""
        self.headers = []
        self.rows = []
        self.statement_context = None
        self._clear_main()
        body = self._scroll_body()
        hero = self._card(body, fg=COLORS["surface"])
        hero.pack(fill="x", padx=4, pady=(4, 14))
        ctk.CTkLabel(hero, text="چهار بخش اصلی گزارشات", font=("Arial", 21, "bold"), text_color=COLORS["text"]).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(hero, text="هر بخش دارای گزارش‌ها و فیلترهای مستقل است.", font=("Arial", 12), text_color=COLORS["muted"]).pack(anchor="w", padx=18, pady=(0, 16))
        grid = ctk.CTkFrame(body, fg_color="transparent")
        grid.pack(fill="both", expand=True)
        for i in range(2):
            grid.grid_columnconfigure(i, weight=1, uniform="main_reports")
            grid.grid_rowconfigure(i, weight=1)
        items = [
            ("01", "گزارشات مشتریان", "عملیات عمومی، وارده و خارجه صندوق مشتریان", COLORS["blue"], self._show_customer_menu),
            ("02", "گزارشات صرافان", "تمام حواله‌های صرافان با فیلتر نوع و وضعیت", COLORS["purple"], self._show_exchanger_menu),
            ("03", "گزارشات حواله‌های ثبت‌شده", "ورودی، خروجی، کنسل شده و در حال اجرا", COLORS["orange"], self._show_transfer_menu),
            ("04", "گزارشات صندوق", "وارده، خارجه، طلبکاری، بدهکاری و سرمایه", COLORS["green"], self._show_treasury_menu),
        ]
        for index, item in enumerate(items):
            self._menu_card(grid, *item, row=index // 2, column=index % 2)

    def _menu_card(self, parent, number, title, description, color, command, row, column):
        card = ctk.CTkFrame(parent, fg_color=COLORS["surface"], corner_radius=17, border_width=1, border_color=COLORS["line"], height=190)
        card.grid(row=row, column=column, sticky="nsew", padx=8, pady=8)
        card.grid_propagate(False)
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, weight=1)
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 6))
        top.grid_columnconfigure(1, weight=1)
        badge = ctk.CTkLabel(top, text=number, width=64, height=44, corner_radius=12, fg_color=COLORS["panel2"], text_color=color, font=("Consolas", 17, "bold"))
        badge.grid(row=0, column=0, sticky="w")
        title_label = ctk.CTkLabel(top, text=title, font=("Arial", 19, "bold"), text_color=COLORS["text"], anchor="e", justify="right")
        title_label.grid(row=0, column=1, sticky="e", padx=(12, 0))
        desc_label = ctk.CTkLabel(card, text=description, font=("Arial", 11), text_color=COLORS["muted"], justify="right", anchor="ne", wraplength=470)
        desc_label.grid(row=1, column=0, sticky="new", padx=18, pady=(4, 8))
        footer = ctk.CTkFrame(card, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=18, pady=(4, 14))
        footer.grid_columnconfigure(0, weight=1)
        enter_button = ctk.CTkButton(footer, text="ورود به بخش  ←", command=command, width=125, height=34, corner_radius=9,
                                     fg_color="transparent", hover_color=COLORS["surface2"], border_width=1, border_color=color,
                                     text_color=color, font=("Arial", 11, "bold"))
        enter_button.grid(row=0, column=0, sticky="w")
        def run_command(_event=None):
            command()
        for widget in (card, top, badge, title_label, desc_label, footer):
            widget.bind("<Button-1>", run_command)
            try:
                widget.configure(cursor="hand2")
            except Exception:
                pass
        enter_button.configure(cursor="hand2")

    def _submenu(self, title: str, subtitle: str, items: Sequence[Tuple[str, str, str, str, Callable[[], None]]]):
        self._clear_main()
        top = ctk.CTkFrame(self.main, fg_color="transparent")
        top.pack(fill="x", pady=(0, 10))
        ctk.CTkButton(top, text="بازگشت", command=self._show_main_menu, width=108, height=38,
                      fg_color="#7f1d1d", hover_color="#991b1b", font=("Arial", 12, "bold")).pack(side="left")
        box = ctk.CTkFrame(top, fg_color="transparent")
        box.pack(side="left", padx=16)
        ctk.CTkLabel(box, text=title, font=("Arial", 22, "bold"), text_color=COLORS["gold"]).pack(anchor="w")
        ctk.CTkLabel(box, text=subtitle, font=("Arial", 12), text_color=COLORS["muted"]).pack(anchor="w", pady=(3, 0))
        body = ctk.CTkScrollableFrame(self.main, fg_color="transparent", scrollbar_button_color=COLORS["gold"])
        body.pack(fill="both", expand=True)
        grid = ctk.CTkFrame(body, fg_color="transparent")
        grid.pack(fill="both", expand=True)
        for i in range(2):
            grid.grid_columnconfigure(i, weight=1, uniform="sub_reports")
        for index, item in enumerate(items):
            self._menu_card(grid, *item, row=index // 2, column=index % 2)

    def _show_customer_menu(self):
        self.current_loader = self._show_customer_menu
        self._submenu("گزارشات مشتریان", "سه گزارش مستقل برای فعالیت‌ها و گردش صندوق مشتریان", [
            ("1-1", "گزارش عمومی مشتریان", "ثبت تغییر اطلاعات، حواله، واریز، برداشت و فعالیت‌های مشتری", COLORS["blue"], self._customer_general),
            ("1-2", "وارده صندوق مشتریان", "تمام عملیات مشتریان که باعث افزایش موجودی صندوق شده است", COLORS["green"], lambda: self._customer_cashflow("in")),
            ("1-3", "خارجه صندوق مشتریان", "تمام عملیات مشتریان که باعث کاهش موجودی صندوق شده است", COLORS["red"], lambda: self._customer_cashflow("out")),
            ("1-4", "صورت حساب چندارزی مشتری", "بیلانس خلاصه، آمد/رفت و مانده لحظه‌ای با خروجی PDF و HTML", COLORS["gold"], lambda: self._account_statement("customer")),
        ])

    def _show_exchanger_menu(self):
        self.current_loader = self._show_exchanger_menu
        self._submenu("گزارشات صرافان", "تمام حواله‌های مرتبط با صرافان در یک گزارش قابل فیلتر", [
            ("2-1", "حواله‌های صرافان", "ورودی، خروجی، کنسل شده و در حال اجرا با فیلتر مستقل", COLORS["purple"], self._exchanger_transfers),
            ("2-2", "صورت حساب چندارزی صراف", "بیلانس خلاصه، آمد/رفت و مانده لحظه‌ای با خروجی PDF و HTML", COLORS["gold"], lambda: self._account_statement("exchanger")),
        ])

    def _show_transfer_menu(self):
        self.current_loader = self._show_transfer_menu
        self._submenu("گزارشات حواله‌های ثبت‌شده", "انتخاب نوع گزارش و سپس فیلتر بر اساس تاریخ دلخواه", [
            ("3-1", "حواله‌های ورودی", "تمام حواله‌های ورودی ثبت‌شده", COLORS["green"], lambda: self._transfer_report("incoming")),
            ("3-2", "حواله‌های خروجی", "تمام حواله‌های خروجی ثبت‌شده", COLORS["red"], lambda: self._transfer_report("outgoing")),
            ("3-3", "حواله‌های کنسل شده", "تمام حواله‌هایی که کنسل شده‌اند", COLORS["orange"], lambda: self._transfer_report("cancelled")),
            ("3-4", "حواله‌های در حال اجرا", "تمام حواله‌هایی که هنوز نهایی نشده‌اند", COLORS["blue"], lambda: self._transfer_report("pending")),
        ])

    def _show_treasury_menu(self):
        self.current_loader = self._show_treasury_menu
        self._submenu("گزارشات صندوق", "گردش کامل صندوق، حساب‌ها و سرمایه واقعی", [
            ("4-1", "وارده صندوق", "هر چیزی که وارد صندوق شده؛ همه، صرافان، مشتریان یا نقد", COLORS["green"], lambda: self._treasury_cashflow("in")),
            ("4-2", "خارجه صندوق", "هر چیزی که از صندوق خارج شده؛ همه، صرافان، مشتریان یا نقد", COLORS["red"], lambda: self._treasury_cashflow("out")),
            ("4-3", "گزارش طلبکاری‌ها", "طلبکاری مشتریان و صرافان با فیلتر نوع شخص", COLORS["blue"], lambda: self._balance_report(True)),
            ("4-4", "گزارش بدهکاری‌ها", "بدهکاری مشتریان و صرافان با فیلتر نوع شخص", COLORS["orange"], lambda: self._balance_report(False)),
            ("4-5", "گزارش سرمایه", "سرمایه واقعی به تفکیک ارز و گزارش سود و زیان", COLORS["purple"], self._capital_report),
        ])

    # ---------------------------- report shell ----------------------------
    def _report_shell(self, title: str, subtitle: str, back_command: Callable[[], None]):
        self._clear_main()
        top = ctk.CTkFrame(self.main, fg_color="transparent")
        top.pack(fill="x", pady=(0, 10))
        ctk.CTkButton(top, text="بازگشت", command=back_command, width=108, height=38,
                      fg_color="#7f1d1d", hover_color="#991b1b", font=("Arial", 12, "bold")).pack(side="left")
        title_box = ctk.CTkFrame(top, fg_color="transparent")
        title_box.pack(side="left", padx=16)
        ctk.CTkLabel(title_box, text=title, font=("Arial", 22, "bold"), text_color=COLORS["gold"]).pack(anchor="w")
        ctk.CTkLabel(title_box, text=subtitle, font=("Arial", 12), text_color=COLORS["muted"]).pack(anchor="w", pady=(3, 0))
        body = ctk.CTkScrollableFrame(self.main, fg_color=COLORS["surface"], corner_radius=18,
                                      border_width=1, border_color=COLORS["line"],
                                      scrollbar_button_color=COLORS["gold"], scrollbar_button_hover_color="#f0c84b")
        body.pack(fill="both", expand=True)
        return body

    def _filter_bar(self, parent, fields: Sequence[Tuple[str, str, Sequence[str]]], apply_command: Callable[[], None]):
        frame = self._card(parent, fg=COLORS["panel"])
        frame.pack(fill="x", padx=14, pady=14)
        controls: Dict[str, Any] = {}
        for label, key, values in fields:
            group = ctk.CTkFrame(frame, fg_color="transparent")
            group.pack(side="right", padx=7, pady=10)
            ctk.CTkLabel(group, text=label, font=("Arial", 10, "bold"), text_color=COLORS["muted"]).pack(anchor="e", pady=(0, 4))
            if values:
                value_list = list(values)
                if key in ("customer", "exchanger") or len(value_list) > 20:
                    widget = SearchableDropdown(group, values=value_list, width=220, height=34, max_visible=8)
                    if value_list:
                        widget.set(value_list[0])
                else:
                    widget = ctk.CTkComboBox(group, values=value_list, width=180, height=34, justify="right", font=("Arial", 11))
                    widget.set(value_list[0])
            else:
                widget = ctk.CTkEntry(group, width=160, height=34, justify="center", font=("Arial", 11), placeholder_text="YYYY-MM-DD")
            widget.pack()
            controls[key] = widget
        ctk.CTkButton(frame, text="اعمال فیلتر", command=apply_command, width=110, height=36,
                      fg_color=COLORS["gold"], hover_color="#b8942f", text_color="#07111f", font=("Arial", 11, "bold")).pack(side="left", padx=12, pady=18)
        return controls

    def _render_table(self, parent, title: str, headers: List[str], rows: List[List[Any]]):
        self.headers = headers
        self.rows = rows
        ctk.CTkLabel(parent, text=title, font=("Arial", 16, "bold"), text_color=COLORS["text"]).pack(anchor="w", padx=16, pady=(8, 8))
        summary = ctk.CTkFrame(parent, fg_color="transparent")
        summary.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(summary, text=f"تعداد ردیف‌ها: {len(rows)}", font=("Arial", 11, "bold"), text_color=COLORS["gold"]).pack(side="left")
        box = self._card(parent, fg=COLORS["surface2"])
        box.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        canvas = ctk.CTkScrollableFrame(box, fg_color=COLORS["surface2"], height=480, scrollbar_button_color=COLORS["gold"])
        canvas.pack(fill="both", expand=True, padx=8, pady=8)
        header = ctk.CTkFrame(canvas, fg_color="#1e293b", corner_radius=8)
        header.pack(fill="x", padx=4, pady=(4, 5))
        for text in headers:
            ctk.CTkLabel(header, text=text, width=135, font=("Arial", 11, "bold"), text_color=COLORS["gold"]).pack(side="right", fill="x", expand=True, padx=2, pady=8)
        if not rows:
            ctk.CTkLabel(canvas, text="اطلاعاتی برای نمایش وجود ندارد.", font=("Arial", 14), text_color=COLORS["muted"]).pack(pady=35)
            return
        for index, values in enumerate(rows[:2500]):
            row = ctk.CTkFrame(canvas, fg_color=COLORS["row"] if index % 2 == 0 else COLORS["row_alt"], corner_radius=7)
            row.pack(fill="x", padx=4, pady=2)
            for value in values:
                ctk.CTkLabel(row, text=str(value), width=135, font=("Arial", 10), text_color=COLORS["text"], wraplength=200).pack(side="right", fill="x", expand=True, padx=2, pady=7)

    # ---------------------------- DB helpers ----------------------------
    def _table_exists(self, table: str) -> bool:
        try:
            row = get_db().fetch_one("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
            return bool(row)
        except Exception:
            return False

    def _columns(self, table: str) -> set:
        if table in self._columns_cache:
            return self._columns_cache[table]
        try:
            rows = get_db().fetch_all(f"PRAGMA table_info({table})")
            cols = {rowdict(r).get("name") for r in rows}
        except Exception:
            cols = set()
        self._columns_cache[table] = cols
        return cols

    def _safe_query(self, sql: str, params: Sequence[Any] = ()) -> List[Dict[str, Any]]:
        try:
            return [rowdict(r) for r in get_db().fetch_all(sql, tuple(params))]
        except Exception as exc:
            # Swallowing the error keeps a broken report from crashing the
            # whole app - but silently returning [] made a bug like the
            # missing sender/receiver columns look exactly like "no data
            # for this filter", which cost real debugging time. Printing it
            # (console/terminal only, never shown in the GUI) means the next
            # such mismatch is visible immediately instead of hidden.
            print(f"[reports] query failed: {exc}\n{sql.strip()}")
            return []

    def _transfers_sender_receiver_select(self, alias: str = "t") -> str:
        # `sender`/`receiver` are selected in a few transfer reports, but if
        # either column doesn't actually exist on the real `transfers` table,
        # the whole query throws and _safe_query() swallows that error and
        # returns an empty list - which shows up to the user as "اطلاعاتی
        # برای نمایش وجود ندارد" even though matching transfers exist. Build
        # the SELECT fragment only from columns that are actually present,
        # so a missing column degrades to "-" for that one field instead of
        # blanking the whole report.
        cols = self._columns("transfers")
        sender_expr = f"{alias}.sender" if "sender" in cols else "NULL"
        receiver_expr = f"{alias}.receiver" if "receiver" in cols else "NULL"
        return f"{sender_expr} AS sender, {receiver_expr} AS receiver"

    def _entity_choices(self, kind: str) -> List[str]:
        table = "customers" if kind == "customer" else "exchangers"
        code_col = "customer_code" if kind == "customer" else "exchanger_code"
        rows = self._safe_query(f"SELECT id, full_name, {code_col} AS code FROM {table} ORDER BY full_name")
        mapping = {"همه": 0}
        values = ["همه"]
        for item in rows:
            display = f"{item.get('full_name') or '-'} | {item.get('code') or item.get('id')}"
            mapping[display] = int(item.get("id") or 0)
            values.append(display)
        self._entity_maps[kind] = mapping
        return values

    def _date_clause(self, column: str, start: str, end: str, params: List[Any]) -> str:
        clauses = []
        if start.strip():
            clauses.append(f"DATE({column}) >= DATE(?)")
            params.append(start.strip())
        if end.strip():
            clauses.append(f"DATE({column}) <= DATE(?)")
            params.append(end.strip())
        return (" AND " + " AND ".join(clauses)) if clauses else ""

    def _status_condition(self, mode: str) -> Tuple[str, List[str]]:
        if mode == "cancelled":
            return "LOWER(t.status) IN ('cancelled','canceled','cancel')", []
        if mode == "pending":
            return "LOWER(t.status) IN ('pending','running')", []
        return "1=1", []

    # ---------------------------- customer reports ----------------------------
    def _customer_general(self):
        self.current_loader = self._customer_general
        self.report_title = "گزارش عمومی مشتریان"
        body = self._report_shell("گزارش عمومی مشتریان", "تمام فعالیت‌های قابل شناسایی مشتریان", self._show_customer_menu)
        choices = self._entity_choices("customer")
        controls: Dict[str, Any] = {}
        def apply():
            customer_id = self._entity_maps["customer"].get(controls["customer"].get(), 0)
            start, end = controls["start"].get(), controls["end"].get()
            rows = self._customer_general_rows(customer_id, start, end)
            for w in list(body.winfo_children())[1:]:
                w.destroy()
            self._render_table(body, "فعالیت‌های مشتریان", ["تاریخ", "مشتری", "نوع عملیات", "جزئیات", "ارز", "مبلغ", "وضعیت"], rows)
        controls = self._filter_bar(body, [("مشتری", "customer", choices), ("از تاریخ", "start", []), ("تا تاریخ", "end", [])], apply)
        apply()

    def _customer_general_rows(self, customer_id: int, start: str, end: str) -> List[List[Any]]:
        output: List[List[Any]] = []
        params: List[Any] = []
        where = "WHERE 1=1"
        if customer_id:
            where += " AND tx.customer_id=?"
            params.append(customer_id)
        where += self._date_clause("tx.created_at", start, end, params)
        # customer_transactions is the same table AccountStatementService.build()
        # reads from for the (working) multi-currency statement - it already
        # covers transfers, deposits (واریز), withdrawals (برداشت) and manual
        # corrections for a customer, so this report reads from it directly
        # instead of re-deriving an incomplete picture from `transfers` alone.
        tx_rows = self._safe_query(f"""
            SELECT tx.created_at, cu.full_name, tx.transaction_type, tx.description, tx.reference_no,
                   c.code AS currency, tx.amount, tr.status AS transfer_status
            FROM customer_transactions tx
            JOIN customers cu ON cu.id=tx.customer_id
            JOIN currencies c ON c.id=tx.currency_id
            LEFT JOIN transfers tr ON tr.transfer_number=tx.reference_no
            {where}
            ORDER BY tx.created_at DESC, tx.id DESC
        """, params)
        for r in tx_rows:
            amount = cents(r.get("amount"))
            operation = _tx_label(r.get("transaction_type"))
            reference = r.get("reference_no") or "-"
            description = str(r.get("description") or "").strip() or operation
            details = f"{description} | مرجع: {reference}"
            status = fa_status(r.get("transfer_status")) if r.get("transfer_status") else "ثبت شده"
            output.append([short_date(r.get("created_at")), r.get("full_name") or "-", operation, details,
                           r.get("currency") or "-", money(amount), status])
        for table in ("audit_logs", "activity_logs", "logs"):
            if not self._table_exists(table):
                continue
            cols = self._columns(table)
            if not {"created_at"}.issubset(cols):
                continue
            actor_col = "entity_id" if "entity_id" in cols else ("customer_id" if "customer_id" in cols else None)
            type_col = "entity_type" if "entity_type" in cols else None
            action_col = "action" if "action" in cols else ("operation" if "operation" in cols else None)
            detail_col = "details" if "details" in cols else ("description" if "description" in cols else None)
            if not actor_col or not action_col:
                continue
            p: List[Any] = []
            conditions = ["1=1"]
            if type_col:
                conditions.append(f"LOWER({type_col}) IN ('customer','customers','مشتری')")
            if customer_id:
                conditions.append(f"{actor_col}=?")
                p.append(customer_id)
            date_part = self._date_clause("created_at", start, end, p).replace(" AND ", " AND ", 1)
            sql = f"SELECT created_at,{actor_col} AS customer_id,{action_col} AS action,{detail_col or "''"} AS details FROM {table} WHERE {' AND '.join(conditions)}{date_part} ORDER BY created_at DESC"
            logs = self._safe_query(sql, p)
            names = {r.get("id"): r.get("full_name") for r in self._safe_query("SELECT id,full_name FROM customers")}
            for r in logs:
                output.append([short_date(r.get("created_at")), names.get(r.get("customer_id"), "-"), r.get("action") or "ویرایش", r.get("details") or "-", "-", "0.00", "ثبت شده"])
            break
        output.sort(key=lambda x: str(x[0]), reverse=True)
        return output

    def _customer_cashflow(self, direction: str):
        self.current_loader = lambda: self._customer_cashflow(direction)
        title = "وارده صندوق مشتریان" if direction == "in" else "خارجه صندوق مشتریان"
        self.report_title = title
        body = self._report_shell(title, "فیلتر بر اساس مشتری و بازه تاریخی", self._show_customer_menu)
        choices = self._entity_choices("customer")
        controls: Dict[str, Any] = {}
        def apply():
            cid = self._entity_maps["customer"].get(controls["customer"].get(), 0)
            rows = self._party_cashflow_rows("customer", direction, cid, controls["start"].get(), controls["end"].get())
            for w in list(body.winfo_children())[1:]:
                w.destroy()
            self._render_table(body, title, ["تاریخ", "مشتری", "منبع", "ارز", "مبلغ", "شرح", "وضعیت"], rows)
        controls = self._filter_bar(body, [("مشتری", "customer", choices), ("از تاریخ", "start", []), ("تا تاریخ", "end", [])], apply)
        apply()

    def _account_statement(self, party_type: str):
        is_customer = party_type == "customer"
        title = "صورت حساب چندارزی مشتری" if is_customer else "صورت حساب چندارزی صراف"
        back = self._show_customer_menu if is_customer else self._show_exchanger_menu
        self.current_loader = lambda: self._account_statement(party_type)
        self.report_title = title
        self.statement_context = None
        body = self._report_shell(title, "مانده از قبل، آمد/طلبکاری، رفت/بدهکاری و مانده لحظه‌ای", back)
        choices = self._entity_choices(party_type)
        controls: Dict[str, Any] = {}
        def apply():
            selected = controls[party_type].get()
            party_id = self._entity_maps[party_type].get(selected, 0)
            if not party_id:
                messagebox.showwarning("انتخاب طرف حساب", "برای صورت حساب، یک طرف حساب مشخص را انتخاب کنید؛ گزینه همه مجاز نیست.")
                return
            try:
                statement = self.statement_service.build(
                    party_type=party_type, party_id=party_id,
                    start=controls["start"].get(), end=controls["end"].get(),
                )
                self.statement_context = statement
                rows: List[List[Any]] = []
                for section in statement["currencies"]:
                    for row in section["rows"]:
                        rows.append([
                            row["row_no"], row["date_display"], row["reference_display"],
                            row["description_display"], section["currency_code"],
                            money(cents(row["credit"])) if row["credit"] else "",
                            money(cents(row["debit"])) if row["debit"] else "",
                            money(cents(row["running_balance"])),
                        ])
                for widget in list(body.winfo_children())[1:]:
                    widget.destroy()
                self._render_statement_summary(body, statement)
                self._render_table(body, title, ["ردیف", "تاریخ و ساعت", "شماره سند", "شرح دقیق", "ارز", "آمد (+)", "رفت (-)", "مانده لحظه‌ای"], rows)
            except Exception as exc:
                messagebox.showerror("خطا", f"خطا در ساخت صورت حساب:\n{exc}")
        controls = self._filter_bar(body, [("مشتری" if is_customer else "صراف", party_type, choices), ("از تاریخ", "start", []), ("تا تاریخ", "end", [])], apply)

    def _render_statement_summary(self, parent, statement: Dict[str, Any]):
        party = statement["party"]
        panel = self._card(parent, fg=COLORS["panel"])
        panel.pack(fill="x", padx=14, pady=(2, 10))
        ctk.CTkLabel(panel, text=f"طرف حساب: {party.get('full_name') or '-'}   |   کد: {party.get('code') or '-'}", font=("Arial", 14, "bold"), text_color=COLORS["gold"]).pack(anchor="e", padx=14, pady=(12, 8))
        wrap = ctk.CTkFrame(panel, fg_color="transparent")
        wrap.pack(fill="x", padx=10, pady=(0, 12))
        for section in statement["currencies"]:
            closing = int(section["closing"] or 0)
            card = ctk.CTkFrame(wrap, fg_color=COLORS["surface2"], corner_radius=10, border_width=1, border_color=COLORS["line"])
            card.pack(side="right", fill="x", expand=True, padx=4)
            ctk.CTkLabel(card, text=section["currency_code"], font=("Arial", 13, "bold"), text_color=COLORS["gold"]).pack(pady=(8, 2))
            ctk.CTkLabel(card, text=f"آمد: {money(cents(section['credit_total']))}", font=("Arial", 10, "bold"), text_color=COLORS["green"]).pack()
            ctk.CTkLabel(card, text=f"رفت: {money(cents(section['debit_total']))}", font=("Arial", 10, "bold"), text_color=COLORS["red"]).pack()
            ctk.CTkLabel(card, text=f"صافی: {money(cents(closing))}", font=("Arial", 11, "bold"), text_color=COLORS["green"] if closing >= 0 else COLORS["red"]).pack(pady=(2, 8))

    # ---------------------------- exchanger reports ----------------------------
    def _exchanger_transfers(self):
        self.current_loader = self._exchanger_transfers
        self.report_title = "حواله‌های صرافان"
        body = self._report_shell("حواله‌های صرافان", "تمام حواله‌های صرافان با فیلتر نوع و وضعیت", self._show_exchanger_menu)
        exchangers = self._entity_choices("exchanger")
        filters = ["همه حواله‌ها", "حواله ورودی", "حواله خروجی", "حواله کنسل شده", "حواله در حال اجرا"]
        controls: Dict[str, Any] = {}
        def apply():
            exchanger_id = self._entity_maps["exchanger"].get(controls["exchanger"].get(), 0)
            rows = self._exchanger_transfer_rows(exchanger_id, controls["filter"].get(), controls["start"].get(), controls["end"].get())
            for w in list(body.winfo_children())[1:]:
                w.destroy()
            self._render_table(body, "لیست حواله‌های صرافان", ["تاریخ", "صراف", "شماره", "نوع", "وضعیت", "ارز", "مبلغ", "کمیشن", "فرستنده", "گیرنده"], rows)
        controls = self._filter_bar(body, [("صراف", "exchanger", exchangers), ("فیلتر حواله", "filter", filters), ("از تاریخ", "start", []), ("تا تاریخ", "end", [])], apply)
        apply()

    def _exchanger_transfer_rows(self, exchanger_id: int, filter_text: str, start: str, end: str) -> List[List[Any]]:
        params: List[Any] = []
        where = "WHERE t.exchanger_id IS NOT NULL"
        if exchanger_id:
            where += " AND t.exchanger_id=?"
            params.append(exchanger_id)
        if filter_text == "حواله ورودی":
            where += " AND LOWER(t.transfer_type)='incoming'"
        elif filter_text == "حواله خروجی":
            where += " AND LOWER(t.transfer_type)='outgoing'"
        elif filter_text == "حواله کنسل شده":
            where += " AND LOWER(t.status) IN ('cancelled','canceled','cancel')"
        elif filter_text == "حواله در حال اجرا":
            where += " AND LOWER(t.status) IN ('pending','running')"
        where += self._date_clause("t.created_at", start, end, params)
        rows = self._safe_query(f"""
            SELECT t.created_at, ex.full_name AS exchanger, t.transfer_number, t.transfer_type, t.status,
                   c.code AS currency, t.amount, t.commission, {self._transfers_sender_receiver_select()}
            FROM transfers t
            JOIN exchangers ex ON ex.id=t.exchanger_id
            JOIN currencies c ON c.id=t.currency_id
            {where}
            ORDER BY t.created_at DESC, t.id DESC
        """, params)
        return [[short_date(r.get("created_at")), r.get("exchanger") or "-", r.get("transfer_number") or "-",
                 fa_transfer_type(r.get("transfer_type")), fa_status(r.get("status")), r.get("currency") or "-",
                 money(cents(r.get("amount"))), money(cents(r.get("commission"))), r.get("sender") or "-", r.get("receiver") or "-"] for r in rows]

    # ---------------------------- transfer reports ----------------------------
    def _transfer_report(self, mode: str):
        title_map = {"incoming": "حواله‌های ورودی", "outgoing": "حواله‌های خروجی", "cancelled": "حواله‌های کنسل شده", "pending": "حواله‌های در حال اجرا"}
        title = title_map[mode]
        self.current_loader = lambda: self._transfer_report(mode)
        self.report_title = title
        body = self._report_shell(title, "فیلتر گزارش بر اساس تاریخ یا بازه تاریخی", self._show_transfer_menu)
        controls: Dict[str, Any] = {}
        def apply():
            rows = self._transfer_rows(mode, controls["start"].get(), controls["end"].get())
            for w in list(body.winfo_children())[1:]:
                w.destroy()
            self._render_table(body, title, ["تاریخ", "شماره", "نوع", "وضعیت", "طرف حساب", "ارز", "مبلغ", "کمیشن", "فرستنده", "گیرنده"], rows)
        controls = self._filter_bar(body, [("از تاریخ", "start", []), ("تا تاریخ", "end", [])], apply)
        apply()

    def _transfer_rows(self, mode: str, start: str, end: str) -> List[List[Any]]:
        params: List[Any] = []
        where = "WHERE 1=1"
        if mode in ("incoming", "outgoing"):
            where += " AND LOWER(t.transfer_type)=?"
            params.append(mode)
        elif mode == "cancelled":
            where += " AND LOWER(t.status) IN ('cancelled','canceled','cancel')"
        elif mode == "pending":
            where += " AND LOWER(t.status) IN ('pending','running')"
        where += self._date_clause("t.created_at", start, end, params)
        rows = self._safe_query(f"""
            SELECT t.created_at,t.transfer_number,t.transfer_type,t.status,c.code AS currency,t.amount,t.commission,
                   cu.full_name AS customer,ex.full_name AS exchanger,{self._transfers_sender_receiver_select()}
            FROM transfers t
            JOIN currencies c ON c.id=t.currency_id
            LEFT JOIN customers cu ON cu.id=t.customer_id
            LEFT JOIN exchangers ex ON ex.id=t.exchanger_id
            {where}
            ORDER BY t.created_at DESC,t.id DESC
        """, params)
        return [[short_date(r.get("created_at")), r.get("transfer_number") or "-", fa_transfer_type(r.get("transfer_type")),
                 fa_status(r.get("status")), r.get("customer") or r.get("exchanger") or "-", r.get("currency") or "-",
                 money(cents(r.get("amount"))), money(cents(r.get("commission"))), r.get("sender") or "-", r.get("receiver") or "-"] for r in rows]

    # ---------------------------- treasury reports ----------------------------
    def _party_cashflow_rows(self, party: str, direction: str, entity_id: int, start: str, end: str) -> List[List[Any]]:
        id_col = "customer_id" if party == "customer" else "exchanger_id"
        name_table = "customers" if party == "customer" else "exchangers"
        params: List[Any] = []
        where = f"WHERE t.{id_col} IS NOT NULL"
        if entity_id:
            where += f" AND t.{id_col}=?"
            params.append(entity_id)
        transfer_type = "incoming" if direction == "in" else "outgoing"
        where += " AND LOWER(t.transfer_type)=? AND LOWER(t.status) NOT IN ('cancelled','canceled','cancel')"
        params.append(transfer_type)
        where += self._date_clause("t.created_at", start, end, params)
        rows = self._safe_query(f"""
            SELECT t.created_at,p.full_name AS party,c.code AS currency,t.amount,t.commission,t.transfer_number,t.status
            FROM transfers t
            JOIN {name_table} p ON p.id=t.{id_col}
            JOIN currencies c ON c.id=t.currency_id
            {where}
            ORDER BY t.created_at DESC,t.id DESC
        """, params)
        return [[short_date(r.get("created_at")), r.get("party") or "-", f"حواله {fa_transfer_type(transfer_type)}",
                 r.get("currency") or "-", money(cents(r.get("amount")) + cents(r.get("commission"))),
                 f"شماره حواله: {r.get('transfer_number') or '-'}", fa_status(r.get("status"))] for r in rows]

    def _treasury_cashflow(self, direction: str):
        title = "وارده صندوق" if direction == "in" else "خارجه صندوق"
        self.current_loader = lambda: self._treasury_cashflow(direction)
        self.report_title = title
        body = self._report_shell(title, "فیلتر: همه، صرافان، مشتریان یا نقد مستقیم", self._show_treasury_menu)
        categories = ["همه", "صرافان", "مشتریان", "نقد"]
        controls: Dict[str, Any] = {}
        def apply():
            rows = self._treasury_cashflow_rows(direction, controls["category"].get(), controls["start"].get(), controls["end"].get())
            for w in list(body.winfo_children())[1:]:
                w.destroy()
            self._render_table(body, title, ["تاریخ", "دسته", "طرف حساب", "ارز", "مبلغ", "شرح", "رفرنس"], rows)
        controls = self._filter_bar(body, [("فیلتر", "category", categories), ("از تاریخ", "start", []), ("تا تاریخ", "end", [])], apply)
        apply()

    def _treasury_cashflow_rows(self, direction: str, category: str, start: str, end: str) -> List[List[Any]]:
        output: List[List[Any]] = []
        transfer_type = "incoming" if direction == "in" else "outgoing"
        params: List[Any] = [transfer_type]
        where = "WHERE LOWER(t.transfer_type)=? AND LOWER(t.status) NOT IN ('cancelled','canceled','cancel')"
        where += self._date_clause("t.created_at", start, end, params)
        rows = self._safe_query(f"""
            SELECT t.created_at,c.code AS currency,t.amount,t.commission,t.transfer_number,
                   cu.full_name AS customer,ex.full_name AS exchanger
            FROM transfers t
            JOIN currencies c ON c.id=t.currency_id
            LEFT JOIN customers cu ON cu.id=t.customer_id
            LEFT JOIN exchangers ex ON ex.id=t.exchanger_id
            {where}
            ORDER BY t.created_at DESC,t.id DESC
        """, params)
        for r in rows:
            kind = "مشتریان" if r.get("customer") else "صرافان"
            if category not in ("همه", kind):
                continue
            output.append([short_date(r.get("created_at")), kind, r.get("customer") or r.get("exchanger") or "-",
                           r.get("currency") or "-", money(cents(r.get("amount")) + cents(r.get("commission"))),
                           f"حواله {fa_transfer_type(transfer_type)}", r.get("transfer_number") or "-"])
        if category in ("همه", "نقد"):
            try:
                transactions = Treasury.get_transactions(limit=5000)
            except Exception:
                transactions = []
            wanted = {"deposit"} if direction == "in" else {"withdraw"}
            for item in transactions:
                d = rowdict(item)
                if str(d.get("operation") or "").lower() not in wanted:
                    continue
                created = str(d.get("created_at") or "")
                day = created[:10]
                if start.strip() and day < start.strip():
                    continue
                if end.strip() and day > end.strip():
                    continue
                output.append([short_date(created), "نقد", "نقد مستقیم", d.get("code") or d.get("currency") or "-",
                               money(d.get("amount")), d.get("description") or "-", d.get("reference") or "-"])
        output.sort(key=lambda x: str(x[0]), reverse=True)
        return output

    def _balance_report(self, receivable: bool):
        title = "گزارش طلبکاری‌ها" if receivable else "گزارش بدهکاری‌ها"
        self.current_loader = lambda: self._balance_report(receivable)
        self.report_title = title
        body = self._report_shell(title, "فیلتر بر اساس مشتریان یا صرافان", self._show_treasury_menu)
        controls: Dict[str, Any] = {}
        def apply():
            rows = self._balance_rows(receivable, controls["party"].get())
            for w in list(body.winfo_children())[1:]:
                w.destroy()
            self._render_table(body, title, ["نوع", "نام", "کد", "ارز", "مبلغ"], rows)
        controls = self._filter_bar(body, [("فیلتر", "party", ["همه", "مشتریان", "صرافان"])], apply)
        apply()

    def _balance_rows(self, receivable: bool, party_filter: str) -> List[List[Any]]:
        op = "<" if receivable else ">"
        sign = "-1" if receivable else "1"
        output = []
        if party_filter in ("همه", "مشتریان"):
            rows = self._safe_query(f"""
                SELECT 'مشتری' AS type,CASE WHEN cu.is_active=0 THEN cu.full_name || ' (حذف‌شده)' ELSE cu.full_name END AS name,cu.customer_code AS code_no,c.code AS currency,cb.balance*{sign} AS amount
                FROM customer_balances cb JOIN customers cu ON cu.id=cb.customer_id JOIN currencies c ON c.id=cb.currency_id
                WHERE cu.is_active=1 AND cb.balance {op} 0 ORDER BY c.code,cu.full_name
            """)
            output += [[r.get("type"), r.get("name"), r.get("code_no"), r.get("currency"), money(cents(r.get("amount")))] for r in rows]
        if party_filter in ("همه", "صرافان"):
            rows = self._safe_query(f"""
                SELECT 'صراف' AS type,CASE WHEN ex.is_active=0 THEN ex.full_name || ' (حذف‌شده)' ELSE ex.full_name END AS name,ex.exchanger_code AS code_no,c.code AS currency,eb.balance*{sign} AS amount
                FROM exchanger_balances eb JOIN exchangers ex ON ex.id=eb.exchanger_id JOIN currencies c ON c.id=eb.currency_id
                WHERE ex.is_active=1 AND eb.balance {op} 0 ORDER BY c.code,ex.full_name
            """)
            output += [[r.get("type"), r.get("name"), r.get("code_no"), r.get("currency"), money(cents(r.get("amount")))] for r in rows]
        return output

    def _capital_report(self):
        self.current_loader = self._capital_report
        self.report_title = "گزارش سرمایه"
        body = self._report_shell("گزارش سرمایه", "نمایش همه سرمایه یا سود و زیان", self._show_treasury_menu)
        controls: Dict[str, Any] = {}
        def apply():
            mode = controls["mode"].get()
            if mode == "سود و زیان":
                rows = self._profit_loss_rows()
                headers = ["ارز", "سود کمیشن", "زیان", "خالص"]
            else:
                rows = self._capital_rows()
                headers = ["ارز", "نقدی", "طلبکاری", "بدهکاری", "سرمایه واقعی"]
            for w in list(body.winfo_children())[1:]:
                w.destroy()
            self._render_table(body, mode, headers, rows)
        controls = self._filter_bar(body, [("نمایش", "mode", ["همه", "سود و زیان"])], apply)
        apply()

    def _balance_summary_map(self, receivable: bool) -> Dict[str, Decimal]:
        op = "<" if receivable else ">"
        sign = "-1" if receivable else "1"
        rows = self._safe_query(f"""
            SELECT c.code,SUM(amount) AS amount FROM (
                SELECT currency_id,SUM(balance)*{sign} AS amount FROM customer_balances cb JOIN customers cu ON cu.id=cb.customer_id WHERE cu.is_active=1 AND cb.balance {op} 0 GROUP BY cb.currency_id
                UNION ALL
                SELECT currency_id,SUM(balance)*{sign} AS amount FROM exchanger_balances eb JOIN exchangers ex ON ex.id=eb.exchanger_id WHERE ex.is_active=1 AND eb.balance {op} 0 GROUP BY eb.currency_id
            ) x JOIN currencies c ON c.id=x.currency_id GROUP BY c.code
        """)
        return {r.get("code"): cents(r.get("amount")) for r in rows}

    def _capital_rows(self) -> List[List[Any]]:
        receivable = self._balance_summary_map(True)
        payable = self._balance_summary_map(False)
        try:
            summary = Treasury.get_summary()
        except Exception:
            summary = []
        rows = []
        for item in summary:
            d = rowdict(item)
            code = d.get("code") or "-"
            cash = dec(d.get("cash"))
            recv = receivable.get(code, Decimal("0"))
            pay = payable.get(code, Decimal("0"))
            capital = cash + recv - pay
            rows.append([code, money(cash), money(recv), money(pay), money(capital)])
        return rows

    def _profit_loss_rows(self) -> List[List[Any]]:
        rows = self._safe_query("""
            SELECT c.code,SUM(CASE WHEN LOWER(t.status) IN ('passed','completed','done') THEN COALESCE(t.commission,0) ELSE 0 END) AS profit
            FROM currencies c LEFT JOIN transfers t ON t.currency_id=c.id
            WHERE c.is_active=1 GROUP BY c.code ORDER BY c.code
        """)
        return [[r.get("code"), money(cents(r.get("profit"))), "0.00", money(cents(r.get("profit")))] for r in rows]

    # ---------------------------- actions / exports ----------------------------
    def _refresh(self):
        if self.current_loader:
            self.current_loader()
        else:
            self._show_main_menu()

    def _export_html(self):
        """خروجی HTML برای همه گزارش‌ها — صورت حساب یا سایر گزارش‌ها."""
        if self.statement_context:
            party_name = str(self.statement_context["party"].get("full_name") or "statement")
            filename = f"صورت_حساب_{party_name}_{datetime.now():%Y%m%d_%H%M%S}.html"
            path = filedialog.asksaveasfilename(defaultextension=".html", filetypes=[("HTML", "*.html")], initialfile=filename)
            if not path:
                return
            try:
                result = self.statement_service.write_html(self.statement_context, path)
                webbrowser.open(result.resolve().as_uri())
                messagebox.showinfo("موفقیت", "گزارش HTML ساخته شد:" + "\n" + str(result))
            except Exception as exc:
                messagebox.showerror("خطا", "خطا در ساخت HTML:" + "\n" + str(exc))
            return
        if not self.headers or not self.rows:
            messagebox.showwarning("HTML", "اول یک گزارش را باز کن.")
            return
        filename = f"{self.report_title}_{datetime.now():%Y%m%d_%H%M%S}.html"
        path = filedialog.asksaveasfilename(defaultextension=".html", filetypes=[("HTML", "*.html")], initialfile=filename)
        if not path:
            return
        try:
            self._write_simple_html(path, self.report_title, self.headers, self.rows)
            webbrowser.open(Path(path).resolve().as_uri())
            messagebox.showinfo("موفقیت", "فایل HTML ساخته شد:" + "\n" + str(path))
        except Exception as exc:
            messagebox.showerror("خطا", "خطا در ساخت HTML:" + "\n" + str(exc))

    def _write_simple_html(self, path, title, headers, rows):
        html = "<!DOCTYPE html>\n"
        html += '<html dir="rtl" lang="fa">\n'
        html += "<head>\n"
        html += '<meta charset="UTF-8">\n'
        html += f"<title>{title}</title>\n"
        html += "<style>\n"
        html += "body { font-family: Tahoma, Arial, sans-serif; margin: 40px; background: #f5f5f5; }\n"
        html += "h1 { color: #d4af37; text-align: center; }\n"
        html += "table { width: 100%; border-collapse: collapse; margin-top: 20px; background: white; }\n"
        html += "th { background: #1e293b; color: #d4af37; padding: 12px; border: 1px solid #ddd; }\n"
        html += "td { padding: 10px; border: 1px solid #ddd; text-align: center; }\n"
        html += "tr:nth-child(even) { background: #f9f9f9; }\n"
        html += ".info { text-align: center; color: #666; margin-bottom: 20px; }\n"
        html += "</style>\n"
        html += "</head>\n"
        html += "<body>\n"
        html += f"<h1>{title}</h1>\n"
        html += f'<div class="info">تاریخ گزارش: {datetime.now().strftime("%Y-%m-%d %H:%M")}</div>\n'
        html += "<table>\n<tr>"
        for h in headers:
            html += f"<th>{h}</th>"
        html += "</tr>\n"
        for row in rows:
            html += "<tr>"
            for cell in row:
                html += f"<td>{cell}</td>"
            html += "</tr>\n"
        html += "</table>\n"
        html += "</body>\n"
        html += "</html>"
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)

    def _export_pdf(self):
        """خروجی PDF برای همه گزارش‌ها — صورت حساب یا سایر گزارش‌ها."""
        if self.statement_context:
            party_name = str(self.statement_context["party"].get("full_name") or "statement")
            filename = f"صورت_حساب_{party_name}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
            path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")], initialfile=filename)
            if not path:
                return
            try:
                result = self.statement_service.write_pdf(self.statement_context, path)
                if os.name == "nt":
                    os.startfile(str(result))
                else:
                    webbrowser.open(result.resolve().as_uri())
                messagebox.showinfo("موفقیت", "فایل PDF ساخته شد:" + "\n" + str(result))
            except Exception as exc:
                messagebox.showerror("خطا", "خطا در ساخت PDF:" + "\n" + str(exc))
            return
        if not self.headers or not self.rows:
            messagebox.showwarning("PDF", "اول یک گزارش را باز کن.")
            return
        filename = f"{self.report_title}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
        path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")], initialfile=filename)
        if not path:
            return
        try:
            self._write_simple_pdf(path, self.report_title, self.headers, self.rows)
            if os.name == "nt":
                os.startfile(path)
            else:
                webbrowser.open(Path(path).resolve().as_uri())
            messagebox.showinfo("موفقیت", "فایل PDF ساخته شد:" + "\n" + str(path))
        except Exception as exc:
            messagebox.showerror("خطا", "خطا در ساخت PDF:" + "\n" + str(exc) + "\n\nبرای PDF فارسی لطفاً این را نصب کنید:\npip install fpdf2")

    def _write_simple_pdf(self, path, title, headers, rows):
        try:
            from fpdf import FPDF
        except ImportError:
            raise ImportError("fpdf2 not installed")
        class PDF(FPDF):
            def header(self):
                self.set_font("Arial", "B", 14)
                self.cell(0, 10, title.encode("latin-1", "replace").decode("latin-1"), ln=True, align="C")
                self.ln(2)
            def footer(self):
                self.set_y(-15)
                self.set_font("Arial", "I", 8)
                self.cell(0, 10, f"Page {self.page_no()}", align="C")
        pdf = PDF(orientation="L")
        pdf.add_page()
        pdf.set_auto_page_break(auto=True, margin=15)
        try:
            pdf.add_font("DejaVu", "", "DejaVuSans.ttf", uni=True)
            pdf.add_font("DejaVu", "B", "DejaVuSans-Bold.ttf", uni=True)
            font_name = "DejaVu"
        except Exception:
            font_name = "Arial"
        pdf.set_font(font_name, "B", 9)
        col_width = min(280 / max(len(headers), 1), 60)
        for h in headers:
            pdf.cell(col_width, 10, str(h), border=1, align="C")
        pdf.ln()
        pdf.set_font(font_name, "", 8)
        for row in rows:
            for cell in row:
                text = str(cell)[:40]
                pdf.cell(col_width, 8, text, border=1, align="C")
            pdf.ln()
        pdf.output(path)

    def _export_csv(self):
        if not self.headers or not self.rows:
            messagebox.showwarning("خروجی", "اول یک گزارش را باز کن.")
            return
        filename = f"{self.report_title}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile=filename)
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow([self.report_title])
                writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M")])
                writer.writerow([])
                writer.writerow(self.headers)
                writer.writerows(self.rows)
            messagebox.showinfo("موفقیت", "فایل ذخیره شد:" + "\n" + str(path))
        except Exception as exc:
            messagebox.showerror("خطا", "خطا در ساخت خروجی:" + "\n" + str(exc))
            