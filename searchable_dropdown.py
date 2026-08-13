from __future__ import annotations

from typing import Callable, Iterable, Optional

import customtkinter as ctk


class SearchableDropdown(ctk.CTkFrame):
    """فهرست جستجویی مشترک برای داده‌های زیاد.

    Popup به‌صورت Toplevel روی همه فریم‌ها باز می‌شود، در پایین یا بالای
    کنترل قرار می‌گیرد، ارتفاع ثابت و اسکرول داخلی دارد و فقط تعداد محدودی
    نتیجه می‌سازد تا برای صدها یا هزاران رکورد سبک بماند.
    """

    def __init__(
        self,
        parent,
        values: Optional[Iterable[str]] = None,
        width: int = 220,
        height: int = 34,
        max_visible: int = 8,
        command: Optional[Callable[[str], None]] = None,
        placeholder_text: str = "جستجو...",
        **kwargs,
    ):
        super().__init__(parent, fg_color="transparent")
        self._all_values = [str(v) for v in (values or [])]
        self._max_visible = max(4, min(10, int(max_visible)))
        self._selected = self._all_values[0] if self._all_values else ""
        self._command = command
        self._placeholder_text = placeholder_text
        self._popup = None
        self._result_frame = None
        self._popup_search = None
        self._visible_matches = []
        self._search_var = ctk.StringVar(value=self._selected)

        self.entry = ctk.CTkEntry(
            self,
            width=width,
            height=height,
            justify="right",
            font=("Arial", 11),
            textvariable=self._search_var,
        )
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Button-1>", self._open_popup)
        self.entry.bind("<KeyRelease>", self._on_main_key_release)
        self.entry.bind("<Down>", lambda _e: self._open_popup())
        self.entry.bind("<Escape>", lambda _e: self._close_popup())

        self.button = ctk.CTkButton(
            self,
            text="▾",
            width=38,
            height=height,
            corner_radius=8,
            command=self._toggle_popup,
            fg_color="#334155",
            hover_color="#475569",
        )
        self.button.pack(side="left", padx=(4, 0))

        # "<Destroy>" is a low-level Tk virtual event that Tk generates for
        # this exact widget whenever it is destroyed - whether that happens
        # via an explicit .destroy() call on this object, or implicitly
        # because a parent/ancestor frame was destroyed (which is how
        # report screens are torn down when the user navigates away).
        # Relying only on an overridden destroy() would miss that second,
        # far more common case and leak the popup + its click-outside
        # binding, so we hook this event instead.
        self.bind("<Destroy>", self._on_self_destroy, add="+")

    def get(self):
        return self._selected or self._search_var.get().strip()

    def set(self, value):
        value = str(value or "")
        self._selected = value
        self._search_var.set(value)
        # Relying only on the textvariable trace to repaint the Entry
        # turned out to be unreliable here (the field would keep showing
        # the old/placeholder text even though .get() already returned
        # the new value) - so also write the text into the Entry widget
        # directly, and flush it to screen right away rather than
        # waiting for the next idle cycle.
        try:
            self.entry.delete(0, "end")
            self.entry.insert(0, value)
            self.entry.update_idletasks()
        except Exception:
            pass

    def set_values(self, values):
        self._all_values = [str(v) for v in (values or [])]
        if self._selected not in self._all_values:
            self.set(self._all_values[0] if self._all_values else "")
        if self._popup and self._popup.winfo_exists():
            self._render_results(self._popup_search.get() if self._popup_search else "")

    def configure(self, cnf=None, **kwargs):
        # سازگاری با CTkComboBox برای command و values
        if cnf:
            kwargs.update(cnf)
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        if "values" in kwargs:
            self.set_values(kwargs.pop("values"))
        if kwargs:
            return super().configure(**kwargs)
        return None

    config = configure

    def destroy(self):
        self._close_popup()
        super().destroy()

    def _toggle_popup(self):
        if self._popup and self._popup.winfo_exists():
            self._close_popup()
        else:
            self._open_popup()

    def _on_main_key_release(self, event=None):
        if event and event.keysym in {"Return", "Escape", "Up", "Down", "Tab"}:
            return
        self._selected = ""
        self._open_popup()
        if self._popup_search and self._popup_search.winfo_exists():
            value = self._search_var.get()
            self._popup_search.delete(0, "end")
            self._popup_search.insert(0, value)
            self._popup_search.icursor("end")
            self._render_results(value)

    def _open_popup(self, _event=None):
        if self._popup and self._popup.winfo_exists():
            self._popup.lift()
            return

        self.update_idletasks()
        root = self.winfo_toplevel()
        popup = ctk.CTkToplevel(root)
        self._popup = popup
        popup.withdraw()
        popup.overrideredirect(True)
        popup.transient(root)
        popup.configure(fg_color="#0f172a")
        try:
            popup.attributes("-topmost", True)
        except Exception:
            pass

        self._root_unmap_binding = None
        self._root_destroy_binding = None
        self._root_click_funcid = None
        self._click_root = root

        try:
            self._root_unmap_binding = root.bind(
                "<Unmap>",
                lambda _e: self._close_popup(),
                add="+",
            )
            self._root_destroy_binding = root.bind(
                "<Destroy>",
                self._on_root_destroy,
                add="+",
            )
        except Exception:
            pass

        # Close on any click that lands outside this popup. Checked
        # synchronously on the click itself (no after()-based delay),
        # so it can never race with — or cancel — a click on one of the
        # popup's own list-item buttons.
        #
        # Deliberately bound on the app's root window with root.bind(),
        # NOT root.bind_all(): bind_all registers on Tk's shared "all"
        # bindtag, which every widget in the *entire application* shares.
        # Two dropdowns opened on different report screens would each
        # add their own bind_all handler, and unbind_all() used to wipe
        # out *all* of them at once (including ones left behind by
        # dropdowns whose screen had already been torn down) - one
        # dropdown selecting a value could silence another dropdown's
        # click-outside handling elsewhere, or a leaked handler from a
        # closed screen could intercept a click meant for a live popup.
        # root.bind() + funcid-based unbind() below is scoped to this
        # one instance only and never touches other widgets' bindings.
        try:
            self._root_click_funcid = root.bind(
                "<ButtonPress-1>", self._on_global_click, add="+"
            )
        except Exception:
            self._root_click_funcid = None

        popup_width = max(310, self.entry.winfo_width() + self.button.winfo_width() + 12)
        visible_rows = min(self._max_visible, max(4, len(self._all_values)))
        popup_height = 58 + visible_rows * 38
        x = self.winfo_rootx()
        below_y = self.winfo_rooty() + self.winfo_height() + 4
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        if x + popup_width > screen_w - 12:
            x = max(12, screen_w - popup_width - 12)
        y = below_y if screen_h - below_y - 46 >= popup_height else max(12, self.winfo_rooty() - popup_height - 4)
        popup.geometry(f"{popup_width}x{popup_height}+{x}+{y}")

        search_wrap = ctk.CTkFrame(popup, fg_color="#111827", corner_radius=10, border_width=1, border_color="#334155")
        search_wrap.pack(fill="x", padx=6, pady=(6, 3))
        self._popup_search = ctk.CTkEntry(
            search_wrap,
            placeholder_text=self._placeholder_text,
            height=38,
            justify="right",
            font=("Arial", 11),
            fg_color="#0b1220",
            border_color="#475569",
        )
        self._popup_search.pack(fill="x", padx=6, pady=6)
        self._popup_search.bind("<KeyRelease>", lambda _e: self._render_results(self._popup_search.get()))
        self._popup_search.bind("<Escape>", lambda _e: self._close_popup())
        self._popup_search.bind("<Return>", lambda _e: self._choose_first_visible())

        self._result_frame = ctk.CTkScrollableFrame(
            popup,
            fg_color="#0f172a",
            corner_radius=8,
            label_text="",
            scrollbar_button_color="#475569",
            scrollbar_button_hover_color="#64748b",
        )
        self._result_frame.pack(fill="both", expand=True, padx=6, pady=(3, 6))
        popup.bind("<Escape>", lambda _e: self._close_popup())
        self._render_results("")
        popup.deiconify()
        popup.lift()
        popup.after(20, self._focus_popup_search)

    def _on_global_click(self, event):
        widget = getattr(event, "widget", None)
        if widget in (self.entry, self.button):
            return
        if not self._popup or not self._popup.winfo_exists():
            return
        try:
            if widget is not None and widget.winfo_toplevel() is self._popup:
                return
        except Exception:
            pass
        self._close_popup()

    def _focus_popup_search(self):
        try:
            if self._popup_search and self._popup_search.winfo_exists():
                self._popup_search.focus_force()
                self._popup_search.icursor("end")
        except Exception:
            pass

    def _on_self_destroy(self, event=None):
        # Bound to "<Destroy>" on self, so Tk only invokes this for this
        # exact widget's own destruction (Tk does not propagate "<Destroy>"
        # bindings up to ancestors). It fires reliably even when a report
        # screen is torn down by destroying one of its container frames
        # rather than by destroying this widget directly - see the
        # comment in __init__ on why that path matters here.
        self._close_popup()

    def _on_root_destroy(self, event=None):
        try:
            root = self.winfo_toplevel()
            if event is None or event.widget == root:
                self._close_popup()
        except Exception:
            self._close_popup()

    def _matching_values(self, query=""):
        q = str(query or "").strip().casefold()
        matches = self._all_values if not q else [v for v in self._all_values if q in v.casefold()]
        return matches[:100]

    def _render_results(self, query=""):
        if not self._result_frame or not self._result_frame.winfo_exists():
            return
        for child in self._result_frame.winfo_children():
            child.destroy()
        matches = self._matching_values(query)
        self._visible_matches = matches
        if not matches:
            ctk.CTkLabel(self._result_frame, text="موردی پیدا نشد", font=("Arial", 11), text_color="#94a3b8").pack(pady=14)
            return
        for value in matches:
            row = ctk.CTkFrame(self._result_frame, fg_color="#1e293b", corner_radius=6, height=34)
            row.pack(fill="x", padx=2, pady=2)
            row.pack_propagate(False)

            label = ctk.CTkLabel(
                row,
                text=value,
                anchor="e",
                font=("Arial", 11),
                text_color="#ffffff",
                fg_color="transparent",
            )
            label.pack(fill="both", expand=True, padx=8)

            def _on_enter(_e, r=row):
                r.configure(fg_color="#334155")

            def _on_leave(_e, r=row):
                r.configure(fg_color="#1e293b")

            def _on_click(_e, selected=value):
                self._choose(selected)

            for widget in (row, label):
                widget.bind("<Enter>", _on_enter)
                widget.bind("<Leave>", _on_leave)
                widget.bind("<Button-1>", _on_click)

    def _choose_first_visible(self):
        if self._visible_matches:
            self._choose(self._visible_matches[0])

    def _choose(self, value):
        self.set(value)
        self._close_popup()
        if callable(self._command):
            try:
                self._command(value)
            except TypeError:
                self._command()
        try:
            self.entry.focus_set()
            self.entry.icursor("end")
        except Exception:
            pass

    def _close_popup(self):
        popup = self._popup
        self._popup = None
        self._result_frame = None
        self._popup_search = None
        self._visible_matches = []

        try:
            root = getattr(self, "_click_root", None) or self.winfo_toplevel()

            funcid = getattr(self, "_root_click_funcid", None)
            if funcid:
                root.unbind("<ButtonPress-1>", funcid)

            binding = getattr(self, "_root_unmap_binding", None)
            if binding:
                root.unbind("<Unmap>", binding)

            binding = getattr(self, "_root_destroy_binding", None)
            if binding:
                root.unbind("<Destroy>", binding)
        except Exception:
            pass

        self._root_click_funcid = None
        self._root_unmap_binding = None
        self._root_destroy_binding = None

        if popup:
            try:
                if popup.winfo_exists():
                    popup.destroy()
            except Exception:
                pass