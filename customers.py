# views/customers.py
# ============================================================
# صفحه مدیریت مشتریان - نسخه دو صفحه‌ای لوکس
# لیست مشتریان جدا، صفحه جزئیات مشتری جدا برای اسکرین‌شات و گزارش
# ============================================================

from __future__ import annotations

import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from tkinter import messagebox, filedialog
from typing import Any, Dict, List, Optional, Callable
import json
import shutil

import customtkinter as ctk

try:
    from PIL import Image
except Exception:
    Image = None

if str(Path(__file__).parent.parent) not in sys.path:
    sys.path.append(str(Path(__file__).parent.parent))

from db.models import Customer, Currency


BG = "#11111f"
PANEL = "#151c35"
PANEL_2 = "#101827"
CARD = "#17182b"
CARD_2 = "#0f1724"
GOLD = "#ffd700"
BLUE = "#2478bd"
GREEN = "#22c55e"
RED = "#ef4444"
TEXT = "#ffffff"
MUTED = "#aab0c0"



def as_dict(row):
    """sqlite3.Row و dict را یکسان می‌کند تا .get همیشه کار کند."""
    if row is None:
        return {}
    if isinstance(row, dict):
        return row
    try:
        return dict(row)
    except Exception:
        return row

def format_number(num) -> str:
    try:
        if num is None:
            return "0.00"
        if isinstance(num, Decimal):
            num = float(num)
        return f"{float(num):,.2f}"
    except Exception:
        return "0.00"


def parse_number(text: str) -> float:
    try:
        if not text or not text.strip():
            return 0.0
        return float(text.replace(",", "").strip())
    except Exception:
        return 0.0


def decimal_to_float(value) -> float:
    try:
        if isinstance(value, Decimal):
            return float(value)
        return float(value or 0)
    except Exception:
        return 0.0


def short_text(value: Any, max_len: int = 22) -> str:
    text = str(value or "").strip()
    if len(text) > max_len:
        return text[: max_len - 2] + "…"
    return text



# ============================================================
# تاریخ شمسی و عکس پروفایل
# ============================================================

def jalali_datetime(value: Any = None) -> str:
    text = str(value or "").strip()
    try:
        import jdatetime
        if text:
            dt = datetime.fromisoformat(text.replace("Z", "").split(".")[0])
        else:
            dt = datetime.now()
        jdt = jdatetime.datetime.fromgregorian(datetime=dt)
        return jdt.strftime("%Y/%m/%d %H:%M")
    except Exception:
        return text[:16] if text else datetime.now().strftime("%Y-%m-%d %H:%M")


def jalali_to_gregorian_str(value: str) -> Optional[str]:
    """
    تبدیل رشته تاریخ شمسی (مثال: 1405/04/14 10:34 یا 1405-04-14) به فرمت
    میلادی "YYYY-MM-DD HH:MM:SS" برای ذخیره در دیتابیس.
    اگر مقدار خالی باشد None برمی‌گرداند (یعنی تغییری اعمال نشود).
    اگر مقدار نامعتبر باشد، ValueError پرتاب می‌شود.
    """
    text = (value or "").strip()
    if not text:
        return None

    import jdatetime

    text = text.replace("-", "/")
    parts = text.split()
    date_part = parts[0]
    time_part = parts[1] if len(parts) > 1 else "00:00"

    date_bits = date_part.split("/")
    if len(date_bits) != 3:
        raise ValueError("فرمت تاریخ باید مثل 1405/04/14 باشد")

    year, month, day = (int(bit) for bit in date_bits)

    time_bits = time_part.split(":")
    hour = int(time_bits[0]) if len(time_bits) > 0 and time_bits[0] else 0
    minute = int(time_bits[1]) if len(time_bits) > 1 and time_bits[1] else 0

    jdt = jdatetime.datetime(year, month, day, hour, minute)
    gdt = jdt.togregorian()
    return gdt.strftime("%Y-%m-%d %H:%M:%S")


class ProfileImageStore:
    def __init__(self, entity_name: str):
        self.root = Path(__file__).resolve().parent.parent
        self.entity_name = entity_name
        self.assets_dir = self.root / "assets" / "profiles" / entity_name
        self.assets_dir.mkdir(parents=True, exist_ok=True)
        self.data_file = self.root / "data" / "profile_images.json"
        self.data_file.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> Dict[str, Any]:
        try:
            if self.data_file.exists():
                return json.loads(self.data_file.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {}

    def _save(self, data: Dict[str, Any]) -> None:
        self.data_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def get(self, record_id: int) -> str:
        data = self._load()
        return str(data.get(self.entity_name, {}).get(str(record_id), ""))

    def set_from_file(self, record_id: int, src_path: str) -> str:
        src = Path(src_path)
        if not src.exists():
            raise FileNotFoundError("فایل عکس پیدا نشد.")

        suffix = src.suffix.lower()
        if suffix not in [".png", ".jpg", ".jpeg", ".webp"]:
            raise ValueError("فقط عکس با فرمت PNG, JPG, JPEG, WEBP مجاز است.")

        dest = self.assets_dir / f"{record_id}{suffix}"
        shutil.copy2(src, dest)

        data = self._load()
        data.setdefault(self.entity_name, {})[str(record_id)] = str(dest)
        self._save(data)
        return str(dest)

    def remove(self, record_id: int) -> None:
        data = self._load()
        path = data.get(self.entity_name, {}).pop(str(record_id), "")
        self._save(data)
        try:
            if path and Path(path).exists():
                Path(path).unlink()
        except Exception:
            pass


_PROFILE_IMAGE_CACHE = {}


def make_ctk_image(path: str, size=(92, 92)):
    """
    ساخت عکس پروفایل دایره‌ای و تمیز.
    عکس crop می‌شود، داخل ماسک دایره‌ای قرار می‌گیرد و مثل عکس چسب‌زده دیده نمی‌شود.
    """
    if not path or Image is None:
        return None

    try:
        p = Path(path)
        if not p.exists():
            return None

        cache_key = (str(p.resolve()), tuple(size), p.stat().st_mtime_ns)
        cached = _PROFILE_IMAGE_CACHE.get(cache_key)
        if cached is not None:
            return cached

        # با thumbnail ابتدا حجم عکس‌های چند مگابایتی کم می‌شود؛ سپس crop انجام می‌شود.
        img = Image.open(p)
        img.thumbnail((max(size) * 3, max(size) * 3), Image.LANCZOS)
        img = img.convert("RGBA")

        # crop مربع از وسط عکس
        w, h = img.size
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        img = img.crop((left, top, left + side, top + side))
        img = img.resize(size, Image.LANCZOS)

        # ماسک دایره‌ای
        mask = Image.new("L", size, 0)
        from PIL import ImageDraw
        draw = ImageDraw.Draw(mask)
        draw.ellipse((0, 0, size[0] - 1, size[1] - 1), fill=255)

        output = Image.new("RGBA", size, (0, 0, 0, 0))
        output.paste(img, (0, 0), mask)

        result = ctk.CTkImage(light_image=output, dark_image=output, size=size)
        _PROFILE_IMAGE_CACHE[cache_key] = result

        # جلوگیری از رشد نامحدود حافظه
        if len(_PROFILE_IMAGE_CACHE) > 150:
            oldest_key = next(iter(_PROFILE_IMAGE_CACHE))
            _PROFILE_IMAGE_CACHE.pop(oldest_key, None)

        return result

    except Exception:
        return None


class CustomerCard(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        customer: Dict[str, Any],
        on_select: Callable,
        on_edit: Callable,
        on_delete: Callable,
    ):
        super().__init__(
            parent,
            fg_color=CARD,
            corner_radius=14,
            border_width=1,
            border_color="#30345a",
        )
        self.customer = customer
        self.on_select = on_select
        self.on_edit = on_edit
        self.on_delete = on_delete
        self._create_widgets()

    def _create_widgets(self):
        # کارت فشرده برای نمایش تعداد بیشتر مشتری در یک صفحه
        info_frame = ctk.CTkFrame(self, fg_color="transparent")
        info_frame.pack(side="left", fill="x", expand=True, padx=14, pady=8)

        top_line = ctk.CTkFrame(info_frame, fg_color="transparent")
        top_line.pack(fill="x")

        ctk.CTkLabel(
            top_line,
            text=self.customer["customer_code"],
            font=("Arial", 11, "bold"),
            text_color=GOLD,
        ).pack(side="left")

        ctk.CTkLabel(
            top_line,
            text=self.customer["full_name"],
            font=("Arial", 12, "bold"),
            text_color=TEXT,
        ).pack(side="left", padx=(18, 8))

        ctk.CTkLabel(
            top_line,
            text=f"📞 {self.customer['phone'] or 'نامشخص'}",
            font=("Arial", 11),
            text_color=MUTED,
        ).pack(side="left", padx=10)

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(side="right", padx=10, pady=7)

        ctk.CTkButton(
            btn_frame,
            text="ورود",
            width=76,
            height=30,
            font=("Arial", 11, "bold"),
            fg_color=BLUE,
            hover_color="#1d5f99",
            command=lambda: self.on_select(self.customer),
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            btn_frame,
            text="✏",
            width=38,
            height=30,
            font=("Arial", 12, "bold"),
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            command=lambda: self.on_edit(self.customer),
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            btn_frame,
            text="🗑",
            width=38,
            height=30,
            font=("Arial", 12, "bold"),
            fg_color="#9b0000",
            hover_color="#cc0000",
            command=lambda: self.on_delete(self.customer),
        ).pack(side="left", padx=3)

class CustomersPage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color=BG)
        self.parent = parent
        self.selected_customer: Optional[Dict[str, Any]] = None
        self._customers_cache: List[Dict[str, Any]] = []
        self._is_loading = False
        self._current_view = "list"
        self._render_job = None
        self._render_generation = 0
        self._loaded_once = False
        self.image_store = ProfileImageStore("customers")

        self._show_list_page()

    # ========================================================
    # ابزارهای UI
    # ========================================================

    def _clear(self):
        self._render_generation += 1
        if self._render_job is not None:
            try:
                self.after_cancel(self._render_job)
            except Exception:
                pass
            self._render_job = None

        for widget in self.winfo_children():
            widget.destroy()

    def _panel(self, parent, **kwargs):
        return ctk.CTkFrame(
            parent,
            fg_color=kwargs.pop("fg_color", PANEL),
            corner_radius=kwargs.pop("corner_radius", 18),
            border_width=kwargs.pop("border_width", 1),
            border_color=kwargs.pop("border_color", "#22294a"),
            **kwargs,
        )

    def _gold_title(self, parent, text, size=22):
        return ctk.CTkLabel(
            parent,
            text=text,
            font=("Arial", size, "bold"),
            text_color=GOLD,
        )

    # ========================================================
    # صفحه لیست
    # ========================================================

    def _show_list_page(self):
        self._current_view = "list"
        self._clear()

        # نوار فشرده بالا: عنوان، جستجو، تازه‌سازی و افزودن در یک سطر
        toolbar = self._panel(
            self,
            fg_color=PANEL,
            corner_radius=12,
            border_color="#1e2c50",
        )
        toolbar.pack(fill="x", padx=18, pady=(12, 7))

        self._gold_title(toolbar, "👤 مدیریت مشتریان", 19).pack(
            side="left", padx=(14, 10), pady=9
        )

        self.search_entry = ctk.CTkEntry(
            toolbar,
            placeholder_text="نام، کد یا شماره تماس...",
            height=34,
            width=300,
            fg_color="#252936",
            border_color="#4b5563",
            text_color=TEXT,
        )
        self.search_entry.pack(side="left", padx=6, pady=8)
        self.search_entry.bind("<Return>", lambda _e: self._search_customers())

        ctk.CTkButton(
            toolbar,
            text="جستجو",
            command=self._search_customers,
            width=76,
            height=34,
            fg_color=BLUE,
            hover_color="#1d5f99",
            font=("Arial", 11, "bold"),
        ).pack(side="left", padx=4, pady=8)

        ctk.CTkButton(
            toolbar,
            text="↻",
            command=self._load_customers,
            width=38,
            height=34,
            fg_color="#334155",
            hover_color="#475569",
            font=("Arial", 15, "bold"),
        ).pack(side="left", padx=4, pady=8)

        ctk.CTkButton(
            toolbar,
            text="＋ افزودن مشتری",
            command=self._add_customer,
            font=("Arial", 12, "bold"),
            height=34,
            width=132,
            fg_color=BLUE,
            hover_color="#1d5f99",
            corner_radius=8,
        ).pack(side="right", padx=12, pady=8)

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        list_panel = self._panel(main, corner_radius=14)
        list_panel.pack(fill="both", expand=True)

        self.list_scroll = ctk.CTkScrollableFrame(
            list_panel,
            fg_color="transparent",
            label_text="",
            scrollbar_button_color="#596170",
            scrollbar_button_hover_color="#7a8494",
        )
        self.list_scroll.pack(fill="both", expand=True, padx=10, pady=10)

        # اسکرول امن فقط روی همان لیست؛ بعد از بسته‌شدن صفحه رویداد باقی نمی‌ماند
        def _on_mousewheel(event):
            try:
                if self.list_scroll.winfo_exists():
                    self.list_scroll._parent_canvas.yview_scroll(
                        int(-1 * (event.delta / 120)),
                        "units",
                    )
            except Exception:
                pass

        self.list_scroll.bind("<MouseWheel>", _on_mousewheel)
        try:
            self.list_scroll._parent_canvas.bind("<MouseWheel>", _on_mousewheel)
        except Exception:
            pass

        self._load_customers()

    def _create_search_bar(self):
        search_frame = self._panel(self, fg_color=PANEL, corner_radius=14, border_color="#1e2c50")
        search_frame.pack(fill="x", padx=28, pady=10)

        ctk.CTkLabel(
            search_frame,
            text="🔍 جستجو:",
            font=("Arial", 14, "bold"),
            text_color=TEXT,
        ).pack(side="left", padx=(18, 8), pady=12)

        self.search_entry = ctk.CTkEntry(
            search_frame,
            placeholder_text="نام، کد مشتری یا شماره تماس...",
            height=40,
            width=380,
            fg_color="#303030",
            border_color="#606060",
            text_color=TEXT,
        )
        self.search_entry.pack(side="left", padx=8, pady=12)
        self.search_entry.bind("<Return>", lambda e: self._search_customers())

        ctk.CTkButton(
            search_frame,
            text="جستجو",
            command=self._search_customers,
            width=110,
            height=40,
            fg_color=BLUE,
            hover_color="#1d5f99",
            font=("Arial", 13, "bold"),
        ).pack(side="left", padx=8)

        ctk.CTkButton(
            search_frame,
            text="🔄",
            command=self._load_customers,
            width=52,
            height=40,
            fg_color=BLUE,
            hover_color="#1d5f99",
        ).pack(side="left", padx=4)

    def _load_customers(self, reset=True):
        """
        بازشدن فوری صفحه مشتریان.

        فقط 10 مشتری از دیتابیس خوانده می‌شود و کارت‌ها در بسته‌های کوچک
        ساخته می‌شوند تا رابط کاربری برای 1 تا 3 ثانیه قفل نشود.
        """
        if self._is_loading:
            return

        self._is_loading = True
        self._render_generation += 1
        generation = self._render_generation

        try:
            if reset:
                self._list_offset = 0
                self._list_page_size = 10

                if hasattr(self, "search_entry"):
                    self.search_entry.delete(0, "end")

                for widget in self.list_scroll.winfo_children():
                    widget.destroy()

                self._customers_cache = []

                loading_label = ctk.CTkLabel(
                    self.list_scroll,
                    text="در حال آماده‌سازی فهرست مشتریان...",
                    font=("Arial", 12),
                    text_color=MUTED,
                )
                loading_label.pack(pady=14)
                self.update_idletasks()

            rows = Customer.get_all(
                limit=getattr(self, "_list_page_size", 10),
                offset=getattr(self, "_list_offset", 0),
            )
            total = Customer.count()

            if reset:
                for widget in self.list_scroll.winfo_children():
                    widget.destroy()

            if reset and not rows:
                ctk.CTkLabel(
                    self.list_scroll,
                    text="❌ هیچ مشتری ثبت نشده است",
                    font=("Arial", 15),
                    text_color=MUTED,
                ).pack(pady=30)
                self._loaded_once = True
                return

            rows = [as_dict(row) for row in rows]

            def render_batch(index=0):
                if generation != self._render_generation:
                    return

                batch_end = min(index + 3, len(rows))

                for row in rows[index:batch_end]:
                    self._customers_cache.append(row)
                    CustomerCard(
                        self.list_scroll,
                        row,
                        on_select=self._show_customer_detail_page,
                        on_edit=self._edit_customer,
                        on_delete=self._delete_customer,
                    ).pack(fill="x", padx=4, pady=5)

                if batch_end < len(rows):
                    self._render_job = self.after(
                        12,
                        lambda: render_batch(batch_end),
                    )
                    return

                self._render_job = None
                self._list_offset = getattr(self, "_list_offset", 0) + len(rows)
                self._loaded_once = True

                if self._list_offset < total:
                    ctk.CTkButton(
                        self.list_scroll,
                        text=f"نمایش مشتریان بیشتر  ({self._list_offset} از {total})",
                        command=lambda: self._load_customers(reset=False),
                        height=36,
                        fg_color=BLUE,
                        hover_color="#1d5f99",
                        font=("Arial", 12, "bold"),
                    ).pack(fill="x", padx=14, pady=10)

            render_batch()

        except Exception as e:
            ctk.CTkLabel(
                self.list_scroll,
                text=f"❌ خطا: {str(e)}",
                font=("Arial", 13),
                text_color=RED,
            ).pack(pady=20)
        finally:
            self._is_loading = False

    def _search_customers(self):
        """جستجوی سراسری میان تمام مشتریان فعال، مستقل از صفحه‌بندی لیست."""
        keyword = self.search_entry.get().strip()
        if not keyword:
            self._load_customers(reset=True)
            return

        # هر رندر قبلی را متوقف می‌کنیم تا نتیجه جستجوی جدید با آن مخلوط نشود.
        self._render_generation += 1
        generation = self._render_generation
        if self._render_job is not None:
            try:
                self.after_cancel(self._render_job)
            except Exception:
                pass
            self._render_job = None

        for widget in self.list_scroll.winfo_children():
            widget.destroy()

        try:
            # Customer.search مستقیماً کل جدول مشتریان را در SQLite جستجو می‌کند؛
            # بنابراین نتیجه به 10 مشتری صفحه فعلی محدود نیست.
            rows = [as_dict(row) for row in Customer.search(keyword)]

            if not rows:
                ctk.CTkLabel(
                    self.list_scroll,
                    text="❌ مشتری یافت نشد",
                    font=("Arial", 14),
                    text_color=MUTED,
                ).pack(pady=20)
                return

            ctk.CTkLabel(
                self.list_scroll,
                text=f"{len(rows):,} نتیجه از تمام مشتریان یافت شد",
                font=("Arial", 11, "bold"),
                text_color=GREEN,
            ).pack(anchor="w", padx=8, pady=(2, 8))

            # نتیجه‌ها در بسته‌های کوچک ساخته می‌شوند تا در جستجوهای بزرگ UI قفل نشود.
            def render_batch(index=0):
                if generation != self._render_generation:
                    return

                batch_end = min(index + 20, len(rows))
                for row in rows[index:batch_end]:
                    CustomerCard(
                        self.list_scroll,
                        row,
                        on_select=self._show_customer_detail_page,
                        on_edit=self._edit_customer,
                        on_delete=self._delete_customer,
                    ).pack(fill="x", padx=4, pady=5)

                if batch_end < len(rows):
                    self._render_job = self.after(10, lambda: render_batch(batch_end))
                else:
                    self._render_job = None

            render_batch()

        except Exception as e:
            ctk.CTkLabel(
                self.list_scroll,
                text=f"❌ خطا: {str(e)}",
                font=("Arial", 13),
                text_color=RED,
            ).pack(pady=20)

    def _show_customer_detail_page(self, customer: Dict[str, Any]):
        customer = as_dict(customer)
        self.selected_customer = customer
        self._current_view = "detail"
        self._clear()

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=28, pady=(20, 8))

        ctk.CTkButton(
            header,
            text="⬅ برگشت به لیست",
            command=self._show_list_page,
            font=("Arial", 13, "bold"),
            height=38,
            width=150,
            fg_color="#334155",
            hover_color="#475569",
        ).pack(side="left")

        self._gold_title(header, "👤 پروفایل کامل مشتری", 26).pack(side="right")

        page = ctk.CTkScrollableFrame(self, fg_color="transparent", label_text="")
        page.pack(fill="both", expand=True, padx=28, pady=(8, 20))

        hero = self._panel(page, fg_color="#121a33", corner_radius=24, border_color="#3d4675")
        hero.pack(fill="x", pady=(0, 16))

        top = ctk.CTkFrame(hero, fg_color="transparent")
        top.pack(fill="x", padx=26, pady=22)

        avatar = ctk.CTkFrame(
            top,
            width=150,
            height=170,
            fg_color="transparent",
        )
        avatar.pack(side="left", padx=(0, 18))
        avatar.pack_propagate(False)

        photo_box = ctk.CTkFrame(
            avatar,
            width=136,
            height=136,
            fg_color="#050814",
            corner_radius=68,
            border_width=2,
            border_color=GOLD,
        )
        photo_box.pack(pady=(0, 6))
        photo_box.pack_propagate(False)

        profile_path = self.image_store.get(customer["id"])
        profile_image = make_ctk_image(profile_path, size=(126, 126))
        if profile_image:
            self._profile_image_ref = profile_image
            ctk.CTkLabel(photo_box, text="", image=profile_image).pack(expand=True)
        else:
            ctk.CTkLabel(
                photo_box,
                text="👤",
                font=("Arial", 34, "bold"),
                text_color=GOLD,
            ).pack(expand=True)

        ctk.CTkButton(
            avatar,
            text="📷 عکس",
            command=lambda: self._change_profile_image(customer),
            width=120,
            height=30,
            fg_color=BLUE,
            hover_color="#1d5f99",
            font=("Arial", 11, "bold"),
        ).pack()

        info = ctk.CTkFrame(top, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            info,
            text=customer["full_name"],
            font=("Arial", 30, "bold"),
            text_color=TEXT,
        ).pack(anchor="w")

        ctk.CTkLabel(
            info,
            text=f"{customer['customer_code']}  •  {'فعال' if customer['is_active'] else 'غیرفعال'}",
            font=("Arial", 15, "bold"),
            text_color=GOLD,
        ).pack(anchor="w", pady=(8, 0))

        action_top = ctk.CTkFrame(top, fg_color="transparent")
        action_top.pack(side="right")

        ctk.CTkButton(
            action_top,
            text="✏ ویرایش",
            command=lambda: self._edit_customer(customer),
            width=110,
            height=38,
            fg_color=BLUE,
            hover_color="#1d5f99",
            font=("Arial", 13, "bold"),
        ).pack(pady=4)

        ctk.CTkButton(
            action_top,
            text="🗑 حذف",
            command=lambda: self._delete_customer(customer),
            width=110,
            height=38,
            fg_color="#9b0000",
            hover_color="#cc0000",
            font=("Arial", 13, "bold"),
        ).pack(pady=4)

        info_grid = ctk.CTkFrame(hero, fg_color="transparent")
        info_grid.pack(fill="x", padx=26, pady=(0, 20))
        for i in range(4):
            info_grid.grid_columnconfigure(i, weight=1)

        self._info_box(info_grid, "📞 تلفن", customer["phone"] or "ندارد", 0, 0)
        self._info_box(info_grid, "📍 آدرس", customer["address"] or "ندارد", 0, 1)
        self._info_box(info_grid, "📅 تاریخ ثبت", jalali_datetime(customer["created_at"]), 0, 2)
        self._info_box(info_grid, "📝 یادداشت", customer["notes"] or "ندارد", 0, 3)

        self._gold_title(page, "💰 موجودی ارزها", 22).pack(anchor="e", pady=(8, 10))

        balances_panel = self._panel(page, fg_color="#101827", corner_radius=20, border_color="#253257")
        balances_panel.pack(fill="x", pady=(0, 16))

        balances_grid = ctk.CTkFrame(balances_panel, fg_color="transparent")
        balances_grid.pack(fill="x", padx=20, pady=18)

        balances = Customer.get_all_balances(customer["id"])
        if not balances:
            ctk.CTkLabel(
                balances_grid,
                text="هیچ موجودی ثبت نشده است",
                font=("Arial", 15),
                text_color=MUTED,
            ).pack(pady=20)
        else:
            for i in range(3):
                balances_grid.grid_columnconfigure(i, weight=1)
            row = col = 0
            for b in balances:
                self._balance_card(
                    balances_grid,
                    code=b["code"],
                    name=b["name"],
                    symbol=b.get("symbol") or "",
                    amount=decimal_to_float(b["balance"]),
                    row=row,
                    col=col,
                )
                col += 1
                if col >= 3:
                    col = 0
                    row += 1

        actions = self._panel(page, fg_color="#121a33", corner_radius=20, border_color="#253257")
        actions.pack(fill="x", pady=(0, 16))

        ctk.CTkButton(
            actions,
            text="➕ حساب به واریز",
            command=lambda: self._deposit_to_customer(customer),
            width=210,
            height=54,
            fg_color=GREEN,
            hover_color="#16a34a",
            font=("Arial", 16, "bold"),
        ).pack(side="left", expand=True, padx=12, pady=18)

        ctk.CTkButton(
            actions,
            text="➖ حساب از برداشت",
            command=lambda: self._withdraw_from_customer(customer),
            width=210,
            height=54,
            fg_color=RED,
            hover_color="#dc2626",
            font=("Arial", 16, "bold"),
        ).pack(side="left", expand=True, padx=12, pady=18)

        ctk.CTkButton(
            actions,
            text="⇄ تبدیل ارز",
            command=lambda: self._convert_customer_currency(customer),
            width=210,
            height=54,
            fg_color="#7c3aed",
            hover_color="#6d28d9",
            font=("Arial", 16, "bold"),
        ).pack(side="left", expand=True, padx=12, pady=18)

        ctk.CTkButton(
            actions,
            text="📊 گزارش",
            command=lambda: self._show_transactions(customer),
            width=210,
            height=54,
            fg_color="#d4af37",
            hover_color="#b8941f",
            text_color="#111111",
            font=("Arial", 16, "bold"),
        ).pack(side="left", expand=True, padx=12, pady=18)

        self._recent_transactions_panel(page, customer)

    def _info_box(self, parent, title, value, row, col):
        box = ctk.CTkFrame(parent, fg_color=CARD_2, corner_radius=14, border_width=1, border_color="#273655")
        box.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)
        ctk.CTkLabel(box, text=title, font=("Arial", 13, "bold"), text_color=GOLD).pack(anchor="e", padx=12, pady=(12, 4))
        ctk.CTkLabel(box, text=short_text(value, 28), font=("Arial", 13), text_color=TEXT).pack(anchor="e", padx=12, pady=(0, 12))

    def _balance_card(self, parent, code, name, symbol, amount, row, col):
        color = RED if amount < 0 else "#00ff88"
        card = ctk.CTkFrame(parent, fg_color="#0b1220", corner_radius=20, border_width=1, border_color="#2d7dff")
        card.grid(row=row, column=col, sticky="nsew", padx=8, pady=8)

        ctk.CTkLabel(card, text=f"{symbol} {code}", font=("Arial", 26, "bold"), text_color=GOLD).pack(pady=(18, 4))
        ctk.CTkLabel(card, text=format_number(amount), font=("Arial", 25, "bold"), text_color=color).pack(pady=4)
        ctk.CTkLabel(card, text=name, font=("Arial", 12), text_color=MUTED).pack(pady=(4, 18))

    def _recent_transactions_panel(self, parent, customer):
        panel = self._panel(parent, fg_color="#121a33", corner_radius=20, border_color="#253257")
        panel.pack(fill="x", pady=(0, 20))

        self._gold_title(panel, "🧾 آخرین تراکنش‌ها", 20).pack(anchor="e", padx=18, pady=(16, 8))

        try:
            transactions = Customer.get_transactions(customer["id"], limit=8)
        except Exception:
            transactions = []

        if not transactions:
            ctk.CTkLabel(panel, text="تراکنشی ثبت نشده است", font=("Arial", 14), text_color=MUTED).pack(pady=18)
            return

        for t in transactions:
            amount = decimal_to_float(t["amount"])
            color = RED if amount < 0 else "#00ff88"
            line = ctk.CTkFrame(panel, fg_color="#0d1426", corner_radius=10)
            line.pack(fill="x", padx=18, pady=4)
            ctk.CTkLabel(line, text=jalali_datetime(t["created_at"]), font=("Arial", 11), text_color=MUTED, width=120).pack(side="left", padx=8, pady=8)
            ctk.CTkLabel(line, text=t["transaction_type"], font=("Arial", 11, "bold"), text_color=GOLD, width=120).pack(side="left", padx=8)
            ctk.CTkLabel(line, text=t["code"], font=("Arial", 11, "bold"), text_color=TEXT, width=70).pack(side="left", padx=8)
            ctk.CTkLabel(line, text=format_number(amount), font=("Arial", 12, "bold"), text_color=color, width=130).pack(side="left", padx=8)
            ctk.CTkLabel(line, text=short_text(t["description"] or "-", 45), font=("Arial", 11), text_color=TEXT).pack(side="left", fill="x", expand=True, padx=8)


    def _change_profile_image(self, customer: Dict[str, Any]):
        customer = as_dict(customer)
        path = filedialog.askopenfilename(
            title="انتخاب عکس پروفایل",
            filetypes=[
                ("Image Files", "*.png *.jpg *.jpeg *.webp"),
                ("PNG", "*.png"),
                ("JPEG", "*.jpg *.jpeg"),
                ("WEBP", "*.webp"),
            ],
        )
        if not path:
            return
        try:
            self.image_store.set_from_file(customer["id"], path)
            self._show_customer_detail_page(customer)
            messagebox.showinfo("موفقیت", "عکس پروفایل با موفقیت ثبت شد.")
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در ثبت عکس:\n{e}")

    # ========================================================
    # CRUD
    # ========================================================

    def _add_customer(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("➕ افزودن مشتری جدید")
        dialog.geometry("400x450")
        dialog.grab_set()
        dialog.resizable(False, False)

        ctk.CTkLabel(dialog, text="➕ اطلاعات مشتری جدید", font=("Arial", 16, "bold"), text_color=GOLD).pack(pady=15)
        form_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        form_frame.pack(padx=30, pady=10)

        ctk.CTkLabel(form_frame, text="نام کامل *", font=("Arial", 12)).grid(row=0, column=0, sticky="w", pady=5)
        name_entry = ctk.CTkEntry(form_frame, width=300, placeholder_text="نام و نام خانوادگی")
        name_entry.grid(row=1, column=0, pady=(0, 10))
        name_entry.focus()

        ctk.CTkLabel(form_frame, text="شماره تماس", font=("Arial", 12)).grid(row=2, column=0, sticky="w", pady=5)
        phone_entry = ctk.CTkEntry(form_frame, width=300, placeholder_text="07xxxxxxxx")
        phone_entry.grid(row=3, column=0, pady=(0, 10))

        ctk.CTkLabel(form_frame, text="آدرس", font=("Arial", 12)).grid(row=4, column=0, sticky="w", pady=5)
        address_entry = ctk.CTkEntry(form_frame, width=300, placeholder_text="آدرس کامل")
        address_entry.grid(row=5, column=0, pady=(0, 10))

        ctk.CTkLabel(form_frame, text="توضیحات", font=("Arial", 12)).grid(row=6, column=0, sticky="w", pady=5)
        notes_entry = ctk.CTkEntry(form_frame, width=300, placeholder_text="توضیحات اختیاری")
        notes_entry.grid(row=7, column=0, pady=(0, 20))

        def save_customer():
            name = name_entry.get().strip()
            if not name:
                messagebox.showerror("خطا", "نام کامل الزامی است!")
                name_entry.focus()
                return
            try:
                Customer.create(
                    full_name=name,
                    phone=phone_entry.get().strip(),
                    address=address_entry.get().strip(),
                    notes=notes_entry.get().strip(),
                )
                dialog.destroy()
                if self._current_view == "list":
                    self._load_customers()
                messagebox.showinfo("موفقیت", "✅ مشتری با موفقیت ثبت شد!")
            except Exception as e:
                messagebox.showerror("خطا", f"خطا در ثبت مشتری: {str(e)}")

        ctk.CTkButton(dialog, text="💾 ذخیره مشتری", command=save_customer, font=("Arial", 14), height=40).pack(pady=10)


    def _show_customer_edit_page(self, customer: Dict[str, Any]):
        customer = as_dict(customer)
        """
        صفحه ویرایش کامل و اصولی مشتری.
        این صفحه جایگزین پنجره کوچک ویرایش است و برای کار حرفه‌ای ساخته شده.
        """
        self._clear()
        self._current_view = "edit"

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=28, pady=(20, 8))

        ctk.CTkButton(
            header,
            text="⬅ برگشت به پروفایل",
            command=lambda: self._show_customer_detail_page(customer),
            font=("Arial", 13, "bold"),
            height=40,
            width=170,
            fg_color="#334155",
            hover_color="#475569",
        ).pack(side="left")

        self._gold_title(header, "✏ ویرایش کامل مشتری", 28).pack(side="right")

        page = ctk.CTkScrollableFrame(self, fg_color="transparent", label_text="")
        page.pack(fill="both", expand=True, padx=28, pady=(8, 20))

        editor = self._panel(page, fg_color="#121a33", corner_radius=26, border_color="#3d4675")
        editor.pack(fill="x", pady=(0, 18))

        top = ctk.CTkFrame(editor, fg_color="transparent")
        top.pack(fill="x", padx=28, pady=26)

        # ---------------- عکس پروفایل حرفه‌ای ----------------
        photo_area = ctk.CTkFrame(top, fg_color="transparent", width=210)
        photo_area.pack(side="left", padx=(0, 28))
        photo_area.pack_propagate(False)

        photo_ring = ctk.CTkFrame(
            photo_area,
            width=168,
            height=168,
            fg_color="#030712",
            corner_radius=84,
            border_width=3,
            border_color=GOLD,
        )
        photo_ring.pack(pady=(0, 12))
        photo_ring.pack_propagate(False)

        selected_image_path = {"value": self.image_store.get(customer["id"])}

        def render_photo():
            for w in photo_ring.winfo_children():
                w.destroy()

            img = make_ctk_image(selected_image_path["value"], size=(156, 156))
            if img:
                self._edit_big_profile_image_ref = img
                ctk.CTkLabel(photo_ring, text="", image=img).pack(expand=True)
            else:
                ctk.CTkLabel(
                    photo_ring,
                    text="👤",
                    font=("Arial", 62, "bold"),
                    text_color=GOLD,
                ).pack(expand=True)

        def choose_photo():
            path = filedialog.askopenfilename(
                title="انتخاب عکس پروفایل",
                filetypes=[
                    ("Image Files", "*.png *.jpg *.jpeg *.webp"),
                    ("PNG", "*.png"),
                    ("JPEG", "*.jpg *.jpeg"),
                    ("WEBP", "*.webp"),
                ],
            )
            if path:
                selected_image_path["value"] = path
                render_photo()

        def remove_photo():
            selected_image_path["value"] = ""
            render_photo()

        render_photo()

        ctk.CTkButton(
            photo_area,
            text="📷 انتخاب عکس",
            command=choose_photo,
            width=168,
            height=38,
            fg_color=BLUE,
            hover_color="#1d5f99",
            font=("Arial", 13, "bold"),
        ).pack(pady=4)

        ctk.CTkButton(
            photo_area,
            text="حذف عکس",
            command=remove_photo,
            width=168,
            height=34,
            fg_color="#7f1d1d",
            hover_color="#991b1b",
            font=("Arial", 12, "bold"),
        ).pack(pady=4)

        ctk.CTkLabel(
            photo_area,
            text="عکس به‌صورت دایره‌ای و منظم داخل پروفایل ذخیره می‌شود.",
            font=("Arial", 11),
            text_color=MUTED,
            wraplength=190,
            justify="center",
        ).pack(pady=(8, 0))

        # ---------------- فرم معلومات ----------------
        form = ctk.CTkFrame(top, fg_color="transparent")
        form.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(
            form,
            text=f"کد: {customer['customer_code']}",
            font=("Arial", 16, "bold"),
            text_color=GOLD,
        ).pack(anchor="e", pady=(0, 14))

        grid = ctk.CTkFrame(form, fg_color="transparent")
        grid.pack(fill="x")

        for i in range(2):
            grid.grid_columnconfigure(i, weight=1)

        def field(parent, label, value, row, col, height=44):
            box = ctk.CTkFrame(parent, fg_color="#0b1220", corner_radius=14, border_width=1, border_color="#273655")
            box.grid(row=row, column=col, sticky="nsew", padx=8, pady=8)
            ctk.CTkLabel(
                box,
                text=label,
                font=("Arial", 13, "bold"),
                text_color=GOLD,
                anchor="e",
            ).pack(fill="x", padx=12, pady=(10, 4))
            entry = ctk.CTkEntry(
                box,
                height=height,
                font=("Arial", 15),
                justify="right",
                fg_color="#111827",
                border_color="#334155",
            )
            entry.insert(0, value or "")
            entry.pack(fill="x", padx=12, pady=(0, 12))
            return entry

        full_name_entry = field(grid, "نام کامل *", customer.get("full_name", ""), 0, 0)
        phone_entry = field(grid, "شماره تلفن", customer.get("phone", ""), 0, 1)
        address_entry = field(grid, "آدرس", customer.get("address", ""), 1, 0)
        code_entry = field(grid, "کد مشتری *", customer.get("customer_code", ""), 2, 0)
        created_at_entry = field(
            grid,
            "تاریخ ثبت (شمسی) — مثال: 1405/04/14 10:34",
            jalali_datetime(customer.get("created_at")),
            2, 1,
        )

        status_box = ctk.CTkFrame(grid, fg_color="#0b1220", corner_radius=14, border_width=1, border_color="#273655")
        status_box.grid(row=1, column=1, sticky="nsew", padx=8, pady=8)
        ctk.CTkLabel(
            status_box,
            text="وضعیت حساب",
            font=("Arial", 13, "bold"),
            text_color=GOLD,
            anchor="e",
        ).pack(fill="x", padx=12, pady=(10, 8))

        status_var = ctk.IntVar(value=1 if customer.get("is_active") else 0)
        ctk.CTkCheckBox(
            status_box,
            text="فعال باشد",
            variable=status_var,
            font=("Arial", 15, "bold"),
            text_color=TEXT,
            fg_color=GOLD,
            hover_color="#d4af37",
            checkmark_color="#111111",
        ).pack(anchor="e", padx=14, pady=(4, 16))

        notes_panel = ctk.CTkFrame(editor, fg_color="#0b1220", corner_radius=16, border_width=1, border_color="#273655")
        notes_panel.pack(fill="x", padx=28, pady=(0, 20))

        ctk.CTkLabel(
            notes_panel,
            text="یادداشت / توضیحات",
            font=("Arial", 14, "bold"),
            text_color=GOLD,
            anchor="e",
        ).pack(fill="x", padx=14, pady=(12, 6))

        notes_box = ctk.CTkTextbox(
            notes_panel,
            height=110,
            font=("Arial", 15),
            fg_color="#111827",
            text_color=TEXT,
            corner_radius=12,
        )
        notes_box.insert("1.0", customer.get("notes", "") or "")
        notes_box.pack(fill="x", padx=14, pady=(0, 14))

        # ---------------- دکمه‌های ذخیره ----------------
        actions = self._panel(page, fg_color="#121a33", corner_radius=20, border_color="#253257")
        actions.pack(fill="x", pady=(0, 16))

        def save_changes():
            name = full_name_entry.get().strip()
            if not name:
                messagebox.showerror("خطا", "نام کامل الزامی است!")
                full_name_entry.focus()
                return

            code_value = code_entry.get().strip()
            if not code_value:
                messagebox.showerror("خطا", "کد مشتری نمی‌تواند خالی باشد!")
                code_entry.focus()
                return

            try:
                created_at_value = jalali_to_gregorian_str(created_at_entry.get())
            except Exception:
                messagebox.showerror("خطا", "فرمت تاریخ ثبت نادرست است.\nمثال درست: 1405/04/14 10:34")
                created_at_entry.focus()
                return

            try:
                update_kwargs = dict(
                    full_name=name,
                    customer_code=code_value,
                    phone=phone_entry.get().strip(),
                    address=address_entry.get().strip(),
                    notes=notes_box.get("1.0", "end").strip(),
                    is_active=int(status_var.get()),
                )
                if created_at_value:
                    update_kwargs["created_at"] = created_at_value

                Customer.update(customer["id"], **update_kwargs)

                current_saved = self.image_store.get(customer["id"])
                selected = selected_image_path["value"]

                if selected:
                    if selected != current_saved:
                        self.image_store.set_from_file(customer["id"], selected)
                else:
                    self.image_store.remove(customer["id"])

                updated = Customer.get_by_id(customer["id"])
                if updated:
                    self._show_customer_detail_page(dict(updated))
                else:
                    self._show_list_page()

                messagebox.showinfo("موفقیت", "✅ تغییرات با موفقیت ذخیره شد.")

            except Exception as e:
                messagebox.showerror("خطا", f"خطا در ذخیره تغییرات:\n{e}")

        ctk.CTkButton(
            actions,
            text="لغو و برگشت",
            command=lambda: self._show_customer_detail_page(customer),
            height=52,
            fg_color="#475569",
            hover_color="#334155",
            font=("Arial", 15, "bold"),
        ).pack(side="left", fill="x", expand=True, padx=14, pady=16)

        ctk.CTkButton(
            actions,
            text="💾 ذخیره تغییرات",
            command=save_changes,
            height=52,
            fg_color=GREEN,
            hover_color="#16a34a",
            font=("Arial", 15, "bold"),
        ).pack(side="left", fill="x", expand=True, padx=14, pady=16)

    def _edit_customer(self, customer: Dict[str, Any]):
        """
        ویرایش کامل مشتری با دکمه ثبت ثابت پایین صفحه.
        این نسخه عمداً ساده و پایدار است تا حتماً ذخیره کند.
        """
        customer = as_dict(customer)

        dialog = ctk.CTkToplevel(self)
        dialog.title(f"ویرایش مشتری - {customer.get('customer_code', '')}")
        dialog.geometry("560x610")
        dialog.grab_set()
        dialog.focus_force()
        dialog.resizable(False, False)
        dialog.configure(fg_color=BG)
        try:
            dialog.geometry("+120+30")
        except Exception:
            pass

        # عنوان ثابت
        ctk.CTkLabel(
            dialog,
            text=f"✏ ویرایش معلومات مشتری",
            font=("Arial", 22, "bold"),
            text_color=GOLD,
        ).pack(pady=(10, 4))

        # بخش اسکرولی فقط برای فیلدها
        form = ctk.CTkScrollableFrame(
            dialog,
            fg_color=PANEL,
            corner_radius=18,
            label_text="",
        )
        form.pack(fill="both", expand=True, padx=18, pady=(4, 8))

        # عکس پروفایل
        photo_box = ctk.CTkFrame(
            form,
            fg_color="#0b1220",
            corner_radius=18,
            border_width=1,
            border_color="#273655",
        )
        photo_box.pack(fill="x", padx=16, pady=(16, 10))

        ctk.CTkLabel(
            photo_box,
            text="عکس پروفایل",
            font=("Arial", 15, "bold"),
            text_color=GOLD,
            anchor="e",
        ).pack(fill="x", padx=16, pady=(12, 6))

        photo_row = ctk.CTkFrame(photo_box, fg_color="transparent")
        photo_row.pack(fill="x", padx=16, pady=(0, 14))

        preview = ctk.CTkFrame(
            photo_row,
            width=86,
            height=86,
            fg_color="#030712",
            corner_radius=43,
            border_width=2,
            border_color=GOLD,
        )
        preview.pack(side="left", padx=(0, 16))
        preview.pack_propagate(False)

        selected_photo = {"path": self.image_store.get(customer["id"]) if hasattr(self, "image_store") else ""}

        def draw_preview():
            for w in preview.winfo_children():
                w.destroy()

            img = make_ctk_image(selected_photo["path"], size=(78, 78)) if "make_ctk_image" in globals() else None
            if img:
                self._edit_photo_ref = img
                ctk.CTkLabel(preview, text="", image=img).pack(expand=True)
            else:
                ctk.CTkLabel(
                    preview,
                    text="👤",
                    font=("Arial", 34, "bold"),
                    text_color=GOLD,
                ).pack(expand=True)

        def choose_photo():
            path = filedialog.askopenfilename(
                title="انتخاب عکس",
                filetypes=[
                    ("Image Files", "*.png *.jpg *.jpeg *.webp"),
                    ("PNG", "*.png"),
                    ("JPEG", "*.jpg *.jpeg"),
                    ("WEBP", "*.webp"),
                ],
            )
            if path:
                selected_photo["path"] = path
                draw_preview()

        def clear_photo():
            selected_photo["path"] = ""
            draw_preview()

        photo_buttons = ctk.CTkFrame(photo_row, fg_color="transparent")
        photo_buttons.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            photo_buttons,
            text="📷 انتخاب عکس جدید",
            command=choose_photo,
            height=38,
            fg_color=BLUE,
            hover_color="#1d5f99",
            font=("Arial", 13, "bold"),
        ).pack(fill="x", pady=4)

        ctk.CTkButton(
            photo_buttons,
            text="حذف عکس",
            command=clear_photo,
            height=34,
            fg_color="#7f1d1d",
            hover_color="#991b1b",
            font=("Arial", 12, "bold"),
        ).pack(fill="x", pady=4)

        draw_preview()

        def add_label(text):
            ctk.CTkLabel(
                form,
                text=text,
                font=("Arial", 14, "bold"),
                text_color=TEXT,
                anchor="e",
            ).pack(fill="x", padx=18, pady=(10, 4))

        add_label("نام کامل *")
        name_entry = ctk.CTkEntry(form, height=36, font=("Arial", 14), justify="right")
        name_entry.insert(0, customer.get("full_name", "") or "")
        name_entry.pack(fill="x", padx=18, pady=(0, 6))

        add_label("شماره تلفن")
        phone_entry = ctk.CTkEntry(form, height=36, font=("Arial", 14), justify="right")
        phone_entry.insert(0, customer.get("phone", "") or "")
        phone_entry.pack(fill="x", padx=18, pady=(0, 6))

        add_label("آدرس")
        address_entry = ctk.CTkEntry(form, height=36, font=("Arial", 14), justify="right")
        address_entry.insert(0, customer.get("address", "") or "")
        address_entry.pack(fill="x", padx=18, pady=(0, 6))

        add_label("یادداشت")
        notes_box = ctk.CTkTextbox(
            form,
            height=75,
            font=("Arial", 15),
            fg_color="#10172a",
            text_color=TEXT,
            corner_radius=10,
        )
        notes_box.insert("1.0", customer.get("notes", "") or "")
        notes_box.pack(fill="x", padx=18, pady=(0, 10))

        status_var = ctk.IntVar(value=1 if customer.get("is_active") else 0)
        status_box = ctk.CTkFrame(
            form,
            fg_color="#0b1220",
            corner_radius=14,
            border_width=1,
            border_color="#273655",
        )
        status_box.pack(fill="x", padx=18, pady=(10, 16))

        ctk.CTkCheckBox(
            status_box,
            text="فعال باشد",
            variable=status_var,
            font=("Arial", 15, "bold"),
            text_color=TEXT,
            fg_color=GOLD,
            hover_color="#d4af37",
            checkmark_color="#111111",
        ).pack(anchor="e", padx=16, pady=14)

        # نوار پایین ثابت؛ همیشه دیده می‌شود
        bottom = ctk.CTkFrame(
            dialog,
            fg_color="#0b1220",
            corner_radius=14,
            border_width=1,
            border_color="#273655",
        )
        bottom.pack(fill="x", padx=18, pady=(0, 10))

        def save_changes():
            name = name_entry.get().strip()
            if not name:
                messagebox.showerror("خطا", "نام کامل الزامی است.")
                name_entry.focus()
                return

            try:
                Customer.update(
                    customer["id"],
                    full_name=name,
                    phone=phone_entry.get().strip(),
                    address=address_entry.get().strip(),
                    notes=notes_box.get("1.0", "end").strip(),
                    is_active=int(status_var.get()),
                )

                if hasattr(self, "image_store"):
                    old_photo = self.image_store.get(customer["id"])
                    new_photo = selected_photo["path"]

                    if new_photo:
                        if new_photo != old_photo:
                            self.image_store.set_from_file(customer["id"], new_photo)
                    else:
                        self.image_store.remove(customer["id"])

                updated = Customer.get_by_id(customer["id"])
                dialog.destroy()

                if updated:
                    self._show_customer_detail_page(as_dict(updated))
                else:
                    self._show_list_page()

                messagebox.showinfo("موفقیت", "✅ تغییرات با موفقیت ثبت شد.")

            except Exception as e:
                messagebox.showerror("خطا", f"خطا در ثبت تغییرات:\n{e}")

        ctk.CTkButton(
            bottom,
            text="لغو",
            command=dialog.destroy,
            height=40,
            fg_color="#475569",
            hover_color="#334155",
            font=("Arial", 15, "bold"),
        ).pack(side="left", fill="x", expand=True, padx=(12, 6), pady=10)

        ctk.CTkButton(
            bottom,
            text="✅ ثبت تغییرات",
            command=save_changes,
            height=40,
            fg_color=GREEN,
            hover_color="#16a34a",
            font=("Arial", 15, "bold"),
        ).pack(side="left", fill="x", expand=True, padx=(6, 12), pady=10)

    def _delete_customer(self, customer: Dict[str, Any]):
        customer = as_dict(customer)
        if not messagebox.askyesno("تأیید حذف", f"آیا از حذف مشتری '{customer['full_name']}' مطمئن هستید؟"):
            return
        try:
            Customer.delete(customer["id"])
            if self._current_view == "detail":
                self._show_list_page()
            else:
                self._load_customers()
            messagebox.showinfo("موفقیت", "✅ مشتری با موفقیت حذف شد!")
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در حذف مشتری: {str(e)}")

    # ========================================================
    # عملیات مالی
    # ========================================================

    def _currency_dialog_values(self):
        currencies = Currency.get_all()
        return currencies, [f"{c['code']} - {c['name']}" for c in currencies]

    def _deposit_to_customer(self, customer: Dict[str, Any]):
        customer = as_dict(customer)
        self._money_dialog(customer, mode="deposit")

    def _withdraw_from_customer(self, customer: Dict[str, Any]):
        customer = as_dict(customer)
        self._money_dialog(customer, mode="withdraw")

    def _convert_customer_currency(self, customer: Dict[str, Any]):
        customer = as_dict(customer)

        dialog = ctk.CTkToplevel(self)
        dialog.title(f"تبدیل ارز - {customer['full_name']}")
        dialog.geometry("720x620")
        dialog.grab_set()
        dialog.resizable(False, False)

        header = ctk.CTkFrame(
            dialog,
            fg_color="#171717",
            corner_radius=0,
            height=78,
        )
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text="⇄ تبدیل ارز",
            font=("Arial", 20, "bold"),
            text_color="#a78bfa",
        ).pack(pady=(12, 2))

        ctk.CTkLabel(
            header,
            text=customer["full_name"],
            font=("Arial", 13, "bold"),
            text_color=GOLD,
        ).pack()

        body = ctk.CTkFrame(dialog, fg_color="transparent")
        # فضای پایین را برای نوار دکمه ثبت خالی می‌گذاریم
        body.pack(fill="both", expand=True, padx=24, pady=(16, 10))
        body.grid_columnconfigure((0, 1), weight=1, uniform="conversion")
        body.grid_rowconfigure(4, weight=1)

        currencies = [as_dict(item) for item in Currency.get_all()]
        option_map = {f"{c['code']} - {c['name']}": c for c in currencies}
        placeholder = "انتخاب ارز..."
        options = [placeholder] + list(option_map.keys())

        from_var = ctk.StringVar(value=placeholder)
        to_var = ctk.StringVar(value=placeholder)

        def field_label(parent, text_value):
            ctk.CTkLabel(
                parent,
                text=text_value,
                font=("Arial", 11, "bold"),
                anchor="e",
            ).pack(fill="x", pady=(0, 4))

        # ستون مبدأ
        left = ctk.CTkFrame(
            body,
            fg_color="#202020",
            corner_radius=14,
            border_width=1,
            border_color="#3f3f46",
        )
        left.grid(row=0, column=0, rowspan=4, sticky="nsew", padx=(0, 8), pady=0)

        left_inner = ctk.CTkFrame(left, fg_color="transparent")
        left_inner.pack(fill="both", expand=True, padx=16, pady=14)

        field_label(left_inner, "ارز مبدأ *")
        from_combo = ctk.CTkComboBox(
            left_inner,
            values=options,
            variable=from_var,
            state="readonly",
            height=36,
        )
        from_combo.pack(fill="x")

        balance_label = ctk.CTkLabel(
            left_inner,
            text="موجودی مبدأ: ---",
            font=("Arial", 10),
            text_color=MUTED,
            anchor="e",
        )
        balance_label.pack(fill="x", pady=(4, 12))

        field_label(left_inner, "مبلغ مبدأ *")
        amount_entry = ctk.CTkEntry(
            left_inner,
            height=36,
            placeholder_text="مثلاً 1000",
        )
        amount_entry.pack(fill="x")

        # ستون مقصد
        right = ctk.CTkFrame(
            body,
            fg_color="#202020",
            corner_radius=14,
            border_width=1,
            border_color="#3f3f46",
        )
        right.grid(row=0, column=1, rowspan=4, sticky="nsew", padx=(8, 0), pady=0)

        right_inner = ctk.CTkFrame(right, fg_color="transparent")
        right_inner.pack(fill="both", expand=True, padx=16, pady=14)

        field_label(right_inner, "ارز مقصد *")
        to_combo = ctk.CTkComboBox(
            right_inner,
            values=options,
            variable=to_var,
            state="readonly",
            height=36,
        )
        to_combo.pack(fill="x")

        field_label(right_inner, "نرخ تبدیل *")
        rate_entry = ctk.CTkEntry(
            right_inner,
            height=36,
            placeholder_text="1 ارز مبدأ چند ارز مقصد است؟",
        )
        rate_entry.pack(fill="x")

        ctk.CTkLabel(
            right_inner,
            text="مثال: USD → AFN و 1 USD = 70 AFN؛ نرخ = 70",
            font=("Arial", 9),
            text_color="#f59e0b",
            wraplength=290,
            anchor="e",
        ).pack(fill="x", pady=(4, 10))

        field_label(right_inner, "کمیشن از ارز مقصد")
        commission_entry = ctk.CTkEntry(
            right_inner,
            height=36,
            placeholder_text="اختیاری",
        )
        commission_entry.pack(fill="x")

        # ردیف نتیجه و شرح
        preview = ctk.CTkLabel(
            body,
            text="مبلغ نهایی مقصد: ---",
            font=("Arial", 15, "bold"),
            text_color="#22c55e",
            fg_color="#10251b",
            corner_radius=12,
            height=54,
        )
        preview.grid(
            row=4,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(14, 8),
        )

        desc_wrap = ctk.CTkFrame(body, fg_color="transparent")
        desc_wrap.grid(row=5, column=0, columnspan=2, sticky="ew")

        ctk.CTkLabel(
            desc_wrap,
            text="شرح",
            font=("Arial", 11, "bold"),
            width=55,
        ).pack(side="right", padx=(8, 0))

        desc_entry = ctk.CTkEntry(
            desc_wrap,
            height=36,
            placeholder_text="توضیحات اختیاری",
        )
        desc_entry.pack(side="right", fill="x", expand=True)

        def selected(combo):
            return option_map.get(combo.get().strip())

        def update_balance(_value=None):
            src = selected(from_combo)
            if not src:
                balance_label.configure(text="موجودی مبدأ: ---")
                return
            bal = Customer.get_balance(int(customer["id"]), int(src["id"]))
            balance_label.configure(
                text=f"موجودی مبدأ: {format_number(decimal_to_float(bal))} {src['code']}"
            )
            calculate()

        def calculate(_event=None):
            src = selected(from_combo)
            dst = selected(to_combo)
            amount = parse_number(amount_entry.get())
            rate = parse_number(rate_entry.get())
            commission = parse_number(commission_entry.get())

            if not src or not dst or amount <= 0 or rate <= 0:
                preview.configure(text="مبلغ نهایی مقصد: ---", text_color="#94a3b8")
                return
            if int(src["id"]) == int(dst["id"]):
                preview.configure(text="ارز مبدأ و مقصد یکسان است", text_color=RED)
                return

            gross = amount * rate
            net = gross - max(0, commission)
            preview.configure(
                text=(
                    f"{format_number(amount)} {src['code']} ⇄ "
                    f"{format_number(net)} {dst['code']}\n"
                    f"خام: {format_number(gross)} | کمیشن: {format_number(commission)}"
                ),
                text_color="#22c55e" if net > 0 else RED,
            )

        from_combo.configure(command=update_balance)
        to_combo.configure(command=calculate)
        amount_entry.bind("<KeyRelease>", calculate)
        rate_entry.bind("<KeyRelease>", calculate)
        commission_entry.bind("<KeyRelease>", calculate)

        def save():
            src = selected(from_combo)
            dst = selected(to_combo)
            amount = parse_number(amount_entry.get())
            rate = parse_number(rate_entry.get())
            commission = parse_number(commission_entry.get())

            if not src or not dst:
                messagebox.showerror("خطا", "ارز مبدأ و مقصد را انتخاب کنید.")
                return
            if int(src["id"]) == int(dst["id"]):
                messagebox.showerror("خطا", "ارز مبدأ و مقصد یکسان است.")
                return
            if amount <= 0 or rate <= 0:
                messagebox.showerror("خطا", "مبلغ و نرخ باید بزرگتر از صفر باشند.")
                return
            if commission < 0 or amount * rate - commission <= 0:
                messagebox.showerror("خطا", "کمیشن نامعتبر است.")
                return

            net = amount * rate - commission
            if not messagebox.askyesno(
                "تأیید تبدیل",
                (
                    f"کاهش: {format_number(amount)} {src['code']}\n"
                    f"افزایش: {format_number(net)} {dst['code']}\n"
                    f"نرخ: {rate}\n"
                    f"کمیشن: {format_number(commission)} {dst['code']}"
                ),
            ):
                return

            try:
                result = Customer.convert_currency(
                    customer_id=int(customer["id"]),
                    from_currency_id=int(src["id"]),
                    to_currency_id=int(dst["id"]),
                    from_amount=amount,
                    rate=rate,
                    commission=commission,
                    description=desc_entry.get().strip(),
                )
                dialog.destroy()
                updated = Customer.get_by_id(int(customer["id"]))
                if updated:
                    self._show_customer_detail_page(as_dict(updated))
                messagebox.showinfo(
                    "موفقیت",
                    (
                        f"✅ تبدیل ثبت شد\n"
                        f"شماره: {result['conversion_no']}\n"
                        f"مبلغ مقصد: {format_number(result['net_to_amount'])} {dst['code']}"
                    ),
                )
            except Exception as exc:
                messagebox.showerror("خطا", f"خطا در تبدیل ارز:\n{exc}")

        footer = ctk.CTkFrame(
            dialog,
            fg_color="#171717",
            corner_radius=0,
            height=66,
        )
        footer.pack(side="bottom", fill="x", pady=(0, 0))
        footer.pack_propagate(False)
        footer.lift()

        ctk.CTkButton(
            footer,
            text="✅ ثبت تبدیل ارز",
            command=save,
            height=44,
            fg_color="#7c3aed",
            hover_color="#6d28d9",
            font=("Arial", 14, "bold"),
            corner_radius=10,
        ).pack(fill="x", padx=28, pady=11)


    def _money_dialog(self, customer: Dict[str, Any], mode: str):
        customer = as_dict(customer)
        is_deposit = mode == "deposit"
        title = "واریز به حساب" if is_deposit else "برداشت از حساب"
        color = GREEN if is_deposit else RED

        dialog = ctk.CTkToplevel(self)
        dialog.title(f"{title} - {customer['full_name']}")
        dialog.geometry("440x470")
        dialog.grab_set()
        dialog.resizable(False, False)

        ctk.CTkLabel(dialog, text=f"{'➕' if is_deposit else '➖'} {title} {customer['full_name']}", font=("Arial", 16, "bold"), text_color=color).pack(pady=15)

        form_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        form_frame.pack(padx=30, pady=10)

        currencies, options = self._currency_dialog_values()
        currency_by_option = {
            option: as_dict(currency)
            for option, currency in zip(options, currencies)
        }
        currency_var = ctk.StringVar(value=options[0] if options else "")

        ctk.CTkLabel(form_frame, text="ارز *", font=("Arial", 12)).grid(row=0, column=0, sticky="w", pady=5)
        currency_combo = ctk.CTkComboBox(
            form_frame,
            values=options,
            variable=currency_var,
            width=320,
            state="readonly",
        )
        currency_combo.grid(row=1, column=0, pady=(0, 10))

        balance_label = ctk.CTkLabel(form_frame, text="موجودی فعلی: ---", font=("Arial", 11), text_color=MUTED)
        balance_label.grid(row=2, column=0, sticky="w", pady=5)

        ctk.CTkLabel(form_frame, text="مبلغ *", font=("Arial", 12)).grid(row=3, column=0, sticky="w", pady=5)
        amount_entry = ctk.CTkEntry(form_frame, placeholder_text="مبلغ را وارد کنید", width=320)
        amount_entry.grid(row=4, column=0, pady=(0, 10))
        amount_entry.focus()

        warn_label = ctk.CTkLabel(form_frame, text="", font=("Arial", 10), text_color="#f39c12")
        warn_label.grid(row=5, column=0, sticky="w", pady=2)

        ctk.CTkLabel(form_frame, text="شرح", font=("Arial", 12)).grid(row=6, column=0, sticky="w", pady=5)
        desc_entry = ctk.CTkEntry(form_frame, placeholder_text="توضیحات اختیاری", width=320)
        desc_entry.grid(row=7, column=0, pady=(0, 18))

        def selected_currency():
            selected_text = currency_combo.get().strip()
            currency = currency_by_option.get(selected_text)
            if not currency:
                return None, ""
            return currency, str(currency.get("code", "")).strip()

        def update_balance_display(*args):
            currency, code = selected_currency()
            if currency:
                balance = Customer.get_balance(customer["id"], currency["id"])
                val = decimal_to_float(balance)
                balance_label.balance_value = val
                balance_label.configure(
                    text=f"موجودی فعلی: {format_number(val)} {code}",
                    text_color=RED if val < 0 else "#88ff88",
                )

        def check_amount(*args):
            if is_deposit:
                return
            amount = parse_number(amount_entry.get())
            balance = getattr(balance_label, "balance_value", 0)
            if amount > 0:
                warn_label.configure(text=f"موجودی بعد از برداشت: {format_number(balance - amount)}")
            else:
                warn_label.configure(text="")

        currency_combo.configure(command=lambda _value: update_balance_display())
        amount_entry.bind("<KeyRelease>", check_amount)
        self.after(100, update_balance_display)

        def process():
            amount = parse_number(amount_entry.get())
            if amount <= 0:
                messagebox.showerror("خطا", "مبلغ باید بزرگتر از صفر باشد!")
                return

            currency, code = selected_currency()
            if not currency:
                messagebox.showerror("خطا", "ارز نامعتبر است!")
                return

            try:
                customer_id = int(customer["id"])
                currency_id = int(currency["id"])
                ref_prefix = "DEP" if is_deposit else "WTH"
                ref = f"{ref_prefix}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
                desc = desc_entry.get().strip() or (
                    f"واریز {code} به حساب {customer['full_name']}"
                    if is_deposit
                    else f"برداشت {code} از حساب {customer['full_name']}"
                )

                # موجودی و تراکنش در یک تراکنش اتمیک ثبت می‌شوند.
                if is_deposit:
                    Customer.deposit(
                        customer_id=customer_id,
                        currency_id=currency_id,
                        amount=amount,
                        description=desc,
                        reference_no=ref,
                    )
                else:
                    Customer.withdraw(
                        customer_id=customer_id,
                        currency_id=currency_id,
                        amount=amount,
                        description=desc,
                        reference_no=ref,
                    )

                dialog.destroy()
                updated = Customer.get_by_id(customer["id"])
                if updated:
                    self._show_customer_detail_page(dict(updated))
                messagebox.showinfo("موفقیت", f"✅ عملیات با موفقیت انجام شد: {format_number(amount)} {code}")
            except Exception as e:
                messagebox.showerror("خطا", f"خطا در عملیات: {str(e)}")

        ctk.CTkButton(dialog, text=f"✅ ثبت {title}", command=process, font=("Arial", 14), height=42, fg_color=color).pack(pady=15)

    def _show_transactions(self, customer: Dict[str, Any]):
        """گزارش سریع مشتری با ظاهر اختصاصی و متفاوت از گزارش صرافان."""
        customer = as_dict(customer)

        dialog = ctk.CTkToplevel(self)
        dialog.title(f"گزارش مشتری - {customer['full_name']}")
        dialog.geometry("1120x720")
        dialog.minsize(980, 620)
        dialog.grab_set()
        dialog.configure(fg_color="#07131f")

        now = datetime.now()
        jalali_now = jalali_datetime(now.isoformat(sep=" ", timespec="seconds"))
        gregorian_now = now.strftime("%Y-%m-%d")
        report_time = now.strftime("%H:%M:%S")

        try:
            balances = Customer.get_all_balances(customer["id"])
            transactions = Customer.get_transactions(customer["id"], limit=200)
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در دریافت گزارش\n{e}")
            dialog.destroy()
            return

        # هدر اختصاصی مشتریان: آبی فیروزه‌ای، متفاوت از صرافان
        header = ctk.CTkFrame(
            dialog,
            fg_color="#0b1f2f",
            corner_radius=20,
            border_width=2,
            border_color="#14b8a6",
        )
        header.pack(fill="x", padx=18, pady=(16, 10))

        title_row = ctk.CTkFrame(header, fg_color="transparent")
        title_row.pack(fill="x", padx=20, pady=(15, 8))

        ctk.CTkLabel(
            title_row,
            text="👤",
            font=("Arial", 30, "bold"),
            text_color="#5eead4",
        ).pack(side="left", padx=(4, 10))

        title_info = ctk.CTkFrame(title_row, fg_color="transparent")
        title_info.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            title_info,
            text=f"گزارش حساب مشتری: {customer['full_name']}",
            font=("Arial", 24, "bold"),
            text_color="#ecfeff",
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_info,
            text=f"کد مشتری: {customer.get('customer_code') or '-'}",
            font=("Arial", 12, "bold"),
            text_color="#67e8f9",
        ).pack(anchor="w", pady=(4, 0))

        date_row = ctk.CTkFrame(header, fg_color="transparent")
        date_row.pack(fill="x", padx=18, pady=(4, 15))

        for title, value in (
            ("📅 تاریخ شمسی", jalali_now.split(" ")[0]),
            ("🌐 تاریخ میلادی", gregorian_now),
            ("🕒 ساعت گزارش", report_time),
            ("🧾 تعداد تراکنش", str(len(transactions))),
        ):
            box = ctk.CTkFrame(
                date_row,
                fg_color="#071824",
                corner_radius=12,
                border_width=1,
                border_color="#164e63",
            )
            box.pack(side="left", fill="x", expand=True, padx=5)
            ctk.CTkLabel(box, text=title, font=("Arial", 10, "bold"), text_color="#94a3b8").pack(pady=(8, 2))
            ctk.CTkLabel(box, text=value, font=("Arial", 13, "bold"), text_color="#f0fdfa").pack(pady=(0, 8))

        container = ctk.CTkScrollableFrame(
            dialog,
            fg_color="#081521",
            corner_radius=18,
            label_text="",
            scrollbar_button_color="#155e75",
            scrollbar_button_hover_color="#0891b2",
        )
        container.pack(fill="both", expand=True, padx=18, pady=(0, 16))

        # تفکیک موجودی‌های فعال و صفر
        active_balances = []
        zero_balances = []
        for b in balances:
            val = decimal_to_float(b["balance"])
            if abs(val) >= 0.005:
                active_balances.append((b, val))
            else:
                zero_balances.append((b, val))

        active_balances.sort(key=lambda item: abs(item[1]), reverse=True)

        section_title = ctk.CTkFrame(container, fg_color="transparent")
        section_title.pack(fill="x", padx=12, pady=(14, 8))
        ctk.CTkLabel(
            section_title,
            text="💎 ارزهای دارای موجودی",
            font=("Arial", 18, "bold"),
            text_color="#5eead4",
        ).pack(side="right")

        if active_balances:
            cards = ctk.CTkFrame(container, fg_color="transparent")
            cards.pack(fill="x", padx=10, pady=(0, 10))
            for col in range(3):
                cards.grid_columnconfigure(col, weight=1, uniform="customer_balance_cards")

            max_value = max(abs(v) for _b, v in active_balances) or 1

            for index, (b, val) in enumerate(active_balances):
                is_negative = val < 0
                accent = "#fb7185" if is_negative else "#2dd4bf"
                card_bg = "#25131d" if is_negative else "#092a2b"
                status_text = "بدهی مشتری" if is_negative else "موجودی مشتری"

                card = ctk.CTkFrame(
                    cards,
                    fg_color=card_bg,
                    corner_radius=18,
                    border_width=2,
                    border_color=accent,
                    height=165,
                )
                card.grid(row=index // 3, column=index % 3, sticky="nsew", padx=7, pady=7)
                card.grid_propagate(False)

                top = ctk.CTkFrame(card, fg_color="transparent")
                top.pack(fill="x", padx=15, pady=(13, 2))

                badge = ctk.CTkFrame(top, fg_color="#083344", corner_radius=10)
                badge.pack(side="left")
                ctk.CTkLabel(
                    badge,
                    text=b["code"],
                    font=("Arial", 16, "bold"),
                    text_color="#fef08a",
                ).pack(padx=10, pady=5)

                ctk.CTkLabel(
                    top,
                    text=b["name"],
                    font=("Arial", 12, "bold"),
                    text_color="#e2e8f0",
                ).pack(side="right")

                ctk.CTkLabel(
                    card,
                    text=format_number(val),
                    font=("Consolas", 29, "bold"),
                    text_color=accent,
                ).pack(pady=(15, 3))

                ctk.CTkLabel(
                    card,
                    text=status_text,
                    font=("Arial", 11, "bold"),
                    text_color="#94a3b8",
                ).pack()

                # نوار دیداری برای برجسته‌شدن مقدار؛ فقط نمایشی است
                bar_wrap = ctk.CTkFrame(card, fg_color="#06111b", height=8, corner_radius=4)
                bar_wrap.pack(fill="x", padx=16, pady=(12, 12))
                bar_wrap.pack_propagate(False)
                ratio = min(abs(val) / max_value, 1.0)
                bar = ctk.CTkFrame(bar_wrap, fg_color=accent, height=8, corner_radius=4)
                bar.place(relx=0, rely=0, relwidth=max(ratio, 0.06), relheight=1)
        else:
            empty = ctk.CTkFrame(container, fg_color="#0b1f2f", corner_radius=14, border_width=1, border_color="#164e63")
            empty.pack(fill="x", padx=12, pady=(0, 12))
            ctk.CTkLabel(empty, text="این مشتری فعلاً در هیچ ارزی موجودی ندارد.", font=("Arial", 14), text_color="#94a3b8").pack(pady=20)

        if zero_balances:
            ctk.CTkLabel(
                container,
                text="ارزهای بدون موجودی",
                font=("Arial", 11, "bold"),
                text_color="#64748b",
            ).pack(anchor="e", padx=14, pady=(4, 4))

            zeros = ctk.CTkFrame(container, fg_color="transparent")
            zeros.pack(fill="x", padx=10, pady=(0, 8))
            for col in range(4):
                zeros.grid_columnconfigure(col, weight=1, uniform="customer_zero_cards")

            for index, (b, _val) in enumerate(zero_balances):
                chip = ctk.CTkFrame(
                    zeros,
                    fg_color="#0b1825",
                    corner_radius=10,
                    border_width=1,
                    border_color="#1e3a4a",
                    height=55,
                )
                chip.grid(row=index // 4, column=index % 4, sticky="nsew", padx=4, pady=4)
                chip.grid_propagate(False)
                ctk.CTkLabel(chip, text=b["code"], font=("Arial", 13, "bold"), text_color="#67e8f9").pack(side="left", padx=(10, 4), pady=10)
                ctk.CTkLabel(chip, text="0.00", font=("Consolas", 12, "bold"), text_color="#64748b").pack(side="right", padx=(4, 10), pady=10)

        ctk.CTkLabel(
            container,
            text="🧾 گردش حساب مشتری",
            font=("Arial", 20, "bold"),
            text_color="#5eead4",
        ).pack(anchor="e", padx=12, pady=(18, 8))

        if not transactions:
            ctk.CTkLabel(container, text="هیچ تراکنشی ثبت نشده است", font=("Arial", 14), text_color="#94a3b8").pack(pady=20)
            return

        table_header = ctk.CTkFrame(container, fg_color="#0e2a3a", corner_radius=10, border_width=1, border_color="#155e75")
        table_header.pack(fill="x", padx=10, pady=(0, 5))
        for title, width in (("تاریخ و ساعت", 145), ("نوع", 120), ("ارز", 75), ("مبلغ", 160), ("شرح", 360)):
            ctk.CTkLabel(table_header, text=title, width=width, font=("Arial", 11, "bold"), text_color="#fef08a").pack(side="left", padx=4, pady=8)

        for index, t in enumerate(transactions):
            amount = decimal_to_float(t["amount"])
            is_withdraw = str(t.get("transaction_type", "")).lower() == "withdraw"
            shown_amount = -abs(amount) if is_withdraw else abs(amount)
            amount_color = "#fb7185" if shown_amount < 0 else "#2dd4bf"

            row = ctk.CTkFrame(
                container,
                fg_color="#0b1f2f" if index % 2 == 0 else "#091925",
                corner_radius=9,
                border_width=1,
                border_color="#123247",
            )
            row.pack(fill="x", padx=10, pady=3)
            ctk.CTkLabel(row, text=jalali_datetime(t["created_at"]), width=145, font=("Arial", 11), text_color="#94a3b8").pack(side="left", padx=4, pady=9)
            ctk.CTkLabel(row, text=t["transaction_type"], width=120, font=("Arial", 11, "bold"), text_color="#67e8f9").pack(side="left", padx=4)
            ctk.CTkLabel(row, text=t["code"], width=75, font=("Arial", 11, "bold"), text_color="#f8fafc").pack(side="left", padx=4)
            ctk.CTkLabel(row, text=format_number(shown_amount), width=160, font=("Consolas", 12, "bold"), text_color=amount_color).pack(side="left", padx=4)
            ctk.CTkLabel(row, text=short_text(t["description"] or "-", 65), font=("Arial", 11), text_color="#e2e8f0", anchor="w").pack(side="left", fill="x", expand=True, padx=8)

