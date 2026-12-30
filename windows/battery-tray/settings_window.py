"""The settings window: every device in reach, with a switch to put it in the
tray. Changes save as they are made."""

import ctypes
import tkinter as tk
from tkinter import messagebox

from PIL import Image, ImageDraw, ImageTk

import icons
from readers import source_of

BG, CARD, FIELD, LINE = "#1f1f1f", "#2b2b2b", "#383838", "#4a4a4a"
TEXT, MUTED, ACCENT = "#ffffff", "#b8b8b8", "#4cc2ff"
SOURCES = {"ds4": "PS4 controller", "ghub": "Logitech G Hub", "bt": "Bluetooth"}


class SettingsWindow:
    def __init__(self, app):
        self.app, self.root = app, app.root
        self.scale = self.root.winfo_fpixels("1i") / 96
        self.top = None

    def px(self, n):
        return round(n * self.scale)

    # ----- opening and closing -----

    def open(self):
        if self.top:
            self.top.deiconify()
            self.top.lift()
            self.top.focus_force()
            return
        self.top = top = tk.Toplevel(self.root, bg=BG)
        top.withdraw()
        top.title("Battery Tray")
        top.resizable(False, False)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: self.close())
        self.window_icon = ImageTk.PhotoImage(icons.tray_image("other", None))
        top.iconphoto(False, self.window_icon)
        self.switch_images = [self.switch_image(on) for on in (False, True)]
        self.rows, self.expanded, self.order, self.drag = {}, None, None, None
        self.build()
        self.app.window_open = True
        self.refresh()
        top.update_idletasks()
        value = ctypes.c_int(1)  # dark title bar
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.windll.user32.GetParent(top.winfo_id()), 20, ctypes.byref(value), 4)
        x = (top.winfo_screenwidth() - top.winfo_reqwidth()) // 2
        y = max((top.winfo_screenheight() - top.winfo_reqheight()) // 3, 0)
        top.geometry(f"+{x}+{y}")
        top.deiconify()
        top.focus_force()
        self.app.wake.set()

    def close(self):
        self.top.focus_set()  # commits a field still being edited
        self.top.update()
        self.top.destroy()
        self.top = None
        self.app.window_closed()

    # ----- building blocks -----

    def switch_image(self, on):
        w, h, s = self.px(40), self.px(20), 4
        img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([s, s, w * s - s, h * s - s], radius=h * s // 2,
                            fill=ACCENT if on else None,
                            outline=ACCENT if on else MUTED, width=s * 3 // 2)
        r = h * s * 0.3
        x = w * s - h * s / 2 if on else h * s / 2
        d.ellipse([x - r, h * s / 2 - r, x + r, h * s / 2 + r], fill=BG if on else MUTED)
        return ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))

    def label(self, parent, text="", size=10, color=TEXT, **kw):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w",
                        justify="left", font=("Segoe UI", size), **kw)

    def switch(self, parent, on, command):
        var = tk.BooleanVar(self.top, on)
        button = tk.Checkbutton(
            parent, variable=var, command=lambda: command(var.get()), indicatoron=False,
            image=self.switch_images[0], selectimage=self.switch_images[1], bd=0, relief="flat",
            offrelief="flat", bg=parent["bg"], activebackground=parent["bg"],
            selectcolor=parent["bg"], highlightthickness=self.px(2),
            highlightbackground=parent["bg"], highlightcolor=TEXT, cursor="hand2")
        button.var = var
        return button

    def button(self, parent, text, command):
        return tk.Button(
            parent, text=text, command=command, font=("Segoe UI", 10), bg=FIELD, fg=TEXT,
            activebackground=LINE, activeforeground=TEXT, relief="flat", bd=0,
            padx=self.px(14), pady=self.px(4), highlightthickness=self.px(2),
            highlightbackground=parent["bg"], highlightcolor=TEXT, cursor="hand2")

    def build(self):
        pad = self.px(20)
        body = tk.Frame(self.top, bg=BG, padx=pad, pady=pad)
        body.pack()
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x")
        self.label(head, "Devices", 16).pack(side="left")
        self.button(head, "Refresh", self.app.wake.set).pack(side="right")
        self.label(body, "Switch on the ones you want in the taskbar. Drag to reorder: top is leftmost.", color=MUTED).pack(
            fill="x", pady=(self.px(2), self.px(12)))
        self.list = tk.Frame(body, bg=BG, width=self.px(460))
        self.list.pack(fill="x")
        tk.Frame(body, bg=BG, width=self.px(460), height=1).pack()
        self.label(
            body, "New icon hidden? Click ^ next to the clock and drag it onto the taskbar.",
            9, MUTED).pack(fill="x", pady=(self.px(4), self.px(12)))
        foot = tk.Frame(body, bg=BG)
        foot.pack(fill="x")
        self.label(foot, "Start with Windows").pack(side="left")
        self.startup = self.switch(foot, self.app.starts_with_windows(), self.toggle_startup)
        self.startup.pack(side="right", padx=(0, self.px(14)))

    # ----- the device list -----

    def refresh(self):
        """Bring the list up to date without disturbing a field being edited."""
        if not self.top or (self.drag and self.drag["moving"]):
            return
        snapshot = self.app.snapshot()
        order = [row[0] for row in snapshot]
        if order != self.order:
            self.order = order
            for child in self.list.winfo_children():
                child.destroy()
            self.rows = {i: self.build_row(i, d) for i, d, _ in snapshot}
            if not snapshot:
                self.label(self.list, "No devices found. Connect or wake one, then Refresh.",
                           color=MUTED).pack(fill="x", pady=self.px(16))
        for device_id, d, reading in snapshot:
            self.update_row(self.rows[device_id], device_id, d, reading)

    def build_row(self, device_id, d):
        gap = self.px(12)
        card = tk.Frame(self.list, bg=CARD, padx=gap, pady=gap, highlightthickness=self.px(1),
                        highlightbackground=CARD)
        card.pack(fill="x", pady=(0, self.px(8)))
        line = tk.Frame(card, bg=CARD)
        line.pack(fill="x")
        row = {"card": card, "icon": tk.Label(line, bg=CARD)}
        grip = tk.Label(line, text="\uE76F", font=("Segoe Fluent Icons", 11), bg=CARD, fg=MUTED,
                        takefocus=True, highlightthickness=self.px(2),
                        highlightbackground=CARD, highlightcolor=TEXT)
        grip.pack(side="left", padx=(0, self.px(8)))
        grip.bind("<Up>", lambda e: self.nudge(device_id, -1))
        grip.bind("<Down>", lambda e: self.nudge(device_id, 1))
        row["icon"].pack(side="left", padx=(0, gap))
        self.switch(line, d["enabled"],
                    lambda on: self.change(device_id, enabled=on)).pack(side="right")
        row["edit"] = self.button(line, "Edit", lambda: self.toggle_edit(device_id))
        row["edit"].pack(side="right", padx=gap)
        words = tk.Frame(line, bg=CARD)
        words.pack(side="left", fill="x", expand=True)
        row["name"] = self.label(words, size=11)
        row["name"].pack(fill="x")
        row["status"] = self.label(words, size=9, color=MUTED)
        row["status"].pack(fill="x")
        for part in (card, line, grip, words, row["icon"], row["name"], row["status"]):
            part.configure(cursor="fleur")
            part.bind("<ButtonPress-1>", lambda e: self.drag_start(device_id, e))
            part.bind("<B1-Motion>", self.drag_move)
            part.bind("<ButtonRelease-1>", self.drag_end)
        if self.expanded == device_id:
            self.build_editor(row, device_id, d)
        return row

    def update_row(self, row, device_id, d, reading):
        percent = reading.percent if reading else None
        image = icons.tray_image(d["kind"], percent, bool(reading and reading.charging),
                                 d["low"], d["critical"])
        size = self.px(40)
        row["image"] = ImageTk.PhotoImage(image.resize((size, size), Image.LANCZOS))
        row["icon"].configure(image=row["image"])
        name = d["name"]
        row["name"].configure(text=name if len(name) <= 30 else name[:29] + "\u2026")
        source = source_of(device_id)
        if percent is not None:
            status = f"{percent}%" + (", charging" if reading.charging else "")
        elif source == "ghub":
            status = "Not connected, or G Hub isn't running"
        else:
            status = "Not connected"
        row["status"].configure(text=f"{status}  \u00b7  {SOURCES[source]}")

    def change(self, device_id, **settings):
        self.app.change(device_id, **settings)
        self.refresh()

    # ----- reordering -----

    def drag_start(self, device_id, event):
        self.top.focus_set()  # commits a field still being edited
        self.drag = {"id": device_id, "from": event.y_root, "moving": False}

    def drag_move(self, event):
        drag = self.drag
        if not drag:
            return
        if not drag["moving"]:
            if abs(event.y_root - drag["from"]) < self.px(5):
                return  # still just a click
            drag["moving"] = True
            if self.expanded:
                self.toggle_edit(self.expanded)  # rows of one height
                self.top.update_idletasks()
            self.rows[drag["id"]]["card"].configure(highlightbackground=ACCENT)
        first = self.rows[self.order[0]]["card"]
        pitch = first.winfo_height() + self.px(8)
        slot = (event.y_root - self.list.winfo_rooty()) // pitch
        self.place(drag["id"], slot)

    def drag_end(self, _):
        drag, self.drag = self.drag, None
        if drag and drag["moving"]:
            self.rows[drag["id"]]["card"].configure(highlightbackground=CARD)
            self.app.reorder(self.order)
            self.refresh()

    def nudge(self, device_id, step):
        self.place(device_id, self.order.index(device_id) + step)
        self.app.reorder(self.order)

    def place(self, device_id, slot):
        """Move a row within the list on screen."""
        slot = min(max(slot, 0), len(self.order) - 1)
        if self.order.index(device_id) == slot:
            return
        self.order.remove(device_id)
        self.order.insert(slot, device_id)
        card = self.rows[device_id]["card"]
        if slot:
            card.pack_configure(after=self.rows[self.order[slot - 1]]["card"])
        else:
            card.pack_configure(before=self.rows[self.order[1]]["card"])

    # ----- the editor under a device -----

    def toggle_edit(self, device_id):
        self.top.focus_set()
        previous, self.expanded = self.expanded, None
        if previous in self.rows:
            self.rows[previous]["editor"].destroy()
            self.rows[previous]["edit"].configure(text="Edit")
        if previous != device_id:
            self.expanded = device_id
            d = next(d for i, d, _ in self.app.snapshot() if i == device_id)
            self.build_editor(self.rows[device_id], device_id, d)

    def build_editor(self, row, device_id, d):
        row["edit"].configure(text="Done")
        grid = row["editor"] = tk.Frame(row["card"], bg=CARD)
        grid.pack(fill="x", pady=(self.px(12), 0))
        grid.columnconfigure(1, weight=1)
        field = dict(bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat", bd=self.px(4),
                     font=("Segoe UI", 10), highlightthickness=self.px(1),
                     highlightbackground=LINE, highlightcolor=ACCENT)

        def caption(n, text):
            self.label(grid, text, color=MUTED).grid(
                row=n, column=0, sticky="w", padx=(0, self.px(16)), pady=self.px(4))

        caption(0, "Name")
        name = tk.Entry(grid, **field)
        name.insert(0, d["name"])
        name.grid(row=0, column=1, sticky="ew", pady=self.px(4))

        def save_name(_=None):
            text = name.get().strip()[:60]
            if text:
                self.change(device_id, name=text)

        name.bind("<Return>", save_name)
        name.bind("<FocusOut>", save_name)

        caption(1, "Symbol")
        strip = tk.Frame(grid, bg=CARD)
        strip.grid(row=1, column=1, sticky="w", pady=self.px(4))
        kind = tk.StringVar(self.top, d["kind"])
        grid.keep = [kind]
        for key, (_, small, _) in icons.KINDS.items():
            size = tuple(self.px(v * 0.75) for v in small)
            image = ImageTk.PhotoImage(icons.glyph(key, size, icons.WHITE))
            grid.keep.append(image)
            tk.Radiobutton(
                strip, image=image, value=key, variable=kind, indicatoron=False,
                width=self.px(44), height=self.px(30), bd=0, relief="flat", offrelief="flat",
                bg=FIELD, selectcolor="#1b5573", activebackground=LINE,
                highlightthickness=self.px(2), highlightbackground=CARD, highlightcolor=TEXT,
                cursor="hand2", command=lambda: self.change(device_id, kind=kind.get()),
            ).pack(side="left", padx=(0, self.px(4)))

        def level(n, text, key):
            caption(n, text)
            box = tk.Frame(grid, bg=CARD)
            box.grid(row=n, column=1, sticky="w", pady=self.px(4))
            spin = tk.Spinbox(box, from_=0, to=100, increment=5, width=4,
                              buttonbackground=FIELD, **field)
            spin.delete(0, "end")
            spin.insert(0, d[key])
            spin.pack(side="left")
            self.label(box, "% or less", color=MUTED).pack(side="left", padx=self.px(6))
            spin.configure(command=lambda: save_levels())
            spin.bind("<Return>", lambda e: save_levels())
            spin.bind("<FocusOut>", lambda e: save_levels())
            return spin

        low = level(2, "Orange at", "low")
        critical = level(3, "Red at", "critical")

        def save_levels():
            try:
                values = [min(max(int(s.get()), 0), 100) for s in (low, critical)]
            except ValueError:
                return
            self.change(device_id, low=values[0], critical=values[1])

    def toggle_startup(self, on):
        try:
            self.app.set_start_with_windows(on)
        except Exception as error:
            self.startup.var.set(not on)
            messagebox.showerror("Battery Tray", f"Couldn't change startup: {error}",
                                 parent=self.top)
