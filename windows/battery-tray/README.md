# Battery Tray

One tray icon per wireless device, each showing the device's symbol above its battery percentage,
with a settings window to choose which ones appear. It does the job of
[ps4-controller-battery-tray](../ps4-controller-battery-tray) and
[mouse-battery-tray](../mouse-battery-tray) in one app, and adds Bluetooth devices.

The number is white, turning orange and then red as it runs down. A yellow bolt appears while the
device charges, and a device that isn't connected is a grey symbol on its own.

## What it can read

| Device | Where the level comes from |
| --- | --- |
| PS4 controllers | The pad itself, over HID. Only reads, so it coexists with DS4Windows. |
| Logitech wireless devices | Logitech G Hub's local websocket, so G Hub must be running. |
| Bluetooth devices | The level Windows already keeps, so the device is never contacted. Windows doesn't record whether these are charging. |

A Bluetooth device that doesn't report its battery to Windows won't be listed; AirPods don't.

## Setup

```
pip install -r requirements.txt
```

Then double-click `Battery Tray.vbs`, which needs `pythonw.exe` on your PATH. It opens the
settings window. Running it again, or clicking any of the icons, brings the window back.

- **Switch** a device on to give it an icon.
- **Drag** a device to reorder. The top of the list is leftmost on the taskbar.
- **Edit** sets its name, symbol, and the levels where the number turns orange and red.
- **Start with Windows** adds a shortcut to your Startup folder.

Settings are saved in `battery-tray-config.json` next to the script. It holds your devices' IDs, so
it is gitignored.

## How the ordering works

Windows won't let an app move its tray icons, but it does say where each one is. The app reads
those positions and picks which device each icon shows. Dragging one of these icons past another on
the taskbar is therefore undone within 30 seconds; reorder them in the settings window instead.

## Adding another kind of device

Write a function in `readers.py` that returns a list of `Reading`s, and add it to `READERS`, plus a
label for it in `SOURCES` in `settings_window.py`.

Run the tests with `python -m unittest`.
