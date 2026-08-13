# services/pdf_service.py
# ============================================================
# موتور کامل PDF برای سیستم مدیریت صرافی
# نسخه مخصوص فارسی/دری/پشتو + انگلیسی
#
# نصب لازم:
#   python -m pip install --upgrade fpdf2 arabic-reshaper python-bidi requests
# ============================================================

from __future__ import annotations

import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from fpdf import FPDF
except Exception as exc:
    raise ImportError(
        "برای ساخت PDF باید fpdf2 نصب باشد. دستور نصب: python -m pip install --upgrade fpdf2"
    ) from exc

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
except Exception as exc:
    raise ImportError(
        "برای پشتیبانی فارسی/دری باید arabic-reshaper و python-bidi نصب باشند. "
        "دستور نصب: python -m pip install arabic-reshaper python-bidi"
    ) from exc

try:
    import requests
except Exception:
    requests = None

try:
    from config import REPORTS_DIR, SETTINGS, load_settings
except Exception:
    REPORTS_DIR = Path.cwd() / "reports"
    SETTINGS = {}
    load_settings = None


PAGE_W = 210
PAGE_H = 297
MARGIN_LEFT = 12
MARGIN_RIGHT = 12
MARGIN_TOP = 14
MARGIN_BOTTOM = 14
CONTENT_W = PAGE_W - MARGIN_LEFT - MARGIN_RIGHT

COLOR_DARK = (30, 39, 46)
COLOR_BLUE = (44, 62, 80)
COLOR_GOLD = (184, 134, 11)
COLOR_GRAY = (110, 110, 110)
COLOR_LIGHT = (245, 247, 250)
COLOR_BORDER = (205, 205, 205)
COLOR_WHITE = (255, 255, 255)
COLOR_BLACK = (0, 0, 0)

RTL_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")


def safe_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).replace("\r\n", "\n").replace("\r", "\n")


def has_rtl(text: Any) -> bool:
    return RTL_RE.search(safe_text(text)) is not None


def fix_rtl(value: Any) -> str:
    text = safe_text(value)
    if not text:
        return ""
    if not has_rtl(text):
        return text
    try:
        reshaped = arabic_reshaper.reshape(text)
        return get_display(reshaped)
    except Exception:
        return text


def clean_filename(name: str) -> str:
    name = safe_text(name).strip()
    name = re.sub(r'[<>:"/\\|?*]+', "_", name)
    name = re.sub(r"\s+", "_", name)
    return name or "report"


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def now_display() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def format_value(value: Any) -> str:
    if value is None:
        return ""
    try:
        if isinstance(value, float):
            return f"{value:,.2f}"
    except Exception:
        pass
    return safe_text(value)


def get_reports_dir() -> Path:
    path = Path(REPORTS_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_pdf_path(title: str = "report") -> Path:
    return get_reports_dir() / f"{clean_filename(title)}_{now_stamp()}.pdf"


def get_settings() -> Dict[str, Any]:
    try:
        if load_settings:
            return dict(load_settings())
    except Exception:
        pass
    try:
        return dict(SETTINGS)
    except Exception:
        return {}


class PDFFontManager:
    REGULAR_NAME = "Vazirmatn-Regular.ttf"
    BOLD_NAME = "Vazirmatn-Bold.ttf"

    DOWNLOADS = {
        REGULAR_NAME: "https://raw.githubusercontent.com/rastikerdar/vazirmatn/master/fonts/ttf/Vazirmatn-Regular.ttf",
        BOLD_NAME: "https://raw.githubusercontent.com/rastikerdar/vazirmatn/master/fonts/ttf/Vazirmatn-Bold.ttf",
    }

    def __init__(self):
        self.project_dir = Path(__file__).resolve().parent.parent
        self.font_dir = self.project_dir / "assets" / "fonts"
        self.font_dir.mkdir(parents=True, exist_ok=True)

    def ensure(self) -> Tuple[str, str]:
        regular = self._local_font(self.REGULAR_NAME)
        bold = self._local_font(self.BOLD_NAME)

        if not regular:
            self._download(self.REGULAR_NAME)
            regular = self._local_font(self.REGULAR_NAME)

        if not bold:
            self._download(self.BOLD_NAME)
            bold = self._local_font(self.BOLD_NAME)

        if not regular:
            regular = self._system_font(bold=False)

        if not bold:
            bold = self._system_font(bold=True) or regular

        if not regular:
            raise FileNotFoundError(
                "هیچ فونت فارسی پیدا نشد. لطفاً فایل Vazirmatn-Regular.ttf یا فونت Tahoma را پیدا نکردم."
            )

        print(f"✅ فونت PDF استفاده شد: {regular}")
        return regular, bold or regular

    def _local_font(self, filename: str) -> str:
        path = self.font_dir / filename
        try:
            if path.exists() and path.stat().st_size > 20_000:
                return str(path)
        except Exception:
            pass
        return ""

    def _download(self, filename: str) -> bool:
        if requests is None:
            return False
        url = self.DOWNLOADS.get(filename)
        if not url:
            return False
        path = self.font_dir / filename
        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            data = response.content
            if len(data) < 20_000:
                return False
            path.write_bytes(data)
            return True
        except Exception:
            return False

    def _system_font(self, bold: bool = False) -> str:
        candidates: List[Path] = []
        if sys.platform.startswith("win"):
            fonts = Path(os.environ.get("WINDIR", "C:\\Windows")) / "Fonts"
            if bold:
                candidates = [
                    fonts / "tahomabd.ttf",
                    fonts / "Tahoma.ttf",
                    fonts / "Vazirmatn-Bold.ttf",
                    fonts / "Vazir-Bold.ttf",
                    fonts / "arialbd.ttf",
                    fonts / "Arialbd.ttf",
                ]
            else:
                candidates = [
                    fonts / "Tahoma.ttf",
                    fonts / "tahoma.ttf",
                    fonts / "Vazirmatn-Regular.ttf",
                    fonts / "Vazir-Regular.ttf",
                    fonts / "Arial.ttf",
                    fonts / "arial.ttf",
                ]
        else:
            candidates = [
                Path("/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Regular.ttf"),
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                Path("/Library/Fonts/Arial Unicode.ttf"),
                Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
            ]

        for path in candidates:
            try:
                if path.exists() and path.stat().st_size > 20_000:
                    return str(path)
            except Exception:
                continue
        return ""


class SarafiPDF(FPDF):
    def __init__(self, title: str = "گزارش", settings: Optional[Dict[str, Any]] = None):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.title_text = title
        self.settings = settings or get_settings()
        self.set_auto_page_break(auto=True, margin=MARGIN_BOTTOM)
        self.set_margins(MARGIN_LEFT, MARGIN_TOP, MARGIN_RIGHT)
        self.alias_nb_pages()
        self.font_regular_path, self.font_bold_path = PDFFontManager().ensure()
        self.add_font("Sarafi", "", self.font_regular_path, uni=True)
        self.add_font("Sarafi", "B", self.font_bold_path, uni=True)

    def header(self):
        self.set_y(7)
        self.set_draw_color(*COLOR_BORDER)
        self.set_line_width(0.2)
        company = self.settings.get("company_name") or self.settings.get("name_company") or "سیستم مدیریت صرافی"
        self.set_font("Sarafi", "", 8)
        self.set_text_color(*COLOR_GRAY)
        self._text_right(company, x=MARGIN_LEFT, y=7, w=CONTENT_W, h=5)
        self.line(MARGIN_LEFT, 13, PAGE_W - MARGIN_RIGHT, 13)

    def footer(self):
        self.set_y(-10)
        self.set_draw_color(*COLOR_BORDER)
        self.set_line_width(0.2)
        self.line(MARGIN_LEFT, PAGE_H - 12, PAGE_W - MARGIN_RIGHT, PAGE_H - 12)
        footer_text = self.settings.get("footer_text") or "سیستم مدیریت صرافی"
        page = f"صفحه {self.page_no()}/{{nb}}"
        self.set_font("Sarafi", "", 8)
        self.set_text_color(*COLOR_GRAY)
        self._text_center(footer_text, x=MARGIN_LEFT, y=PAGE_H - 9, w=CONTENT_W, h=5)
        self._text_left(page, x=MARGIN_LEFT, y=PAGE_H - 9, w=CONTENT_W, h=5)

    def _text_right(self, text: Any, x: float, y: float, w: float, h: float = 6):
        self.set_xy(x, y)
        self.cell(w, h, fix_rtl(text), border=0, align="R")

    def _text_left(self, text: Any, x: float, y: float, w: float, h: float = 6):
        self.set_xy(x, y)
        self.cell(w, h, fix_rtl(text), border=0, align="L")

    def _text_center(self, text: Any, x: float, y: float, w: float, h: float = 6):
        self.set_xy(x, y)
        self.cell(w, h, fix_rtl(text), border=0, align="C")

    def _wrap_text(self, text: str, max_chars: int = 90) -> List[str]:
        text = safe_text(text)
        if len(text) <= max_chars:
            return [text]
        words = text.split(" ")
        lines = []
        current = ""
        for word in words:
            if len(current) + len(word) + 1 <= max_chars:
                current = (current + " " + word).strip()
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines or [text]

    def write_rtl(self, text: Any, size: int = 11, bold: bool = False, color=COLOR_BLACK, line_h: float = 7):
        self.set_font("Sarafi", "B" if bold else "", size)
        self.set_text_color(*color)
        for line in safe_text(text).split("\n"):
            line = line.strip()
            if not line:
                self.ln(line_h / 2)
                continue
            wrapped = self._wrap_text(line, max_chars=95 if size <= 10 else 75)
            for part in wrapped:
                self.set_x(MARGIN_LEFT)
                self.multi_cell(CONTENT_W, line_h, fix_rtl(part), border=0, align="R")
            self.ln(0.5)

    def title_block(self, title: str, subtitle: str = ""):
        self.add_page()
        self.ln(10)
        company = self.settings.get("company_name") or self.settings.get("name_company") or "سیستم مدیریت صرافی"
        logo = self.settings.get("company_logo") or ""
        show_logo = int(self.settings.get("show_logo", 1) or 0)

        if show_logo and logo:
            try:
                logo_path = Path(logo)
                if logo_path.exists():
                    self.image(str(logo_path), x=(PAGE_W - 24) / 2, y=self.get_y(), w=24)
                    self.ln(25)
            except Exception:
                pass

        self.set_font("Sarafi", "B", 18)
        self.set_text_color(0, 32, 128)
        self._text_center(company, MARGIN_LEFT, self.get_y(), CONTENT_W, 9)
        self.ln(12)

        self.set_font("Sarafi", "B", 15)
        self.set_text_color(*COLOR_DARK)
        self._text_center(title, MARGIN_LEFT, self.get_y(), CONTENT_W, 8)
        self.ln(10)

        self.set_font("Sarafi", "", 10)
        self.set_text_color(*COLOR_GRAY)
        subtitle = subtitle or f"تاریخ تولید: {now_display()}"
        self._text_center(subtitle, MARGIN_LEFT, self.get_y(), CONTENT_W, 6)
        self.ln(10)

        self.set_draw_color(*COLOR_BORDER)
        self.line(MARGIN_LEFT, self.get_y(), PAGE_W - MARGIN_RIGHT, self.get_y())
        self.ln(8)

    def section_title(self, title: str):
        self.ln(3)
        self.set_fill_color(*COLOR_BLUE)
        self.set_text_color(*COLOR_WHITE)
        self.set_font("Sarafi", "B", 11)
        self.set_x(MARGIN_LEFT)
        self.cell(CONTENT_W, 8, fix_rtl(title), border=0, align="R", fill=True)
        self.ln(10)
        self.set_text_color(*COLOR_BLACK)

    def key_value_table(self, data: Dict[str, Any]):
        col_key_w = 55
        col_val_w = CONTENT_W - col_key_w
        self.set_font("Sarafi", "", 9)
        for key, value in data.items():
            if self.get_y() > PAGE_H - 28:
                self.add_page()
            y = self.get_y()
            self.set_draw_color(*COLOR_BORDER)
            self.set_fill_color(*COLOR_LIGHT)
            self.set_text_color(*COLOR_BLACK)
            self.set_xy(MARGIN_LEFT, y)
            self.cell(col_val_w, 8, fix_rtl(format_value(value)), border=1, align="R", fill=True)
            self.set_fill_color(*COLOR_BLUE)
            self.set_text_color(*COLOR_WHITE)
            self.set_xy(MARGIN_LEFT + col_val_w, y)
            self.cell(col_key_w, 8, fix_rtl(key), border=1, align="C", fill=True)
            self.set_y(y + 8)
        self.ln(4)
        self.set_text_color(*COLOR_BLACK)

    def data_table(
        self,
        headers: Sequence[Any],
        rows: Iterable[Sequence[Any]],
        col_widths: Optional[Sequence[float]] = None,
        font_size: int = 8,
        row_h: float = 7,
    ):
        headers = list(headers)
        rows = [list(row) for row in rows]
        if not headers:
            return

        n = len(headers)
        if col_widths and len(list(col_widths)) == n:
            widths = list(col_widths)
        else:
            widths = [CONTENT_W / n] * n

        total = sum(widths)
        if total > CONTENT_W:
            scale = CONTENT_W / total
            widths = [w * scale for w in widths]

        headers_rtl = list(reversed(headers))
        widths_rtl = list(reversed(widths))
        rows_rtl = [list(reversed(row)) for row in rows]

        self._table_header(headers_rtl, widths_rtl, row_h, font_size)
        self.set_font("Sarafi", "", font_size)
        self.set_text_color(*COLOR_BLACK)

        fill = False
        for row in rows_rtl:
            if self.get_y() > PAGE_H - 25:
                self.add_page()
                self._table_header(headers_rtl, widths_rtl, row_h, font_size)

            y = self.get_y()
            x = MARGIN_LEFT
            max_lines = 1
            cell_texts = []

            for i, cell in enumerate(row):
                text = format_value(cell)
                max_chars = max(int(widths_rtl[i] / 2.2), 8)
                parts = self._wrap_text(text, max_chars=max_chars)
                max_lines = max(max_lines, len(parts))
                cell_texts.append(parts)

            actual_h = max(row_h, max_lines * (font_size * 0.55 + 2))

            self.set_fill_color(248, 249, 250) if fill else self.set_fill_color(255, 255, 255)
            self.set_draw_color(*COLOR_BORDER)

            for i, parts in enumerate(cell_texts):
                w = widths_rtl[i]
                self.set_xy(x, y)
                self.rect(x, y, w, actual_h, style="DF")
                text_y = y + 1.6
                line_step = font_size * 0.45 + 2
                for part in parts[:3]:
                    self.set_xy(x + 1, text_y)
                    self.cell(w - 2, line_step, fix_rtl(part), border=0, align="C")
                    text_y += line_step
                x += w

            self.set_y(y + actual_h)
            fill = not fill
        self.ln(4)

    def _table_header(self, headers: Sequence[Any], widths: Sequence[float], row_h: float, font_size: int):
        if self.get_y() > PAGE_H - 25:
            self.add_page()
        self.set_font("Sarafi", "B", font_size)
        self.set_text_color(*COLOR_WHITE)
        self.set_fill_color(*COLOR_BLUE)
        self.set_draw_color(*COLOR_BORDER)
        x = MARGIN_LEFT
        y = self.get_y()
        for header, w in zip(headers, widths):
            self.set_xy(x, y)
            self.cell(w, row_h, fix_rtl(header), border=1, align="C", fill=True)
            x += w
        self.set_y(y + row_h)
        self.set_text_color(*COLOR_BLACK)

    def text_report_body(self, content: str):
        for line in safe_text(content).split("\n"):
            raw = line
            line = line.strip()
            if not line:
                self.ln(3)
                continue
            if set(line) <= {"=", "-", "_"}:
                self.set_draw_color(*COLOR_BORDER)
                self.line(MARGIN_LEFT, self.get_y() + 2, PAGE_W - MARGIN_RIGHT, self.get_y() + 2)
                self.ln(6)
                continue
            if line.startswith("#"):
                self.section_title(line.replace("#", "").strip())
                continue
            if any(icon in line for icon in ["📋", "💰", "👤", "💼", "🔁", "🏦", "💱", "🧾", "📌"]):
                self.write_rtl(line, size=12, bold=True, color=COLOR_BLUE, line_h=7)
            else:
                self.write_rtl(raw, size=10, bold=False, color=COLOR_BLACK, line_h=6)


class PDFService:
    def __init__(self):
        self.settings = get_settings()

    def create_text_report(
        self,
        title: str,
        content: str,
        path: str | Path | None = None,
        subtitle: str = "",
    ) -> Path:
        if path is None:
            path = default_pdf_path(title)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        pdf = SarafiPDF(title=title, settings=self.settings)
        pdf.title_block(title, subtitle)
        pdf.text_report_body(content)
        pdf.output(str(path))
        return path

    def create_table_report(
        self,
        title: str,
        headers: Sequence[Any],
        rows: Iterable[Sequence[Any]],
        path: str | Path | None = None,
        subtitle: str = "",
        summary: Optional[Dict[str, Any]] = None,
        col_widths: Optional[Sequence[float]] = None,
    ) -> Path:
        if path is None:
            path = default_pdf_path(title)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = [list(row) for row in rows]
        pdf = SarafiPDF(title=title, settings=self.settings)
        pdf.title_block(title, subtitle)
        if summary:
            pdf.section_title("خلاصه گزارش")
            pdf.key_value_table(summary)
        pdf.section_title(title)
        pdf.data_table(headers, rows, col_widths=col_widths)
        pdf.output(str(path))
        return path

    def create_receipt(
        self,
        title: str,
        info: Dict[str, Any],
        path: str | Path | None = None,
        notes: str = "",
    ) -> Path:
        if path is None:
            path = default_pdf_path(title)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        pdf = SarafiPDF(title=title, settings=self.settings)
        pdf.title_block(title)
        pdf.section_title("مشخصات")
        pdf.key_value_table(info)
        if notes:
            pdf.section_title("یادداشت")
            pdf.write_rtl(notes, size=10)
        pdf.output(str(path))
        return path

    def create_transfer_receipt(self, transfer: Dict[str, Any], path: str | Path | None = None) -> Path:
        title = "رسید حواله"
        info = {
            "شماره حواله": transfer.get("transfer_number", ""),
            "نوع حواله": transfer.get("transfer_type", ""),
            "وضعیت": transfer.get("status", ""),
            "مشتری": transfer.get("customer_name", ""),
            "صراف": transfer.get("exchanger_name", ""),
            "ارز": transfer.get("code", ""),
            "مبلغ": transfer.get("amount", ""),
            "کمیشن": transfer.get("commission", ""),
            "فرستنده": transfer.get("sender", ""),
            "گیرنده": transfer.get("receiver", ""),
            "مقصد": transfer.get("destination", ""),
            "تاریخ": transfer.get("created_at", ""),
        }
        return self.create_receipt(title=title, info=info, path=path, notes=transfer.get("notes", ""))


def create_text_pdf(title: str, content: str, path: str | Path | None = None, subtitle: str = "") -> Path:
    return PDFService().create_text_report(title=title, content=content, path=path, subtitle=subtitle)


def create_table_pdf(
    title: str,
    headers: Sequence[Any],
    rows: Iterable[Sequence[Any]],
    path: str | Path | None = None,
    subtitle: str = "",
    summary: Optional[Dict[str, Any]] = None,
    col_widths: Optional[Sequence[float]] = None,
) -> Path:
    return PDFService().create_table_report(
        title=title,
        headers=headers,
        rows=rows,
        path=path,
        subtitle=subtitle,
        summary=summary,
        col_widths=col_widths,
    )


def create_receipt_pdf(title: str, info: Dict[str, Any], path: str | Path | None = None, notes: str = "") -> Path:
    return PDFService().create_receipt(title=title, info=info, path=path, notes=notes)


def create_transfer_receipt_pdf(transfer: Dict[str, Any], path: str | Path | None = None) -> Path:
    return PDFService().create_transfer_receipt(transfer=transfer, path=path)


def export_text_report(title: str, content: str, file_path: str | Path | None = None) -> Path:
    return create_text_pdf(title=title, content=content, path=file_path)


def export_table_report(
    title: str,
    headers: Sequence[Any],
    rows: Iterable[Sequence[Any]],
    file_path: str | Path | None = None,
    summary: Optional[Dict[str, Any]] = None,
) -> Path:
    return create_table_pdf(title=title, headers=headers, rows=rows, path=file_path, summary=summary)


def save_report_pdf(title: str, content: str, file_path: str | Path | None = None) -> Path:
    return create_text_pdf(title=title, content=content, path=file_path)


def generate_pdf(title: str, content: str, file_path: str | Path | None = None) -> Path:
    return create_text_pdf(title=title, content=content, path=file_path)


def format_for_pdf(value: Any) -> str:
    return fix_rtl(value)


if __name__ == "__main__":
    test_path = default_pdf_path("test_farsi_dari")
    create_text_pdf(
        title="تست فارسی و دری",
        content="""
گزارش سرمایه واقعی
تاریخ گزارش: ۱۴۰۵/۰۴/۱۴

این یک متن آزمایشی فارسی و دری است.
صرافی صدیقی - مدیریت حواله و صندوق
AFN:
سرمایه واقعی: 0.00
نقد صندوق: 0.00
""",
        path=test_path,
    )
    print(f"PDF created: {test_path}")
