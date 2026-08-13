"""ابزار نمایش حرفه‌ای تصویر با حالت Cover/Crop و قاب‌های مختلف.

تصویر بدون کشیدگی، از مرکز برش می‌خورد و فقط داخل شکل قاب دیده می‌شود.
برای لوگوهایی که زمینهٔ سفید دارند، زمینهٔ متصل به کناره‌های تصویر نیز
به‌صورت خودکار شفاف می‌شود تا ظاهر «کاغذ چسبانده‌شده» ایجاد نشود.
"""
from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Literal, Tuple, Union

from PIL import Image, ImageChops, ImageDraw, ImageOps

Shape = Literal["square", "rounded", "circle"]
PathLike = Union[str, Path]


def _remove_border_background(
    image: Image.Image,
    *,
    tolerance: int = 28,
) -> Image.Image:
    """پس‌زمینهٔ روشنِ متصل به لبه‌های تصویر را شفاف می‌کند.

    فقط پیکسل‌هایی حذف می‌شوند که:
    1) بسیار روشن و کم‌رنگ باشند؛
    2) از یکی از لبه‌های تصویر به همان ناحیهٔ روشن متصل باشند.

    به همین دلیل بخش‌های سفید داخل خود لوگو حفظ می‌شوند.
    """
    rgba = image.convert("RGBA")
    width, height = rgba.size
    if width <= 1 or height <= 1:
        return rgba

    pixels = rgba.load()
    visited = bytearray(width * height)
    queue: deque[tuple[int, int]] = deque()

    def index(x: int, y: int) -> int:
        return y * width + x

    def is_background(x: int, y: int) -> bool:
        r, g, b, a = pixels[x, y]
        if a == 0:
            return True

        # سفید، خاکستری بسیار روشن یا سفید مایل به رنگ
        brightness = (int(r) + int(g) + int(b)) / 3
        spread = max(r, g, b) - min(r, g, b)
        return (
            brightness >= 255 - tolerance
            and spread <= tolerance
        )

    def add(x: int, y: int) -> None:
        pos = index(x, y)
        if not visited[pos] and is_background(x, y):
            visited[pos] = 1
            queue.append((x, y))

    # شروع Flood Fill از هر چهار لبه
    for x in range(width):
        add(x, 0)
        add(x, height - 1)
    for y in range(height):
        add(0, y)
        add(width - 1, y)

    while queue:
        x, y = queue.popleft()
        r, g, b, _ = pixels[x, y]
        pixels[x, y] = (r, g, b, 0)

        if x > 0:
            add(x - 1, y)
        if x + 1 < width:
            add(x + 1, y)
        if y > 0:
            add(x, y - 1)
        if y + 1 < height:
            add(x, y + 1)

    return rgba


def _trim_transparent_edges(
    image: Image.Image,
    *,
    padding_ratio: float = 0.06,
) -> Image.Image:
    """حاشیهٔ شفاف را حذف و کمی فاصلهٔ امن دور محتوای لوگو نگه می‌دارد."""
    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    bbox = alpha.getbbox()

    if bbox is None:
        return rgba

    left, top, right, bottom = bbox
    content_w = max(1, right - left)
    content_h = max(1, bottom - top)
    padding = max(1, int(max(content_w, content_h) * max(0.0, padding_ratio)))

    left = max(0, left - padding)
    top = max(0, top - padding)
    right = min(rgba.width, right + padding)
    bottom = min(rgba.height, bottom + padding)

    return rgba.crop((left, top, right, bottom))


def cover_crop(
    source: PathLike | Image.Image,
    size: Tuple[int, int],
    *,
    shape: Shape = "square",
    radius: int = 18,
    focus: Tuple[float, float] = (0.5, 0.5),
    remove_background: bool = True,
    background_tolerance: int = 28,
    trim_padding: float = 0.06,
) -> Image.Image:
    """تصویر را مانند CSS ``object-fit: cover`` داخل قاب قرار می‌دهد.

    - نسبت تصویر حفظ می‌شود.
    - تصویر قاب را کامل پُر می‌کند.
    - قسمت‌های اضافه از مرکز/نقطهٔ تمرکز Crop می‌شوند.
    - پیکسل‌های بیرون قاب دایره یا گوشه‌گرد شفاف می‌شوند.
    - زمینهٔ سفید متصل به لبه‌های لوگو به‌صورت خودکار حذف می‌شود.
    """
    width = max(1, int(size[0]))
    height = max(1, int(size[1]))

    if isinstance(source, Image.Image):
        image = source.copy()
    else:
        image = Image.open(Path(source))

    image = ImageOps.exif_transpose(image).convert("RGBA")

    if remove_background:
        image = _remove_border_background(
            image,
            tolerance=max(0, min(80, int(background_tolerance))),
        )
        image = _trim_transparent_edges(
            image,
            padding_ratio=max(0.0, min(0.50, float(trim_padding))),
        )

    fx = min(1.0, max(0.0, float(focus[0])))
    fy = min(1.0, max(0.0, float(focus[1])))

    image = ImageOps.fit(
        image,
        (width, height),
        method=Image.Resampling.LANCZOS,
        centering=(fx, fy),
    )

    if shape == "square":
        return image

    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)

    if shape == "circle":
        draw.ellipse((0, 0, width - 1, height - 1), fill=255)
    elif shape == "rounded":
        safe_radius = max(0, min(int(radius), width // 2, height // 2))
        draw.rounded_rectangle(
            (0, 0, width - 1, height - 1),
            radius=safe_radius,
            fill=255,
        )
    else:
        raise ValueError(f"شکل قاب نامعتبر است: {shape}")

    # ماسک شکل را با شفافیت فعلی تصویر ترکیب می‌کنیم.
    current_alpha = image.getchannel("A")
    combined_alpha = ImageChops.multiply(current_alpha, mask)
    image.putalpha(combined_alpha)
    return image


def cover_ctk_image(
    source: PathLike | Image.Image,
    size: Tuple[int, int],
    *,
    shape: Shape = "square",
    radius: int = 18,
    focus: Tuple[float, float] = (0.5, 0.5),
    remove_background: bool = True,
    background_tolerance: int = 28,
    trim_padding: float = 0.06,
):
    """نسخهٔ آمادهٔ ``CTkImage`` برای CustomTkinter می‌سازد."""
    import customtkinter as ctk

    prepared = cover_crop(
        source,
        size,
        shape=shape,
        radius=radius,
        focus=focus,
        remove_background=remove_background,
        background_tolerance=background_tolerance,
        trim_padding=trim_padding,
    )
    return ctk.CTkImage(
        light_image=prepared,
        dark_image=prepared,
        size=size,
    )
