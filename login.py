from __future__ import annotations

import random

import customtkinter as ctk
from tkinter import messagebox
from pathlib import Path
from PIL import Image

from config import reload_settings, save_settings, ASSETS_DIR
from security import (
    generate_recovery_code, hash_secret, verify_secret,
    hash_password, verify_password, migrate_password_fields
)


def _install_tk_bgerror_filter(window):
    try:
        window.tk.eval(r"""
            if {[llength [info commands __sediqi_original_bgerror]] == 0} {
                if {[llength [info commands bgerror]] > 0} {
                    rename bgerror __sediqi_original_bgerror
                }
                proc bgerror {msg} {
                    if {[string match "*invalid command name*" $msg]} {
                        if {
                            [string match "*check_dpi_scaling*" $msg] ||
                            [string match "*_click_animation*" $msg] ||
                            [string match "*update*" $msg]
                        } {
                            return
                        }
                    }
                    if {[llength [info commands __sediqi_original_bgerror]] > 0} {
                        __sediqi_original_bgerror $msg
                    }
                }
            }
        """)
    except Exception:
        pass


def _cancel_after_jobs(window):
    try:
        jobs = window.tk.call("after", "info")
        for job in jobs:
            try:
                window.after_cancel(job)
            except Exception:
                pass
    except Exception:
        pass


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


def ensure_user_defaults(settings: dict) -> dict:
    changed = False
    settings, migrated = migrate_password_fields(settings)
    changed = changed or migrated
    if settings.get("employee_name") in (None, ""):
        settings["employee_name"] = "کارمند"
        changed = True
    default_permissions = {
        "dashboard": True, "customers": True, "exchangers": True,
        "transfers": True, "treasury": True, "reports": False,
        "journal": False, "notes": True, "settings": False,
        "rates": False, "backup": False, "delete": False, "edit": True,
    }
    permissions = settings.get("employee_permissions")
    if not isinstance(permissions, dict):
        settings["employee_permissions"] = default_permissions
        changed = True
    else:
        for key, value in default_permissions.items():
            if key not in permissions:
                permissions[key] = value
                changed = True
        settings["employee_permissions"] = permissions
    settings["require_login"] = True
    for key in ("admin_recovery_question", "admin_recovery_answer_hash", "admin_recovery_code_hash"):
        if key not in settings:
            settings[key] = ""
            changed = True
    if changed:
        save_settings(settings)
    return settings


class ParticleCanvas(ctk.CTkCanvas):
    """Canvas متحرک با ذرات درخشان طلایی."""

    def __init__(self, parent, **kwargs):
        super().__init__(parent, highlightthickness=0, **kwargs)
        self.particles = []
        self._animate_id = None
        self._create_particles(60)
        self._animate()

    def _create_particles(self, count):
        w = self.winfo_screenwidth()
        h = self.winfo_screenheight()
        for _ in range(count):
            self.particles.append({
                "x": random.randint(0, w),
                "y": random.randint(0, h),
                "size": random.randint(1, 3),
                "speed": random.uniform(0.3, 1.5),
                "opacity": random.uniform(0.1, 0.9),
                "direction": random.uniform(-0.5, 0.5),
            })

    def _animate(self):
        self.delete("particle")
        w = self.winfo_width() or 1920
        h = self.winfo_height() or 1080
        for p in self.particles:
            p["y"] -= p["speed"]
            p["x"] += p["direction"]
            if p["y"] < -10:
                p["y"] = h + 10
                p["x"] = random.randint(0, w)
            alpha = int(p["opacity"] * 255)
            r = min(255, int(alpha * 0.83))
            g = min(255, int(alpha * 0.69))
            b = min(255, int(alpha * 0.22))
            color = f"#{r:02x}{g:02x}{b:02x}"
            self.create_oval(
                p["x"] - p["size"], p["y"] - p["size"],
                p["x"] + p["size"], p["y"] + p["size"],
                fill=color, outline="", tags="particle"
            )
        self._animate_id = self.after(30, self._animate)

    def stop(self):
        if self._animate_id:
            self.after_cancel(self._animate_id)
            self._animate_id = None


class LoginWindow(ctk.CTk):
    """صفحه ورود انیمیشنی با افکت‌های بصری حرفه‌ای."""

    def __init__(self, selected_role: str = "admin"):
        super().__init__()

        self.authenticated = False
        self.logged_role = None
        self.logged_user = None
        self.logged_permissions = {}
        self.failed_attempts = 0
        self.max_attempts = 3

        _install_tk_bgerror_filter(self)
        self.title("ورود به سیستم — SFP")
        self.configure(fg_color="#020617")
        self.protocol("WM_DELETE_WINDOW", self._exit_app)
        self.bind("<Return>", lambda _e: self._login())
        self.bind("<Escape>", lambda _e: self._exit_app())

        self.role_var = ctk.StringVar(
            value=selected_role if selected_role in ("admin", "employee") else "admin"
        )

        self._build_background()
        self._build_widgets()

    def _build_background(self):
        """پس‌زمینه گرادیانتی با ذرات متحرک."""
        self.particle_canvas = ParticleCanvas(self, bg="#020617")
        self.particle_canvas.place(x=0, y=0, relwidth=1, relheight=1)

    def _load_logo(self):
        """بارگذاری لوگو از assets — با حفظ بک‌گراند شفاف."""
        try:
            logo_path = ASSETS_DIR / "sfp_logo.png"
            if logo_path.exists():
                img = Image.open(logo_path).convert("RGBA")
                img.thumbnail((120, 120), Image.LANCZOS)
                return ctk.CTkImage(light_image=img, dark_image=img, size=(120, 120))
        except Exception:
            pass
        return None

    def _build_widgets(self):
        # کارت مرکزی شیشه‌ای
        self.card = ctk.CTkFrame(
            self, width=500, height=680,
            fg_color="#0b1426", corner_radius=28,
            border_width=2, border_color="#d4af37",
        )
        self.card.place(relx=0.5, rely=0.5, anchor="center")
        self.card.pack_propagate(False)

        # لوگو تصویری
        logo_img = self._load_logo()
        if logo_img:
            self.logo_label = ctk.CTkLabel(
                self.card, image=logo_img, text="",
            )
            self.logo_label.pack(pady=(30, 5))
        else:
            self.logo_label = ctk.CTkLabel(
                self.card, text="SFP",
                font=("Arial", 42, "bold"), text_color="#d4af37",
            )
            self.logo_label.pack(pady=(30, 5))

        self.logo_sub = ctk.CTkLabel(
            self.card, text="SEDIQI Finance Pro",
            font=("Arial", 14, "bold"), text_color="#64748b"
        )
        self.logo_sub.pack(pady=(2, 5))

        # خط طلایی
        self._gold_line = ctk.CTkFrame(self.card, height=2, fg_color="#d4af37")
        self._gold_line.pack(fill="x", padx=80, pady=(0, 15))

        # عنوان
        self.title_label = ctk.CTkLabel(
            self.card, text="ورود امن به سیستم",
            font=("Arial", 18, "bold"), text_color="#e2e8f0"
        )
        self.title_label.pack(pady=(5, 15))

        # انتخاب نقش
        role_box = ctk.CTkFrame(self.card, fg_color="#07111f", corner_radius=16)
        role_box.pack(fill="x", padx=50, pady=(0, 18))

        ctk.CTkRadioButton(
            role_box, text="مدیر سیستم", variable=self.role_var, value="admin",
            font=("Arial", 13, "bold"), text_color="#ffffff",
            fg_color="#d4af37", hover_color="#b8941f",
        ).pack(side="right", expand=True, padx=15, pady=12)

        ctk.CTkRadioButton(
            role_box, text="کارمند", variable=self.role_var, value="employee",
            font=("Arial", 13, "bold"), text_color="#ffffff",
            fg_color="#22c55e", hover_color="#16a34a",
        ).pack(side="right", expand=True, padx=15, pady=12)

        # فیلد رمز
        self.pw_frame = ctk.CTkFrame(self.card, fg_color="transparent")
        self.pw_frame.pack(fill="x", padx=50, pady=(5, 5))

        self.password_entry = ctk.CTkEntry(
            self.pw_frame, width=400, height=52,
            font=("Arial", 16, "bold"), justify="center",
            show="•", placeholder_text="رمز عبور را وارد کنید",
            corner_radius=14, border_color="#344365",
            fg_color="#07111f", text_color="#ffffff",
            border_width=2,
        )
        self.password_entry.pack(fill="x")
        self.password_entry.bind("<FocusIn>", lambda e: self._on_focus_in())
        self.password_entry.bind("<FocusOut>", lambda e: self._on_focus_out())

        # چک‌باکس نمایش رمز
        self.show_pw_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            self.card, text="نمایش رمز",
            variable=self.show_pw_var, command=self._toggle_password,
            font=("Arial", 11), text_color="#94a3b8",
            fg_color="#d4af37", hover_color="#b8941f",
        ).pack(anchor="e", padx=50, pady=(8, 10))

        # پیام وضعیت
        self.status_label = ctk.CTkLabel(
            self.card, text="", font=("Arial", 12, "bold"),
            text_color="#ef4444",
        )
        self.status_label.pack(pady=(0, 8))

        # دکمه ورود
        self.login_btn = ctk.CTkButton(
            self.card, text="ورود به سیستم",
            command=self._login, width=400, height=52,
            font=("Arial", 15, "bold"),
            fg_color="#d4af37", hover_color="#b8941f",
            text_color="#020617", corner_radius=14,
        )
        self.login_btn.pack(pady=(5, 10))

        # دکمه فراموشی
        ctk.CTkButton(
            self.card, text="رمز را فراموش کرده‌ام",
            command=self._open_password_recovery,
            width=400, height=42,
            font=("Arial", 12, "bold"),
            fg_color="transparent", hover_color="#0f1c33",
            text_color="#d4af37", border_width=1, border_color="#d4af37",
            corner_radius=14,
        ).pack(pady=(0, 10))

        # دکمه خروج
        ctk.CTkButton(
            self.card, text="خروج",
            command=self._exit_app, width=400, height=38,
            font=("Arial", 12, "bold"),
            fg_color="#1e293b", hover_color="#334155",
            text_color="#94a3b8", corner_radius=14,
        ).pack(pady=(0, 15))

        # فوتر
        ctk.CTkLabel(
            self.card, text="© 2026 SEDIQI Finance Pro  •  نسخه ۲.۰",
            font=("Arial", 9), text_color="#475569"
        ).pack(pady=(5, 20))

        self.password_entry.focus_set()

    def _on_focus_in(self):
        self.password_entry.configure(border_color="#d4af37")

    def _on_focus_out(self):
        self.password_entry.configure(border_color="#344365")

    def _toggle_password(self):
        self.password_entry.configure(show="" if self.show_pw_var.get() else "•")

    def _shake_card(self):
        """لرزش کارت هنگام خطا."""
        original_x = self.card.winfo_x()
        original_y = self.card.winfo_y()
        shakes = [(-10, 0), (10, 0), (-8, 0), (8, 0), (-5, 0), (5, 0), (0, 0)]

        def do_shake(index=0):
            if index >= len(shakes):
                return
            dx, dy = shakes[index]
            self.card.place(x=original_x + dx, y=original_y + dy)
            self.after(50, lambda: do_shake(index + 1))

        do_shake()

    def _show_success(self):
        """انیمیشن موفقیت — تیک سبز و محو شدن."""
        for widget in [self.password_entry, self.login_btn, self.status_label,
                       self.pw_frame, self.title_label]:
            try:
                widget.pack_forget()
            except Exception:
                pass

        success_frame = ctk.CTkFrame(self.card, fg_color="transparent")
        success_frame.pack(expand=True)

        check = ctk.CTkLabel(
            success_frame, text="✓",
            font=("Arial", 60, "bold"), text_color="#22c55e",
            width=100, height=100,
            fg_color="#0f1c33", corner_radius=50,
        )
        check.pack(pady=(60, 15))

        msg = ctk.CTkLabel(
            success_frame, text="ورود موفقیت‌آمیز",
            font=("Arial", 20, "bold"), text_color="#22c55e"
        )
        msg.pack()

        sub = ctk.CTkLabel(
            success_frame, text="در حال ورود به داشبورد...",
            font=("Arial", 12), text_color="#94a3b8"
        )
        sub.pack(pady=(5, 20))

        self.after(1200, self._finish_login)

    def _login(self):
        entered = self.password_entry.get().strip()
        settings = ensure_user_defaults(reload_settings())
        role = self.role_var.get()

        if role == "admin":
            saved_password = str(settings.get("admin_password_hash") or settings.get("admin_password") or "9800")
            username = "Admin"
            permissions = {"all": True}
        else:
            saved_password = str(settings.get("employee_password_hash") or settings.get("employee_password") or "1234")
            username = settings.get("employee_name") or "کارمند"
            permissions = settings.get("employee_permissions") or {}

        if verify_password(entered, saved_password):
            if role == "admin":
                self._ensure_admin_recovery_setup()
            self.authenticated = True
            self.logged_role = role
            self.logged_user = username
            self.logged_permissions = permissions
            self._show_success()
            return

        self.failed_attempts += 1
        remaining = self.max_attempts - self.failed_attempts
        self.password_entry.delete(0, "end")
        self.password_entry.configure(border_color="#ef4444")
        self._shake_card()

        if remaining <= 0:
            messagebox.showerror("ورود ناموفق", "رمز ۳ بار اشتباه وارد شد. برنامه بسته می‌شود.")
            self._exit_app()
            return

        self.status_label.configure(text=f"رمز اشتباه است. {remaining} فرصت باقی مانده.")
        self.after(2000, lambda: self.status_label.configure(text=""))

    def _open_password_recovery(self):
        role = self.role_var.get()
        settings = ensure_user_defaults(reload_settings())

        dialog = ctk.CTkToplevel(self)
        dialog.title("بازیابی رمز عبور")
        dialog.geometry("580x620")
        dialog.resizable(False, False)
        dialog.grab_set()
        dialog.focus_force()
        dialog.configure(fg_color="#020617")

        ctk.CTkLabel(
            dialog, text="بازیابی رمز مدیر" if role == "admin" else "بازیابی رمز کارمند",
            font=("Arial", 24, "bold"), text_color="#d4af37",
        ).pack(pady=(20, 8))

        body = ctk.CTkFrame(dialog, fg_color="#0b1426", corner_radius=18, border_width=1, border_color="#1e293b")
        body.pack(fill="both", expand=True, padx=22, pady=(8, 14))

        if role == "admin":
            question = str(settings.get("admin_recovery_question") or "").strip()
            answer_hash = str(settings.get("admin_recovery_answer_hash") or "").strip()
            code_hash = str(settings.get("admin_recovery_code_hash") or "").strip()

            if not question or not answer_hash or not code_hash:
                ctk.CTkLabel(
                    body,
                    text="بازیابی رمز مدیر هنوز تنظیم نشده است.\nابتدا با رمز فعلی مدیر وارد شوید؛ سپس سیستم از شما سؤال امنیتی و کد بازیابی می‌گیرد.",
                    font=("Arial", 14, "bold"), text_color="#ef4444",
                    justify="center", wraplength=470,
                ).pack(expand=True, padx=24, pady=30)
                ctk.CTkButton(dialog, text="بستن", command=dialog.destroy, height=42, fg_color="#475569").pack(fill="x", padx=22, pady=(0, 18))
                return

            ctk.CTkLabel(body, text=question, font=("Arial", 15, "bold"), text_color="#ffffff", wraplength=470, justify="right").pack(anchor="e", padx=20, pady=(24, 8))
            answer_entry = ctk.CTkEntry(body, height=42, justify="right", placeholder_text="پاسخ سؤال امنیتی")
            answer_entry.pack(fill="x", padx=20, pady=6)
            code_entry = ctk.CTkEntry(body, height=42, justify="center", placeholder_text="کد بازیابی اضطراری")
            code_entry.pack(fill="x", padx=20, pady=6)
            new_password = ctk.CTkEntry(body, height=42, justify="center", show="•", placeholder_text="رمز جدید")
            new_password.pack(fill="x", padx=20, pady=6)
            confirm_password = ctk.CTkEntry(body, height=42, justify="center", show="•", placeholder_text="تکرار رمز جدید")
            confirm_password.pack(fill="x", padx=20, pady=6)

            def reset_admin():
                answer_ok = verify_secret(answer_entry.get(), answer_hash)
                code_ok = verify_secret(code_entry.get(), code_hash)
                if not (answer_ok or code_ok):
                    messagebox.showerror("خطا", "پاسخ امنیتی یا کد بازیابی صحیح نیست.", parent=dialog)
                    return
                password1 = new_password.get().strip()
                password2 = confirm_password.get().strip()
                if len(password1) < 4:
                    messagebox.showerror("خطا", "رمز جدید حداقل ۴ کاراکتر باشد.", parent=dialog)
                    return
                if password1 != password2:
                    messagebox.showerror("خطا", "رمز جدید و تکرار آن یکسان نیست.", parent=dialog)
                    return
                current = reload_settings()
                current["admin_password_hash"] = hash_password(password1)
                current["admin_password"] = ""
                save_settings(current)
                dialog.destroy()
                messagebox.showinfo("موفقیت", "رمز مدیر با موفقیت تغییر کرد.")

            ctk.CTkButton(body, text="ثبت رمز جدید", command=reset_admin, height=44, font=("Arial", 14, "bold"), fg_color="#22c55e", hover_color="#16a34a").pack(fill="x", padx=20, pady=(18, 20))

        else:
            ctk.CTkLabel(body, text="برای ریست رمز کارمند، رمز مدیر را وارد کنید.", font=("Arial", 14, "bold"), text_color="#ffffff").pack(anchor="e", padx=20, pady=(24, 8))
            admin_password_entry = ctk.CTkEntry(body, height=42, justify="center", show="•", placeholder_text="رمز مدیر")
            admin_password_entry.pack(fill="x", padx=20, pady=6)
            new_password = ctk.CTkEntry(body, height=42, justify="center", show="•", placeholder_text="رمز جدید کارمند")
            new_password.pack(fill="x", padx=20, pady=6)
            confirm_password = ctk.CTkEntry(body, height=42, justify="center", show="•", placeholder_text="تکرار رمز جدید")
            confirm_password.pack(fill="x", padx=20, pady=6)

            def reset_employee():
                current = reload_settings()
                admin_password = str(current.get("admin_password_hash") or current.get("admin_password") or "9800")
                if not verify_password(admin_password_entry.get().strip(), admin_password):
                    messagebox.showerror("خطا", "رمز مدیر صحیح نیست.", parent=dialog)
                    return
                password1 = new_password.get().strip()
                password2 = confirm_password.get().strip()
                if len(password1) < 4:
                    messagebox.showerror("خطا", "رمز جدید حداقل ۴ کاراکتر باشد.", parent=dialog)
                    return
                if password1 != password2:
                    messagebox.showerror("خطا", "رمز جدید و تکرار آن یکسان نیست.", parent=dialog)
                    return
                current["employee_password_hash"] = hash_password(password1)
                current["employee_password"] = ""
                save_settings(current)
                dialog.destroy()
                messagebox.showinfo("موفقیت", "رمز کارمند با موفقیت تغییر کرد.")

            ctk.CTkButton(body, text="ریست رمز کارمند", command=reset_employee, height=44, font=("Arial", 14, "bold"), fg_color="#22c55e", hover_color="#16a34a").pack(fill="x", padx=20, pady=(18, 20))

        ctk.CTkButton(dialog, text="بستن", command=dialog.destroy, height=40, fg_color="#475569", hover_color="#334155").pack(fill="x", padx=22, pady=(0, 18))

    def _ensure_admin_recovery_setup(self):
        settings = ensure_user_defaults(reload_settings())
        recovery_ready = all(
            str(settings.get(key) or "").strip()
            for key in ("admin_recovery_question", "admin_recovery_answer_hash", "admin_recovery_code_hash")
        )
        if recovery_ready:
            return

        dialog = ctk.CTkToplevel(self)
        dialog.title("تنظیم بازیابی رمز مدیر")
        dialog.geometry("620x670")
        dialog.resizable(False, False)
        dialog.grab_set()
        dialog.focus_force()
        dialog.configure(fg_color="#020617")
        dialog.protocol("WM_DELETE_WINDOW", lambda: None)

        ctk.CTkLabel(dialog, text="تنظیم بازیابی رمز مدیر", font=("Arial", 24, "bold"), text_color="#d4af37").pack(pady=(20, 6))
        ctk.CTkLabel(dialog, text="این مرحله فقط یک بار انجام می‌شود.", font=("Arial", 12, "bold"), text_color="#9ca3af").pack(pady=(0, 10))

        body = ctk.CTkFrame(dialog, fg_color="#0b1426", corner_radius=18, border_width=1, border_color="#1e293b")
        body.pack(fill="both", expand=True, padx=22, pady=10)

        question_entry = ctk.CTkEntry(body, height=42, justify="right", placeholder_text="مثلاً نام اولین محل کار من چیست؟")
        question_entry.pack(fill="x", padx=20, pady=(24, 8))
        answer_entry = ctk.CTkEntry(body, height=42, justify="right", placeholder_text="پاسخ سؤال امنیتی")
        answer_entry.pack(fill="x", padx=20, pady=8)

        recovery_code = generate_recovery_code()
        ctk.CTkLabel(body, text="کد بازیابی اضطراری", font=("Arial", 14, "bold"), text_color="#ffffff").pack(pady=(22, 6))
        ctk.CTkLabel(body, text=recovery_code, font=("Consolas", 20, "bold"), text_color="#d4af37", fg_color="#050814", corner_radius=12, height=52).pack(fill="x", padx=20)
        ctk.CTkLabel(body, text="این کد فقط همین یک بار نمایش داده می‌شود.\nآن را در جای امن یادداشت کنید.", font=("Arial", 12, "bold"), text_color="#ef4444", justify="center").pack(pady=(12, 8))

        confirm_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(body, text="کد بازیابی را در جای امن ذخیره کردم", variable=confirm_var, text_color="#ffffff", fg_color="#d4af37").pack(pady=10)

        def save_recovery():
            question = question_entry.get().strip()
            answer = answer_entry.get().strip()
            if len(question) < 5 or len(answer) < 2:
                messagebox.showerror("خطا", "سؤال و پاسخ را کامل وارد کنید.", parent=dialog)
                return
            if not confirm_var.get():
                messagebox.showwarning("تأیید لازم", "ابتدا ذخیره‌کردن کد بازیابی را تأیید کنید.", parent=dialog)
                return
            current = reload_settings()
            current["admin_recovery_question"] = question
            current["admin_recovery_answer_hash"] = hash_secret(answer)
            current["admin_recovery_code_hash"] = hash_secret(recovery_code)
            save_settings(current)
            dialog.destroy()
            messagebox.showinfo("موفقیت", "اطلاعات بازیابی رمز مدیر ذخیره شد.")

        ctk.CTkButton(body, text="ذخیره اطلاعات بازیابی", command=save_recovery, height=46, font=("Arial", 14, "bold"), fg_color="#22c55e", hover_color="#16a34a").pack(fill="x", padx=20, pady=(18, 24))
        self.wait_window(dialog)

    def _safe_close(self):
        _cancel_after_jobs(self)
        try:
            self.particle_canvas.stop()
        except Exception:
            pass
        try:
            self.withdraw()
        except Exception:
            pass
        try:
            self.quit()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass

    def _finish_login(self):
        """بعد از لاگین موفق فقط از mainloop خارج می‌شویم، بدون destroy کردن پنجره.

        نکته مهم: اگر اینجا self.destroy() هم صدا زده شود، این پنجره (و
        interpreter مرتبط با آن) قبل از ساخته‌شدن WelcomeWindow و Dashboard
        در main.py از بین می‌رود. ساختن ویجت جدید (از جمله CTkImage برای
        لوگو) روی یک پنجرهٔ از قبل destroy شده باعث خطای
        `_tkinter.TclError: image "pyimageN" doesn't exist` می‌شود.
        بنابراین destroy واقعی این پنجره به main.py واگذار می‌شود؛ آنجا درست
        قبل از ساخت Dashboard صدا زده می‌شود.
        """
        _cancel_after_jobs(self)
        try:
            self.particle_canvas.stop()
        except Exception:
            pass
        try:
            self.withdraw()
        except Exception:
            pass
        try:
            self.quit()
        except Exception:
            pass

    def _exit_app(self):
        self.authenticated = False
        self._safe_close()
        