import os
from pathlib import Path
import requests

class FontManager:
    BASE_URL = "https://github.com/rastikerdar/vazirmatn/raw/v33.003/fonts/ttf"

    FONT_FILES = {
        "regular": "Vazirmatn-Regular.ttf",
        "bold": "Vazirmatn-Bold.ttf"
    }

    def __init__(self):
        self.font_dir = Path(__file__).resolve().parent.parent / "assets" / "fonts"
        self.font_dir.mkdir(parents=True, exist_ok=True)

    def _download(self, filename: str):
        url = f"{self.BASE_URL}/{filename}"
        path = self.font_dir / filename

        try:
            print(f"⬇️ دانلود فونت: {filename}")
            r = requests.get(url, timeout=20)
            r.raise_for_status()

            with open(path, "wb") as f:
                f.write(r.content)

            print(f"✅ ذخیره شد: {path}")

        except Exception as e:
            print(f"❌ خطا در دانلود {filename}: {e}")

    def ensure_fonts(self):
        """بررسی و دانلود فونت‌ها اگر وجود ندارند"""
        for name, filename in self.FONT_FILES.items():
            path = self.font_dir / filename

            if not path.exists() or path.stat().st_size < 10_000:
                self._download(filename)

    def get_font_path(self, bold=False):
        """برگرداندن مسیر فونت"""
        key = "bold" if bold else "regular"
        return str(self.font_dir / self.FONT_FILES[key])

    def fonts_ok(self):
        """بررسی سلامت فونت‌ها"""
        return all(
            (self.font_dir / f).exists()
            for f in self.FONT_FILES.values()
        )
        