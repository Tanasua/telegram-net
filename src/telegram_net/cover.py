"""Дизайнерська обкладинка для поста: фото на весь кадр, затемнення знизу,
великий білий заголовок і маленький логотип каналу в кутку.

Зразок — пости «24 Каналу» у Facebook: темне фото, заголовок жирним унизу.
Фото беремо з кандидата-джерела; якщо його не вдалося завантажити, пост
виходить звичайним (див. publish.drain)."""

from __future__ import annotations

import io
import textwrap
from pathlib import Path

from telegram_net.config import ChannelConfig
from telegram_net.heart import heart_image
from telegram_net.signature import channel_title

ASSETS = Path(__file__).resolve().parents[2] / "assets"
W, H = 1080, 1350  # 4:5 — повний кадр у стрічці Telegram
MARGIN = 64
MAX_TITLE_LINES = 6


def _font(size: int, weight: str = "ExtraBold"):
    from PIL import ImageFont

    font = ImageFont.truetype(str(ASSETS / "fonts" / "Nunito.ttf"), size)
    try:
        font.set_variation_by_name(weight)
    except (OSError, ValueError):
        pass
    return font


def _cover_crop(photo, size: tuple[int, int]):
    """Фото на весь кадр без викривлень (масштаб + обрізка по центру, трохи вище — обличчя)."""
    from PIL import Image

    w, h = photo.size
    scale = max(size[0] / w, size[1] / h)
    photo = photo.resize((max(size[0], round(w * scale)), max(size[1], round(h * scale))), Image.LANCZOS)
    left = (photo.width - size[0]) // 2
    top = round((photo.height - size[1]) * 0.35)
    return photo.crop((left, top, left + size[0], top + size[1]))


def _fit_title(draw, title: str):
    """Підбирає найбільший шрифт, за якого заголовок вміщається в MAX_TITLE_LINES рядків."""
    width = W - 2 * MARGIN
    for size in range(92, 47, -4):
        font = _font(size)
        chars = max(8, int(width / (size * 0.5)))
        lines: list[str] = []
        for paragraph in title.split("\n"):
            lines += textwrap.wrap(paragraph, chars, break_long_words=False) or [""]
        if len(lines) <= MAX_TITLE_LINES and all(draw.textlength(line, font=font) <= width for line in lines):
            return font, lines
    font = _font(48)
    lines = textwrap.wrap(title, 36)[:MAX_TITLE_LINES]
    return font, lines


def render_cover(photo_bytes: bytes, title: str, channel: ChannelConfig) -> bytes:
    from PIL import Image, ImageDraw

    photo = Image.open(io.BytesIO(photo_bytes)).convert("RGB")
    img = _cover_crop(photo, (W, H)).convert("RGBA")

    # Затемнення: легке по всьому кадру + густе знизу під заголовком.
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for y in range(H):
        t = y / H
        alpha = 70 + (0 if t < 0.35 else round(((t - 0.35) / 0.65) ** 1.4 * 185))
        sd.line([(0, y), (W, y)], fill=(0, 0, 0, min(alpha, 245)))
    img = Image.alpha_composite(img, shade)
    d = ImageDraw.Draw(img)

    # Логотип у лівому верхньому куті: ❤ + назва каналу.
    logo_font = _font(36, "ExtraBold")
    name = channel_title(channel)
    heart_size = 40
    img.alpha_composite(heart_image(heart_size), (MARGIN, MARGIN))
    d.text((MARGIN + heart_size + 14, MARGIN + heart_size / 2), name, font=logo_font, fill=(255, 255, 255, 235), anchor="lm")

    # Заголовок: великий, білий, жирний, внизу.
    font, lines = _fit_title(d, title.strip())
    line_h = round(font.size * 1.18)
    block_h = line_h * len(lines)
    y = H - MARGIN - 40 - block_h
    d.rounded_rectangle((MARGIN, y - 34, MARGIN + 130, y - 22), radius=6, fill=(239, 68, 68, 255))  # акцентна планка
    for line in lines:
        d.text((MARGIN, y), line, font=font, fill=(255, 255, 255, 255))
        y += line_h

    out = io.BytesIO()
    img.convert("RGB").save(out, format="JPEG", quality=90, optimize=True)
    return out.getvalue()
