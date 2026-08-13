from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.append(str(BASE_DIR))
from config import reload_settings
from login import LoginWindow, ensure_user_defaults
from views.dashboard import Dashboard
from views.splash import CorporateSplash
from utils.backup_manager import run_auto_backup_if_due
import customtkinter as ctk
from db.database import get_db
from license.validator import validate_license
from license.activation import ActivationWindow


def _maximize(window):
    for method in [lambda: window.state("zoomed"), lambda: window.attributes("-zoomed", True)]:
        try:
            method()
            return
        except Exception:
            pass
    try:
        w, h = window.winfo_screenwidth(), window.winfo_screenheight()
        window.geometry(f"{w}x{h}+0+0")
    except Exception:
        pass


def ensure_fonts():
    try:
        from utils.font_manager import FontManager
        FontManager().ensure_fonts()
    except Exception:
        pass


def _schedule_deferred_backup(app) -> None:
    def run_backup():
        try:
            run_auto_backup_if_due()
        except Exception as exc:
            print("⚠️ BACKUP ERROR:", exc)
    try:
        app.after(1800, run_backup)
    except Exception:
        pass


def _check_database_health() -> None:
    result = get_db().health_check()
    if not result.get("ok"):
        integrity = result.get("integrity", "unknown")
        foreign_errors = result.get("foreign_key_errors", [])
        raise RuntimeError(
            f"سلامت دیتابیس تأیید نشد. integrity={integrity}, foreign_key_errors={len(foreign_errors)}"
        )


def _pump_tk(root, seconds=0.03):
    import time
    deadline = time.monotonic() + max(0.0, float(seconds))
    while time.monotonic() < deadline:
        try:
            root.update_idletasks()
            root.update()
        except Exception:
            break
        time.sleep(0.005)


class WelcomeWindow(ctk.CTkToplevel):
    """پنجره خوش‌آمدید کوتاه بعد از لاگین موفق."""

    def __init__(self, parent, username: str, role: str):
        super().__init__(parent)
        self.overrideredirect(True)
        self.configure(fg_color="#020617")

        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        w, h = 500, 300
        x = (screen_w - w) // 2
        y = (screen_h - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")

        # پس‌زمینه
        self.canvas = ctk.CTkCanvas(self, highlightthickness=0, bg="#020617")
        self.canvas.pack(fill="both", expand=True)

        # کارت
        card = ctk.CTkFrame(self, width=460, height=260, fg_color="#0b1426",
                              corner_radius=24, border_width=2, border_color="#d4af37")
        card.place(relx=0.5, rely=0.5, anchor="center")

        # ✅ لوگوی تصویری به جای ایموجی
        try:
            from config import ASSETS_DIR
            logo_path = ASSETS_DIR / "sfp_logo.png"
            if logo_path.exists():
                from PIL import Image
                img = Image.open(logo_path).convert("RGBA")
                img.thumbnail((80, 80), Image.LANCZOS)
                logo_img = ctk.CTkImage(light_image=img, dark_image=img, size=(80, 80))
                icon = ctk.CTkLabel(self, image=logo_img, text="", bg_color="#0b1426")
                icon.place(relx=0.5, y=70, anchor="center")
                self._welcome_logo_ref = logo_img  # keep reference
            else:
                raise FileNotFoundError()
        except Exception:
            icon = ctk.CTkLabel(self, text="👋", font=("Arial", 48), bg_color="#0b1426")
            icon.place(relx=0.5, y=70, anchor="center")

        # پیام خوش‌آمدید
        role_fa = "مدیر سیستم" if role == "admin" else "کارمند"
        msg = ctk.CTkLabel(self, text=f"خوش آمدید، {username}",
                           font=("Arial", 22, "bold"), text_color="#ffffff", bg_color="#0b1426")
        msg.place(relx=0.5, y=140, anchor="center")

        sub = ctk.CTkLabel(self, text=f"ورود به عنوان {role_fa}  •  SFP Finance Pro",
                             font=("Arial", 12), text_color="#94a3b8", bg_color="#0b1426")
        sub.place(relx=0.5, y=180, anchor="center")

        # نوار پیشرفت
        self.progress = ctk.CTkProgressBar(self, width=300, height=6, corner_radius=3,
                                            progress_color="#d4af37", fg_color="#1e293b", bg_color="#0b1426")
        self.progress.place(relx=0.5, y=230, anchor="center")
        self.progress.set(0)

        self._animate_progress()

    def _animate_progress(self, step=0):
        if step > 20:
            self.destroy()
            return
        self.progress.set(step / 20)
        self.after(80, lambda: self._animate_progress(step + 1))


def _prepare_first_window():
    import time
    started = time.monotonic()

    settings = reload_settings()
    require_login = bool(settings.get("require_login", True))

    if require_login:
        first_window = LoginWindow()
    else:
        first_window = Dashboard(
            current_role="admin", current_user="Admin", permissions={"all": True}
        )

    try:
        first_window.withdraw()
        first_window.update_idletasks()
    except Exception:
        pass

    splash = CorporateSplash(
        first_window,
        company_name="SEDIQI Finance Pro",
        subtitle="سیستم جامع مدیریت صرافی",
        duration_ms=4000,
    )

    try:
        splash.transient(first_window)
        splash.lift()
        splash.focus_force()
    except Exception:
        pass

    try:
        splash.set_loading_state("در حال آماده‌سازی فونت‌ها...", 0.10)
        _pump_tk(first_window, 0.15)
        ensure_fonts()

        splash.set_loading_state("در حال بررسی سلامت پایگاه داده...", 0.30)
        _pump_tk(first_window, 0.15)
        _check_database_health()

        splash.set_loading_state("در حال آماده‌سازی کاربران و تنظیمات...", 0.55)
        _pump_tk(first_window, 0.15)
        ensure_user_defaults(settings)

        splash.set_loading_state("در حال بارگذاری خدمات سیستم...", 0.75)
        _pump_tk(first_window, 0.15)

        splash.set_loading_state("سیستم آماده است", 1.0)
        _pump_tk(first_window, 0.20)

        # بستن Splash
        try:
            splash.withdraw()
        except Exception:
            pass
        splash.close_splash()

        # نمایش لاگین
        try:
            first_window.deiconify()
            first_window.update_idletasks()
            first_window.lift()
            first_window.focus_force()
            first_window.after(80, lambda: _maximize(first_window))
        except Exception:
            pass

        return first_window, require_login

    except Exception:
        try:
            splash.close_splash()
        except Exception:
            pass
        try:
            first_window.destroy()
        except Exception:
            pass
        raise


def run_app():
    result = validate_license()
    while not result.is_valid:
        if not ActivationWindow().show():
            sys.exit(0)
        result = validate_license()

    first_window, require_login = _prepare_first_window()

    if require_login:
        login = first_window
        login.mainloop()

        authenticated = bool(getattr(login, "authenticated", False))
        logged_role = getattr(login, "logged_role", None)
        logged_user = getattr(login, "logged_user", None)
        logged_permissions = getattr(login, "logged_permissions", {})

        if not authenticated:
            return

        # خوش‌آمدید کوتاه (هنوز روی همان پنجرهٔ لاگین، که زنده نگه داشته شده)
        welcome = WelcomeWindow(login, logged_user or "کاربر", logged_role or "admin")
        welcome.transient(login)
        welcome.lift()
        welcome.focus_force()
        login.wait_window(welcome)

        # فقط همین‌جا و درست قبل از ساخت داشبورد، پنجرهٔ لاگین را واقعاً نابود می‌کنیم
        try:
            login.destroy()
        except Exception:
            pass

        # باز کردن داشبورد
        app = Dashboard(
            current_role=logged_role,
            current_user=logged_user,
            permissions=logged_permissions,
        )
        app.after(0, lambda: _maximize(app))
        _schedule_deferred_backup(app)
        app.mainloop()
        return

    app = first_window
    app.after(0, lambda: _maximize(app))
    _schedule_deferred_backup(app)
    app.mainloop()


if __name__ == "__main__":
    run_app()
    