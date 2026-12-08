"""Tạo biểu tượng HanaFlow (ui/assets/logo.png & packaging/hanaflow.ico) sắc nét cho Windows .exe."""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent


def render_logo(size: int = 512) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Nền bo góc gradient Emerald Teal
    radius = int(size * 0.24)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)

    grad = Image.new("RGBA", (size, size))
    gdraw = ImageDraw.Draw(grad)
    top = (16, 185, 165)     # #10B9A5
    bot = (13, 118, 110)     # #0D766E
    for y in range(size):
        t = y / max(size - 1, 1)
        r = int(top[0] + (bot[0] - top[0]) * t)
        g = int(top[1] + (bot[1] - top[1]) * t)
        b = int(top[2] + (bot[2] - top[2]) * t)
        gdraw.line([(0, y), (size, y)], fill=(r, g, b, 255))
    img.paste(grad, (0, 0), mask)

    # Chữ H cách điệu + chấm sáng vàng hổ phách
    bar_w = int(size * 0.14)
    bar_h = int(size * 0.44)
    left_x = int(size * 0.27)
    right_x = int(size * 0.59)
    top_y = int(size * 0.28)
    mid_y = int(size * 0.455)
    mid_h = int(size * 0.105)
    rad = max(4, int(size * 0.03))

    white = (255, 255, 255, 245)
    draw.rounded_rectangle([left_x, top_y, left_x + bar_w, top_y + bar_h], radius=rad, fill=white)
    draw.rounded_rectangle([right_x, top_y, right_x + bar_w, top_y + bar_h], radius=rad, fill=white)
    draw.rounded_rectangle([left_x + bar_w - 4, mid_y, right_x + 4, mid_y + mid_h], radius=rad // 2, fill=white)

    # Điểm nhấn spark vàng
    dot_r = int(size * 0.068)
    cx, cy = int(size * 0.74), int(size * 0.25)
    draw.ellipse([cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r], fill=(253, 230, 138, 255))
    return img


def main():
    logo = render_logo(512)
    png_path = ROOT / "ui" / "assets" / "logo.png"
    png_path.parent.mkdir(parents=True, exist_ok=True)
    logo.resize((256, 256), Image.Resampling.LANCZOS).save(png_path, "PNG")

    ico_path = ROOT / "packaging" / "hanaflow.ico"
    ico_path.parent.mkdir(parents=True, exist_ok=True)
    logo.save(ico_path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"Generated {png_path} and {ico_path}")


if __name__ == "__main__":
    main()
