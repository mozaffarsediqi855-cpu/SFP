# services/account_statement_service.py
from __future__ import annotations

import html
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import SETTINGS
from db.database import get_db


def _dict(row: Any) -> Dict[str, Any]:
    try:
        return dict(row)
    except Exception:
        return row or {}


def _money_cents(value: Any) -> str:
    try:
        amount = Decimal(int(value or 0)) / Decimal("100")
        return f"{amount:,.2f}"
    except Exception:
        return "0.00"


def _signed_money(value: Any) -> str:
    try:
        cents = int(value or 0)
        prefix = "+" if cents > 0 else ("-" if cents < 0 else "")
        return f"{prefix}{_money_cents(abs(cents))}"
    except Exception:
        return "0.00"


def _safe(value: Any) -> str:
    return html.escape(str(value or "-"), quote=True)


def _jalali(value: Any) -> str:
    text = str(value or "")
    try:
        import jdatetime
        dt = datetime.fromisoformat(text.replace("Z", "").split(".")[0])
        return jdatetime.datetime.fromgregorian(datetime=dt).strftime("%Y/%m/%d %H:%M")
    except Exception:
        return text[:16] if text else "-"


def _report_sign(tx_type: str, amount_cents: int, original_transfer_type: str = "") -> int:
    """آمد/طلبکاری مثبت و رفت/بدهکاری منفی، دقیقاً طبق قانون گزارش."""
    t = str(tx_type or "").strip().lower()
    original = str(original_transfer_type or "").strip().lower()
    if "cancel" in t and "reverse" in t:
        if original == "incoming":
            return -1
        if original == "outgoing":
            return 1
    if "incoming" in t:
        return -1

    if "outgoing" in t:
        return 1

    if t in {"deposit", "income", "credit", "آمد", "وارده"}:
        return 1

    if t in {"withdraw", "expense", "debit", "رفت", "خارجه"}:
        return -1
    return 1 if int(amount_cents or 0) >= 0 else -1


def _tx_label(tx_type: str) -> str:
    labels = {
        "deposit": "واریز / آمد",
        "withdraw": "برداشت / رفت",
        "transfer_incoming": "حواله وارده",
        "transfer_outgoing": "حواله صادره",
        "transfer_cancel_reverse": "برگشت حواله کنسل‌شده",
        "correction": "اصلاح حساب",
    }
    key = str(tx_type or "").lower()
    return labels.get(key, str(tx_type or "تراکنش"))


class AccountStatementService:
    ROWS_PER_PAGE = 22

    def __init__(self):
        self.db = get_db()

    def build(self, party_type: str, party_id: int, start: str = "", end: str = "") -> Dict[str, Any]:
        party_type = str(party_type).lower().strip()
        if party_type not in {"customer", "exchanger"}:
            raise ValueError("نوع طرف حساب نامعتبر است.")
        if int(party_id or 0) <= 0:
            raise ValueError("یک مشتری یا صراف مشخص را انتخاب کنید.")

        if party_type == "customer":
            party_table, code_col = "customers", "customer_code"
            tx_table, id_col = "customer_transactions", "customer_id"
            commission_sql = "0 AS commission"
        else:
            party_table, code_col = "exchangers", "exchanger_code"
            tx_table, id_col = "exchanger_transactions", "exchanger_id"
            commission_sql = "COALESCE(tx.commission,0) AS commission"

        party = self.db.fetch_one(
            f"SELECT id, full_name, {code_col} AS code, phone, address FROM {party_table} WHERE id=?",
            (int(party_id),),
        )
        if not party:
            raise ValueError("طرف حساب پیدا نشد.")
        party = _dict(party)

        params: List[Any] = [int(party_id)]
        conditions = [f"tx.{id_col}=?"]
        if end.strip():
            conditions.append("DATE(tx.created_at) <= DATE(?)")
            params.append(end.strip())
        where_sql = " AND ".join(conditions)

        rows = self.db.fetch_all(
            f"""
            SELECT tx.id, tx.created_at, tx.transaction_type, tx.amount,
                   tx.description, tx.reference_no, {commission_sql},
                   c.id AS currency_id, c.code AS currency_code, c.name AS currency_name,
                   tr.transfer_type AS original_transfer_type
            FROM {tx_table} tx
            JOIN currencies c ON c.id=tx.currency_id
            LEFT JOIN transfers tr ON tr.transfer_number=tx.reference_no
            WHERE {where_sql}
            ORDER BY c.code ASC, tx.created_at ASC, tx.id ASC
            """,
            tuple(params),
        ) or []

        grouped: Dict[str, Dict[str, Any]] = {}
        for raw in rows:
            r = _dict(raw)
            code = str(r.get("currency_code") or "-")
            group = grouped.setdefault(code, {
                "currency_code": code,
                "currency_name": r.get("currency_name") or code,
                "all_rows": [],
            })
            group["all_rows"].append(r)

        currency_sections = []
        for code, group in grouped.items():
            opening = 0
            visible = []
            credit_total = 0
            debit_total = 0
            for r in group["all_rows"]:
                raw_amount = int(r.get("amount") or 0)
                sign = _report_sign(r.get("transaction_type"), raw_amount, r.get("original_transfer_type"))
                amount = abs(raw_amount)
                created = str(r.get("created_at") or "")
                if start.strip() and created[:10] < start.strip():
                    opening += sign * amount
                    continue
                if sign > 0:
                    credit_total += amount
                else:
                    debit_total += amount
                visible.append({**r, "credit": amount if sign > 0 else 0, "debit": amount if sign < 0 else 0})

            running = opening
            for index, r in enumerate(visible, 1):
                running += int(r["credit"]) - int(r["debit"])
                r["row_no"] = index
                r["running_balance"] = running
                r["date_display"] = _jalali(r.get("created_at"))
                r["reference_display"] = r.get("reference_no") or f"TX-{r.get('id')}"
                r["description_display"] = str(r.get("description") or "").strip() or _tx_label(r.get("transaction_type"))

            currency_sections.append({
                "currency_code": code,
                "currency_name": group["currency_name"],
                "opening": opening,
                "credit_total": credit_total,
                "debit_total": debit_total,
                "closing": opening + credit_total - debit_total,
                "rows": visible,
            })

        balance_table = "customer_balances" if party_type == "customer" else "exchanger_balances"
        balance_id_col = "customer_id" if party_type == "customer" else "exchanger_id"
        balance_rows = self.db.fetch_all(
            f"SELECT c.code,c.name,b.balance FROM {balance_table} b JOIN currencies c ON c.id=b.currency_id WHERE b.{balance_id_col}=? ORDER BY c.code",
            (int(party_id),),
        ) or []
        known = {s["currency_code"] for s in currency_sections}
        for raw in balance_rows:
            r = _dict(raw)
            code = str(r.get("code") or "-")
            if code not in known:
                currency_sections.append({
                    "currency_code": code,
                    "currency_name": r.get("name") or code,
                    "opening": 0,
                    "credit_total": 0,
                    "debit_total": 0,
                    "closing": 0,
                    "rows": [],
                })

        currency_sections.sort(key=lambda item: item["currency_code"])
        return {
            "party_type": party_type,
            "party": party,
            "start": start.strip(),
            "end": end.strip(),
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "currencies": currency_sections,
        }

    def _summary_html(self, statement: Dict[str, Any]) -> str:
        cards = []
        for item in statement["currencies"]:
            closing_class = "positive" if item["closing"] >= 0 else "negative"
            cards.append(f"""
            <section class="currency-summary">
              <div class="currency-head"><b>{_safe(item['currency_code'])}</b><span>{_safe(item['currency_name'])}</span></div>
              <div class="summary-grid">
                <div><small>مانده از قبل</small><strong class="num">{_signed_money(item['opening'])}</strong></div>
                <div><small>جمع آمد / طلبکاری</small><strong class="positive num">+{_money_cents(item['credit_total'])}</strong></div>
                <div><small>جمع رفت / بدهکاری</small><strong class="negative num">-{_money_cents(item['debit_total'])}</strong></div>
                <div><small>صافی بیلانس نهایی</small><strong class="{closing_class} num">{_signed_money(item['closing'])}</strong></div>
              </div>
            </section>
            """)
        return "".join(cards) or '<p class="empty">هیچ بیلانسی موجود نیست.</p>'

    def render_html(self, statement: Dict[str, Any]) -> str:
        company = SETTINGS.get("company_name") or SETTINGS.get("name_company") or "سیستم مدیریت صرافی"
        party = statement["party"]
        period = f"از {statement['start'] or 'ابتدا'} تا {statement['end'] or 'امروز'}"
        pages = []
        page_no = 0
        for section in statement["currencies"]:
            rows = section["rows"]
            chunks = [rows[i:i + self.ROWS_PER_PAGE] for i in range(0, len(rows), self.ROWS_PER_PAGE)] or [[]]
            carried = section["opening"]
            for chunk_index, chunk in enumerate(chunks):
                page_no += 1
                page_credit = sum(int(r["credit"]) for r in chunk)
                page_debit = sum(int(r["debit"]) for r in chunk)
                page_end = carried + page_credit - page_debit
                row_html = []
                for r in chunk:
                    bal_class = "positive" if int(r["running_balance"]) >= 0 else "negative"
                    row_html.append(f"""
                    <tr><td>{r['row_no']}</td><td>{_safe(r['date_display'])}</td><td>{_safe(r['reference_display'])}</td>
                    <td class="desc">{_safe(r['description_display'])}</td>
                    <td class="positive num">{('+' + _money_cents(r['credit'])) if r['credit'] else ''}</td>
                    <td class="negative num">{('-' + _money_cents(r['debit'])) if r['debit'] else ''}</td>
                    <td class="{bal_class} num">{_signed_money(r['running_balance'])}</td></tr>
                    """)
                first_summary = self._summary_html(statement) if page_no == 1 else ""
                carry_label = "مانده منقول از صفحه قبل" if chunk_index else "مانده از قبل"
                next_label = "منقول‌شده به صفحه بعد" if chunk_index < len(chunks) - 1 else "صافی بیلانس نهایی"
                pages.append(f"""
                <article class="page">
                  <header class="report-header"><div><h1>{_safe(company)}</h1><h2>صورت حساب چندارزی</h2></div>
                  <div class="meta">تاریخ تولید: {_safe(statement['generated_at'])}<br>دوره گزارش: {_safe(period)}</div></header>
                  <div class="party-box"><b>نام طرف حساب:</b> {_safe(party.get('full_name'))}
                  <span><b>کد:</b> {_safe(party.get('code'))}</span><span><b>تلفن:</b> {_safe(party.get('phone'))}</span></div>
                  {first_summary}
                  <div class="currency-title">گردش حساب {_safe(section['currency_name'])} ({_safe(section['currency_code'])})</div>
                  <table><thead><tr><th>ردیف</th><th>تاریخ و ساعت</th><th>شماره سند</th><th>شرح دقیق تراکنش</th>
                  <th>آمد / طلبکاری (+)</th><th>رفت / بدهکاری (-)</th><th>مانده لحظه‌ای</th></tr></thead>
                  <tbody><tr class="carry"><td colspan="6">{carry_label}</td><td class="num">{_signed_money(carried)}</td></tr>
                  {''.join(row_html) if row_html else '<tr><td colspan="7" class="empty">در این بازه تراکنشی ثبت نشده است.</td></tr>'}
                  </tbody><tfoot><tr><td colspan="4">جمع این صفحه</td><td class="positive num">+{_money_cents(page_credit)}</td>
                  <td class="negative num">-{_money_cents(page_debit)}</td><td class="num">{_signed_money(page_end)}</td></tr>
                  <tr class="next"><td colspan="6">{next_label}</td><td class="num">{_signed_money(page_end)}</td></tr></tfoot></table>
                  <footer>صفحه {page_no}</footer>
                </article>
                """)
                carried = page_end

        return f"""<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">
<title>صورت حساب {_safe(party.get('full_name'))}</title><style>
@page{{size:A4 portrait;margin:10mm}}*{{box-sizing:border-box}}body{{margin:0;background:#e9edf3;color:#172033;font-family:Tahoma,'Segoe UI',Arial,sans-serif;direction:rtl}}
.page{{width:190mm;min-height:277mm;margin:8mm auto;background:#fff;padding:9mm;position:relative;page-break-after:always;box-shadow:0 2px 18px #0002}}.page:last-child{{page-break-after:auto}}
.report-header{{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #174a8b;padding-bottom:8px}}h1{{font-size:18px;margin:0;color:#123f78}}h2{{font-size:14px;margin:5px 0 0}}.meta{{font-size:10px;line-height:1.8;text-align:left}}
.party-box{{margin:9px 0;padding:8px 10px;border:1px solid #cbd5e1;background:#f8fafc;border-radius:6px;font-size:11px}}.party-box span{{margin-right:24px}}
.currency-summary{{border:1px solid #b7c7dc;border-radius:7px;margin:7px 0;overflow:hidden}}.currency-head{{display:flex;justify-content:space-between;background:#174a8b;color:#fff;padding:6px 10px;font-size:11px}}
.summary-grid{{display:grid;grid-template-columns:repeat(4,1fr)}}.summary-grid>div{{padding:7px;border-left:1px solid #d7e0ea;text-align:center}}.summary-grid>div:last-child{{border-left:0}}small{{display:block;color:#5c6878;font-size:8.5px;margin-bottom:4px}}strong{{font-size:11px}}
.currency-title{{background:#eef4fb;border-right:4px solid #f59e0b;padding:7px 9px;margin:9px 0 5px;font-weight:bold;font-size:11px}}
table{{width:100%;border-collapse:collapse;table-layout:fixed;font-size:8.5px}}th,td{{border:1px solid #bac5d3;padding:5px 4px;text-align:center;vertical-align:middle;overflow-wrap:anywhere}}th{{background:#174a8b;color:#fff}}
tbody tr:nth-child(odd){{background:#fff}}tbody tr:nth-child(even){{background:#f4f6f8}}th:nth-child(1),td:nth-child(1){{width:6%}}th:nth-child(2),td:nth-child(2){{width:14%}}th:nth-child(3),td:nth-child(3){{width:13%}}th:nth-child(4),td:nth-child(4){{width:28%}}th:nth-child(5),td:nth-child(5),th:nth-child(6),td:nth-child(6){{width:13%}}th:nth-child(7),td:nth-child(7){{width:13%}}
.desc{{text-align:right}}.num{{direction:ltr;unicode-bidi:isolate}}.positive{{color:#087d42;font-weight:bold}}.negative{{color:#c62828;font-weight:bold}}.carry{{background:#fff8df!important;font-weight:bold}}tfoot td{{font-weight:bold;background:#eaf1f9}}tfoot .next td{{background:#fff1d6;border-top:2px solid #f59e0b}}.empty{{padding:20px;color:#6b7280}}
footer{{position:absolute;bottom:5mm;left:9mm;right:9mm;text-align:center;color:#6b7280;font-size:8px;border-top:1px solid #d4dbe4;padding-top:4px}}@media print{{body{{background:#fff}}.page{{margin:0;box-shadow:none;width:auto;min-height:277mm}}}}
</style></head><body>{''.join(pages)}</body></html>"""

    def write_html(self, statement: Dict[str, Any], path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.render_html(statement), encoding="utf-8")
        return path

    def write_pdf(self, statement: Dict[str, Any], path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="sarafi_report_") as temp_dir:
            html_path = Path(temp_dir) / "statement.html"
            self.write_html(statement, html_path)

            # اگر WeasyPrint موجود باشد، سریع‌ترین و پایدارترین راه است.
            try:
                from weasyprint import HTML
                HTML(filename=str(html_path)).write_pdf(str(path))
                if path.exists() and path.stat().st_size >= 1000:
                    return path
            except Exception:
                pass

            # در ویندوز معمولاً Edge از قبل نصب است؛ بدون پنجره PDF می‌سازد.
            browser = self._find_browser()
            browser_error = ""
            if browser:
                try:
                    profile = Path(temp_dir) / "browser_profile"
                    command = [
                        browser, "--headless=new", "--disable-gpu", "--no-sandbox",
                        "--disable-extensions", "--no-pdf-header-footer",
                        f"--user-data-dir={profile}", f"--print-to-pdf={path.resolve()}",
                        html_path.resolve().as_uri(),
                    ]
                    result = subprocess.run(command, capture_output=True, text=True, timeout=45)
                    if result.returncode == 0 and path.exists() and path.stat().st_size >= 1000:
                        return path
                    browser_error = result.stderr[-500:]
                except Exception as exc:
                    browser_error = str(exc)

            raise RuntimeError(
                "ساخت PDF انجام نشد. Microsoft Edge یا Google Chrome را نصب/فعال کنید. "
                f"جزئیات: {browser_error}"
            )

    @staticmethod
    def _find_browser() -> Optional[str]:
        for name in ["msedge", "chrome", "google-chrome", "chromium", "chromium-browser"]:
            found = shutil.which(name)
            if found:
                return found
        if sys.platform.startswith("win"):
            roots = [os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")]
            relative = [Path("Microsoft/Edge/Application/msedge.exe"), Path("Google/Chrome/Application/chrome.exe")]
            for root in roots:
                if not root:
                    continue
                for rel in relative:
                    candidate = Path(root) / rel
                    if candidate.exists():
                        return str(candidate)
        return None
