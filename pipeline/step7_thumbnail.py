import json
import os
import re
from PIL import Image, ImageDraw, ImageEnhance, ImageFont


def extract_fallback_text(narration: str, fallback_title: str) -> str:
    """Fallback hook if 'thumbnail_text' is missing in script.json."""
    clean_text = re.sub(r"[^\w\s']", "", narration).upper().strip()
    words = clean_text.split()
    if len(words) <= 5:
        return " ".join(words) if words else fallback_title.upper()
    return " ".join(words[:4]) + "..."


def get_bold_font(size: int) -> ImageFont.FreeTypeFont:
    """Finds a bold Windows font (Impact or Arial Black) for high-CTR thumbnails."""
    font_candidates = [
        r"C:\Windows\Fonts\impact.ttf",
        r"C:\Windows\Fonts\ariblk.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
    ]
    for path in font_candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def resize_and_crop(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """Resizes and center-crops an image to match target aspect ratio without distortion."""
    src_w, src_h = img.size
    src_ratio = src_w / src_h
    target_ratio = target_w / target_h

    if src_ratio > target_ratio:
        new_h = target_h
        new_w = int(target_h * src_ratio)
        resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        left = (new_w - target_w) // 2
        return resized.crop((left, 0, left + target_w, target_h))
    else:
        new_w = target_w
        new_h = int(target_w / src_ratio)
        resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        top = (new_h - target_h) // 2
        return resized.crop((0, top, target_w, top + target_h))


def apply_cinema_grade_and_vignette(img: Image.Image) -> Image.Image:
    """Boosts contrast/saturation and adds a dark bottom gradient for text readability."""
    img = ImageEnhance.Contrast(img).enhance(1.22)
    img = ImageEnhance.Color(img).enhance(1.18)
    img = ImageEnhance.Sharpness(img).enhance(1.15)

    w, h = img.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Dark gradient across the bottom 50% of the image
    gradient_start = int(h * 0.50)
    for y in range(gradient_start, h):
        progress = (y - gradient_start) / (h - gradient_start)
        alpha = int(225 * (progress ** 1.25))
        draw.line([(0, y), (w, y)], fill=(0, 0, 0, alpha))

    combined = Image.alpha_composite(img.convert("RGBA"), overlay)
    return combined.convert("RGB")


def wrap_text_by_pixel_width(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int
) -> list[str]:
    """Wraps text cleanly onto new lines by whole words based on actual pixel width."""
    words = text.split()
    if not words:
        return []

    lines = []
    current_line = words[0]

    for word in words[1:]:
        test_line = f"{current_line} {word}"
        if draw.textlength(test_line, font=font) <= max_width:
            current_line = test_line
        else:
            lines.append(current_line)
            current_line = word

    lines.append(current_line)
    return lines


def draw_bottom_center_text(
    img: Image.Image, text: str, is_vertical: bool = False
) -> Image.Image:
    """Draws whole-word wrapped, auto-fitted text at the bottom center."""
    draw = ImageDraw.Draw(img)
    w, h = img.size

    # Keep 6% padding on left and right (88% usable width)
    max_text_width = int(w * 0.88)
    font_size = int(w * 0.088) if is_vertical else int(w * 0.078)
    min_font_size = 32
    font = get_bold_font(font_size)

    # Auto-shrink font if any single long word exceeds max_text_width
    words = text.split()
    while font_size > min_font_size and any(
        draw.textlength(word, font=font) > max_text_width for word in words
    ):
        font_size -= 4
        font = get_bold_font(font_size)

    lines = wrap_text_by_pixel_width(draw, text, font, max_text_width)
    line_spacing = int(font_size * 0.16)

    # Measure total block height using actual glyph bounding boxes
    line_heights = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_heights.append(bbox[3] - bbox[1])

    total_height = sum(line_heights) + line_spacing * (len(lines) - 1)

    # Bottom-center anchor with safe bottom margin
    bottom_margin = int(h * 0.14) if is_vertical else int(h * 0.07)
    current_y = h - bottom_margin - total_height

    stroke_width = max(4, int(font_size * 0.07))
    shadow_offset = max(6, int(font_size * 0.08))

    for idx, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font)
        text_w = bbox[2] - bbox[0]
        x = (w - text_w) // 2 - bbox[0]

        # Alternate white and viral yellow (#FFE600) per line
        text_color = "#FFE600" if idx % 2 == 1 or len(lines) == 1 else "#FFFFFF"

        # 1. Hard drop shadow
        draw.text(
            (x + shadow_offset, current_y + shadow_offset),
            line,
            font=font,
            fill="#000000",
        )

        # 2. Main text with thick black outline
        draw.text(
            (x, current_y),
            line,
            font=font,
            fill=text_color,
            stroke_width=stroke_width,
            stroke_fill="#000000",
        )

        current_y += line_heights[idx] + line_spacing

    return img


def generate_thumbnails(project_slug: str):
    base_dir = os.path.join("workspace", project_slug)
    script_path = os.path.join(base_dir, "script.json")
    visuals_dir = os.path.join(base_dir, "visuals")

    yt_thumb_dir = os.path.join(base_dir, "output", "thumbnails_youtube")
    tt_thumb_dir = os.path.join(base_dir, "output", "thumbnails_tiktok")
    os.makedirs(yt_thumb_dir, exist_ok=True)
    os.makedirs(tt_thumb_dir, exist_ok=True)

    with open(script_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    title = data.get("title", "SHOCKING TRUTH")

    for scene in data["scenes"]:
        scene_id = scene["scene_id"]
        src_img_path = os.path.join(visuals_dir, f"scene_{scene_id}.png")

        if not os.path.exists(src_img_path):
            print(f"⚠️ Skipping Scene {scene_id}: {src_img_path} not found.")
            continue

        # Prioritizes 'thumbnail_text' from script.json
        raw_text = (
            scene.get("thumbnail_text")
            or scene.get("hook_text")
            or extract_fallback_text(scene.get("narration", ""), title)
        )
        thumb_text = raw_text.strip().upper()

        with Image.open(src_img_path) as base_img:
            base_img = base_img.convert("RGB")

            # --- 1. YouTube Thumbnail (1280x720 - 16:9) ---
            yt_img = resize_and_crop(base_img, 1280, 720)
            yt_img = apply_cinema_grade_and_vignette(yt_img)
            yt_img = draw_bottom_center_text(yt_img, thumb_text, is_vertical=False)
            yt_out = os.path.join(yt_thumb_dir, f"yt_thumb_scene_{scene_id}.jpg")
            yt_img.save(yt_out, quality=95)

            # --- 2. TikTok / Shorts Thumbnail (1080x1920 - 9:16) ---
            tt_img = resize_and_crop(base_img, 1080, 1920)
            tt_img = apply_cinema_grade_and_vignette(tt_img)
            tt_img = draw_bottom_center_text(tt_img, thumb_text, is_vertical=True)
            tt_out = os.path.join(tt_thumb_dir, f"tt_thumb_scene_{scene_id}.jpg")
            tt_img.save(tt_out, quality=95)

        print(f"🖼️ Created YouTube & TikTok thumbnails for Scene {scene_id} -> '{thumb_text}'")

    print(f"✅ All thumbnails saved inside {os.path.join(base_dir, 'output')}")


if __name__ == "__main__":
    generate_thumbnails("never_slept_again")
