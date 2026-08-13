# services/dashboard_analytics.py
# ============================================================
# منبع داده نمودار قابل انتخاب داشبورد
#
# metric:
#   status_count      تعداد حواله‌ها بر اساس وضعیت
#   transfer_turnover گردش مبلغ حواله‌ها بر اساس روز
#   commission        مجموع کمیشن بر اساس روز
#   currency_turnover گردش حواله‌ها بر اساس ارز
#   treasury          موجودی فعلی صندوق بر اساس ارز
#
# period_days:
#   1, 7, 30, 90 یا هر تعداد روز دلخواه
# ============================================================

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List

from db.database import get_db
from db.models import from_cents


class DashboardAnalytics:
    METRICS = {
        "daily_profit_loss": "سود و زیان امروز",
        "status_count": "وضعیت حواله‌ها",
        "transfer_turnover": "گردش حواله‌ها",
        "commission": "کمیشن",
        "currency_turnover": "گردش ارزها",
        "treasury": "موجودی صندوق",
    }

    @staticmethod
    def available_metrics() -> Dict[str, str]:
        return dict(DashboardAnalytics.METRICS)

    @staticmethod
    def get_chart_data(
        metric: str = "transfer_turnover",
        period_days: int = 30,
    ) -> Dict[str, Any]:
        if metric not in DashboardAnalytics.METRICS:
            metric = "transfer_turnover"

        try:
            period_days = max(1, min(int(period_days), 3650))
        except Exception:
            period_days = 30

        if metric == "daily_profit_loss":
            return DashboardAnalytics._daily_profit_loss()
        if metric == "status_count":
            return DashboardAnalytics._status_count(period_days)
        if metric == "commission":
            return DashboardAnalytics._daily_amount(period_days, "commission")
        if metric == "currency_turnover":
            return DashboardAnalytics._currency_turnover(period_days)
        if metric == "treasury":
            return DashboardAnalytics._treasury()
        return DashboardAnalytics._daily_amount(period_days, "amount")

    @staticmethod
    def _since(days: int) -> str:
        return (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d 00:00:00")

    @staticmethod
    def _daily_profit_loss() -> Dict[str, Any]:
        """
        سود و زیان واقعی امروز به تفکیک ساعت.

        درآمد = درآمدهای ثبت‌شده + کمیشن حواله‌های غیرکنسل
        هزینه = هزینه‌های ثبت‌شده
        همه مبلغ‌ها با نرخ جاری به ارز پایه (USD پیش‌فرض) تبدیل می‌شوند.
        """
        db = get_db()

        def rate_for(currency_id: int) -> float:
            row = db.fetch_one(
                """
                SELECT COALESCE(er.rate, 1) AS rate
                FROM currencies c
                LEFT JOIN exchange_rates er ON er.currency_id = c.id
                WHERE c.id = ?
                """,
                (currency_id,),
            )
            try:
                value = float(row["rate"] if row else 1)
                return value if value > 0 else 1.0
            except Exception:
                return 1.0

        hourly_income = [0.0] * 24
        hourly_expense = [0.0] * 24

        income_rows = db.fetch_all(
            """
            SELECT currency_id, amount, CAST(strftime('%H', created_at, 'localtime') AS INTEGER) AS hour
            FROM incomes
            WHERE date(created_at, 'localtime') = date('now', 'localtime')
            """
        ) or []

        expense_rows = db.fetch_all(
            """
            SELECT currency_id, amount, CAST(strftime('%H', created_at, 'localtime') AS INTEGER) AS hour
            FROM expenses
            WHERE date(created_at, 'localtime') = date('now', 'localtime')
            """
        ) or []

        commission_rows = db.fetch_all(
            """
            SELECT currency_id, commission AS amount,
                   CAST(strftime('%H', COALESCE(executed_at, completed_at, created_at), 'localtime') AS INTEGER) AS hour
            FROM transfers
            WHERE date(COALESCE(executed_at, completed_at, created_at), 'localtime') = date('now', 'localtime')
              AND status != 'cancelled'
              AND COALESCE(commission, 0) != 0
            """
        ) or []

        rate_cache: Dict[int, float] = {}

        def to_base(row) -> float:
            currency_id = int(row["currency_id"])
            if currency_id not in rate_cache:
                rate_cache[currency_id] = rate_for(currency_id)
            rate = rate_cache[currency_id]
            amount = float(from_cents(row["amount"] or 0))
            return amount / rate if rate else amount

        for row in income_rows:
            hour = max(0, min(int(row["hour"] or 0), 23))
            hourly_income[hour] += abs(to_base(row))

        for row in commission_rows:
            hour = max(0, min(int(row["hour"] or 0), 23))
            hourly_income[hour] += abs(to_base(row))

        for row in expense_rows:
            hour = max(0, min(int(row["hour"] or 0), 23))
            hourly_expense[hour] += abs(to_base(row))

        now_hour = datetime.now().hour
        cumulative = 0.0
        data = []

        for hour in range(now_hour + 1):
            cumulative += hourly_income[hour] - hourly_expense[hour]
            data.append(
                {
                    "label": f"{hour:02d}:00",
                    "value": round(cumulative, 2),
                    "income": round(hourly_income[hour], 2),
                    "expense": round(hourly_expense[hour], 2),
                }
            )

        total_income = round(sum(hourly_income), 2)
        total_expense = round(sum(hourly_expense), 2)
        net_profit = round(total_income - total_expense, 2)

        return {
            "metric": "daily_profit_loss",
            "title": "سود و زیان امروز",
            "chart_type": "profit_loss",
            "period_days": 1,
            "currency": "USD",
            "summary": {
                "income": total_income,
                "expense": total_expense,
                "net": net_profit,
            },
            "data": data,
        }

    @staticmethod
    def _status_count(days: int) -> Dict[str, Any]:
        rows = get_db().fetch_all(
            """
            SELECT status, COUNT(*) AS value
            FROM transfers
            WHERE created_at >= ?
            GROUP BY status
            """,
            (DashboardAnalytics._since(days),),
        ) or []

        labels = {
            "pending": "در حال اجرا",
            "passed": "اجرا شده",
            "completed": "اجرا شده",
            "cancelled": "کنسل شده",
        }
        merged: Dict[str, int] = {}
        for row in rows:
            label = labels.get(str(row["status"]), str(row["status"]))
            merged[label] = merged.get(label, 0) + int(row["value"] or 0)

        return {
            "metric": "status_count",
            "title": "وضعیت حواله‌ها",
            "chart_type": "pie",
            "period_days": days,
            "data": [{"label": key, "value": value} for key, value in merged.items()],
        }

    @staticmethod
    def _daily_amount(days: int, field: str) -> Dict[str, Any]:
        field = "commission" if field == "commission" else "amount"
        rows = get_db().fetch_all(
            f"""
            SELECT DATE(created_at) AS day, SUM(ABS({field})) AS value
            FROM transfers
            WHERE created_at >= ?
              AND status != 'cancelled'
            GROUP BY DATE(created_at)
            ORDER BY day
            """,
            (DashboardAnalytics._since(days),),
        ) or []

        title = "کمیشن روزانه" if field == "commission" else "گردش روزانه حواله‌ها"
        return {
            "metric": "commission" if field == "commission" else "transfer_turnover",
            "title": title,
            "chart_type": "line",
            "period_days": days,
            "data": [
                {
                    "label": str(row["day"]),
                    "value": float(from_cents(row["value"] or 0)),
                }
                for row in rows
            ],
        }

    @staticmethod
    def _currency_turnover(days: int) -> Dict[str, Any]:
        rows = get_db().fetch_all(
            """
            SELECT c.code AS label, SUM(ABS(t.amount) + ABS(t.commission)) AS value
            FROM transfers t
            JOIN currencies c ON c.id = t.currency_id
            WHERE t.created_at >= ?
              AND t.status != 'cancelled'
            GROUP BY c.id, c.code
            ORDER BY value DESC
            """,
            (DashboardAnalytics._since(days),),
        ) or []

        return {
            "metric": "currency_turnover",
            "title": "گردش حواله بر اساس ارز",
            "chart_type": "bar",
            "period_days": days,
            "data": [
                {
                    "label": str(row["label"]),
                    "value": float(from_cents(row["value"] or 0)),
                }
                for row in rows
            ],
        }

    @staticmethod
    def _treasury() -> Dict[str, Any]:
        rows = get_db().fetch_all(
            """
            SELECT c.code AS label, COALESCE(t.cash_amount, 0) AS value
            FROM currencies c
            LEFT JOIN treasury t ON t.currency_id = c.id
            WHERE c.is_active = 1
            ORDER BY c.code
            """
        ) or []

        return {
            "metric": "treasury",
            "title": "موجودی فعلی صندوق",
            "chart_type": "bar",
            "period_days": None,
            "data": [
                {
                    "label": str(row["label"]),
                    "value": float(from_cents(row["value"] or 0)),
                }
                for row in rows
            ],
        }
