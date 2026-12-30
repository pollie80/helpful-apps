"""DS4 battery tray icon.

Shows the DualShock 4 battery percentage as a number in the Windows
system tray, polling the controller over HID (Bluetooth or USB).
Run with pythonw.exe to avoid a console window.
"""

import json
import threading
import time
from pathlib import Path

import hid
import pystray
from PIL import Image, ImageDraw, ImageFont

VID = 0x054C
PIDS = (0x09CC, 0x05C4, 0x0BA0)  # DS4 v2, DS4 v1, Sony wireless adapter

CONFIG_PATH = Path(__file__).with_name("ds4-battery-config.json")


def load_controller_names():
    """Friendly names per controller serial (Bluetooth MAC) from the config
    file next to this script. Unknown serials show the raw ID instead, and a
    missing or unreadable file just means no names."""
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            names = json.load(f).get("controller_names", {})
        # The driver reports the MAC without colons; accept either form.
        return {k.replace(":", "").upper(): v for k, v in names.items()}
    except (OSError, ValueError, AttributeError):
        return {}


CONTROLLER_NAMES = load_controller_names()
POLL_SECONDS = 30
FONT_PATH = r"C:\Windows\Fonts\segoeuib.ttf"  # Segoe UI Bold
ICON_SIZE = 64


def read_battery():
    """Return (percent, charging, serial) or None if no controller responds."""
    try:
        devices = hid.enumerate(VID)
    except OSError:
        return None
    for info in devices:
        if info["product_id"] not in PIDS:
            continue
        try:
            dev = hid.device()
            dev.open_path(info["path"])
        except OSError:
            continue
        try:
            # Reading feature report 0x05 switches a Bluetooth DS4 into
            # extended mode so it sends 0x11 reports, which carry battery
            # data. Harmless over USB.
            try:
                dev.get_feature_report(0x05, 41)
            except OSError:
                pass
            data = dev.read(78, timeout_ms=2000)
            if not data:
                continue
            if data[0] == 0x11:  # Bluetooth extended report
                b = data[32]
            elif data[0] == 0x01 and len(data) >= 34:  # USB report
                b = data[30]
            else:
                continue
            charging = bool(b & 0x10)
            level = b & 0x0F
            if charging:
                pct = 100 if level > 10 else min(level, 10) * 10
            else:
                pct = min((level + 1) * 10, 100)
            serial = (info.get("serial_number") or "").replace(":", "").upper()
            return pct, charging, serial
        except OSError:
            continue
        finally:
            dev.close()
    return None


def make_controller_icon(color):
    """Gamepad silhouette; shown on its own when no controller is connected."""
    s = 4  # draw 4x and downscale for smooth edges
    big = Image.new("RGBA", (ICON_SIZE * s, ICON_SIZE * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)

    def box(*v):
        return [c * s for c in v]

    draw.rounded_rectangle(box(6, 18, 58, 42), radius=10 * s, fill=color)
    draw.ellipse(box(3, 26, 24, 58), fill=color)   # left grip
    draw.ellipse(box(40, 26, 61, 58), fill=color)  # right grip
    cut = (0, 0, 0, 0)  # punch the d-pad and buttons out of the body
    draw.rectangle(box(16, 24, 20, 36), fill=cut)
    draw.rectangle(box(12, 28, 24, 32), fill=cut)
    for cx, cy in ((46, 24), (46, 36), (40, 30), (52, 30)):
        draw.ellipse(box(cx - 2.5, cy - 2.5, cx + 2.5, cy + 2.5), fill=cut)
    return big.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)


def add_bolt(glyph):
    """Return glyph with a yellow charging bolt to its right."""
    s, w, h = 4, 17, 28  # draw 4x and downscale for smooth edges
    bolt = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    pts = ((0.68, 0), (0, 0.58), (0.42, 0.58), (0.28, 1), (1, 0.38), (0.56, 0.38))
    ImageDraw.Draw(bolt).polygon(
        [(x * (w * s - 1), y * (h * s - 1)) for x, y in pts], fill=(255, 215, 60, 255)
    )
    out = Image.new("RGBA", (glyph.width + 3 + w, max(glyph.height, h)), (0, 0, 0, 0))
    out.alpha_composite(glyph, (0, 0))
    out.alpha_composite(bolt.resize((w, h), Image.LANCZOS), (glyph.width + 3, 0))
    return out


def make_icon_image(pct, charging):
    if pct is None:
        return make_controller_icon((140, 140, 140, 255))
    img = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    text = str(pct)
    if charging:
        color = (80, 220, 120, 255)   # green while charging
    elif pct <= 15:
        color = (235, 70, 70, 255)    # red
    elif pct <= 30:
        color = (240, 180, 50, 255)   # amber
    else:
        color = (255, 255, 255, 255)  # white
    glyph = make_controller_icon((255, 255, 255, 255))
    glyph = glyph.crop(glyph.getbbox()).resize((44, 27), Image.LANCZOS)
    if charging:
        glyph = add_bolt(glyph)
    # Glyph above, number below: side by side, neither is readable at tray size.
    img.alpha_composite(glyph, ((ICON_SIZE - glyph.width) // 2, 0))
    try:
        font = ImageFont.truetype(FONT_PATH, 38 if len(text) >= 3 else 46)
    except OSError:
        font = ImageFont.load_default()
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text(
        ((ICON_SIZE - (right - left)) / 2 - left, ICON_SIZE - bottom),
        text, font=font, fill=color,
    )
    return img


def update(icon):
    result = read_battery()
    if result is None:
        icon.icon = make_icon_image(None, False)
        icon.title = "PS4 controller: not connected"
    else:
        pct, charging, serial = result
        icon.icon = make_icon_image(pct, charging)
        state = "charging" if charging else "on battery"
        title = f"PS4 controller: {pct}% ({state})"
        if serial:
            name = CONTROLLER_NAMES.get(serial, f"ID: {serial}")
            title += f"\n{name}"
        icon.title = title


def poll_loop(icon):
    while True:
        try:
            update(icon)
        except Exception:
            pass  # never let a bad read kill the tray icon
        time.sleep(POLL_SECONDS)


def on_refresh(icon, item):
    threading.Thread(target=update, args=(icon,), daemon=True).start()


def setup(icon):
    icon.visible = True
    threading.Thread(target=poll_loop, args=(icon,), daemon=True).start()


def main():
    icon = pystray.Icon(
        "ds4battery",
        make_icon_image(None, False),
        "PS4 controller: reading...",
        menu=pystray.Menu(
            pystray.MenuItem("Refresh now", on_refresh),
            pystray.MenuItem("Exit", lambda icon, item: icon.stop()),
        ),
    )
    icon.run(setup)


if __name__ == "__main__":
    main()
