"""QR + barcode label generation: barcode on top, QR code at the bottom, one PNG."""
from io import BytesIO

import barcode
import qrcode
from barcode.writer import ImageWriter
from PIL import Image, ImageDraw, ImageFont

from ..config import ASSETS_DIR

INK = (23, 32, 51)
PLUM = (0, 68, 216)
GOLD = (166, 206, 57)


def _font(size: int, bold: bool = False):
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "arialbd.ttf" if bold else "arial.ttf"]
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _barcode_image(code: str) -> Image.Image:
    bc = barcode.get("code128", code, writer=ImageWriter())
    buf = BytesIO()
    bc.write(buf, options={"module_height": 14, "module_width": 0.32, "quiet_zone": 2,
                           "write_text": False, "dpi": 300})
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def _qr_image(code: str, size: int) -> Image.Image:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=1)
    qr.add_data(code)
    qr.make(fit=True)
    img = qr.make_image(fill_color=INK, back_color="white").convert("RGB")
    return img.resize((size, size), Image.NEAREST)


def build_label(part_number: str, name: str, location: str = "") -> bytes:
    W, H = 720, 1000
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 6, W - 7, 120], radius=36, fill=PLUM)
    d.rectangle([6, 96, W - 7, 120], fill="white")
    d.rounded_rectangle([6, 6, W - 7, H - 7], radius=36, outline=PLUM, width=6)
    d.line([6, 96, W - 7, 96], fill=PLUM, width=1)

    logo_path = ASSETS_DIR / "kiilogo.png"
    x_text = 40
    if logo_path.exists():
        try:
            logo = Image.open(logo_path).convert("RGBA")
            logo.thumbnail((148, 58))
            d.rounded_rectangle([24, 17, 190, 91], radius=16, fill="white")
            img.paste(logo, (107 - logo.width // 2, 54 - logo.height // 2), logo)
            x_text = 210
        except OSError:
            pass
    d.text((x_text, 22), "KII CENTRAL STORE", font=_font(34, True), fill="white")
    d.text((x_text, 62), "Kurdistan Innovation Institute", font=_font(20), fill=(226, 244, 190))

    bc = _barcode_image(part_number)
    bc.thumbnail((W - 100, 190))
    img.paste(bc, ((W - bc.width) // 2, 145))
    f_pn = _font(30, True)
    tw = d.textlength(part_number, font=f_pn)
    d.text(((W - tw) / 2, 150 + bc.height + 8), part_number, font=f_pn, fill=INK)

    title = name if len(name) <= 34 else name[:33] + "…"
    f_name = _font(26)
    tw = d.textlength(title, font=f_name)
    y_name = 150 + bc.height + 56
    d.text(((W - tw) / 2, y_name), title, font=f_name, fill=(90, 84, 100))
    d.line([60, y_name + 50, W - 60, y_name + 50], fill=GOLD, width=3)

    qr_size = min(420, H - (y_name + 80) - 70)
    qr = _qr_image(part_number, qr_size)
    img.paste(qr, ((W - qr_size) // 2, y_name + 74))
    if location:
        f_loc = _font(22)
        txt = f"Location: {location}"
        tw = d.textlength(txt, font=f_loc)
        d.text(((W - tw) / 2, H - 52), txt, font=f_loc, fill=PLUM)

    out = BytesIO()
    img.save(out, "PNG", dpi=(300, 300))
    return out.getvalue()
