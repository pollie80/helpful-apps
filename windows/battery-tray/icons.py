"""Draws the tray icons: a device glyph above its battery percentage."""

from PIL import Image, ImageDraw, ImageFont

FONT_PATH = r"C:\Windows\Fonts\segoeuib.ttf"  # Segoe UI Bold
SIZE = 64
SS = 4  # draw 4x and downscale for smooth edges
CLEAR = (0, 0, 0, 0)
WHITE = (255, 255, 255, 255)
GREY = (140, 140, 140, 255)
ORANGE = (245, 150, 40, 255)
RED = (235, 70, 70, 255)
BOLT = (255, 215, 60, 255)
PINK = (255, 80, 200, 255)
CYAN = (40, 220, 255, 255)

# kind: (label, size above a number, size on its own)
KINDS = {
    "controller": ("Controller", (44, 27), (60, 37)),
    "mouse": ("Mouse", (20, 28), (34, 54)),
    "headphones": ("Headphones", (34, 28), (56, 50)),
    "keyboard": ("Keyboard", (44, 25), (62, 36)),
    "other": ("Other", (17, 28), (32, 54)),
}


def _controller(d, w, h, color):
    def box(*v):  # laid out on a 58 x 40 grid
        return [c * (w / 58 if i % 2 == 0 else h / 40) for i, c in enumerate(v)]

    d.rounded_rectangle(box(3, 0, 55, 24), radius=w * 0.17, fill=color)
    d.ellipse(box(0, 8, 21, 40), fill=color)
    d.ellipse(box(37, 8, 58, 40), fill=color)
    d.rectangle(box(13, 6, 17, 18), fill=CLEAR)
    d.rectangle(box(9, 10, 21, 14), fill=CLEAR)
    for x, y in ((43, 6), (43, 18), (37, 12), (49, 12)):
        d.ellipse(box(x - 2.5, y - 2.5, x + 2.5, y + 2.5), fill=CLEAR)


def _mouse(d, w, h, color):
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=w // 2, fill=color)
    d.rectangle([w // 2 - SS, 0, w // 2 + SS, h * 0.42], fill=CLEAR)
    d.rounded_rectangle(
        [w // 2 - 3 * SS, h * 0.14, w // 2 + 3 * SS, h * 0.32], radius=3 * SS, fill=CLEAR
    )
    d.line([0, h * 0.42, w, h * 0.42], fill=CLEAR, width=2 * SS)


def _headphones(d, w, h, color):
    cup, inset = round(w * 0.28), round(w * 0.05)
    d.arc([inset, 0, w - 1 - inset, h * 1.3], 180, 360, fill=color, width=round(w * 0.12))
    for x in (0, w - 1 - cup):
        d.rounded_rectangle([x, h * 0.52, x + cup, h - 1], radius=cup // 3, fill=color)


def _keyboard(d, w, h, color):
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=w * 0.09, fill=color)
    for row in (0.2, 0.47):
        for col in range(4):
            x = w * (0.12 + col * 0.21)
            d.rectangle([x, h * row, x + w * 0.11, h * (row + 0.13)], fill=CLEAR)
    d.rectangle([w * 0.26, h * 0.73, w * 0.74, h * 0.85], fill=CLEAR)


def _other(d, w, h, color):
    d.rectangle([w * 0.3, 0, w * 0.7, h * 0.12], fill=color)
    d.rounded_rectangle([0, h * 0.1, w - 1, h - 1], radius=w * 0.18, fill=color)
    d.rectangle([w * 0.22, h * 0.24, w * 0.78, h * 0.5], fill=CLEAR)


_DRAW = {"controller": _controller, "mouse": _mouse, "headphones": _headphones,
         "keyboard": _keyboard, "other": _other}


def glyph(kind, size, color):
    """The device's symbol. The mouse is pink to cyan unless it is greyed out."""
    w, h = size[0] * SS, size[1] * SS
    img = Image.new("RGBA", (w, h), CLEAR)
    _DRAW[kind](ImageDraw.Draw(img), w, h, color)
    if kind == "mouse" and color == WHITE:
        ramp = Image.linear_gradient("L").resize((w, h))
        tint = Image.composite(Image.new("RGBA", (w, h), CYAN),
                               Image.new("RGBA", (w, h), PINK), ramp)
        tint.putalpha(img.getchannel("A"))
        img = tint
    return img.resize(size, Image.LANCZOS)


def _add_bolt(symbol):
    w, h = 17, 28
    bolt = Image.new("RGBA", (w * SS, h * SS), CLEAR)
    pts = ((0.68, 0), (0, 0.58), (0.42, 0.58), (0.28, 1), (1, 0.38), (0.56, 0.38))
    ImageDraw.Draw(bolt).polygon(
        [(x * (w * SS - 1), y * (h * SS - 1)) for x, y in pts], fill=BOLT
    )
    out = Image.new("RGBA", (symbol.width + 3 + w, max(symbol.height, h)), CLEAR)
    out.alpha_composite(symbol, (0, 0))
    out.alpha_composite(bolt.resize((w, h), Image.LANCZOS), (symbol.width + 3, 0))
    return out


def tray_image(kind, percent, charging=False, low=30, critical=15):
    """The icon for one device; percent None means it isn't connected."""
    kind = kind if kind in KINDS else "other"
    _, small, large = KINDS[kind]
    img = Image.new("RGBA", (SIZE, SIZE), CLEAR)
    if percent is None:
        img.alpha_composite(
            glyph(kind, large, GREY), ((SIZE - large[0]) // 2, (SIZE - large[1]) // 2)
        )
        return img
    symbol = glyph(kind, small, WHITE)
    if charging:
        symbol = _add_bolt(symbol)
    img.alpha_composite(symbol, ((SIZE - symbol.width) // 2, 0))
    color = RED if percent <= critical else ORANGE if percent <= low else WHITE
    text = str(percent)
    try:
        font = ImageFont.truetype(FONT_PATH, 38 if len(text) >= 3 else 46)
    except OSError:
        font = ImageFont.load_default()
    draw = ImageDraw.Draw(img)
    left, _, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text(((SIZE - (right - left)) / 2 - left, SIZE - bottom), text, font=font, fill=color)
    return img
