"""Mouse battery tray icon.

Shows a Logitech mouse's battery percentage below a mouse glyph in the
Windows system tray. The battery data comes from the G Hub agent's local
websocket (ws://127.0.0.1:9010), so G Hub must be running. When no mouse is
reported the icon is a grey mouse on its own.
Run with pythonw.exe to avoid a console window.
"""

import base64
import json
import os
import socket
import struct
import threading
import time

import pystray
from PIL import Image, ImageDraw, ImageFont

GHUB_HOST, GHUB_PORT = "127.0.0.1", 9010
POLL_SECONDS = 30
FONT_PATH = r"C:\Windows\Fonts\segoeuib.ttf"  # Segoe UI Bold
ICON_SIZE = 64
GREY = (140, 140, 140, 255)
PINK = (255, 80, 200, 255)
CYAN = (40, 220, 255, 255)


class GHub:
    """Just enough of a websocket client (stdlib only) to ask the G Hub agent
    one question at a time."""

    def __init__(self):
        self.sock = socket.create_connection((GHUB_HOST, GHUB_PORT), timeout=5)
        self.buf = b""
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(
            (
                f"GET / HTTP/1.1\r\nHost: {GHUB_HOST}:{GHUB_PORT}\r\n"
                "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                "Sec-WebSocket-Protocol: json\r\nOrigin: file://\r\n\r\n"
            ).encode()
        )
        self._need_until(b"\r\n\r\n")
        head, self.buf = self.buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise ConnectionError("G Hub refused the websocket")

    def close(self):
        self.sock.close()

    def _recv_more(self):
        chunk = self.sock.recv(65536)
        if not chunk:
            raise ConnectionError("G Hub closed the connection")
        self.buf += chunk

    def _need_until(self, marker):
        while marker not in self.buf:
            self._recv_more()

    def _need(self, n):
        while len(self.buf) < n:
            self._recv_more()

    def _send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(data)
        if n < 126:
            hdr = bytes([0x81, 0x80 | n])
        elif n < 65536:
            hdr = bytes([0x81, 0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr = bytes([0x81, 0x80 | 127]) + struct.pack(">Q", n)
        body = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(hdr + mask + body)

    def _recv(self):
        self._need(2)
        n, off = self.buf[1] & 0x7F, 2
        if n == 126:
            self._need(4)
            n, off = struct.unpack(">H", self.buf[2:4])[0], 4
        elif n == 127:
            self._need(10)
            n, off = struct.unpack(">Q", self.buf[2:10])[0], 10
        self._need(off + n)
        payload, self.buf = self.buf[off:off + n], self.buf[off + n:]
        return payload

    def get(self, path):
        """GET path and return the reply's payload, skipping the agent's
        unsolicited messages."""
        self._send({"msgId": "", "verb": "GET", "path": path})
        while True:
            try:
                msg = json.loads(self._recv())
            except ValueError:
                continue
            if msg.get("path") == path and msg.get("verb") == "GET":
                if (msg.get("result") or {}).get("code") != "SUCCESS":
                    return None
                return msg.get("payload") or {}


def read_mouse():
    """Return (name, percent, charging) for the first active mouse G Hub
    reports a battery for, or None if there is none or G Hub is not
    reachable."""
    try:
        ghub = GHub()
    except OSError:
        return None
    try:
        devices = (ghub.get("/devices/list") or {}).get("deviceInfos", [])
        for d in devices:
            if d.get("deviceType") != "MOUSE" or d.get("state") != "ACTIVE":
                continue
            batt = ghub.get(f"/battery/{d['id']}/state")
            if not batt or "percentage" not in batt:
                continue
            name = d.get("extendedDisplayName") or d.get("displayName") or "Mouse"
            return name, round(batt["percentage"]), bool(batt.get("charging"))
        return None
    except OSError:
        return None
    finally:
        ghub.close()


def draw_mouse(w, h, fill_top, fill_bottom):
    """Mouse glyph, w x h, with a vertical gradient from fill_top to
    fill_bottom and the button split and scroll wheel cut out."""
    s = 4  # draw 4x and downscale for smooth edges
    W, H = w * s, h * s
    mask = Image.new("L", (W, H), 0)
    m = ImageDraw.Draw(mask)
    m.rounded_rectangle([0, 0, W - 1, H - 1], radius=W // 2, fill=255)
    # Button split down the top half, and the scroll wheel across it.
    m.rectangle([W // 2 - s, 0, W // 2 + s, H * 0.42], fill=0)
    m.rounded_rectangle(
        [W // 2 - 3 * s, H * 0.14, W // 2 + 3 * s, H * 0.32], radius=3 * s, fill=0
    )
    m.line([0, H * 0.42, W, H * 0.42], fill=0, width=2 * s)
    grad = Image.new("RGBA", (W, H))
    g = ImageDraw.Draw(grad)
    for y in range(H):
        t = y / (H - 1)
        g.line(
            [0, y, W, y],
            fill=tuple(round(a + (b - a) * t) for a, b in zip(fill_top, fill_bottom)),
        )
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(grad, (0, 0), mask)
    return out.resize((w, h), Image.LANCZOS)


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
    img = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
    if pct is None:
        glyph = draw_mouse(34, 54, GREY, GREY)
        img.alpha_composite(glyph, ((ICON_SIZE - 34) // 2, (ICON_SIZE - 54) // 2))
        return img
    draw = ImageDraw.Draw(img)
    text = str(pct)
    # Charging adds a bolt; the number stays white unless low.
    if pct <= 15:
        color = (235, 70, 70, 255)    # red
    elif pct <= 30:
        color = (245, 150, 40, 255)   # orange
    else:
        color = (255, 255, 255, 255)  # white
    glyph = draw_mouse(20, 28, PINK, CYAN)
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
    result = read_mouse()
    if result is None:
        icon.icon = make_icon_image(None, False)
        icon.title = "Mouse: not connected (or G Hub not running)"
    else:
        name, pct, charging = result
        icon.icon = make_icon_image(pct, charging)
        state = "charging" if charging else "on battery"
        icon.title = f"{name}: {pct}% ({state})"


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
        "mousebattery",
        make_icon_image(None, False),
        "Mouse: reading...",
        menu=pystray.Menu(
            pystray.MenuItem("Refresh now", on_refresh),
            pystray.MenuItem("Exit", lambda icon, item: icon.stop()),
        ),
    )
    icon.run(setup)


if __name__ == "__main__":
    main()
