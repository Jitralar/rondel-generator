"""Generování plakátků PS Rondel – pouze Pillow, žádný Photoshop ani AI."""
import json
import math
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
FONT_PATH = BASE / "assets/fonts/Trebuchet MS Bold.ttf"
TEMPLATE_PATH = BASE / "config/templates.json"


def get_path(path):
    path = Path(path)
    return path if path.is_absolute() else BASE / path


def photo_cover(image_path, width, height, focus_x=0.5, focus_y=0.35, zoom=1.0):
    """Cover-crop. focus_x/y (0–1) říká, který bod snímku má být uprostřed."""
    if not 0 <= focus_x <= 1 or not 0 <= focus_y <= 1:
        raise ValueError("focus_x a focus_y musí být v rozsahu 0 až 1")
    if not 1 <= zoom <= 4:
        raise ValueError("zoom musí být v rozsahu 1.0 až 4.0")
    with Image.open(get_path(image_path)) as original:
        # Mobilní fotografie často používají EXIF orientaci.
        photo = ImageOps.exif_transpose(original)
        photo = photo.convert("RGB")
    w, h = photo.size
    scale = max(width / w, height / h) * zoom
    scaled_w = max(width, math.ceil(w * scale))
    scaled_h = max(height, math.ceil(h * scale))
    photo = photo.resize((scaled_w, scaled_h), Image.Resampling.LANCZOS)
    left = round(focus_x * scaled_w - width / 2)
    top = round(focus_y * scaled_h - height / 2)
    left = max(0, min(left, scaled_w - width))
    top = max(0, min(top, scaled_h - height))
    return photo.crop((left, top, left + width, top + height)).convert("RGBA")


def render(event, fmt, layout, output_dir):
    width, height = layout["width"], layout["height"]
    result = photo_cover(
        event["image_path"], width, height,
        float(event.get("focus_x", 0.5)),
        float(event.get("focus_y", 0.35)),
        float(event.get("zoom", 1.0)),
    )
    with Image.open(get_path(layout["overlay"])) as src:
        overlay = src.convert("RGBA")
    if overlay.size != (width, height):
        raise ValueError(f"Nesprávné rozměry overlaye pro {fmt}: {overlay.size}")
    # Pořadí: fotografie → gradient + logo → dynamické texty.
    result.alpha_composite(overlay)
    draw = ImageDraw.Draw(result)
    for key in ("date_text", "event_type", "title_1", "title_2"):
        opts = layout["text"][key]
        label = str(event.get(key, ""))
        if not label:
            continue
        font = ImageFont.truetype(str(FONT_PATH), size=int(opts["size"]))
        max_width = int(opts.get("max_width", width - int(opts["x"]) - 24))
        text_width = draw.textlength(label, font=font)
        if text_width > max_width:
            print(f"VAROVÁNÍ {fmt} / {key}: text je širší než vyhrazená oblast "
                  f"({text_width:.0f}px > {max_width}px). Text nezmenšuji.")
        # lt = left-top skutečné kresby, odpovídá pozici textové vrstvy v PSD.
        draw.text((int(opts["x"]), int(opts["y"])), label,
                  font=font, fill=opts["fill"], anchor="lt")
    output_dir.mkdir(parents=True, exist_ok=True)
    slug = event.get("output_slug", "akce")
    target = output_dir / f"{slug}_{'fb' if fmt == 'facebook' else 'ig'}.png"
    result.convert("RGB").save(target, "PNG", optimize=True)
    print(f"Hotovo: {target} ({width} × {height})")
    return target


def render_event(event, output_dir=None):
    if not FONT_PATH.is_file():
        raise FileNotFoundError(
            "Chybí font: " + str(FONT_PATH) +
            "\nZkopíruj sem svůj soubor 'Trebuchet MS Bold.ttf'."
        )
    layouts = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    output_dir = Path(output_dir) if output_dir else BASE / "output"
    return {fmt:render(event,fmt,layout,output_dir) for fmt,layout in layouts.items()}
