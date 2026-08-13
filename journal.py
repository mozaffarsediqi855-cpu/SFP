# views/journal.py
# ============================================================
# روزنامچه هوشمند - نسخه عملیاتی کامل
# جدول + تریگرها + همگام‌سازی اطلاعات قبلی
# ============================================================

import customtkinter as ctk
from tkinter import messagebox, filedialog
from datetime import datetime
from pathlib import Path
import sys

if str(Path(__file__).parent.parent) not in sys.path:
    sys.path.append(str(Path(__file__).parent.parent))

from db.database import get_db


COLORS = {
    "bg": "#07111f",
    "panel": "#0b1426",
    "card": "#0e1a2e",
    "gold": "#ffd700",
    "green": "#22c55e",
    "red": "#ef4444",
    "blue": "#2563eb",
    "purple": "#a855f7",
    "orange": "#f59e0b",
    "text": "#ffffff",
    "muted": "#9ca3af",
    "border": "#24314f",
}


def _money_expr(expr: str) -> str:
    """
    مقدارهای پولی در دیتابیس ×100 ذخیره می‌شوند.
    برای روزنامچه باید مقدار واقعی نمایش داده شود.
    """
    return f"ROUND(COALESCE({expr}, 0) / 100.0, 2)"


def _fix_journal_amounts_from_sources():
    """مبالغ اشتباه قبلی را از جدول اصلی دوباره درست می‌کند."""
    try:
        db = get_db()
        fixes = [
            ("transfers", "amount"),
            ("customer_transactions", "amount"),
            ("exchanger_transactions", "amount"),
            ("treasury_transactions", "amount"),
            ("expenses", "amount"),
            ("incomes", "amount"),
        ]
        for table, col in fixes:
            try:
                db.execute(f"""
                    UPDATE smart_journal
                    SET amount = (
                        SELECT ROUND(COALESCE({table}.{col}, 0) / 100.0, 2)
                        FROM {table}
                        WHERE {table}.id = smart_journal.source_id
                    )
                    WHERE source_table = ?
                      AND EXISTS (
                          SELECT 1 FROM {table}
                          WHERE {table}.id = smart_journal.source_id
                      )
                """, (table,))
            except Exception:
                pass
        try:
            db.commit()
        except Exception:
            pass
    except Exception:
        pass


def ensure_journal_system():
    """ساخت کامل روزنامچه و وصل کردن تریگرهای خودکار."""
    db = get_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS smart_journal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            journal_no TEXT UNIQUE,
            action TEXT NOT NULL,
            person TEXT,
            currency TEXT,
            amount REAL DEFAULT 0,
            result TEXT DEFAULT 'موفق',
            description TEXT,
            source_table TEXT,
            source_id INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute("CREATE INDEX IF NOT EXISTS idx_smart_journal_created ON smart_journal(created_at)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_smart_journal_action ON smart_journal(action)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_smart_journal_source ON smart_journal(source_table, source_id)")

    # تریگرهای قدیمی مبلغ خام را ثبت کرده‌اند؛ هر بار روزنامچه باز شود بازسازی می‌شوند.
    for _trg in [
        "trg_journal_transfer_insert",
        "trg_journal_customer_transaction_insert",
        "trg_journal_exchanger_transaction_insert",
        "trg_journal_treasury_transaction_insert",
        "trg_journal_expense_insert",
        "trg_journal_income_insert",
    ]:
        try:
            db.execute(f"DROP TRIGGER IF EXISTS {_trg}")
        except Exception:
            pass


    # شماره خودکار
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_smart_journal_no
        AFTER INSERT ON smart_journal
        WHEN NEW.journal_no IS NULL OR NEW.journal_no = ''
        BEGIN
            UPDATE smart_journal
            SET journal_no = 'JV-' || printf('%06d', NEW.id)
            WHERE id = NEW.id;
        END;
    """)

    # مشتری
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_customer_insert
        AFTER INSERT ON customers
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                ('ثبت مشتری', NEW.full_name, '', 0, 'موفق',
                 'مشتری جدید ثبت شد: ' || IFNULL(NEW.customer_code, ''),
                 'customers', NEW.id);
        END;
    """)

    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_customer_update
        AFTER UPDATE ON customers
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                ('ویرایش مشتری', NEW.full_name, '', 0, 'موفق',
                 'اطلاعات مشتری ویرایش شد',
                 'customers', NEW.id);
        END;
    """)

    # صراف
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_exchanger_insert
        AFTER INSERT ON exchangers
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                ('ثبت صراف', NEW.full_name, '', 0, 'موفق',
                 'صراف جدید ثبت شد: ' || IFNULL(NEW.exchanger_code, ''),
                 'exchangers', NEW.id);
        END;
    """)

    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_exchanger_update
        AFTER UPDATE ON exchangers
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                ('ویرایش صراف', NEW.full_name, '', 0, 'موفق',
                 'اطلاعات صراف ویرایش شد',
                 'exchangers', NEW.id);
        END;
    """)

    # حواله
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_transfer_insert
        AFTER INSERT ON transfers
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                (
                    CASE
                        WHEN NEW.transfer_type = 'incoming' OR NEW.transfer_type = 'ورودی'
                        THEN 'حواله ورودی'
                        WHEN NEW.transfer_type = 'outgoing' OR NEW.transfer_type = 'خروجی'
                        THEN 'حواله خروجی'
                        ELSE 'ثبت حواله'
                    END,
                    COALESCE(
                        (SELECT full_name FROM customers WHERE id = NEW.customer_id),
                        (SELECT full_name FROM exchangers WHERE id = NEW.exchanger_id),
                        NEW.sender,
                        NEW.receiver,
                        ''
                    ),
                    COALESCE((SELECT code FROM currencies WHERE id = NEW.currency_id), ''),
                    ROUND(COALESCE(NEW.amount, 0) / 100.0, 2),
                    NEW.status,
                    'شماره حواله: ' || IFNULL(NEW.transfer_number, '') ||
                    ' | فرستنده: ' || IFNULL(NEW.sender, '') ||
                    ' | گیرنده: ' || IFNULL(NEW.receiver, '') ||
                    ' | مقصد: ' || IFNULL(NEW.destination, ''),
                    'transfers',
                    NEW.id
                );
        END;
    """)

    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_transfer_update
        AFTER UPDATE ON transfers
        WHEN OLD.status != NEW.status
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                (
                    'تغییر وضعیت حواله',
                    COALESCE(
                        (SELECT full_name FROM customers WHERE id = NEW.customer_id),
                        (SELECT full_name FROM exchangers WHERE id = NEW.exchanger_id),
                        NEW.sender,
                        NEW.receiver,
                        ''
                    ),
                    COALESCE((SELECT code FROM currencies WHERE id = NEW.currency_id), ''),
                    ROUND(COALESCE(NEW.amount, 0) / 100.0, 2),
                    NEW.status,
                    'وضعیت حواله از ' || IFNULL(OLD.status, '') || ' به ' || IFNULL(NEW.status, '') || ' تغییر کرد',
                    'transfers',
                    NEW.id
                );
        END;
    """)

    # تراکنش مشتری
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_customer_transaction_insert
        AFTER INSERT ON customer_transactions
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                (
                    'تراکنش مشتری',
                    COALESCE((SELECT full_name FROM customers WHERE id = NEW.customer_id), ''),
                    COALESCE((SELECT code FROM currencies WHERE id = NEW.currency_id), ''),
                    ROUND(COALESCE(NEW.amount, 0) / 100.0, 2),
                    'موفق',
                    IFNULL(NEW.transaction_type, '') || ' | ' || IFNULL(NEW.description, ''),
                    'customer_transactions',
                    NEW.id
                );
        END;
    """)

    # تراکنش صراف
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_exchanger_transaction_insert
        AFTER INSERT ON exchanger_transactions
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                (
                    'تراکنش صراف',
                    COALESCE((SELECT full_name FROM exchangers WHERE id = NEW.exchanger_id), ''),
                    COALESCE((SELECT code FROM currencies WHERE id = NEW.currency_id), ''),
                    ROUND(COALESCE(NEW.amount, 0) / 100.0, 2),
                    'موفق',
                    IFNULL(NEW.transaction_type, '') || ' | کمیشن: ' || IFNULL(NEW.commission, 0) || ' | ' || IFNULL(NEW.description, ''),
                    'exchanger_transactions',
                    NEW.id
                );
        END;
    """)

    # صندوق
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_treasury_transaction_insert
        AFTER INSERT ON treasury_transactions
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                (
                    CASE
                        WHEN NEW.operation = 'deposit' OR NEW.operation = 'واریز'
                        THEN 'واریز صندوق'
                        WHEN NEW.operation = 'withdraw' OR NEW.operation = 'برداشت'
                        THEN 'برداشت صندوق'
                        WHEN NEW.operation = 'correction' OR NEW.operation = 'اصلاح'
                        THEN 'اصلاح صندوق'
                        ELSE 'تراکنش صندوق'
                    END,
                    '',
                    COALESCE((SELECT code FROM currencies WHERE id = NEW.currency_id), ''),
                    ROUND(COALESCE(NEW.amount, 0) / 100.0, 2),
                    'موفق',
                    IFNULL(NEW.description, '') || ' | شماره مرجع: ' || IFNULL(NEW.reference_no, ''),
                    'treasury_transactions',
                    NEW.id
                );
        END;
    """)

    # یادداشت سریع
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_quick_note_insert
        AFTER INSERT ON quick_notes
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                ('ثبت یادداشت', 'Admin', '', 0, 'موفق',
                 'یادداشت جدید ثبت شد: ' || IFNULL(NEW.title, ''),
                 'quick_notes', NEW.id);
        END;
    """)

    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_quick_note_update
        AFTER UPDATE ON quick_notes
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                ('ویرایش یادداشت', 'Admin', '', 0, 'موفق',
                 'یادداشت ویرایش شد: ' || IFNULL(NEW.title, ''),
                 'quick_notes', NEW.id);
        END;
    """)

    # نرخ ارز
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_exchange_rate_update
        AFTER UPDATE ON exchange_rates
        WHEN OLD.rate != NEW.rate
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                (
                    'تغییر نرخ ارز',
                    '',
                    COALESCE((SELECT code FROM currencies WHERE id = NEW.currency_id), ''),
                    NEW.rate,
                    'موفق',
                    'نرخ از ' || OLD.rate || ' به ' || NEW.rate || ' تغییر کرد',
                    'exchange_rates',
                    NEW.id
                );
        END;
    """)

    # تنظیمات
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_journal_settings_update
        AFTER UPDATE ON settings
        BEGIN
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES
                ('تنظیمات', 'Admin', '', 0, 'موفق',
                 'تنظیمات سیستم تغییر کرد',
                 'settings', NEW.id);
        END;
    """)

    try:
        db.commit()
    except Exception:
        pass


def add_journal(action, person="", currency="", amount=0, result="موفق", description="", source_table="", source_id=None):
    """ثبت دستی رویداد در روزنامچه؛ برای استفاده در صفحات دیگر."""
    try:
        ensure_journal_system()
        db = get_db()
        db.execute("""
            INSERT INTO smart_journal
                (action, person, currency, amount, result, description, source_table, source_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            action,
            person,
            currency,
            float(amount or 0),
            result,
            description,
            source_table,
            source_id,
        ))
        try:
            db.commit()
        except Exception:
            pass
    except Exception:
        pass


def sync_old_data_to_journal():
    """اطلاعاتی که قبل از فعال شدن روزنامچه ثبت شده بودند را یک بار وارد روزنامچه می‌کند."""
    ensure_journal_system()
    db = get_db()

    statements = [
        # مشتریان قدیمی
        """
        INSERT INTO smart_journal (action, person, currency, amount, result, description, source_table, source_id, created_at)
        SELECT 'ثبت مشتری', full_name, '', 0, 'موفق',
               'مشتری قبلاً ثبت شده: ' || IFNULL(customer_code, ''),
               'customers', id, created_at
        FROM customers c
        WHERE NOT EXISTS (
            SELECT 1 FROM smart_journal j
            WHERE j.source_table = 'customers' AND j.source_id = c.id AND j.action = 'ثبت مشتری'
        )
        """,
        # صرافان قدیمی
        """
        INSERT INTO smart_journal (action, person, currency, amount, result, description, source_table, source_id, created_at)
        SELECT 'ثبت صراف', full_name, '', 0, 'موفق',
               'صراف قبلاً ثبت شده: ' || IFNULL(exchanger_code, ''),
               'exchangers', id, created_at
        FROM exchangers e
        WHERE NOT EXISTS (
            SELECT 1 FROM smart_journal j
            WHERE j.source_table = 'exchangers' AND j.source_id = e.id AND j.action = 'ثبت صراف'
        )
        """,
        # حواله‌های قدیمی
        """
        INSERT INTO smart_journal (action, person, currency, amount, result, description, source_table, source_id, created_at)
        SELECT
            CASE
                WHEN t.transfer_type = 'incoming' OR t.transfer_type = 'ورودی' THEN 'حواله ورودی'
                WHEN t.transfer_type = 'outgoing' OR t.transfer_type = 'خروجی' THEN 'حواله خروجی'
                ELSE 'ثبت حواله'
            END,
            COALESCE(c.full_name, e.full_name, t.sender, t.receiver, ''),
            COALESCE(cur.code, ''),
            ROUND(COALESCE(t.amount, 0) / 100.0, 2),
            t.status,
            'شماره حواله: ' || IFNULL(t.transfer_number, '') ||
            ' | فرستنده: ' || IFNULL(t.sender, '') ||
            ' | گیرنده: ' || IFNULL(t.receiver, '') ||
            ' | مقصد: ' || IFNULL(t.destination, ''),
            'transfers',
            t.id,
            t.created_at
        FROM transfers t
        LEFT JOIN customers c ON c.id = t.customer_id
        LEFT JOIN exchangers e ON e.id = t.exchanger_id
        LEFT JOIN currencies cur ON cur.id = t.currency_id
        WHERE NOT EXISTS (
            SELECT 1 FROM smart_journal j
            WHERE j.source_table = 'transfers' AND j.source_id = t.id
        )
        """,
        # تراکنش‌های صندوق قدیمی
        """
        INSERT INTO smart_journal (action, person, currency, amount, result, description, source_table, source_id, created_at)
        SELECT
            CASE
                WHEN tt.operation = 'deposit' OR tt.operation = 'واریز' THEN 'واریز صندوق'
                WHEN tt.operation = 'withdraw' OR tt.operation = 'برداشت' THEN 'برداشت صندوق'
                WHEN tt.operation = 'correction' OR tt.operation = 'اصلاح' THEN 'اصلاح صندوق'
                ELSE 'تراکنش صندوق'
            END,
            '',
            COALESCE(c.code, ''),
            ROUND(COALESCE(tt.amount, 0) / 100.0, 2),
            'موفق',
            IFNULL(tt.description, '') || ' | شماره مرجع: ' || IFNULL(tt.reference_no, ''),
            'treasury_transactions',
            tt.id,
            tt.created_at
        FROM treasury_transactions tt
        LEFT JOIN currencies c ON c.id = tt.currency_id
        WHERE NOT EXISTS (
            SELECT 1 FROM smart_journal j
            WHERE j.source_table = 'treasury_transactions' AND j.source_id = tt.id
        )
        """,
        # یادداشت‌های قدیمی
        """
        INSERT INTO smart_journal (action, person, currency, amount, result, description, source_table, source_id, created_at)
        SELECT 'ثبت یادداشت', 'Admin', '', 0, 'موفق',
               'یادداشت قبلاً ثبت شده: ' || IFNULL(title, ''),
               'quick_notes', id, created_at
        FROM quick_notes n
        WHERE NOT EXISTS (
            SELECT 1 FROM smart_journal j
            WHERE j.source_table = 'quick_notes' AND j.source_id = n.id
        )
        """,
    ]

    for sql in statements:
        try:
            db.execute(sql)
        except Exception:
            pass

    try:
        db.commit()
    except Exception:
        pass


class JournalPage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS["bg"])
        ensure_journal_system()
        self.rows = []
        self._create_widgets()
        self.refresh()

    def _create_widgets(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(20, 10))

        ctk.CTkLabel(
            header,
            text="📒 روزنامچه هوشمند",
            font=("Arial", 28, "bold"),
            text_color=COLORS["gold"],
        ).pack(side="left")

        btns = ctk.CTkFrame(header, fg_color="transparent")
        btns.pack(side="right")

        ctk.CTkButton(
            btns,
            text="🛠 اصلاح مبالغ",
            command=self.fix_amounts_and_refresh,
            width=135,
            height=42,
            font=("Arial", 13, "bold"),
            fg_color=COLORS["red"],
            hover_color="#dc2626",
            corner_radius=12,
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            btns,
            text="🔁 همگام‌سازی قبلی‌ها",
            command=self.sync_and_refresh,
            width=170,
            height=42,
            font=("Arial", 13, "bold"),
            fg_color=COLORS["orange"],
            hover_color="#d97706",
            corner_radius=12,
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            btns,
            text="🔄 بروزرسانی",
            command=self.refresh,
            width=130,
            height=42,
            font=("Arial", 13, "bold"),
            fg_color=COLORS["blue"],
            hover_color="#1d4ed8",
            corner_radius=12,
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            btns,
            text="📄 خروجی TXT",
            command=self.export_txt,
            width=130,
            height=42,
            font=("Arial", 13, "bold"),
            fg_color=COLORS["green"],
            hover_color="#16a34a",
            corner_radius=12,
        ).pack(side="left", padx=5)

        search_panel = ctk.CTkFrame(
            self,
            fg_color=COLORS["panel"],
            corner_radius=16,
            border_width=1,
            border_color=COLORS["border"],
        )
        search_panel.pack(fill="x", padx=24, pady=(0, 12))

        self.search_entry = ctk.CTkEntry(
            search_panel,
            placeholder_text="جستجو در عملیات، شخص، ارز یا شرح...",
            height=42,
            font=("Arial", 13),
            corner_radius=12,
            justify="right",
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=12, pady=12)
        self.search_entry.bind("<Return>", lambda _e: self.refresh())

        self.action_filter = ctk.CTkComboBox(
            search_panel,
            values=["همه", "ثبت مشتری", "ثبت صراف", "حواله", "صندوق", "تراکنش مشتری", "تراکنش صراف", "یادداشت", "تنظیمات", "ویرایش", "حذف"],
            width=170,
            height=42,
            font=("Arial", 13),
            state="readonly",
        )
        self.action_filter.set("همه")
        self.action_filter.pack(side="right", padx=12, pady=12)

        ctk.CTkButton(
            search_panel,
            text="🔍 جستجو",
            command=self.refresh,
            width=110,
            height=42,
            font=("Arial", 13, "bold"),
            fg_color=COLORS["purple"],
            hover_color="#7e22ce",
            corner_radius=12,
        ).pack(side="right", padx=(0, 12), pady=12)

        table = ctk.CTkFrame(
            self,
            fg_color=COLORS["panel"],
            corner_radius=18,
            border_width=1,
            border_color=COLORS["border"],
        )
        table.pack(fill="both", expand=True, padx=24, pady=(0, 18))

        head = ctk.CTkFrame(table, fg_color="#050814", corner_radius=12, height=46)
        head.pack(fill="x", padx=12, pady=(12, 6))
        head.pack_propagate(False)

        cols = [
            ("شرح", 360),
            ("نتیجه", 90),
            ("مبلغ", 120),
            ("ارز", 70),
            ("شخص", 150),
            ("عملیات", 160),
            ("زمان", 155),
            ("شماره", 105),
        ]
        for title, width in cols:
            ctk.CTkLabel(
                head,
                text=title,
                font=("Arial", 12, "bold"),
                text_color=COLORS["gold"],
                width=width,
                anchor="center",
            ).pack(side="right", padx=3)

        self.body = ctk.CTkScrollableFrame(
            table,
            fg_color="transparent",
            label_text="",
            scrollbar_button_color="#334155",
            scrollbar_button_hover_color=COLORS["gold"],
        )
        self.body.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    def fix_amounts_and_refresh(self):
        try:
            _fix_journal_amounts_from_sources()
            self.refresh()
            messagebox.showinfo("موفقیت", "✅ مبالغ روزنامچه اصلاح شد.")
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در اصلاح مبالغ: {e}")

    def sync_and_refresh(self):
        try:
            sync_old_data_to_journal()
            _fix_journal_amounts_from_sources()
            self.refresh()
            messagebox.showinfo("موفقیت", "✅ اطلاعات قبلی هم وارد روزنامچه شد.")
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در همگام‌سازی: {e}")

    def refresh(self):
        ensure_journal_system()

        for widget in self.body.winfo_children():
            widget.destroy()

        query = """
            SELECT journal_no, created_at, action, person, currency, amount, result, description
            FROM smart_journal
            WHERE 1=1
        """
        params = []

        search = self.search_entry.get().strip() if hasattr(self, "search_entry") else ""
        if search:
            query += """
                AND (
                    journal_no LIKE ? OR action LIKE ? OR person LIKE ?
                    OR currency LIKE ? OR description LIKE ? OR result LIKE ?
                )
            """
            like = f"%{search}%"
            params.extend([like, like, like, like, like, like])

        action = self.action_filter.get() if hasattr(self, "action_filter") else "همه"
        if action and action != "همه":
            query += " AND action LIKE ?"
            params.append(f"%{action}%")

        query += " ORDER BY id DESC LIMIT 700"

        try:
            db = get_db()
            self.rows = db.fetch_all(query, params)
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در خواندن روزنامچه: {e}")
            self.rows = []

        if not self.rows:
            ctk.CTkLabel(
                self.body,
                text="هنوز رویدادی در روزنامچه ثبت نشده است.\nبرای آوردن اطلاعات قبلی، روی «همگام‌سازی قبلی‌ها» بزن.",
                font=("Arial", 15, "bold"),
                text_color=COLORS["muted"],
                justify="center",
            ).pack(pady=80)
            return

        for row in self.rows:
            self._add_row(row)

    def _add_row(self, row):
        item = ctk.CTkFrame(
            self.body,
            fg_color=COLORS["card"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["border"],
            height=54,
        )
        item.pack(fill="x", pady=4)
        item.pack_propagate(False)

        amount = row["amount"] or 0
        amount_text = f"{amount:,.2f}" if amount else "-"

        values = [
            (row["description"] or "-", 360, COLORS["muted"]),
            (row["result"] or "-", 90, COLORS["green"]),
            (amount_text, 120, COLORS["green"] if amount >= 0 else COLORS["red"]),
            (row["currency"] or "-", 70, COLORS["green"]),
            (row["person"] or "-", 150, COLORS["text"]),
            (row["action"] or "-", 160, COLORS["text"]),
            (str(row["created_at"] or "-")[:19], 155, COLORS["muted"]),
            (row["journal_no"] or "-", 105, COLORS["gold"]),
        ]

        for text, width, color in values:
            ctk.CTkLabel(
                item,
                text=str(text),
                font=("Arial", 11, "bold"),
                text_color=color,
                width=width,
                anchor="center",
            ).pack(side="right", padx=3)

    def export_txt(self):
        if not self.rows:
            messagebox.showwarning("خالی", "برای خروجی گرفتن، اول روزنامچه را بروزرسانی کن.")
            return

        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            initialfile=f"journal_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
        )
        if not path:
            return

        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("روزنامچه هوشمند\n")
                f.write("=" * 80 + "\n")
                for row in self.rows:
                    f.write(
                        f"{row['journal_no']} | {row['created_at']} | {row['action']} | "
                        f"{row['person'] or '-'} | {row['currency'] or '-'} | "
                        f"{row['amount'] or 0} | {row['result']} | {row['description'] or ''}\n"
                    )
            messagebox.showinfo("موفقیت", f"فایل ذخیره شد:\n{path}")
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در ذخیره فایل: {e}")
