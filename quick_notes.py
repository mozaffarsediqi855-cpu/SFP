# views/quick_notes.py
# ============================================================
# یادداشت سریع - نسخه عملیاتی کامل
# ذخیره، ویرایش، حذف، جستجو، سنجاق و وضعیت
# ============================================================

import customtkinter as ctk
from tkinter import messagebox
from datetime import datetime
from pathlib import Path
import sys

if str(Path(__file__).parent.parent) not in sys.path:
    sys.path.append(str(Path(__file__).parent.parent))

from db.database import get_db

try:
    from views.journal import add_journal
except Exception:
    def add_journal(*args, **kwargs):
        pass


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


def ensure_notes_table():
    db = get_db()
    db.execute("""
        CREATE TABLE IF NOT EXISTS quick_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            note TEXT NOT NULL,
            status TEXT DEFAULT 'عادی',
            is_pinned INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_quick_notes_status ON quick_notes(status)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_quick_notes_pinned ON quick_notes(is_pinned)")
    try:
        db.commit()
    except Exception:
        pass


class QuickNotesPage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS["bg"])
        self.parent = parent
        self.selected_note_id = None
        ensure_notes_table()
        self._create_widgets()
        self.refresh()

    def _create_widgets(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(20, 10))

        ctk.CTkLabel(
            header,
            text="📝 یادداشت سریع",
            font=("Arial", 28, "bold"),
            text_color=COLORS["gold"],
        ).pack(side="left")

        header_buttons = ctk.CTkFrame(header, fg_color="transparent")
        header_buttons.pack(side="right")

        ctk.CTkButton(
            header_buttons,
            text="🔄 بروزرسانی",
            command=self.refresh,
            width=130,
            height=42,
            font=("Arial", 13, "bold"),
            fg_color=COLORS["purple"],
            hover_color="#7e22ce",
            corner_radius=12,
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            header_buttons,
            text="➕ یادداشت جدید",
            command=self.clear_form,
            width=150,
            height=42,
            font=("Arial", 13, "bold"),
            fg_color=COLORS["blue"],
            hover_color="#1d4ed8",
            corner_radius=12,
        ).pack(side="left", padx=5)

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        main.grid_columnconfigure(0, weight=2)
        main.grid_columnconfigure(1, weight=3)
        main.grid_rowconfigure(0, weight=1)

        # فرم سمت چپ
        self.form = ctk.CTkFrame(
            main,
            fg_color=COLORS["panel"],
            corner_radius=18,
            border_width=1,
            border_color=COLORS["border"],
        )
        self.form.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        ctk.CTkLabel(
            self.form,
            text="ثبت / ویرایش یادداشت",
            font=("Arial", 20, "bold"),
            text_color=COLORS["gold"],
        ).pack(anchor="e", padx=18, pady=(18, 10))

        ctk.CTkLabel(
            self.form,
            text="عنوان:",
            font=("Arial", 12, "bold"),
            text_color=COLORS["muted"],
        ).pack(anchor="e", padx=18)

        self.title_entry = ctk.CTkEntry(
            self.form,
            height=42,
            font=("Arial", 13),
            corner_radius=12,
            justify="right",
        )
        self.title_entry.pack(fill="x", padx=18, pady=(4, 12))

        ctk.CTkLabel(
            self.form,
            text="یادداشت:",
            font=("Arial", 12, "bold"),
            text_color=COLORS["muted"],
        ).pack(anchor="e", padx=18)

        self.note_text = ctk.CTkTextbox(
            self.form,
            height=170,
            font=("Arial", 13),
            corner_radius=12,
        )
        self.note_text.pack(fill="x", padx=18, pady=(4, 12))

        ctk.CTkLabel(
            self.form,
            text="وضعیت:",
            font=("Arial", 12, "bold"),
            text_color=COLORS["muted"],
        ).pack(anchor="e", padx=18)

        self.status_combo = ctk.CTkComboBox(
            self.form,
            values=["عادی", "در حال انجام", "فوری", "انجام شد"],
            height=42,
            font=("Arial", 13),
            state="readonly",
        )
        self.status_combo.set("عادی")
        self.status_combo.pack(fill="x", padx=18, pady=(4, 12))

        self.pin_var = ctk.IntVar(value=0)
        ctk.CTkCheckBox(
            self.form,
            text="📌 سنجاق شود",
            variable=self.pin_var,
            font=("Arial", 13, "bold"),
            text_color=COLORS["text"],
            fg_color=COLORS["gold"],
            hover_color="#d4af37",
        ).pack(anchor="e", padx=18, pady=(0, 12))

        btn_row = ctk.CTkFrame(self.form, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=(0, 18))

        ctk.CTkButton(
            btn_row,
            text="💾 ذخیره",
            command=self.save_note,
            height=42,
            font=("Arial", 13, "bold"),
            fg_color=COLORS["green"],
            hover_color="#16a34a",
            corner_radius=12,
        ).pack(side="right", fill="x", expand=True, padx=(5, 0))

        ctk.CTkButton(
            btn_row,
            text="🗑 حذف",
            command=self.delete_note,
            height=42,
            font=("Arial", 13, "bold"),
            fg_color=COLORS["red"],
            hover_color="#dc2626",
            corner_radius=12,
        ).pack(side="right", fill="x", expand=True, padx=(0, 5))

        ctk.CTkButton(
            self.form,
            text="پاک کردن فرم",
            command=self.clear_form,
            height=38,
            font=("Arial", 12, "bold"),
            fg_color="#475569",
            hover_color="#334155",
            corner_radius=12,
        ).pack(fill="x", padx=18, pady=(0, 18))

        # لیست سمت راست
        list_panel = ctk.CTkFrame(
            main,
            fg_color=COLORS["panel"],
            corner_radius=18,
            border_width=1,
            border_color=COLORS["border"],
        )
        list_panel.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        top = ctk.CTkFrame(list_panel, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(16, 8))

        self.search_entry = ctk.CTkEntry(
            top,
            placeholder_text="جستجوی یادداشت...",
            height=40,
            font=("Arial", 13),
            corner_radius=12,
            justify="right",
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.search_entry.bind("<Return>", lambda _e: self.refresh())

        ctk.CTkButton(
            top,
            text="🔍",
            command=self.refresh,
            width=52,
            height=40,
            fg_color=COLORS["purple"],
            hover_color="#7e22ce",
            corner_radius=12,
        ).pack(side="right")

        self.notes_body = ctk.CTkScrollableFrame(
            list_panel,
            fg_color="transparent",
            label_text="",
            scrollbar_button_color="#334155",
            scrollbar_button_hover_color=COLORS["gold"],
        )
        self.notes_body.pack(fill="both", expand=True, padx=16, pady=(0, 16))

    def refresh(self):
        ensure_notes_table()

        for widget in self.notes_body.winfo_children():
            widget.destroy()

        search = self.search_entry.get().strip() if hasattr(self, "search_entry") else ""
        query = "SELECT * FROM quick_notes WHERE 1=1"
        params = []

        if search:
            query += " AND (title LIKE ? OR note LIKE ? OR status LIKE ?)"
            like = f"%{search}%"
            params.extend([like, like, like])

        query += " ORDER BY is_pinned DESC, id DESC"

        try:
            db = get_db()
            rows = db.fetch_all(query, params)
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در خواندن یادداشت‌ها: {e}")
            rows = []

        if not rows:
            ctk.CTkLabel(
                self.notes_body,
                text="هنوز یادداشتی ثبت نشده است.",
                font=("Arial", 15, "bold"),
                text_color=COLORS["muted"],
            ).pack(pady=80)
            return

        for row in rows:
            self._add_note_card(row)

    def _add_note_card(self, row):
        status = row["status"] or "عادی"
        color = {
            "عادی": COLORS["blue"],
            "در حال انجام": COLORS["orange"],
            "فوری": COLORS["red"],
            "انجام شد": COLORS["green"],
        }.get(status, COLORS["blue"])

        card = ctk.CTkFrame(
            self.notes_body,
            fg_color=COLORS["card"],
            corner_radius=14,
            border_width=1,
            border_color=color if row["is_pinned"] else COLORS["border"],
        )
        card.pack(fill="x", pady=6)

        title = row["title"] or "بدون عنوان"
        pin = "📌 " if row["is_pinned"] else ""

        title_label = ctk.CTkLabel(
            card,
            text=f"{pin}{title}",
            font=("Arial", 15, "bold"),
            text_color=COLORS["gold"] if row["is_pinned"] else COLORS["text"],
        )
        title_label.pack(anchor="e", padx=12, pady=(10, 2))

        preview = (row["note"] or "").strip()
        if len(preview) > 160:
            preview = preview[:160] + "..."

        note_label = ctk.CTkLabel(
            card,
            text=preview,
            font=("Arial", 12),
            text_color=COLORS["muted"],
            wraplength=560,
            justify="right",
        )
        note_label.pack(anchor="e", padx=12, pady=(0, 8))

        bottom = ctk.CTkFrame(card, fg_color="transparent")
        bottom.pack(fill="x", padx=12, pady=(0, 10))

        status_label = ctk.CTkLabel(
            bottom,
            text=status,
            font=("Arial", 11, "bold"),
            text_color=color,
        )
        status_label.pack(side="right")

        date_label = ctk.CTkLabel(
            bottom,
            text=row["updated_at"] or row["created_at"],
            font=("Arial", 10),
            text_color=COLORS["muted"],
        )
        date_label.pack(side="left")

        # کلیک روی کارت برای ویرایش
        widgets = [card, title_label, note_label, bottom, status_label, date_label]
        for w in widgets:
            w.bind("<Button-1>", lambda _e, r=row: self.load_note(r))
            w.configure(cursor="hand2")

    def load_note(self, row):
        self.selected_note_id = row["id"]
        self.title_entry.delete(0, "end")
        self.title_entry.insert(0, row["title"] or "")
        self.note_text.delete("1.0", "end")
        self.note_text.insert("1.0", row["note"] or "")
        self.status_combo.set(row["status"] or "عادی")
        self.pin_var.set(int(row["is_pinned"] or 0))

    def clear_form(self):
        self.selected_note_id = None
        self.title_entry.delete(0, "end")
        self.note_text.delete("1.0", "end")
        self.status_combo.set("عادی")
        self.pin_var.set(0)

    def save_note(self):
        title = self.title_entry.get().strip()
        note = self.note_text.get("1.0", "end").strip()
        status = self.status_combo.get() or "عادی"
        is_pinned = int(self.pin_var.get())

        if not note:
            messagebox.showerror("خطا", "متن یادداشت خالی است.")
            return

        try:
            ensure_notes_table()
            db = get_db()

            if self.selected_note_id:
                db.execute("""
                    UPDATE quick_notes
                    SET title = ?, note = ?, status = ?, is_pinned = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (title, note, status, is_pinned, self.selected_note_id))

                add_journal(
                    action="ویرایش یادداشت",
                    person="Admin",
                    result="موفق",
                    description=f"یادداشت ویرایش شد: {title or note[:30]}",
                    source_table="quick_notes",
                    source_id=self.selected_note_id,
                )
            else:
                cursor = db.execute("""
                    INSERT INTO quick_notes (title, note, status, is_pinned)
                    VALUES (?, ?, ?, ?)
                """, (title, note, status, is_pinned))
                new_id = cursor.lastrowid
                try:
                    cursor.close()
                except Exception:
                    pass

                add_journal(
                    action="ثبت یادداشت",
                    person="Admin",
                    result="موفق",
                    description=f"یادداشت جدید ثبت شد: {title or note[:30]}",
                    source_table="quick_notes",
                    source_id=new_id,
                )

            try:
                db.commit()
            except Exception:
                pass

            self.clear_form()
            self.refresh()
            messagebox.showinfo("موفقیت", "✅ یادداشت ذخیره شد.")

        except Exception as e:
            messagebox.showerror("خطا", f"خطا در ذخیره یادداشت: {e}")

    def delete_note(self):
        if not self.selected_note_id:
            messagebox.showwarning("انتخاب نشده", "اول یک یادداشت را انتخاب کن.")
            return

        if not messagebox.askyesno("حذف", "آیا از حذف این یادداشت مطمئن هستی؟"):
            return

        try:
            note_id = self.selected_note_id
            title = self.title_entry.get().strip()
            db = get_db()
            db.execute("DELETE FROM quick_notes WHERE id = ?", (note_id,))

            add_journal(
                action="حذف یادداشت",
                person="Admin",
                result="موفق",
                description=f"یادداشت حذف شد: {title or note_id}",
                source_table="quick_notes",
                source_id=note_id,
            )

            try:
                db.commit()
            except Exception:
                pass

            self.clear_form()
            self.refresh()
            messagebox.showinfo("موفقیت", "✅ یادداشت حذف شد.")

        except Exception as e:
            messagebox.showerror("خطا", f"خطا در حذف یادداشت: {e}")
