# services/balance_engine.py
# ============================================================
# لایه سازگاری پروژه
#
# منطق اصلی حواله از این پس داخل transfer_service.py است.
# این فایل برای خراب‌نشدن Viewهای فعلی، نام‌های قدیمی را نگه می‌دارد.
# ============================================================

from __future__ import annotations

from typing import Any, Optional

from services.transfer_service import (
    STATUS_CANCELLED,
    STATUS_PASSED,
    STATUS_PENDING,
    TRANSFER_INCOMING,
    TRANSFER_OUTGOING,
    TransferService,
)


class BalanceEngine:
    @staticmethod
    def create_transfer(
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
        **kwargs,
    ) -> int:
        return TransferService.create_transfer(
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
            user_id=user_id,
            branch_id=kwargs.get("branch_id"),
            device_id=kwargs.get("device_id"),
            idempotency_key=kwargs.get("idempotency_key", ""),
        )

    @staticmethod
    def create_passed_transfer(
        customer_id: Optional[int],
        exchanger_id: Optional[int],
        currency_id: int,
        amount: Any,
        commission: Any = 0,
        transfer_type: str = TRANSFER_OUTGOING,
        transfer_number: str = "",
        sender: str = "",
        receiver: str = "",
        destination: str = "",
        notes: str = "",
        user_id: Optional[int] = None,
        **kwargs,
    ) -> int:
        return BalanceEngine.create_transfer(
            customer_id=customer_id,
            exchanger_id=exchanger_id,
            currency_id=currency_id,
            amount=amount,
            commission=commission,
            transfer_type=transfer_type,
            status=STATUS_PASSED,
            transfer_number=transfer_number,
            sender=sender,
            receiver=receiver,
            destination=destination,
            notes=notes,
            user_id=user_id,
            **kwargs,
        )

    @staticmethod
    def pass_transfer(transfer_id: int, user_id: Optional[int] = None) -> None:
        TransferService.execute_transfer(transfer_id, user_id=user_id)

    @staticmethod
    def complete_transfer(transfer_id: int, user_id: Optional[int] = None) -> None:
        TransferService.execute_transfer(transfer_id, user_id=user_id)

    @staticmethod
    def cancel_transfer(
        transfer_id: int,
        user_id: Optional[int] = None,
        reason: str = "",
    ) -> None:
        TransferService.cancel_transfer(
            transfer_id,
            user_id=user_id,
            reason=reason,
        )

    @staticmethod
    def mark_cancelled_without_effect(
        transfer_id: int,
        user_id: Optional[int] = None,
    ) -> None:
        # نام قدیمی است؛ کنسل صحیح همیشه اثرهای مالی را برمی‌گرداند.
        TransferService.cancel_transfer(transfer_id, user_id=user_id)

    @staticmethod
    def calculate_transfer_effect(
        amount: Any,
        commission: Any,
        transfer_type: str,
    ):
        return TransferService.calculate_balance_effect(
            amount,
            commission,
            transfer_type,
        )
