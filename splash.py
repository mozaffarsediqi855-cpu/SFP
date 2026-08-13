from __future__ import annotations

from datetime import datetime
from pathlib import Path

import customtkinter as ctk
from PIL import Image
from utils.image_tools import cover_ctk_image


class CorporateSplash(ctk.CTkToplevel):
    """Splash شرکتی سریع ۴ ثانیه‌ای — فقط لودینگ، بدون خوش‌آمدید."""

    def __init__(
        self,
        parent,
        company_name="SEDIQI Finance Pro",
        subtitle="سیستم جامع مدیریت صرافی",
        duration_ms=4000,
    ):
        super().__init__(parent)

        self.duration_ms = max(2500, int(duration_ms))
        self.company_name = company_name
        self.subtitle = subtitle

        self._closed = False
        self._animation_job = None
        self._progress = 0.0
        self._step_delay_ms = 40
        self._progress_step = self._step_delay_ms / float(self.duration_ms)

        self.overrideredirect(True)
        self.configure(fg_color="#020617")

        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        width = min(1000, screen_w - 100)
        height = min(600, screen_h - 100)
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

        self._build_ui()
        self._animation_job = self.after(self._step_delay_ms, self._animate)

    def _build_ui(self):
        # پس‌زمینه گرادیانتی با Canvas
        import tkinter as tk
        self.canvas = tk.Canvas(self, highlightthickness=0, bg="#020617")
        self.canvas.pack(fill="both", expand=True)

        # گرادیان ساده با مستطیل‌های رنگی
        for i in range(60):
            ratio = i / 60
            r = int(2 + ratio * 8)
            g = int(6 + ratio * 15)
            b = int(23 + ratio * 40)
            color = f"#{r:02x}{g:02x}{b:02x}"
            self.canvas.create_rectangle(
                0, i * 10, 2000, (i + 1) * 10,
                fill=color, outline=""
            )

        # کارت مرکزی شیشه‌ای
        card_x = self.winfo_screenwidth() // 2 - 200
        card_y = self.winfo_screenheight() // 2 - 180
        self.canvas.create_rectangle(
            card_x - 20, card_y - 20, card_x + 420, card_y + 360,
            fill="#0b1426", outline="#d4af37", width=2, stipple="gray50"
        )

        # لوگو
        logo_path = Path(__file__).resolve().parents[1] / "assets" / "sfp_logo.png"
        try:
            self._logo_ctk = cover_ctk_image(logo_path, (160, 160), shape="rounded", radius=28, focus=(0.5, 0.5))
            self.logo_label = ctk.CTkLabel(self, image=self._logo_ctk, text="", bg_color="#0b1426")
            self.logo_label.place(relx=0.5, y=card_y + 80, anchor="center")
        except Exception:
            self.logo_label = ctk.CTkLabel(self, text="SFP", font=("Arial", 48, "bold"), text_color="#d4af37", bg_color="#0b1426")
            self.logo_label.place(relx=0.5, y=card_y + 80, anchor="center")

        # نام شرکت
        self.name_label = ctk.CTkLabel(
            self, text=self.company_name,
            font=("Arial", 26, "bold"), text_color="#ffd700", bg_color="#0b1426"
        )
        self.name_label.place(relx=0.5, y=card_y + 170, anchor="center")

        # زیرعنوان
        self.sub_label = ctk.CTkLabel(
            self, text=self.subtitle,
            font=("Arial", 14), text_color="#9ca3af", bg_color="#0b1426"
        )
        self.sub_label.place(relx=0.5, y=card_y + 210, anchor="center")

        # نوار پیشرفت
        self.progress = ctk.CTkProgressBar(
            self, width=320, height=8, corner_radius=4,
            progress_color="#d4af37", fg_color="#1e293b", bg_color="#0b1426"
        )
        self.progress.place(relx=0.5, y=card_y + 260, anchor="center")
        self.progress.set(0)

        # درصد
        self.percent = ctk.CTkLabel(
            self, text="0%", font=("Consolas", 12, "bold"),
            text_color="#d4af37", bg_color="#0b1426"
        )
        self.percent.place(relx=0.5, y=card_y + 285, anchor="center")

        # وضعیت
        self.status = ctk.CTkLabel(
            self, text="در حال راه‌اندازی...",
            font=("Arial", 11), text_color="#64748b", bg_color="#0b1426"
        )
        self.status.place(relx=0.5, y=card_y + 315, anchor="center")

        # نسخه
        self.version = ctk.CTkLabel(
            self, text="v2.0  •  © 2026 SFP",
            font=("Arial", 9), text_color="#475569", bg_color="#0b1426"
        )
        self.version.place(relx=0.5, y=card_y + 345, anchor="center")

    def _animate(self):
        if self._closed:
            return

        self._progress = min(1.0, self._progress + self._progress_step)
        self.progress.set(self._progress)
        self.percent.configure(text=f"{int(self._progress * 100)}%")

        p = self._progress
        if p < 0.20:
            self.status.configure(text="در حال بارگذاری هسته سیستم...")
        elif p < 0.40:
            self.status.configure(text="بررسی امنیت پایگاه داده...")
        elif p < 0.60:
            self.status.configure(text="بارگذاری فونت‌ها و ترجمه‌ها...")
        elif p < 0.80:
            self.status.configure(text="آماده‌سازی رابط کاربری...")
        elif p < 0.95:
            self.status.configure(text="در حال ورود به سیستم...")
        else:
            self.status.configure(text="آماده")

        if self._progress < 1.0:
            self._animation_job = self.after(self._step_delay_ms, self._animate)
        else:
            self._animation_job = None

    def set_loading_state(self, text=None, progress=None):
        if self._closed:
            return
        if text is not None:
            try:
                self.status.configure(text=str(text))
            except Exception:
                pass
        if progress is not None:
            try:
                value = max(0.0, min(1.0, float(progress)))
                self._progress = max(self._progress, value)
                self.progress.set(self._progress)
                self.percent.configure(text=f"{int(self._progress * 100)}%")
            except Exception:
                pass
        try:
            self.update_idletasks()
        except Exception:
            pass

    def close_splash(self):
        if self._closed:
            return
        self._closed = True
        if self._animation_job is not None:
            try:
                self.after_cancel(self._animation_job)
            except Exception:
                pass
            self._animation_job = None
        try:
            self.withdraw()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass