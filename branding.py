from __future__ import annotations

import sys
from pathlib import Path

BRAND_SHORT = "SFP"
BRAND_NAME = "SEDIQI Finance Pro"
BRAND_TAGLINE = "Smart Finance Platform"
BRAND_COPYRIGHT = "© 2026 SFP | SEDIQI Finance Pro — تمامی حقوق محفوظ است"


def resource_root() -> Path:
    """Return the project root in development and PyInstaller resource root when frozen."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


RESOURCE_ROOT = resource_root()
BRAND_LOGO_PATH = RESOURCE_ROOT / "assets" / "sfp_logo.png"
BRAND_ICON_PATH = RESOURCE_ROOT / "assets" / "icons" / "sfp.ico"


def apply_window_branding(window, title: str | None = None) -> None:
    """Apply the official SFP title and icon to any Tk/CustomTkinter window."""
    try:
        window.title(title or BRAND_NAME)
    except Exception:
        pass
    try:
        if BRAND_ICON_PATH.exists():
            try:
                window.iconbitmap(default=str(BRAND_ICON_PATH))
            except Exception:
                pass
    except Exception:
        pass
