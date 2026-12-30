"""Battery levels of your wireless devices, one tray icon each.

Run with pythonw.exe. Opens the settings window; pass --tray to start with the
icons only. Running it again opens the settings of the copy already running.
"""

import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path

import pystray

import icons
import readers
from settings_window import SettingsWindow

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "battery-tray-config.json"
STARTUP_LINK = (Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"
                / "Battery Tray.lnk")
POLL_SECONDS = 30
DEFAULTS = {"enabled": False, "low": 30, "critical": 15}


def load_config(path=CONFIG_PATH):
    try:
        devices = json.loads(path.read_text(encoding="utf-8"))["devices"]
        return {i: {**DEFAULTS, "name": i, "kind": "other", **d} for i, d in devices.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def save_config(devices, path=CONFIG_PATH):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps({"devices": devices}, indent=2, ensure_ascii=False),
                    encoding="utf-8")
    temp.replace(path)


def describe(reading):
    if reading is None or reading.percent is None:
        return "not connected"
    return f"{reading.percent}%" + (" (charging)" if reading.charging else "")


class NotifyIconId(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND),
                ("uID", wintypes.UINT), ("guidItem", ctypes.c_byte * 16)]


def tray_left(icon):
    """How far left Windows drew the icon; infinity while it isn't on show."""
    ident = NotifyIconId(hWnd=icon._hwnd)  # pystray leaves uID at 0
    ident.cbSize = ctypes.sizeof(ident)
    rect = wintypes.RECT()
    failed = ctypes.windll.shell32.Shell_NotifyIconGetRect(
        ctypes.byref(ident), ctypes.byref(rect))
    return float("inf") if failed else rect.left


class App:
    def __init__(self):
        self.devices = load_config()  # in taskbar order, leftmost first
        self.readings = {}
        self.slots = []  # tray icons; which device each shows can change
        self.window_open = False
        self.lock = threading.Lock()  # guards devices and readings
        self.wake = threading.Event()
        self.quitting = False
        self.root = tk.Tk()
        self.root.withdraw()
        self.window = SettingsWindow(self)
        self.root.bind("<<OpenSettings>>", lambda e: self.window.open())
        self.root.bind("<<Readings>>", lambda e: self.window.refresh())
        self.root.bind("<<Quit>>", lambda e: self.root.quit())

    # ----- used by the settings window -----

    def snapshot(self):
        """[(id, settings, reading)] for every known device, in taskbar order.
        Ones that are off and out of reach stay, so they can be turned back
        on."""
        with self.lock:
            return [(i, dict(d), self.readings.get(i)) for i, d in self.devices.items()]

    def change(self, device_id, **settings):
        with self.lock:
            self.devices[device_id].update(settings)
            save_config(self.devices)
        self.wake.set()

    def reorder(self, order):
        with self.lock:
            # Anything found since the list was drawn goes on the end.
            order = [i for i in order if i in self.devices]
            order += [i for i in self.devices if i not in order]
            self.devices = {i: self.devices[i] for i in order}
            save_config(self.devices)
        self.wake.set()

    def window_closed(self):
        self.window_open = False
        if not any(d["enabled"] for d in self.devices.values()):
            self.root.quit()  # no icons left to reach the app from

    @staticmethod
    def starts_with_windows():
        return STARTUP_LINK.exists()

    @staticmethod
    def set_start_with_windows(on):
        if not on:
            STARTUP_LINK.unlink(missing_ok=True)
            return
        script = (
            "$l=(New-Object -ComObject WScript.Shell).CreateShortcut($env:BT_LINK);"
            "$l.TargetPath=$env:BT_TARGET;$l.Arguments='--tray';"
            "$l.WorkingDirectory=$env:BT_DIR;$l.Save()"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "BT_LINK": str(STARTUP_LINK), "BT_DIR": str(HERE),
                 "BT_TARGET": str(HERE / "Battery Tray.vbs")},
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=30, check=True,
        )

    # ----- background thread: the only one that touches icons and devices -----

    def poll_loop(self):
        while not self.quitting:
            self.wake.clear()
            self.sync_icons()  # settings changes show without waiting for a scan
            with self.lock:
                wanted = [s for s in readers.READERS if self.window_open or any(
                    d["enabled"] and readers.source_of(i) == s for i, d in self.devices.items())]
            found = readers.scan(wanted)
            with self.lock:
                self.readings = found
                for i, r in found.items():
                    self.devices.setdefault(i, {**DEFAULTS, "name": r.name, "kind": r.kind})
            self.sync_icons()
            if self.window_open and not self.quitting:
                self.root.event_generate("<<Readings>>", when="tail")
            self.wake.wait(POLL_SECONDS)

    def sync_icons(self):
        """One icon per device that is on. Windows won't let an app move its
        icons, so ordering means choosing which device each one shows."""
        with self.lock:
            wanted = [(dict(d), self.readings.get(i))
                      for i, d in self.devices.items() if d["enabled"]]
        while len(self.slots) > len(wanted):
            self.slots.pop().stop()
        added = len(wanted) - len(self.slots)
        for d, reading in wanted[len(self.slots):]:
            look, title = self.appearance(d, reading)
            icon = pystray.Icon("batterytray", icons.tray_image(*look), title, self.menu())
            icon.shown = (look, title)
            icon.run_detached()
            self.slots.append(icon)
        if added:
            time.sleep(0.5)  # until Windows has placed them
        self.slots.sort(key=tray_left)
        for icon, (d, reading) in zip(self.slots, wanted):
            look, title = self.appearance(d, reading)
            if icon.shown != (look, title):
                if icon.shown[0] != look:
                    icon.icon = icons.tray_image(*look)
                icon.title = title
                icon.shown = (look, title)

    @staticmethod
    def appearance(d, reading):
        look = (d["kind"], reading.percent if reading else None,
                bool(reading and reading.charging), d["low"], d["critical"])
        return look, f"{d['name']}: {describe(reading)}"

    def menu(self):
        return pystray.Menu(
            pystray.MenuItem("Settings", self.request_settings, default=True),
            pystray.MenuItem("Refresh now", lambda: self.wake.set()),
            pystray.MenuItem("Exit", lambda: self.root.event_generate("<<Quit>>", when="tail")),
        )

    def request_settings(self):
        self.root.event_generate("<<OpenSettings>>", when="tail")

    # ----- lifetime -----

    def run(self, show_settings):
        poller = threading.Thread(target=self.poll_loop, daemon=True)
        if show_settings or not any(d["enabled"] for d in self.devices.values()):
            self.root.after(0, self.window.open)
        self.root.after(0, poller.start)
        self.root.mainloop()
        self.quitting = True
        self.wake.set()
        poller.join(timeout=10)
        for icon in self.slots:
            icon.stop()


def main():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateEventW.restype = ctypes.c_void_p
    kernel32.SetEvent.argtypes = [ctypes.c_void_p]
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    show_settings = "--tray" not in sys.argv[1:]
    event = kernel32.CreateEventW(None, False, False, "BatteryTraySettings")
    if ctypes.get_last_error() == 183:  # already running
        if show_settings:
            kernel32.SetEvent(event)
        return
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    app = App()

    def listen():
        while kernel32.WaitForSingleObject(event, 0xFFFFFFFF) == 0:
            app.request_settings()

    app.root.after(0, threading.Thread(target=listen, daemon=True).start)
    app.run(show_settings)


if __name__ == "__main__":
    main()
