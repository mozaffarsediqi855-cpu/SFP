# services/transfer_service.py
# ============================================================
# سرویس مرکزی و اتمیک حواله‌ها
#
# قانون مالی:
#   ثبت حواله:
#       فقط بیلانس مشتری/صراف تغییر می‌کند.
#       صندوق تغییر نمی‌کند.
#
#   اجرای حواله:
#       فقط صندوق تغییر می‌کند.
#
#   کنسل حواله:
#       اثر بیلانس برمی‌گردد.
#       اگر حواله اجرا شده باشد، اثر صندوق هم برمی‌گردد.
#       سپس مبلغ و کمیشن صفر می‌شود.
#
# این فایل مستقل از رابط کاربری است و بعداً می‌تواند عیناً
# به Backend آنلاین منتقل شود.
# ============================================================

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Optional
from uuid import uuid4

from db.database import get_db
from db.models import Customer, Exchanger, Treasury, to_cents, from_cents


TRANSFER_INCOMING = "incoming"
TRANSFER_OUTGOING = "outgoing"

STATUS_PENDING = "pending"
STATUS_PASSED = "passed"
STATUS_CANCELLED = "cancelled"


def _clean_text(value: Any, max_len: int = 255) -> str:
    return "" if value is None else str(value).strip()[:max_len]


def _normalize_transfer_type(value: str) -> str:
    value = _clean_text(value, 50).lower()
    if value in {"incoming", "in", "ورودی", "دخولی", "داخلی"}:
        return TRANSFER_INCOMING
    if value in {"outgoing", "out", "خروجی"}:
        return TRANSFER_OUTGOING
    raise ValueError("نوع حواله نامعتبر است؛ فقط ورودی یا خروجی مجاز است.")


def _normalize_status(value: str) -> str:
    value = _clean_text(value, 50).lower()
    if value in {"pending", "running", "in_progress", "در حال اجرا", "درحال اجرا", "در انتظار", "جاری"}:
        return STATUS_PENDING
    if value in {"passed", "pass", "completed", "complete", "اجرا شده", "پاس", "پاس شده", "تکمیل شده"}:
        return STATUS_PASSED
    if value in {"cancelled", "canceled", "cancel", "کنسل", "کنسل شده", "لغو", "لغو شده"}:
        return STATUS_CANCELLED
    raise ValueError("وضعیت حواله نامعتبر است.")


def _balance_sign(transfer_type: str) -> int:
    return -1 if _normalize_transfer_type(transfer_type) == TRANSFER_INCOMING else 1


def _treasury_sign(transfer_type: str) -> int:
    return 1 if _normalize_transfer_type(transfer_type) == TRANSFER_INCOMING else -1


def _total_cents(row: Dict[str, Any]) -> int:
    return int(row.get("amount") or 0) + int(row.get("commission") or 0)


class TransferService:
    """تنها نقطه مجاز برای ایجاد، اجرا و کنسل حواله."""

    @staticmethod
    def _table_columns(table: str) -> set[str]:
        db = get_db()
        rows = db.fetch_all(f"PRAGMA table_info({table})") or []
        return {str(row["name"]) for row in rows}

    @staticmethod
    def _has_column(table: str, column: str) -> bool:
        return column in TransferService._table_columns(table)

    @staticmethod
    def _next_transfer_number() -> str:
        db = get_db()
        prefix = f"TRF-{datetime.now():%Y%m%d}"
        row = db.fetch_one(
            """
            SELECT transfer_number
            FROM transfers
            WHERE transfer_number LIKE ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (f"{prefix}-%",),
        )
        number = 1
        if row:
            try:
                number = int(str(row["transfer_number"]).split("-")[-1]) + 1
            except Exception:
                number = 1
        return f"{prefix}-{number:04d}"

    @staticmethod
    def _get_transfer(transfer_id: int) -> Dict[str, Any]:
        row = get_db().fetch_one("SELECT * FROM transfers WHERE id = ?", (int(transfer_id),))
        if not row:
            raise ValueError("حواله پیدا نشد.")
        return dict(row)

    @staticmethod
    def _write_audit(
        *,
        action: str,
        transfer_id: int,
        user_id: Optional[int],
        details: str = "",
    ) -> None:
        """اگر جدول audit_events موجود باشد، رویداد را ثبت می‌کند."""
        db = get_db()
        try:
            tables = db.fetch_all(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='audit_events'"
            )
            if not tables:
                return

            columns = TransferService._table_columns("audit_events")
            data = {
                "event_uuid": str(uuid4()),
                "entity_type": "transfer",
                "entity_id": transfer_id,
                "action": action,
                "user_id": user_id,
                "details": details,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            usable = {k: v for k, v in data.items() if k in columns}
            if not usable:
                return
            names = ", ".join(usable)
            marks = ", ".join("?" for _ in usable)
            cur = db.execute(
                f"INSERT INTO audit_events ({names}) VALUES ({marks})",
                tuple(usable.values()),
            )
            cur.close()
        except Exception:
            # لاگ نباید عملیات مالی اصلی را خراب کند.
            pass

    @staticmethod
    def _apply_balance_effect(transfer: Dict[str, Any], reverse: bool = False) -> None:
        total = _total_cents(transfer)
        if total == 0:
            return

        sign = _balance_sign(transfer["transfer_type"])
        if reverse:
            sign *= -1

        amount = sign * total
        currency_id = transfer["currency_id"]
        transfer_number = _clean_text(transfer.get("transfer_number"), 80)
        customer_id = transfer.get("customer_id")
        exchanger_id = transfer.get("exchanger_id")
        user_id = transfer.get("user_id")

        if reverse:
            tx_type = "transfer_cancel_reverse"
            description = f"برگشت بیلانس حواله کنسل‌شده {transfer_number}"
        elif transfer["transfer_type"] == TRANSFER_INCOMING:
            tx_type = "transfer_incoming"
            description = f"حواله ورودی {transfer_number} - ثبت"
        else:
            tx_type = "transfer_outgoing"
            description = f"حواله خروجی {transfer_number} - ثبت"

        if customer_id is not None:
            Customer._update_balance_no_commit(customer_id, currency_id, amount)
            Customer._add_transaction_no_commit(
                customer_id=customer_id,
                currency_id=currency_id,
                transaction_type=tx_type,
                amount_cents=amount,
                description=description,
                reference_no=transfer_number,
                user_id=user_id,
            )

        if exchanger_id is not None:
            Exchanger._update_balance_no_commit(exchanger_id, currency_id, amount)
            Exchanger._add_transaction_no_commit(
                exchanger_id=exchanger_id,
                currency_id=currency_id,
                transaction_type=tx_type,
                amount_cents=amount,
                commission_cents=sign * int(transfer.get("commission") or 0),
                sender=_clean_text(transfer.get("sender"), 150),
                receiver=_clean_text(transfer.get("receiver"), 150),
                destination=_clean_text(transfer.get("destination"), 150),
                description=description,
                reference_no=transfer_number,
                user_id=user_id,
            )

    @staticmethod
    def _apply_treasury_effect(transfer: Dict[str, Any], reverse: bool = False) -> None:
        total = _total_cents(transfer)
        if total == 0:
            return

        sign = _treasury_sign(transfer["transfer_type"])
        if reverse:
            sign *= -1

        transfer_number = _clean_text(transfer.get("transfer_number"), 80)
        if reverse:
            operation = "transfer_cancel_reverse"
            description = f"برگشت صندوق حواله کنسل‌شده {transfer_number}"
        elif transfer["transfer_type"] == TRANSFER_INCOMING:
            operation = "transfer_incoming"
            description = f"حواله ورودی {transfer_number} - اجرا"
        else:
            operation = "transfer_outgoing"
            description = f"حواله خروجی {transfer_number} - اجرا"

        Treasury._update_cash_no_commit(
            currency_id=transfer["currency_id"],
            amount_cents=sign * total,
            description=description,
            reference_no=transfer_number,
            user_id=transfer.get("user_id"),
            operation=operation,
        )

    @staticmethod
    def create_transfer(
        *,
        customer_id: Optional[int],
        exchanger_id: Optional[int],
        currency_id: int,
        amount: Any,
        commission: Any = 0,
        transfer_type: str = TRANSFER_OUTGOING,
        status: str = STATUS_PENDING,
        transfer_number: str = "",
        sender: str = "",
        receiver: str = "",
        destination: str = "",
        notes: str = "",
        user_id: Optional[int] = None,
        branch_id: Optional[int] = None,
        device_id: Optional[int] = None,
        idempotency_key: str = "",
    ) -> int:
        db = get_db()

        transfer_type = _normalize_transfer_type(transfer_type)
        status = _normalize_status(status)
        amount_cents = abs(to_cents(amount))
        commission_cents = abs(to_cents(commission))

        if amount_cents <= 0:
            raise ValueError("مبلغ حواله باید بزرگ‌تر از صفر باشد.")
        if customer_id is None and exchanger_id is None:
            raise ValueError("حداقل یک مشتری یا صراف باید انتخاب شود.")
        if customer_id is not None and exchanger_id is not None:
            raise ValueError("یک حواله نمی‌تواند هم‌زمان متعلق به مشتری و صراف باشد.")

        columns = TransferService._table_columns("transfers")
        idempotency_key = _clean_text(idempotency_key, 120)

        with db.transaction():
            if idempotency_key and "idempotency_key" in columns:
                previous = db.fetch_one(
                    "SELECT id FROM transfers WHERE idempotency_key = ?",
                    (idempotency_key,),
                )
                if previous:
                    return int(previous["id"])

            transfer_number = (
                _clean_text(transfer_number, 80)
                or TransferService._next_transfer_number()
            )

            data = {
                "uuid": str(uuid4()),
                "transfer_number": transfer_number,
                "customer_id": customer_id,
                "exchanger_id": exchanger_id,
                "currency_id": int(currency_id),
                "amount": amount_cents,
                "commission": commission_cents,
                "sender": _clean_text(sender, 150),
                "receiver": _clean_text(receiver, 150),
                "destination": _clean_text(destination, 150),
                "transfer_type": transfer_type,
                "status": status,
                "notes": _clean_text(notes, 500),
                "user_id": user_id,
                "created_by": user_id,
                "branch_id": branch_id,
                "device_id": device_id,
                "idempotency_key": idempotency_key or None,
                "balance_effect_applied": 0 if status == STATUS_CANCELLED else 1,
                "treasury_effect_applied": 1 if status == STATUS_PASSED else 0,
                "completed_at": (
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    if status == STATUS_PASSED else None
                ),
                "executed_at": (
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    if status == STATUS_PASSED else None
                ),
            }
            usable = {key: value for key, value in data.items() if key in columns}
            names = ", ".join(usable)
            marks = ", ".join("?" for _ in usable)

            cursor = db.execute(
                f"INSERT INTO transfers ({names}) VALUES ({marks})",
                tuple(usable.values()),
            )
            transfer_id = int(cursor.lastrowid)
            cursor.close()

            transfer = TransferService._get_transfer(transfer_id)

            if status != STATUS_CANCELLED:
                TransferService._apply_balance_effect(transfer)

            if status == STATUS_PASSED:
                TransferService._apply_treasury_effect(transfer)

            TransferService._write_audit(
                action="transfer_created",
                transfer_id=transfer_id,
                user_id=user_id,
                details=f"status={status}; type={transfer_type}",
            )

            return transfer_id

    @staticmethod
    def execute_transfer(
        transfer_id: int,
        *,
        user_id: Optional[int] = None,
    ) -> None:
        db = get_db()
        columns = TransferService._table_columns("transfers")

        with db.transaction():
            transfer = TransferService._get_transfer(transfer_id)
            status = _normalize_status(transfer.get("status", ""))

            if status == STATUS_PASSED:
                return
            if status == STATUS_CANCELLED:
                raise ValueError("حواله کنسل‌شده قابل اجرا نیست.")

            treasury_applied = bool(
                int(transfer.get("treasury_effect_applied") or 0)
            ) if "treasury_effect_applied" in columns else False

            if not treasury_applied:
                TransferService._apply_treasury_effect(transfer)

            updates = {
                "status": STATUS_PASSED,
                "completed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "executed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "executed_by": user_id,
                "treasury_effect_applied": 1,
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            usable = {key: value for key, value in updates.items() if key in columns}
            sets = ", ".join(f"{key} = ?" for key in usable)
            cursor = db.execute(
                f"UPDATE transfers SET {sets} WHERE id = ? AND status = ?",
                (*usable.values(), int(transfer_id), STATUS_PENDING),
            )
            cursor.close()

            TransferService._write_audit(
                action="transfer_executed",
                transfer_id=int(transfer_id),
                user_id=user_id or transfer.get("user_id"),
            )

    @staticmethod
    def cancel_transfer(
        transfer_id: int,
        *,
        user_id: Optional[int] = None,
        reason: str = "",
    ) -> None:
        db = get_db()
        columns = TransferService._table_columns("transfers")

        with db.transaction():
            transfer = TransferService._get_transfer(transfer_id)
            status = _normalize_status(transfer.get("status", ""))

            if status == STATUS_CANCELLED:
                return

            balance_applied = (
                bool(int(transfer.get("balance_effect_applied") or 0))
                if "balance_effect_applied" in columns
                else True
            )
            treasury_applied = (
                bool(int(transfer.get("treasury_effect_applied") or 0))
                if "treasury_effect_applied" in columns
                else status == STATUS_PASSED
            )

            if balance_applied and _total_cents(transfer):
                TransferService._apply_balance_effect(transfer, reverse=True)

            if treasury_applied and _total_cents(transfer):
                TransferService._apply_treasury_effect(transfer, reverse=True)

            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            updates = {
                "status": STATUS_CANCELLED,
                "amount": 0,
                "commission": 0,
                "completed_at": None,
                "executed_at": None,
                "cancelled_at": now,
                "cancelled_by": user_id,
                "cancel_reason": _clean_text(reason, 500),
                "balance_effect_applied": 0,
                "treasury_effect_applied": 0,
                "updated_at": now,
            }
            usable = {key: value for key, value in updates.items() if key in columns}
            sets = ", ".join(f"{key} = ?" for key in usable)
            cursor = db.execute(
                f"UPDATE transfers SET {sets} WHERE id = ?",
                (*usable.values(), int(transfer_id)),
            )
            cursor.close()

            TransferService._write_audit(
                action="transfer_cancelled",
                transfer_id=int(transfer_id),
                user_id=user_id or transfer.get("user_id"),
                details=_clean_text(reason, 500),
            )

    @staticmethod
    def calculate_balance_effect(
        amount: Any,
        commission: Any,
        transfer_type: str,
    ) -> Decimal:
        sign = _balance_sign(transfer_type)
        total = abs(to_cents(amount)) + abs(to_cents(commission))
        return from_cents(sign * total)
