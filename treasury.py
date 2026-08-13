# views/treasury.py
# ============================================================
# صندوق حرفه‌ای شرکتی - نسخه منطق نهایی صندوق - 2026
# ساختار: داشبورد مدیریتی + ماژول‌های عملیاتی + صفحات داخلی جدول‌محور
# ============================================================

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from tkinter import messagebox
from typing import Any, Dict, List

import customtkinter as ctk

if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.append(str(Path(__file__).resolve().parent.parent))

from db.database import get_db
from db.models import Currency, Treasury


COLORS = {
    "bg": "#07111f",
    "surface": "#0b1426",
    "surface2": "#101a2f",
    "panel": "#0f1c33",
    "line": "#26365e",
    "gold": "#d4af37",
    "text": "#ffffff",
    "muted": "#9ca3af",
    "green": "#22c55e",
    "red": "#ef4444",
    "blue": "#38bdf8",
    "orange": "#f59e0b",
    "purple": "#a855f7",
    "panel2": "#152238",
    "row": "#0d1830",
}


def money(value: Any) -> str:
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


def dec(value: Any) -> Decimal:
    try:
        if value is None:
            return Decimal("0")
        if isinstance(value, Decimal):
            return value
        return Decimal(str(value))
    except Exception:
        return Decimal("0")


def cents(value: Any) -> Decimal:
    try:
        return Decimal(str(int(value or 0))) / Decimal("100")
    except Exception:
        return Decimal("0")


def rowdict(row: Any) -> Dict[str, Any]:
    try:
        return dict(row)
    except Exception:
        return row or {}


def currency_display(currency: Any) -> str:
    try:
        code = currency.get("code") if isinstance(currency, dict) else currency["code"]
        name = currency.get("name") if isinstance(currency, dict) else currency["name"]
        return f"{code} - {name}"
    except Exception:
        return ""


def code_from_display(text: str) -> str:
    text = str(text or "").strip()
    return text.split(" - ")[0].strip() if " - " in text else text


def short_date(value: Any) -> str:
    text = str(value or "")
    return text[:16] if len(text) >= 16 else text


class TreasuryPage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS["bg"])
        self.parent = parent
        self.currencies: List[Any] = []
        self.current_section = None

        self._build_shell()
        self._ensure_initial_capital_table()
        self.after(80, self._load_data)

    # ========================================================
    # Shell
    # ========================================================

    def _build_shell(self):
        self.header = ctk.CTkFrame(self, fg_color=COLORS["surface"], corner_radius=18, border_width=1, border_color=COLORS["line"], height=86)
        self.header.pack(fill="x", padx=18, pady=(16, 8))
        self.header.pack_propagate(False)

        title_box = ctk.CTkFrame(self.header, fg_color="transparent")
        title_box.pack(side="left", padx=20, pady=13)

        ctk.CTkLabel(title_box, text="صندوق مرکزی", font=("Arial", 24, "bold"), text_color=COLORS["gold"]).pack(anchor="w")
        ctk.CTkLabel(title_box, text="مدیریت بدهکاری‌ها، طلبکاری‌ها، حواله‌های در حال اجرا و سرمایه", font=("Arial", 12, "bold"), text_color=COLORS["muted"]).pack(anchor="w", pady=(4, 0))

        actions = ctk.CTkFrame(self.header, fg_color="transparent")
        actions.pack(side="right", padx=18)

        for txt, op, color in [
            ("واریز نقدی", "deposit", COLORS["green"]),
            ("برداشت نقدی", "withdraw", COLORS["red"]),
            ("اصلاح نقدی", "correction", COLORS["orange"]),
        ]:
            ctk.CTkButton(actions, text=txt, command=lambda o=op: self._safe_action(lambda: self._open_operation_dialog(o)), width=112, height=38, font=("Arial", 12, "bold"), fg_color=color, hover_color=color, corner_radius=10).pack(side="left", padx=4)

        ctk.CTkButton(actions, text="تازه‌سازی", command=lambda: self._safe_action(self._load_data), width=98, height=38, font=("Arial", 12, "bold"), fg_color="#334155", hover_color="#475569", corner_radius=10).pack(side="left", padx=4)

        self.main = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=0,
            label_text="",
            scrollbar_button_color=COLORS["gold"],
            scrollbar_button_hover_color="#f5c542",
        )
        self.main.pack(fill="both", expand=True, padx=(18, 8), pady=(6, 12))

        self.menu_frame = ctk.CTkFrame(self.main, fg_color="transparent")
        self.content_frame = ctk.CTkFrame(self.main, fg_color="transparent")

        self._show_menu()

    def _clear(self, frame):
        for w in frame.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass

    def _safe_action(self, action):
        """اجرای امن دکمه‌ها؛ خطا به‌جای خاموش ماندن دکمه نمایش داده می‌شود."""
        try:
            action()
        except Exception as exc:
            messagebox.showerror("خطای صندوق", f"این بخش باز نشد:\n{exc}")

    def _scroll_to_top(self):
        try:
            self.main._parent_canvas.yview_moveto(0)
        except Exception:
            pass

    def _card(self, parent, **kw):
        return ctk.CTkFrame(parent, fg_color=kw.get("fg", COLORS["surface"]), corner_radius=kw.get("radius", 16), border_width=1, border_color=kw.get("border", COLORS["line"]))

    def _show_menu(self):
        self.current_section = None
        self.content_frame.pack_forget()
        self.menu_frame.pack(fill="both", expand=True)
        self._clear(self.menu_frame)
        self.after_idle(self._scroll_to_top)

        summary = self._summary()
        receivable = self._balance_summary(True)
        payable = self._balance_summary(False)
        pending = self._pending_summary()

        hero = self._card(self.menu_frame, fg=COLORS["surface"], radius=18)
        hero.pack(fill="x", pady=(8, 12))

        hero_left = ctk.CTkFrame(hero, fg_color="transparent")
        hero_left.pack(side="left", padx=20, pady=16)
        ctk.CTkLabel(hero_left, text="داشبورد نقدینگی", font=("Arial", 22, "bold"), text_color=COLORS["text"]).pack(anchor="w")
        ctk.CTkLabel(hero_left, text="تصویر فوری از بدهکاری‌ها، طلبکاری‌ها، حواله‌های در حال اجرا و سرمایه واقعی", font=("Arial", 12, "bold"), text_color=COLORS["muted"]).pack(anchor="w", pady=(4, 0))

        hero_right = ctk.CTkFrame(hero, fg_color="transparent")
        hero_right.pack(side="right", padx=18, pady=12)
        ctk.CTkLabel(hero_right, text=date.today().strftime("%Y-%m-%d"), font=("Consolas", 13, "bold"), text_color=COLORS["gold"]).pack(anchor="e")
        ctk.CTkLabel(hero_right, text="آخرین وضعیت ثبت‌شده در سیستم", font=("Arial", 10), text_color=COLORS["muted"]).pack(anchor="e", pady=(4, 0))

        kpis = ctk.CTkFrame(self.menu_frame, fg_color="transparent")
        kpis.pack(fill="x", pady=(0, 12))
        for i in range(4):
            kpis.grid_columnconfigure(i, weight=1)

        pending_count = sum(int(x.get("count_items") or 0) for x in pending)
        kpi_data = [
            ("ارزهای بدهکاری", str(len(payable)), "قابل پرداخت", COLORS["red"]),
            ("ارزهای طلبکاری", str(len(receivable)), "قابل دریافت", COLORS["blue"]),
            ("حواله در حال اجرا", str(pending_count), "ثبت‌شده اما اجرا نشده", COLORS["orange"]),
            ("ارزهای سرمایه", str(len(summary)), "سرمایه محاسبه‌شده", COLORS["purple"]),
        ]
        for idx, (title, value, note, color) in enumerate(kpi_data):
            card = self._card(kpis, fg=COLORS["panel"], radius=14, border=COLORS["line"])
            card.grid(row=0, column=idx, sticky="nsew", padx=6)
            accent = ctk.CTkFrame(card, fg_color=color, width=5, corner_radius=3)
            accent.pack(side="left", fill="y", padx=(0, 10), pady=10)
            info = ctk.CTkFrame(card, fg_color="transparent")
            info.pack(fill="both", expand=True, padx=(4, 12), pady=12)
            ctk.CTkLabel(info, text=title, font=("Arial", 11, "bold"), text_color=COLORS["muted"]).pack(anchor="w")
            ctk.CTkLabel(info, text=value, font=("Arial", 26, "bold"), text_color=COLORS["text"]).pack(anchor="w", pady=(3, 0))
            ctk.CTkLabel(info, text=note, font=("Arial", 9), text_color=color).pack(anchor="w", pady=(2, 0))

        title_row = ctk.CTkFrame(self.menu_frame, fg_color="transparent")
        title_row.pack(fill="x", pady=(4, 6))
        ctk.CTkLabel(title_row, text="بخش‌های صندوق", font=("Arial", 17, "bold"), text_color=COLORS["text"]).pack(side="left")
        ctk.CTkLabel(title_row, text="برای مشاهده جزئیات، یک بخش را انتخاب کنید", font=("Arial", 11), text_color=COLORS["muted"]).pack(side="right")

        modules = ctk.CTkFrame(self.menu_frame, fg_color="transparent")
        modules.pack(fill="x", expand=False)
        for i in range(2):
            modules.grid_columnconfigure(i, weight=1, uniform="treasury_modules")

        items = [
            ("01", "بدهکاری‌ها", "تمام بدهکاری‌های مشتریان و صرافان به تفکیک ارز", COLORS["red"], self._show_payable, self._balance_total_text(False)),
            ("02", "طلبکاری‌ها", "تمام طلبکاری‌های مشتریان و صرافان به تفکیک ارز", COLORS["blue"], self._show_receivable, self._balance_total_text(True)),
            ("03", "حواله‌های در حال اجرا", "همه حواله‌هایی که ثبت شده‌اند اما هنوز اجرا نشده‌اند", COLORS["orange"], self._show_pending, self._pending_total_text()),
            ("04", "سرمایه", "صندوق + طلبکاری + حواله‌های در حال اجرا - بدهکاری", COLORS["purple"], self._show_capital, self._capital_total_text()),
        ]
        for idx, item in enumerate(items):
            self._module_row(modules, *item, row=idx // 2, col=idx % 2)

        ctk.CTkFrame(self.menu_frame, fg_color="transparent", height=20).pack(fill="x")

    def _module_row(self, parent, num, title, desc, color, command, amount_text, row=0, col=0, columnspan=1):
        """کارت کامل، هم‌اندازه و با دکمه واقعی و قابل اعتماد."""
        card = ctk.CTkFrame(
            parent, fg_color=COLORS["surface"], corner_radius=16,
            border_width=1, border_color=COLORS["line"], height=150
        )
        card.grid(row=row, column=col, columnspan=columnspan, sticky="nsew", padx=7, pady=7)
        card.grid_propagate(False)
        card.grid_columnconfigure(1, weight=1)

        badge = ctk.CTkFrame(card, fg_color=COLORS["panel2"], corner_radius=12, width=64, height=64, border_width=1, border_color=color)
        badge.grid(row=0, column=0, rowspan=3, sticky="nw", padx=(18, 12), pady=18)
        badge.grid_propagate(False)
        ctk.CTkLabel(badge, text=num, font=("Consolas", 18, "bold"), text_color=color).place(relx=.5, rely=.5, anchor="center")

        ctk.CTkLabel(card, text=title, font=("Arial", 19, "bold"), text_color=COLORS["text"], anchor="w").grid(row=0, column=1, sticky="w", padx=4, pady=(18, 0))
        ctk.CTkLabel(card, text=desc, font=("Arial", 11), text_color=COLORS["muted"], anchor="w", justify="left", wraplength=600 if columnspan == 2 else 360).grid(row=1, column=1, sticky="ew", padx=4, pady=(5, 0))
        ctk.CTkLabel(card, text=amount_text, font=("Arial", 13, "bold"), text_color=color, anchor="w").grid(row=2, column=1, sticky="sw", padx=4, pady=(8, 18))

        open_cmd = lambda: self._safe_action(command)
        btn = ctk.CTkButton(
            card, text="مشاهده جزئیات  ←", command=open_cmd,
            width=145, height=42, font=("Arial", 11, "bold"),
            fg_color=COLORS["panel2"], hover_color=COLORS["surface2"],
            text_color=color, border_width=1, border_color=color, corner_radius=10
        )
        btn.grid(row=0, column=2, rowspan=3, sticky="e", padx=18, pady=18)

        # برای جلوگیری از اجرای دوباره، فقط دکمه ورود فرمان را اجرا می‌کند.


    def _section(self, title, subtitle):
        self.menu_frame.pack_forget()
        self.content_frame.pack(fill="both", expand=True)
        self._clear(self.content_frame)

        top = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        top.pack(fill="x", pady=(0, 10))

        ctk.CTkButton(top, text="بازگشت", command=lambda: self._safe_action(self._show_menu), width=110, height=38, fg_color="#7f1d1d", hover_color="#991b1b", font=("Arial", 12, "bold"), corner_radius=10).pack(side="left")

        title_box = ctk.CTkFrame(top, fg_color="transparent")
        title_box.pack(side="left", padx=16)

        ctk.CTkLabel(title_box, text=title, font=("Arial", 22, "bold"), text_color=COLORS["gold"]).pack(anchor="w")
        ctk.CTkLabel(title_box, text=subtitle, font=("Arial", 12, "bold"), text_color=COLORS["muted"]).pack(anchor="w", pady=(3, 0))

        body = ctk.CTkFrame(self.content_frame, fg_color=COLORS["surface"], corner_radius=18, border_width=1, border_color=COLORS["line"])
        body.pack(fill="both", expand=True)
        self.after_idle(self._scroll_to_top)
        return body

    def _load_data(self):
        try:
            self.currencies = Currency.get_all(active_only=True)
            if self.current_section == "receivable": self._show_receivable()
            elif self.current_section == "payable": self._show_payable()
            elif self.current_section == "pending": self._show_pending()
            elif self.current_section == "capital": self._show_capital()
            elif self.current_section is None: self._show_menu()
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در بارگذاری صندوق:\n{e}")

    # ========================================================
    # Data
    # ========================================================

    def _db_execute(self, sql, params=()):
        """اجرای سازگار کوئری نوشتنی با ساختارهای مختلف Database پروژه."""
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

    def _ensure_initial_capital_table(self):
        try:
            self._db_execute("""
                CREATE TABLE IF NOT EXISTS treasury_initial_capital (
                    currency_id INTEGER PRIMARY KEY,
                    amount INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
        except Exception:
            # اگر دیتابیس در شروع هنوز آماده نبود، هنگام بازکردن بخش سرمایه دوباره تلاش می‌شود.
            pass

    def _initial_capital_map(self):
        self._ensure_initial_capital_table()
        try:
            rows = get_db().fetch_all("""
                SELECT c.code, COALESCE(ic.amount, 0) AS amount
                FROM currencies c
                LEFT JOIN treasury_initial_capital ic ON ic.currency_id = c.id
                WHERE c.is_active = 1
                ORDER BY c.code
            """)
            return {rowdict(r).get("code"): cents(rowdict(r).get("amount")) for r in rows}
        except Exception:
            return {}

    def _open_initial_capital_dialog(self):
        self._ensure_initial_capital_table()
        dialog = ctk.CTkToplevel(self)
        dialog.title("تنظیم سرمایه اولیه")
        dialog.geometry("520x420")
        dialog.resizable(False, False)
        dialog.transient(self.winfo_toplevel())
        dialog.after(80, dialog.grab_set)
        dialog.configure(fg_color=COLORS["bg"])

        ctk.CTkLabel(dialog, text="تنظیم سرمایه اولیه", font=("Arial", 23, "bold"), text_color=COLORS["gold"]).pack(pady=(20, 8))
        ctk.CTkLabel(dialog, text="سود و زیان = سرمایه فعلی − سرمایه اولیه", font=("Arial", 12), text_color=COLORS["muted"]).pack(pady=(0, 12))

        box = ctk.CTkFrame(dialog, fg_color=COLORS["surface"], corner_radius=16, border_width=1, border_color=COLORS["line"])
        box.pack(fill="both", expand=True, padx=22, pady=10)

        values = [currency_display(c) for c in self.currencies]
        ctk.CTkLabel(box, text="ارز", font=("Arial", 13, "bold"), text_color=COLORS["text"]).pack(anchor="e", padx=18, pady=(20, 5))
        cur = ctk.CTkComboBox(box, values=values, height=38, font=("Arial", 13), justify="right")
        cur.pack(fill="x", padx=18)
        if values:
            cur.set(values[0])

        ctk.CTkLabel(box, text="مبلغ سرمایه اولیه", font=("Arial", 13, "bold"), text_color=COLORS["text"]).pack(anchor="e", padx=18, pady=(18, 5))
        amount = ctk.CTkEntry(box, height=40, font=("Arial", 14), justify="center", placeholder_text="مثلاً 100000")
        amount.pack(fill="x", padx=18)

        def load_current(*_):
            try:
                code = code_from_display(cur.get())
                current = self._initial_capital_map().get(code, Decimal("0"))
                amount.delete(0, "end")
                amount.insert(0, str(current))
            except Exception:
                pass

        try:
            cur.configure(command=load_current)
        except Exception:
            pass
        load_current()

        def save():
            try:
                currency = Currency.get_by_code(code_from_display(cur.get()))
                if not currency:
                    messagebox.showerror("خطا", "ارز انتخاب‌شده معتبر نیست.")
                    return
                value = parse_number(amount.get())
                if value < 0:
                    messagebox.showerror("خطا", "سرمایه اولیه نمی‌تواند منفی باشد.")
                    return
                value_cents = int(round(value * 100))
                self._db_execute("""
                    INSERT INTO treasury_initial_capital(currency_id, amount, updated_at)
                    VALUES(?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(currency_id) DO UPDATE SET
                        amount=excluded.amount,
                        updated_at=CURRENT_TIMESTAMP
                """, (currency["id"], value_cents))
                dialog.destroy()
                self._show_capital()
                messagebox.showinfo("موفقیت", "سرمایه اولیه ثبت شد.")
            except Exception as exc:
                messagebox.showerror("خطا", f"ثبت سرمایه اولیه انجام نشد:\n{exc}")

        footer = ctk.CTkFrame(dialog, fg_color="transparent")
        footer.pack(fill="x", padx=22, pady=(4, 18))
        ctk.CTkButton(footer, text="لغو", command=dialog.destroy, height=42, fg_color="#64748b", hover_color="#64748b", font=("Arial", 13, "bold")).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(footer, text="ثبت سرمایه اولیه", command=save, height=42, fg_color=COLORS["purple"], hover_color="#9333ea", font=("Arial", 13, "bold")).pack(side="left", fill="x", expand=True, padx=(8, 0))

    def _summary(self):
        try: return Treasury.get_summary()
        except Exception: return []

    def _balance_summary(self, receivable=True):
        op = "<" if receivable else ">"
        sign = "-1" if receivable else "1"
        rows = get_db().fetch_all(f"""
            SELECT c.code, c.name, SUM(amount) AS amount FROM (
                SELECT cb.currency_id, SUM(cb.balance) * {sign} AS amount FROM customer_balances cb JOIN customers cu ON cu.id=cb.customer_id WHERE cu.is_active=1 AND cb.balance {op} 0 GROUP BY cb.currency_id
                UNION ALL
                SELECT eb.currency_id, SUM(eb.balance) * {sign} AS amount FROM exchanger_balances eb JOIN exchangers ex ON ex.id=eb.exchanger_id WHERE ex.is_active=1 AND eb.balance {op} 0 GROUP BY eb.currency_id
            ) x JOIN currencies c ON c.id=x.currency_id
            WHERE c.is_active=1
            GROUP BY c.code, c.name
            ORDER BY c.code
        """)
        out=[]
        for r in rows:
            d=rowdict(r); d["amount"]=cents(d.get("amount")); out.append(d)
        return out

    def _balance_details(self, receivable=True):
        op = "<" if receivable else ">"
        sign = "-1" if receivable else "1"
        rows = get_db().fetch_all(f"""
            SELECT 'مشتری' AS type, cu.full_name AS name, cu.customer_code AS code_no, c.code AS currency, cb.balance * {sign} AS amount
            FROM customer_balances cb
            JOIN customers cu ON cu.id=cb.customer_id
            JOIN currencies c ON c.id=cb.currency_id
            WHERE cu.is_active=1 AND cb.balance {op} 0
            UNION ALL
            SELECT 'صراف' AS type, ex.full_name AS name, ex.exchanger_code AS code_no, c.code AS currency, eb.balance * {sign} AS amount
            FROM exchanger_balances eb
            JOIN exchangers ex ON ex.id=eb.exchanger_id
            JOIN currencies c ON c.id=eb.currency_id
            WHERE ex.is_active=1 AND eb.balance {op} 0
            ORDER BY currency, type, name
        """)
        out=[]
        for r in rows:
            d=rowdict(r); d["amount"]=cents(d.get("amount")); out.append(d)
        return out

    def _pending_summary(self):
        rows = get_db().fetch_all("""
            SELECT c.code, c.name, COUNT(*) AS count_items, SUM(t.amount) AS amount
            FROM transfers t JOIN currencies c ON c.id=t.currency_id
            WHERE LOWER(COALESCE(t.status,'')) IN ('pending','in_progress','running')
            GROUP BY c.code, c.name
            ORDER BY c.code
        """)
        out=[]
        for r in rows:
            d=rowdict(r); d["amount"]=cents(d.get("amount")); out.append(d)
        return out

    def _pending_details(self):
        rows = get_db().fetch_all("""
            SELECT t.transfer_number, t.transfer_type, c.code AS currency, t.amount, t.commission,
                   cu.full_name AS customer, ex.full_name AS exchanger, t.sender, t.receiver, t.created_at
            FROM transfers t
            JOIN currencies c ON c.id=t.currency_id
            LEFT JOIN customers cu ON cu.id=t.customer_id
            LEFT JOIN exchangers ex ON ex.id=t.exchanger_id
            WHERE LOWER(COALESCE(t.status,'')) IN ('pending','in_progress','running')
            ORDER BY t.id DESC
            LIMIT 500
        """)
        out=[]
        for r in rows:
            d=rowdict(r); d["amount"]=cents(d.get("amount")); d["commission"]=cents(d.get("commission")); out.append(d)
        return out

    def _profit_today(self):
        today = date.today().strftime("%Y-%m-%d")
        rows = get_db().fetch_all("""
            SELECT c.code, c.name, SUM(COALESCE(t.commission,0)) AS profit
            FROM transfers t JOIN currencies c ON c.id=t.currency_id
            WHERE LOWER(COALESCE(t.status,'')) NOT IN ('cancelled','canceled') AND DATE(t.created_at)=?
            GROUP BY c.code, c.name ORDER BY c.code
        """, (today,))
        out=[]
        for r in rows:
            d=rowdict(r); d["profit"]=cents(d.get("profit")); out.append(d)
        return out

    # ========================================================
    # Totals for menu
    # ========================================================

    def _cash_total_text(self):
        rows = self._summary()
        return f"{len(rows)} ارز فعال"

    def _balance_total_text(self, receivable):
        rows = self._balance_summary(receivable)
        return f"{len(rows)} ارز دارای حساب"

    def _pending_total_text(self):
        rows = self._pending_summary()
        total = sum(int(r.get("count_items") or 0) for r in rows)
        return f"{total} حواله در حال اجرا"

    def _capital_total_text(self):
        return "محاسبه سرمایه"

    # ========================================================
    # Render blocks
    # ========================================================

    def _metric_grid(self, parent, rows, kind):
        grid = ctk.CTkFrame(parent, fg_color="transparent")
        grid.pack(fill="x", padx=16, pady=16)
        for i in range(3): grid.grid_columnconfigure(i, weight=1)

        for idx, item in enumerate(rows):
            code = item.get("code","")
            amount = dec(item.get("cash", item.get("amount", 0)))
            color = COLORS["green"] if amount >= 0 else COLORS["red"]
            card = self._card(grid, fg=COLORS["panel"], radius=14)
            card.grid(row=idx//3, column=idx%3, sticky="nsew", padx=8, pady=8)
            ctk.CTkLabel(card, text=code, font=("Arial", 20, "bold"), text_color=COLORS["gold"]).pack(anchor="w", padx=14, pady=(12, 4))
            ctk.CTkLabel(card, text=kind, font=("Arial", 11, "bold"), text_color=COLORS["muted"]).pack(anchor="w", padx=14)
            ctk.CTkLabel(card, text=f"{money(amount)} {code}", font=("Arial", 22, "bold"), text_color=color if kind=="نقدی" else COLORS["text"]).pack(anchor="e", padx=14, pady=(8, 14))

    def _table(self, parent, title, headers, rows):
        """جدول مشترک صندوق با ستون‌های ثابت و هم‌تراز.

        هدر و ردیف‌ها از یک شبکه و یک مجموعه عرض استفاده می‌کنند؛ بنابراین
        مبلغ، کمیشن و سایر اطلاعات دقیقاً زیر عنوان مربوط خود قرار می‌گیرند.
        """
        box = self._card(parent, fg=COLORS["panel"], radius=14)
        box.pack(fill="both", expand=True, padx=16, pady=(8, 16))

        title_bar = ctk.CTkFrame(box, fg_color="transparent")
        title_bar.pack(fill="x", padx=14, pady=(14, 8))
        ctk.CTkLabel(
            title_bar, text=title, font=("Arial", 16, "bold"),
            text_color=COLORS["text"]
        ).pack(side="left")
        ctk.CTkLabel(
            title_bar, text=f"{len(rows)} ردیف", font=("Arial", 10),
            text_color=COLORS["muted"]
        ).pack(side="right")

        # عرض مناسب بر اساس نوع ستون. همین عرض‌ها هم برای هدر و هم برای
        # تمام ردیف‌ها استفاده می‌شوند تا هیچ ستونی جابه‌جا نشود.
        width_map = {
            "شماره": 165, "تاریخ": 145, "نوع": 90, "ارز": 75,
            "مبلغ": 125, "کمیشن": 110, "طرف حساب": 150,
            "فرستنده": 135, "گیرنده": 135, "وضعیت": 105,
            "نام": 170, "کد": 105, "شرح": 230, "عملیات": 110,
            "مانده": 130, "صندوق": 125, "طلبکاری": 125,
            "بدهکاری": 125, "حواله در حال اجرا": 165,
            "سرمایه فعلی": 140, "سرمایه اولیه": 140,
            "سود": 115, "زیان": 115, "خالص": 125,
            "کمیشن امروز": 140,
        }
        widths = [width_map.get(str(h), max(95, min(190, len(str(h)) * 16))) for h in headers]

        table = ctk.CTkScrollableFrame(
            box, fg_color=COLORS["surface2"], corner_radius=12,
            label_text="", height=390,
            scrollbar_button_color="#64748b",
            scrollbar_button_hover_color=COLORS["gold"],
        )
        table.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        def build_grid_row(parent_frame, values, header=False, row_index=0):
            bg = "#1e293b" if header else (COLORS["row"] if row_index % 2 == 0 else "#101c33")
            frame = ctk.CTkFrame(parent_frame, fg_color=bg, corner_radius=8)
            frame.pack(fill="x", padx=6, pady=(6, 4) if header else 2)

            for col, width in enumerate(widths):
                frame.grid_columnconfigure(col, minsize=width, weight=0)

            for col, value in enumerate(values):
                label = ctk.CTkLabel(
                    frame,
                    text=str(value if value is not None else "-"),
                    width=widths[col],
                    anchor="center",
                    justify="center",
                    wraplength=max(70, widths[col] - 14),
                    font=("Arial", 12, "bold") if header else ("Arial", 11),
                    text_color=COLORS["gold"] if header else COLORS["text"],
                )
                label.grid(row=0, column=col, sticky="nsew", padx=1, pady=9 if header else 8)
            return frame

        build_grid_row(table, headers, header=True)

        if not rows:
            ctk.CTkLabel(
                table, text="اطلاعاتی برای نمایش وجود ندارد.",
                font=("Arial", 14), text_color=COLORS["muted"]
            ).pack(pady=28)
            return

        expected = len(headers)
        for idx, data in enumerate(rows):
            values = list(data)
            if len(values) < expected:
                values.extend(["-"] * (expected - len(values)))
            elif len(values) > expected:
                values = values[:expected]
            build_grid_row(table, values, header=False, row_index=idx)

    # ========================================================
    # Sections
    # ========================================================

    def _show_cash(self):
        self.current_section = "cash"
        body = self._section("صندوق نقدی", "پول واقعی داخل صندوق و تراکنش‌های نقدی")
        summary = self._summary()
        self._metric_grid(body, summary, "نقدی")

        trans = Treasury.get_transactions(limit=200)
        rows = [[short_date(t.get("created_at")), t.get("code",""), t.get("operation",""), money(t.get("amount")), money(t.get("balance_after")), t.get("description","") or "-"] for t in trans]
        self._table(body, "آخرین تراکنش‌های نقدی", ["تاریخ","ارز","عملیات","مبلغ","مانده","شرح"], rows)

    def _show_receivable(self):
        self.current_section = "receivable"
        body = self._section("صندوق طلبکاری", "پول‌هایی که باید دریافت شود")
        self._metric_grid(body, self._balance_summary(True), "طلبکاری")
        details = self._balance_details(True)
        rows = [[d.get("type"), d.get("name"), d.get("code_no"), d.get("currency"), money(d.get("amount"))] for d in details]
        self._table(body, "جزئیات طلبکاری", ["نوع","نام","کد","ارز","مبلغ"], rows)

    def _show_payable(self):
        self.current_section = "payable"
        body = self._section("صندوق بدهکاری", "پول‌هایی که باید پرداخت شود")
        self._metric_grid(body, self._balance_summary(False), "بدهکاری")
        details = self._balance_details(False)
        rows = [[d.get("type"), d.get("name"), d.get("code_no"), d.get("currency"), money(d.get("amount"))] for d in details]
        self._table(body, "جزئیات بدهکاری", ["نوع","نام","کد","ارز","مبلغ"], rows)

    def _show_pending(self):
        self.current_section = "pending"
        body = self._section("حواله‌های در حال اجرا", "همه حواله‌های ثبت‌شده‌ای که هنوز اجرا نشده‌اند")
        self._metric_grid(body, self._pending_summary(), "در حال اجرا")
        details = self._pending_details()
        rows = [[d.get("transfer_number"), "ورودی" if d.get("transfer_type")=="incoming" else "خروجی", d.get("currency"), money(d.get("amount")), money(d.get("commission")), d.get("customer") or d.get("exchanger") or "-", d.get("sender") or "-", d.get("receiver") or "-", short_date(d.get("created_at"))] for d in details]
        self._table(body, "لیست حواله‌های در حال اجرا", ["شماره","نوع","ارز","مبلغ","کمیشن","طرف حساب","فرستنده","گیرنده","تاریخ"], rows)

    def _show_capital(self):
        self.current_section = "capital"
        body = self._section("سرمایه، سود و زیان", "سرمایه = صندوق + طلبکاری + حواله‌های در حال اجرا - بدهکاری")

        toolbar = ctk.CTkFrame(body, fg_color="transparent")
        toolbar.pack(fill="x", padx=16, pady=(16, 2))
        ctk.CTkLabel(toolbar, text="سود و زیان بر اساس سرمایه اولیه هر ارز محاسبه می‌شود.", font=("Arial", 11), text_color=COLORS["muted"]).pack(side="left")
        ctk.CTkButton(
            toolbar, text="تنظیم سرمایه اولیه", command=lambda: self._safe_action(self._open_initial_capital_dialog),
            width=165, height=38, fg_color=COLORS["purple"], hover_color="#9333ea",
            font=("Arial", 12, "bold"), corner_radius=10
        ).pack(side="right")

        rec = {r.get("code"): dec(r.get("amount")) for r in self._balance_summary(True)}
        pay = {r.get("code"): dec(r.get("amount")) for r in self._balance_summary(False)}
        pen = {r.get("code"): dec(r.get("amount")) for r in self._pending_summary()}
        initial_map = self._initial_capital_map()

        rows = []
        cap_cards = []
        pl_rows = []
        for item in self._summary():
            code = item.get("code", "")
            cash = dec(item.get("cash", 0))
            receivable = rec.get(code, Decimal("0"))
            payable = pay.get(code, Decimal("0"))
            pending = pen.get(code, Decimal("0"))
            capital = cash + receivable + pending - payable
            initial = initial_map.get(code, Decimal("0"))
            net = capital - initial
            profit = net if net > 0 else Decimal("0")
            loss = -net if net < 0 else Decimal("0")
            status = "سود" if net > 0 else ("زیان" if net < 0 else "بدون تغییر")

            cap_cards.append({"code": code, "amount": capital})
            rows.append([
                code, money(cash), money(receivable), money(payable),
                money(pending), money(capital)
            ])
            pl_rows.append([
                code, money(initial), money(capital), money(profit),
                money(loss), money(net), status
            ])

        self._metric_grid(body, cap_cards, "سرمایه فعلی")
        self._table(body, "جدول سرمایه", ["ارز", "صندوق", "طلبکاری", "بدهکاری", "حواله در حال اجرا", "سرمایه فعلی"], rows)
        self._table(body, "سود و زیان", ["ارز", "سرمایه اولیه", "سرمایه فعلی", "سود", "زیان", "خالص", "وضعیت"], pl_rows)

        commission = self._profit_today()
        commission_rows = [[x.get("code"), money(x.get("profit"))] for x in commission]
        self._table(body, "کمیشن ثبت‌شده امروز", ["ارز", "کمیشن امروز"], commission_rows)

    # ========================================================
    # Cash operation
    # ========================================================

    def _open_operation_dialog(self, operation):
        dialog = ctk.CTkToplevel(self)
        dialog.title("عملیات نقدی")
        dialog.geometry("520x560")
        dialog.resizable(False, False)
        dialog.transient(self.winfo_toplevel())
        dialog.after(80, dialog.grab_set)
        dialog.after(100, dialog.focus_force)
        dialog.configure(fg_color=COLORS["bg"])

        ctk.CTkLabel(dialog, text=self._operation_title(operation), font=("Arial", 24, "bold"), text_color=COLORS["gold"]).pack(padx=20, pady=(20,10))

        box = ctk.CTkFrame(dialog, fg_color=COLORS["surface"], corner_radius=16, border_width=1, border_color=COLORS["line"])
        box.pack(fill="both", expand=True, padx=22, pady=10)

        ctk.CTkLabel(box, text="ارز", font=("Arial", 13, "bold"), text_color=COLORS["text"]).pack(anchor="e", padx=18, pady=(20,5))
        values = [currency_display(c) for c in self.currencies]
        cur = ctk.CTkComboBox(box, values=values, height=38, font=("Arial",13), justify="right")
        cur.pack(fill="x", padx=18)
        if values: cur.set(values[0])

        ctk.CTkLabel(box, text="موجودی جدید" if operation=="correction" else "مبلغ", font=("Arial", 13, "bold"), text_color=COLORS["text"]).pack(anchor="e", padx=18, pady=(14,5))
        amount = ctk.CTkEntry(box, height=38, font=("Arial",14), justify="center")
        amount.pack(fill="x", padx=18)

        ctk.CTkLabel(box, text="شرح", font=("Arial", 13, "bold"), text_color=COLORS["text"]).pack(anchor="e", padx=18, pady=(14,5))
        desc = ctk.CTkTextbox(box, height=80, font=("Arial",13), fg_color=COLORS["panel2"], text_color=COLORS["text"], corner_radius=10, border_width=1, border_color=COLORS["line"])
        desc.pack(fill="x", padx=18)

        ctk.CTkLabel(box, text="رفرنس", font=("Arial", 13, "bold"), text_color=COLORS["text"]).pack(anchor="e", padx=18, pady=(14,5))
        ref = ctk.CTkEntry(box, height=36, font=("Arial",13), justify="right")
        ref.pack(fill="x", padx=18)

        footer = ctk.CTkFrame(dialog, fg_color="transparent")
        footer.pack(fill="x", padx=22, pady=(6,18))

        ctk.CTkButton(footer, text="لغو", command=dialog.destroy, height=42, fg_color="#64748b", hover_color="#64748b", font=("Arial",13,"bold"), corner_radius=10).pack(side="left", fill="x", expand=True, padx=(0,8))
        ctk.CTkButton(footer, text="ثبت", command=lambda: self._submit_operation(dialog, operation, cur.get(), amount.get(), desc.get("1.0","end").strip(), ref.get().strip()), height=42, fg_color=self._op_color(operation), hover_color=self._op_color(operation), font=("Arial",13,"bold"), corner_radius=10).pack(side="left", fill="x", expand=True, padx=(8,0))

    def _submit_operation(self, dialog, operation, currency_text, amount_text, description, reference):
        try:
            currency = Currency.get_by_code(code_from_display(currency_text))
            if not currency:
                messagebox.showerror("خطا", "ارز انتخاب‌شده معتبر نیست.")
                return
            value = parse_number(amount_text)
            if operation != "correction" and value <= 0:
                messagebox.showerror("خطا", "مبلغ باید بزرگتر از صفر باشد.")
                return
            description = description or self._operation_title(operation)
            if operation == "deposit":
                Treasury.add_transaction(currency["id"], "deposit", value, description, reference)
            elif operation == "withdraw":
                Treasury.add_transaction(currency["id"], "withdraw", value, description, reference)
            elif operation == "correction":
                current = Treasury.get_cash(currency["id"])
                Treasury.add_transaction(currency["id"], "correction", value - float(current), f"{description} | قبلی: {money(current)} | جدید: {money(value)}", reference)
            dialog.destroy()
            self._load_data()
            messagebox.showinfo("موفقیت", "عملیات ثبت شد.")
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در ثبت عملیات:\n{e}")

    def _operation_title(self, op):
        return {"deposit":"واریز نقدی","withdraw":"برداشت نقدی","correction":"اصلاح موجودی نقدی"}.get(op,"عملیات نقدی")

    def _op_color(self, op):
        return {"deposit":COLORS["green"],"withdraw":COLORS["red"],"correction":COLORS["orange"]}.get(op,COLORS["blue"])
