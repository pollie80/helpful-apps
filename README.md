# helpful-apps

Small desktop utilities that each fix one specific annoyance. Nothing here needs a server, an
account, or a subscription - they are single files or single projects you run locally.

One folder per platform, one folder per app inside it. Every app has its own README.

## windows

| App | What it is for |
| --- | --- |
| [battery-tray](windows/battery-tray) | Battery levels of your wireless devices in the system tray, one icon each: PS4 controllers, Logitech devices, and Bluetooth devices that report to Windows. A settings window picks, names and orders them. |
| [call-status](windows/call-status) | An always-on-top badge showing whether your mic or camera is live, so people can see when you are in a call. Detects device mute and Discord's in-app mute too. |
| [ps4-controller-battery-tray](windows/ps4-controller-battery-tray) | The DualShock 4's battery percentage in the system tray, which Windows otherwise will not show you. Reads the pad directly over HID. |
| [rgb-colour-once](windows/rgb-colour-once) | Sets all your RGB to one colour at logon through OpenRGB, then exits - a replacement for SignalRGB-style apps that re-send colours all day. |

## apple

| App | What it is for |
| --- | --- |
| [claude-usage-bar](apple/claude-usage-bar) | Your Claude subscription usage in the macOS menu bar as a live percentage. Reads the real numbers from the same endpoint Claude Code's `/usage` panel uses, rather than estimating from local logs, and lets you pick which limit window the number tracks. |

## web

Open these in the browser at <https://pollie80.github.io/helpful-apps/>, or straight from disk.

| App | What it is for |
| --- | --- |
| [frame-timer](web/frame-timer) | Measures the time between two moments in a high-frame-rate video, frame by frame. Trims clips and burns in a stopwatch without dropping frames. Opens straight from disk in Chrome or Edge, and the video never leaves your computer. |

## skills

Procedures rather than programs - see [skills/](skills).

| Skill | What it is for |
| --- | --- |
| [game-network-priority](skills/game-network-priority) | Why a competitive game loses packets while something is downloading, and the fixes that actually work. |
| [windows-game-telemetry](skills/windows-game-telemetry) | How to measure what a Windows game is really doing - frametimes, CPU/GPU attribution, DPC time - from outside the process, and the traps that produce confident wrong answers. |

## Conventions

- Anything holding a credential is gitignored and ships as a `.example` file instead.
- Build output (`bin/`, `obj/`, `__pycache__/`) stays out of the repo.

Licensed under the [MIT License](LICENSE).
