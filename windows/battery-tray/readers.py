"""Where the battery levels come from. Each reader returns the devices it can
see right now; adding support for another kind of device means adding one."""

import base64
import ctypes
import json
import os
import re
import socket
import struct
import uuid
from ctypes import wintypes
from dataclasses import dataclass

import hid


@dataclass
class Reading:
    id: str           # stable across reconnects and restarts
    name: str
    kind: str         # a key of icons.KINDS
    percent: int | None = None    # None: known, but not connected
    charging: bool | None = None  # None: this source can't tell


# ---------- PS4 controllers, straight from the pad over HID ----------

SONY = 0x054C
DS4_PIDS = (0x09CC, 0x05C4, 0x0BA0)  # DS4 v2, DS4 v1, Sony wireless adapter


def parse_ds4(report):
    """(percent, charging) from a DS4 input report, or None if it has none."""
    if len(report) > 32 and report[0] == 0x11:    # Bluetooth, extended
        status = report[32]
    elif len(report) > 33 and report[0] == 0x01:  # USB
        status = report[30]
    else:
        return None
    level, charging = status & 0x0F, bool(status & 0x10)
    return min((level if charging else level + 1) * 10, 100), charging


def read_ds4():
    found = {}
    for info in hid.enumerate(SONY):
        if info["product_id"] not in DS4_PIDS:
            continue
        dev = hid.device()
        try:
            dev.open_path(info["path"])
        except OSError:
            continue
        try:
            serial = (info.get("serial_number") or "").replace(":", "").upper()
            if not serial:  # over USB the MAC is only in this feature report
                pairing = dev.get_feature_report(0x12, 64)
                serial = bytes(reversed(pairing[1:7])).hex().upper()
            try:
                # Asking for this makes a Bluetooth DS4 send the longer
                # reports that carry the battery level.
                dev.get_feature_report(0x05, 41)
            except OSError:
                pass
            status = parse_ds4(dev.read(78, timeout_ms=2000))
            if status and serial:
                found[serial] = Reading(f"ds4:{serial}", "PS4 controller", "controller", *status)
        except OSError:
            continue
        finally:
            dev.close()
    return list(found.values())


# ---------- Logitech devices, from G Hub's local websocket ----------

GHUB_KINDS = {"MOUSE": "mouse", "KEYBOARD": "keyboard", "HEADSET": "headphones"}


class GHub:
    """Just enough of a websocket client to ask the G Hub agent questions."""

    HOST, PORT = "127.0.0.1", 9010

    def __enter__(self):
        self.sock = socket.create_connection((self.HOST, self.PORT), timeout=5)
        self.buf = b""
        try:
            self._handshake()
        except BaseException:
            self.sock.close()
            raise
        return self

    def __exit__(self, *_):
        self.sock.close()

    def _handshake(self):
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(
            (
                f"GET / HTTP/1.1\r\nHost: {self.HOST}:{self.PORT}\r\n"
                "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                "Sec-WebSocket-Protocol: json\r\nOrigin: file://\r\n\r\n"
            ).encode()
        )
        while b"\r\n\r\n" not in self.buf:
            self._recv_more()
        head, self.buf = self.buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise ConnectionError("G Hub refused the websocket")

    def _recv_more(self):
        chunk = self.sock.recv(65536)
        if not chunk:
            raise ConnectionError("G Hub closed the connection")
        self.buf += chunk

    def _take(self, n):
        while len(self.buf) < n:
            self._recv_more()
        data, self.buf = self.buf[:n], self.buf[n:]
        return data

    def _send(self, obj):
        data = json.dumps(obj).encode()
        n = len(data)
        head = bytes([0x81, 0x80 | n]) if n < 126 else b"\x81\xfe" + struct.pack(">H", n)
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _recv(self):
        n = self._take(2)[1] & 0x7F
        if n == 126:
            n = struct.unpack(">H", self._take(2))[0]
        elif n == 127:
            n = struct.unpack(">Q", self._take(8))[0]
        return self._take(n)

    def get(self, path):
        """The reply's payload, skipping the agent's unsolicited messages."""
        self._send({"msgId": "", "verb": "GET", "path": path})
        while True:
            try:
                msg = json.loads(self._recv())
            except ValueError:
                continue
            if msg.get("path") == path and msg.get("verb") == "GET":
                ok = (msg.get("result") or {}).get("code") == "SUCCESS"
                return (msg.get("payload") or {}) if ok else {}


def read_ghub():
    found = []
    try:
        with GHub() as ghub:
            for d in ghub.get("/devices/list").get("deviceInfos", []):
                if d.get("state") != "ACTIVE":
                    continue
                battery = ghub.get(f"/battery/{d['id']}/state")
                if "percentage" not in battery:
                    continue
                found.append(Reading(
                    f"ghub:{d.get('deviceUnitId') or d['id']}",
                    d.get("extendedDisplayName") or d.get("displayName") or "Logitech device",
                    GHUB_KINDS.get(d.get("deviceType"), "other"),
                    round(battery["percentage"]),
                    bool(battery.get("charging")),
                ))
    except OSError:
        pass  # G Hub isn't running
    return found


# ---------- Bluetooth devices, from the level Windows already keeps ----------

cfgmgr = ctypes.WinDLL("cfgmgr32")
FILTER_ENUMERATOR = 1
MAC = re.compile(r"(?:DEV_|&)([0-9A-F]{12})(?:[_\\]|$)", re.I)
KIND_WORDS = (
    ("mouse", r"mouse|trackball"),
    ("keyboard", r"keyboard|keys"),
    ("controller", r"controller|gamepad"),
    ("headphones", r"head(phone|set)|buds|pods|WH-|WF-"),
)


class DevPropKey(ctypes.Structure):
    _fields_ = [("fmtid", ctypes.c_byte * 16), ("pid", wintypes.ULONG)]

    def __init__(self, fmtid, pid):
        super().__init__((ctypes.c_byte * 16)(*uuid.UUID(fmtid).bytes_le), pid)


BATTERY = DevPropKey("104EA319-6EE2-4701-BD47-8DDBF425BBE5", 2)
CONNECTED = DevPropKey("83DA6326-97A6-4088-9453-A1923F573B29", 15)
FRIENDLY_NAME = DevPropKey("A45C254E-DF1C-4EFD-8020-67D146A850E0", 14)


def _bluetooth_nodes():
    for enumerator in ("BTHENUM", "BTHLE"):
        size = wintypes.ULONG()
        if cfgmgr.CM_Get_Device_ID_List_SizeW(
            ctypes.byref(size), enumerator, FILTER_ENUMERATOR
        ):
            continue
        buf = ctypes.create_unicode_buffer(size.value)
        if not cfgmgr.CM_Get_Device_ID_ListW(enumerator, buf, size, FILTER_ENUMERATOR):
            yield from filter(None, buf[:].split("\0"))


def _property(node_id, key):
    """Raw bytes of a device property, or None if the device doesn't have it."""
    node = wintypes.DWORD()
    if cfgmgr.CM_Locate_DevNodeW(ctypes.byref(node), node_id, 0):
        return None
    kind, buf, size = wintypes.ULONG(), ctypes.create_string_buffer(512), wintypes.ULONG(512)
    if cfgmgr.CM_Get_DevNode_PropertyW(
        node, ctypes.byref(key), ctypes.byref(kind), buf, ctypes.byref(size), 0
    ):
        return None
    return buf.raw[:size.value]


def guess_kind(name):
    return next((k for k, words in KIND_WORDS if re.search(words, name, re.I)), None)


def read_bluetooth():
    nodes, levels = {}, {}
    for node_id in _bluetooth_nodes():
        match = MAC.search(node_id)
        if not match:
            continue
        mac = match[1].upper()
        if "\\DEV_" in node_id.upper():
            nodes[mac] = node_id
        level = _property(node_id, BATTERY)
        if level:
            # The hands-free service only exists on headsets.
            levels[mac] = (level[0], "0000111E" in node_id.upper())
    found = []
    for mac, (percent, hands_free) in levels.items():
        node_id = nodes.get(mac)
        if not node_id:
            continue
        name = (_property(node_id, FRIENDLY_NAME) or b"").decode("utf-16-le").rstrip("\0")
        # Windows keeps the last level after a disconnect, so check the link.
        connected = any(_property(node_id, CONNECTED) or b"")
        found.append(Reading(
            f"bt:{mac}", name or "Bluetooth device",
            guess_kind(name) or ("headphones" if hands_free else "other"),
            percent if connected else None,
        ))
    return found


READERS = {"ds4": read_ds4, "ghub": read_ghub, "bt": read_bluetooth}


def source_of(device_id):
    return device_id.split(":", 1)[0]


def scan(sources):
    """{device id: Reading} from the named readers. One failing doesn't stop
    the rest."""
    found = {}
    for source in sources:
        try:
            found.update((r.id, r) for r in READERS[source]())
        except Exception:
            continue
    return found
