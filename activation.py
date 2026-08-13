"""
license/activation.py

Activation window for the Exchange Office Management System.

This module provides a standalone CustomTkinter GUI that appears when
the software detects no valid license. The window allows the customer to:

    1. View their unique Device ID (HWID)
    2. Copy the Device ID to clipboard to send to the developer
    3. Paste a Base64-encoded or raw JSON license code
    4. Select a license.dat file from disk
    5. Activate the software by validating and storing the license
    6. Exit the application if activation is declined

The activation flow:
    - Read/paste the license data
    - Validate via ``validator.validate_license()``
    - If valid: write ``license.dat`` and signal success
    - If invalid: display a friendly, non-technical error message

This module is designed to be called once at application startup.
It blocks until the user either activates successfully or exits.

Usage:
    from license.activation import ActivationWindow
    result = ActivationWindow().show()
    if result:
        print("Activated successfully")
    else:
        print("Activation cancelled or failed")
"""

from __future__ import annotations

import base64
import json
import logging
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable, Optional

from license import constants as lic_const
from license import hwid
from license import storage
from license import validator

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------------------
# Third-party import with graceful fallback
# ------------------------------------------------------------------------------

try:
    import customtkinter as ctk
except ImportError as exc:
    # This should never happen in production since CustomTkinter is a
    # declared dependency, but we handle it defensively.
    logger.critical("customtkinter is not installed: %s", exc)
    raise RuntimeError(
        "customtkinter is required. Install with: pip install customtkinter"
    ) from exc


# ------------------------------------------------------------------------------
# Activation Window
# ------------------------------------------------------------------------------

class ActivationWindow:
    """Modal activation dialog for offline license activation.

    This class manages the entire activation lifecycle:
        - Displaying the current hardware ID
        - Accepting license input (file or text paste)
        - Validating the license
        - Persisting a valid license to disk
        - Communicating success/failure back to the caller

    The window is modal and blocks until the user completes activation
    or explicitly exits.
    """

    def __init__(self) -> None:
        self._root: Optional[ctk.CTk] = None
        self._hwid: Optional[str] = None
        self._success: bool = False
        self._on_success_callback: Optional[Callable[[], None]] = None

    def show(
        self,
        on_success: Optional[Callable[[], None]] = None,
    ) -> bool:
        """Display the activation window and block until closed.

        Args:
            on_success: Optional callback invoked if activation succeeds.
                The callback runs before the window closes.

        Returns:
            True if activation was successful, False otherwise.
        """
        self._on_success_callback = on_success
        self._success = False

        self._root = ctk.CTk()
        self._root.title("Software Activation — Exchange Office Management System")
        self._root.geometry("720x780")
        self._root.minsize(650, 700)
        self._root.resizable(True, True)

        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        # Center the window on screen
        self._center_window()

        # Make modal
        self._root.protocol("WM_DELETE_WINDOW", self._on_exit)
        self._root.grab_set()

        try:
            self._hwid = hwid.get_hwid()
        except hwid.HWIDError as exc:
            logger.error("Failed to query hardware ID: %s", exc)
            msg = """Unable to read hardware information.

Please ensure you are running on a physical Windows machine with administrator privileges."""
            messagebox.showerror(
                "Hardware Error",
                msg,
                parent=self._root,
            )
            self._root.destroy()
            return False

        self._build_ui()
        self._root.mainloop()

        return self._success

    def _center_window(self) -> None:
        """Center the window on the primary monitor."""
        self._root.update_idletasks()
        width = self._root.winfo_width()
        height = self._root.winfo_height()
        x = (self._root.winfo_screenwidth() // 2) - (width // 2)
        y = (self._root.winfo_screenheight() // 2) - (height // 2)
        self._root.geometry(f"{width}x{height}+{x}+{y}")

    def _build_ui(self) -> None:
        """Construct all GUI widgets."""
        self._root.grid_columnconfigure(0, weight=1)
        self._root.grid_rowconfigure(0, weight=1)

        container = ctk.CTkFrame(self._root)
        container.grid(row=0, column=0, padx=25, pady=25, sticky="nsew")
        container.grid_columnconfigure(0, weight=1)

        # ----------------------------------------------------------------------
        # Header
        # ----------------------------------------------------------------------
        header = ctk.CTkLabel(
            container,
            text="Software Activation Required",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        header.grid(row=0, column=0, pady=(10, 5))

        subheader = ctk.CTkLabel(
            container,
            text="Exchange Office Management System — Offline License",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        subheader.grid(row=1, column=0, pady=(0, 20))

        info_text = (
            "This software requires a valid license to run.\n"
            "Please send your Device ID to the developer to receive a license."
        )
        info_label = ctk.CTkLabel(
            container,
            text=info_text,
            font=ctk.CTkFont(size=12),
            wraplength=600,
            justify="center",
        )
        info_label.grid(row=2, column=0, pady=(0, 20))

        # ----------------------------------------------------------------------
        # Device ID Section
        # ----------------------------------------------------------------------
        hwid_frame = ctk.CTkFrame(container)
        hwid_frame.grid(row=3, column=0, padx=10, pady=10, sticky="ew")
        hwid_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            hwid_frame,
            text="Device ID",
            font=ctk.CTkFont(weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=15, pady=(12, 5), sticky="w")

        self._entry_hwid = ctk.CTkEntry(
            hwid_frame,
            font=ctk.CTkFont(family="Consolas", size=12),
            state="readonly",
        )
        self._entry_hwid.grid(row=1, column=0, columnspan=2, padx=15, pady=(0, 8), sticky="ew")

        # Insert HWID into the readonly entry
        self._entry_hwid.configure(state="normal")
        self._entry_hwid.insert(0, self._hwid)
        self._entry_hwid.configure(state="readonly")

        self._btn_copy_hwid = ctk.CTkButton(
            hwid_frame,
            text="Copy Device ID",
            command=self._copy_hwid,
            width=140,
        )
        self._btn_copy_hwid.grid(row=2, column=0, padx=15, pady=(0, 12), sticky="w")

        # ----------------------------------------------------------------------
        # License Input Section
        # ----------------------------------------------------------------------
        input_frame = ctk.CTkFrame(container)
        input_frame.grid(row=4, column=0, padx=10, pady=10, sticky="nsew")
        input_frame.grid_columnconfigure(0, weight=1)
        container.grid_rowconfigure(4, weight=1)

        ctk.CTkLabel(
            input_frame,
            text="Enter License",
            font=ctk.CTkFont(weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=15, pady=(12, 5), sticky="w")

        hint = ctk.CTkLabel(
            input_frame,
            text='Paste your license code below, or use "Browse File" to select license.dat',
            font=ctk.CTkFont(size=11),
            text_color="gray",
            anchor="w",
        )
        hint.grid(row=1, column=0, padx=15, pady=(0, 8), sticky="w")

        self._text_license = ctk.CTkTextbox(
            input_frame,
            wrap="word",
            font=ctk.CTkFont(family="Consolas", size=11),
            height=180,
        )
        self._text_license.grid(row=2, column=0, padx=15, pady=(0, 10), sticky="nsew")
        input_frame.grid_rowconfigure(2, weight=1)

        btn_row = ctk.CTkFrame(input_frame, fg_color="transparent")
        btn_row.grid(row=3, column=0, padx=15, pady=(0, 12), sticky="ew")
        btn_row.grid_columnconfigure((0, 1, 2), weight=1)

        self._btn_paste = ctk.CTkButton(
            btn_row,
            text="Paste from Clipboard",
            command=self._paste_from_clipboard,
        )
        self._btn_paste.grid(row=0, column=0, padx=5, pady=5)

        self._btn_browse = ctk.CTkButton(
            btn_row,
            text="Browse File",
            command=self._browse_file,
        )
        self._btn_browse.grid(row=0, column=1, padx=5, pady=5)

        self._btn_clear = ctk.CTkButton(
            btn_row,
            text="Clear",
            command=self._clear_input,
            fg_color="transparent",
            border_width=2,
        )
        self._btn_clear.grid(row=0, column=2, padx=5, pady=5)

        # ----------------------------------------------------------------------
        # Action Buttons
        # ----------------------------------------------------------------------
        action_frame = ctk.CTkFrame(container, fg_color="transparent")
        action_frame.grid(row=5, column=0, padx=10, pady=15, sticky="ew")
        action_frame.grid_columnconfigure((0, 1), weight=1)

        self._btn_activate = ctk.CTkButton(
            action_frame,
            text="Activate",
            command=self._on_activate,
            font=ctk.CTkFont(weight="bold"),
            height=42,
            width=160,
        )
        self._btn_activate.grid(row=0, column=0, padx=10, pady=10)

        self._btn_exit = ctk.CTkButton(
            action_frame,
            text="Exit",
            command=self._on_exit,
            fg_color="#C0392B",
            hover_color="#922B21",
            height=42,
            width=160,
        )
        self._btn_exit.grid(row=0, column=1, padx=10, pady=10)

        # ----------------------------------------------------------------------
        # Status Label
        # ----------------------------------------------------------------------
        self._status_label = ctk.CTkLabel(
            container,
            text="Ready — Paste your license code and click Activate",
            font=ctk.CTkFont(size=11),
            text_color="gray",
            wraplength=600,
        )
        self._status_label.grid(row=6, column=0, padx=15, pady=(5, 10), sticky="ew")

    # --------------------------------------------------------------------------
    # Event Handlers
    # --------------------------------------------------------------------------

    def _copy_hwid(self) -> None:
        """Copy the current hardware ID to the system clipboard."""
        if not self._hwid:
            return

        try:
            self._root.clipboard_clear()
            self._root.clipboard_append(self._hwid)
            self._root.update()
            self._set_status("Device ID copied to clipboard.", "green")
            logger.info("Device ID copied to clipboard.")
        except Exception as exc:
            logger.warning("Failed to copy to clipboard: %s", exc)
            self._set_status("Failed to copy. Please select and copy manually.", "orange")

    def _paste_from_clipboard(self) -> None:
        """Paste clipboard content into the license text box."""
        try:
            text = self._root.clipboard_get()
            self._text_license.delete("1.0", "end")
            self._text_license.insert("1.0", text)
            self._set_status("License code pasted from clipboard.", "green")
        except tk.TclError:
            self._set_status("Clipboard is empty.", "orange")

    def _browse_file(self) -> None:
        """Open a file dialog to select a license.dat file."""
        file_path = filedialog.askopenfilename(
            parent=self._root,
            title="Select License File",
            filetypes=[
                ("License files", "*.dat"),
                ("All files", "*.*"),
            ],
        )

        if not file_path:
            return

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            self._text_license.delete("1.0", "end")
            self._text_license.insert("1.0", content)
            self._set_status(f"Loaded license file: {Path(file_path).name}", "green")
            logger.info("License file loaded from dialog: %s", file_path)

        except Exception as exc:
            logger.error("Failed to read selected license file: %s", exc)
            messagebox.showerror(
                "Read Error",
                f"Could not read the selected file:\n{exc}",
                parent=self._root,
            )

    def _clear_input(self) -> None:
        """Clear the license input text box."""
        self._text_license.delete("1.0", "end")
        self._set_status("Input cleared. Ready.", "gray")

    def _on_activate(self) -> None:
        """Validate the entered license and activate the software."""
        raw_text = self._text_license.get("1.0", "end").strip()

        if not raw_text:
            self._set_status("Please enter or paste a license code.", "orange")
            return

        self._set_status("Validating license... Please wait.", "gray")
        self._root.update_idletasks()

        # ----------------------------------------------------------------------
        # Step 1: Parse the license text (file content, Base64, or raw JSON)
        # ----------------------------------------------------------------------
        license_data: Optional[dict] = None

        try:
            # Try parsing as raw JSON first
            license_data = json.loads(raw_text)
        except json.JSONDecodeError:
            # Try Base64 decoding
            try:
                decoded = base64.b64decode(raw_text, validate=True)
                license_data = json.loads(decoded.decode("utf-8"))
            except Exception:
                pass

        if license_data is None:
            self._set_status(
                "Invalid license format. Please paste valid license code or select a file.",
                "red",
            )
            return

        # ----------------------------------------------------------------------
        # Step 2: Write to disk temporarily for validator to read
        # ----------------------------------------------------------------------
        try:
            storage.write_license(license_data)
        except storage.LicenseWriteError as exc:
            logger.error("Failed to write license file: %s", exc)
            err_msg = f"""Could not save the license file:
{exc}

Please run the application as administrator."""
            messagebox.showerror(
                "Write Error",
                err_msg,
                parent=self._root,
            )
            self._set_status("Failed to save license file.", "red")
            return

        # ----------------------------------------------------------------------
        # Step 3: Validate via the validator engine
        # ----------------------------------------------------------------------
        result = validator.validate_license()

        if result.is_valid and result.license_info is not None:
            # Success
            logger.info(
                "Activation successful for %s (%s)",
                result.license_info.customer,
                result.license_info.license_type,
            )
            self._set_status(
                f"Activated successfully! Welcome, {result.license_info.customer}.",
                "green",
            )

            if self._on_success_callback:
                try:
                    self._on_success_callback()
                except Exception as exc:
                    logger.error("Success callback raised an exception: %s", exc)

            self._success = True
            self._root.after(1200, self._root.destroy)
            return

        # ----------------------------------------------------------------------
        # Step 4: Handle validation failure
        # ----------------------------------------------------------------------
        logger.warning("Activation failed: %s", result.message)

        # Clean up the invalid license file we just wrote
        try:
            storage.delete_license()
        except Exception:
            pass

        # Map status to user-friendly messages
        friendly_messages = {
            validator.ValidationStatus.SIGNATURE_INVALID: """The license signature is invalid.

This license may have been modified or is not genuine. Please contact support for assistance.""",
            validator.ValidationStatus.DECRYPTION_FAILED: """This license cannot be decrypted on this device.

Possible causes:
- The license was created for a different machine
- The license file has been corrupted

Please verify your Device ID matches the one used during license generation.""",
            validator.ValidationStatus.HWID_MISMATCH: """This license is registered to a different device.

Your current Device ID does not match the one bound to this license. Please request a license for this machine.""",
            validator.ValidationStatus.EXPIRED: (
                f"{result.message}\n\n"
                "Please renew your license to continue using the software."
            ),
            validator.ValidationStatus.VERSION_MISMATCH: """This license was created with an incompatible version.

Please request an updated license from the developer.""",
            validator.ValidationStatus.STRUCTURE_INVALID: """The license data is incomplete or malformed.

Please request a new license from the developer.""",
            validator.ValidationStatus.HARDWARE_UNREACHABLE: """Unable to read hardware information.

Please run the application as administrator.""",
        }

        detailed = friendly_messages.get(
            result.status,
            f"""Activation failed: {result.message}

Please contact support for assistance.""",
        )

        self._set_status(result.message, "red")
        messagebox.showerror("Activation Failed", detailed, parent=self._root)

    def _on_exit(self) -> None:
        """Handle the Exit button or window close event."""
        logger.info("User exited activation window without activating.")
        self._success = False
        self._root.destroy()

    def _set_status(self, text: str, color: str) -> None:
        """Update the status label with a color-coded message.

        Args:
            text: The status message to display.
            color: One of ``green``, ``red``, ``orange``, ``gray``.
        """
        color_map = {
            "red": "#E74C3C",
            "green": "#2ECC71",
            "gray": "gray",
            "orange": "#F39C12",
        }
        self._status_label.configure(
            text=text,
            text_color=color_map.get(color, color),
        )


# ------------------------------------------------------------------------------
# Convenience Function
# ------------------------------------------------------------------------------

def run_activation(
    on_success: Optional[Callable[[], None]] = None,
) -> bool:
    """Display the activation window and return the result.

    This is the recommended entry point for the activation flow.

    Args:
        on_success: Optional callback to run after successful activation.

    Returns:
        True if the user activated successfully, False otherwise.
    """
    window = ActivationWindow()
    return window.show(on_success=on_success)
    