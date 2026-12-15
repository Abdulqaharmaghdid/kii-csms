"""Generates placeholder kiilogo.png / kiiwp.png. Replace them with the real KII files."""
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import math, random

def font(sz, bold=True):
    try: return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", sz)
    except OSError: return ImageFont.load_default()

# Logo (transparent)
S = 512
logo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(logo)
d.ellipse([16, 16, S-16, S-16], fill=(113, 75, 103, 255))
d.ellipse([40, 40, S-40, S-40], outline=(214, 178, 94, 255), width=10)
for i in range(12):
    a = i * math.pi / 6
    x, y = S/2 + 200*math.cos(a), S/2 + 200*math.sin(a)
    d.ellipse([x-9, y-9, x+9, y+9], fill=(214, 178, 94, 255))
f = font(170); t = "KII"
w = d.textlength(t, font=f)
d.text(((S-w)/2, S/2-110), t, font=f, fill="white")
f2 = font(30, False); t2 = "INNOVATION"
w2 = d.textlength(t2, font=f2)
d.text(((S-w2)/2, S/2+80), t2, font=f2, fill=(240, 226, 196))
logo.save("assets/kiilogo.png")

# Wallpaper
W, H = 1920, 1080
wp = Image.new("RGB", (W, H))
px = wp.load()
for y in range(H):
    for x in range(0, W):
        t = (x / W) * 0.6 + (y / H) * 0.4
        px[x, y] = (int(28 + 70*t), int(22 + 30*t), int(48 + 60*t))
d = ImageDraw.Draw(wp, "RGBA")
rnd = random.Random(3)
for _ in range(60):
    r = rnd.randint(30, 260); x = rnd.randint(-100, W); y = rnd.randint(-100, H)
    d.ellipse([x, y, x+r, y+r], fill=(214, 178, 94, rnd.randint(8, 30)))
for i in range(0, W, 80):
    d.line([(i, 0), (i - 400, H)], fill=(255, 255, 255, 10), width=2)
wp = wp.filter(ImageFilter.GaussianBlur(2))
wp.save("assets/kiiwp.png")
print("ok")
