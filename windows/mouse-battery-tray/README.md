# Mouse Battery Tray

Puts a Logitech mouse's battery percentage in the Windows system tray as a number next to a small
pink-to-cyan mouse. The number is white, turning orange at 30% and red at 15%. With no mouse
connected the icon is a grey mouse on its own, so it is always there. Charging shows in the
tooltip.

## Where the reading comes from

It asks the Logitech G Hub agent, which listens on a local websocket (`ws://127.0.0.1:9010`), for
its device list and the first active mouse's battery state. G Hub has to be running; nothing else
does. The websocket client is a few dozen lines of standard library, so there is no extra
dependency for it.

## Setup

```
pip install -r requirements.txt
```

Run it with `pythonw.exe` rather than `python.exe` so you do not get a console window:

```
pythonw mouse_battery_tray.py
```

To start it with Windows, put a shortcut to that command in `shell:startup`.

## Configuring

- `POLL_SECONDS` (default 30) - how often to re-read the battery.
- `PINK` / `CYAN` - the mouse glyph's top and bottom colours.
