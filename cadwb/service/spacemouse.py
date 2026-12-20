"""A-23: 3D-Maus (3Dconnexion SpaceMouse) lokal über die Windows-HID-Schnittstelle lesen.

Kein Treiber-SDK, keine zusätzliche Bibliothek: SetupAPI/HID über ctypes, nur lesend (GENERIC_READ, geteilter Zugriff,
der 3DxWare-Treiber bleibt unberührt). Ein Hintergrundfaden liest Berichte, erkennt Trennen und verbindet neu.
Die Oberfläche holt den Zustand (6 Achsen, Tasten) und wendet Empfindlichkeit, Invertierung und Totzone an –
nur solange ihr Fenster den Fokus hat.

Berichtsformat 3Dconnexion: ID 1 = Verschiebung x,y,z (int16 LE) – bei neueren Geräten mit Drehung im selben Bericht
(12 Byte); ID 2 = Drehung rx,ry,rz; ID 3 = Tasten (Bitmaske); ID 23 (0x17) = Akkustand 0–100 % (Usage Page 6).
Logischer Bereich laut HID-Deskriptor ±350. Gemessen am echten SpaceMouse Wireless Receiver (PID C62F) bei 1 % Akku:
Werte bis ±20 000 – deshalb werden die Achsen auf den Deskriptorbereich begrenzt und gezählt, damit ein Ausreißer
die Ansicht nicht wegschleudert.
"""
from __future__ import annotations

import os
import struct
import threading
import time
from typing import Any

VENDORS = {0x256F: "3Dconnexion", 0x046D: "3Dconnexion (Logitech-ID)"}
SPACEMOUSE_PIDS_046D = {0xC603, 0xC605, 0xC606, 0xC621, 0xC623, 0xC625, 0xC626, 0xC627, 0xC628, 0xC629, 0xC62B}
AXIS_MAX = 350.0


def parse_report(data: bytes, state: dict[str, Any]) -> bool:
    """Bericht in den Zustand übernehmen. True, wenn er zur 3D-Maus gehört."""
    if not data:
        return False
    rid = data[0]
    lim = int(AXIS_MAX)

    def clamp(vals: tuple[int, ...]) -> list[int]:
        return [max(-lim, min(lim, v)) for v in vals]
    if rid in (1, 2) and len(data) >= 7:                # je Bericht höchstens einmal als Ausreißer zählen
        n = 6 if rid == 1 and len(data) >= 13 else 3
        vals = struct.unpack_from("<" + "h" * n, data, 1)
        if any(abs(v) > lim for v in vals):
            state["clipped"] = state.get("clipped", 0) + 1
    if rid == 1 and len(data) >= 7:
        state["axes"][0:3] = clamp(struct.unpack_from("<hhh", data, 1))
        if len(data) >= 13:
            state["axes"][3:6] = clamp(struct.unpack_from("<hhh", data, 7))
        return True
    if rid == 2 and len(data) >= 7:
        state["axes"][3:6] = clamp(struct.unpack_from("<hhh", data, 1))
        return True
    if rid == 0x17 and len(data) >= 2:                  # Akkustand (Battery Strength, 0–100)
        state["battery"] = min(int(data[1]), 100)
        return False                                    # keine Bewegung: Folgezähler bleibt
    if rid == 3 and len(data) >= 2:
        mask = int.from_bytes(data[1:min(len(data), 5)], "little")
        state["buttons"] = [i for i in range(32) if mask >> i & 1]
        return True
    return False


class SpaceMouse:
    """Lesefaden mit Wiederverbinden. Ohne Windows oder ohne Gerät: connected = False, keine Fehler."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.state: dict[str, Any] = {"connected": False, "device": None, "axes": [0] * 6, "buttons": [], "seq": 0,
                                      "reports": 0, "last_report": None, "reconnects": 0, "error": None, "battery": None, "clipped": 0}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.enabled = os.name == "nt" and os.environ.get("CADWB_NO_SPACEMOUSE") != "1"

    def start(self) -> None:
        if self.enabled and self._thread is None:
            self._thread = threading.Thread(target=self._run, name="spacemouse", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def view(self) -> dict[str, Any]:
        with self._lock:
            return {**self.state, "axes": list(self.state["axes"]), "buttons": list(self.state["buttons"]),
                    "supported": self.enabled, "axis_max": AXIS_MAX}

    def feed(self, data: bytes) -> None:
        with self._lock:
            if parse_report(data, self.state):
                self.state["seq"] += 1
                self.state["reports"] += 1
                self.state["last_report"] = time.time()

    def _set(self, **kw: Any) -> None:
        with self._lock:
            self.state.update(kw)

    def _run(self) -> None:
        was = False
        while not self._stop.is_set():
            try:
                dev = _find_device()
            except Exception as e:  # noqa: BLE001
                self._set(error=f"Geräteliste: {type(e).__name__}")
                dev = None
            if dev is None:
                self._set(connected=False, device=None, axes=[0] * 6, buttons=[])
                self._stop.wait(2.0)
                continue
            if was:
                with self._lock:
                    self.state["reconnects"] += 1
            self._set(connected=True, device={k: dev[k] for k in ("name", "vid", "pid", "usage")}, error=None)
            was = True
            try:
                _read_loop(dev["path"], dev["report_len"], self.feed, self._stop)
            except OSError as e:
                self._set(error=f"Gerät getrennt ({e.__class__.__name__})")
            self._set(connected=False, axes=[0] * 6, buttons=[])
            self._stop.wait(0.5)


# ---------------------------------------------------------------- Windows-HID über ctypes
def _find_device() -> dict[str, Any] | None:
    import ctypes
    from ctypes import wintypes as W
    setupapi, hid, k32 = ctypes.windll.setupapi, ctypes.windll.hid, ctypes.windll.kernel32

    class GUID(ctypes.Structure):
        _fields_ = [("d1", W.DWORD), ("d2", W.WORD), ("d3", W.WORD), ("d4", ctypes.c_ubyte * 8)]

    class IFDATA(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("guid", GUID), ("flags", W.DWORD), ("res", ctypes.c_void_p)]

    class ATTR(ctypes.Structure):
        _fields_ = [("Size", W.ULONG), ("VendorID", W.USHORT), ("ProductID", W.USHORT), ("Version", W.USHORT)]

    class CAPS(ctypes.Structure):
        _fields_ = [("Usage", W.USHORT), ("UsagePage", W.USHORT), ("InLen", W.USHORT), ("OutLen", W.USHORT),
                    ("FeatLen", W.USHORT), ("Reserved", W.USHORT * 17), ("rest", W.USHORT * 10)]

    g = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(g))
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    hs = setupapi.SetupDiGetClassDevsW(ctypes.byref(g), None, None, 0x12)  # PRESENT | DEVICEINTERFACE
    k32.CreateFileW.restype = ctypes.c_void_p
    try:
        i = 0
        while True:
            ifd = IFDATA()
            ifd.cbSize = ctypes.sizeof(IFDATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(ctypes.c_void_p(hs), None, ctypes.byref(g), i, ctypes.byref(ifd)):
                return None
            i += 1
            need = W.DWORD()
            setupapi.SetupDiGetDeviceInterfaceDetailW(ctypes.c_void_p(hs), ctypes.byref(ifd), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            ctypes.cast(buf, ctypes.POINTER(W.DWORD))[0] = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(ctypes.c_void_p(hs), ctypes.byref(ifd), buf, need, None, None):
                continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            low = path.lower()
            if "vid_256f" not in low and "vid_046d" not in low:
                continue
            h = k32.CreateFileW(path, 0, 3, None, 3, 0, None)  # nur Attribute (kein Lesezugriff nötig)
            if h in (None, ctypes.c_void_p(-1).value):
                continue
            try:
                at = ATTR()
                at.Size = ctypes.sizeof(ATTR)
                hid.HidD_GetAttributes(ctypes.c_void_p(h), ctypes.byref(at))
                pre = ctypes.c_void_p()
                caps = CAPS()
                if not hid.HidD_GetPreparsedData(ctypes.c_void_p(h), ctypes.byref(pre)):
                    continue
                hid.HidP_GetCaps(pre, ctypes.byref(caps))
                hid.HidD_FreePreparsedData(pre)
                name_buf = ctypes.create_unicode_buffer(128)
                hid.HidD_GetProductString(ctypes.c_void_p(h), name_buf, ctypes.sizeof(name_buf))
            finally:
                k32.CloseHandle(ctypes.c_void_p(h))
            if at.VendorID == 0x046D and at.ProductID not in SPACEMOUSE_PIDS_046D:
                continue
            if caps.UsagePage == 1 and caps.Usage == 8:  # Generic Desktop / Multi-axis Controller
                return {"path": path, "vid": f"{at.VendorID:04x}", "pid": f"{at.ProductID:04x}", "usage": "multi-axis",
                        "report_len": int(caps.InLen), "name": name_buf.value or "3D-Maus"}
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(ctypes.c_void_p(hs))


def _read_loop(path: str, report_len: int, feed: Any, stop: threading.Event) -> None:
    import ctypes
    from ctypes import wintypes as W
    k32 = ctypes.windll.kernel32
    k32.CreateFileW.restype = ctypes.c_void_p
    k32.CreateEventW.restype = ctypes.c_void_p
    h = k32.CreateFileW(path, 0x80000000, 3, None, 3, 0x40000000, None)  # GENERIC_READ, geteilt, OVERLAPPED
    if h in (None, ctypes.c_void_p(-1).value):
        raise OSError("öffnen fehlgeschlagen")

    class OV(ctypes.Structure):
        _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p), ("Offset", W.DWORD),
                    ("OffsetHigh", W.DWORD), ("hEvent", ctypes.c_void_p)]
    ev = k32.CreateEventW(None, True, False, None)
    buf = ctypes.create_string_buffer(max(report_len, 13))
    try:
        while not stop.is_set():
            ov = OV()
            ov.hEvent = ev
            k32.ResetEvent(ctypes.c_void_p(ev))
            got = W.DWORD()
            ok = k32.ReadFile(ctypes.c_void_p(h), buf, len(buf), ctypes.byref(got), ctypes.byref(ov))
            if not ok:
                err = k32.GetLastError()
                if err != 997:  # ERROR_IO_PENDING
                    raise OSError(f"ReadFile {err}")
                while True:
                    r = k32.WaitForSingleObject(ctypes.c_void_p(ev), 200)
                    if r == 0:
                        break
                    if stop.is_set():
                        k32.CancelIo(ctypes.c_void_p(h))
                        return
                if not k32.GetOverlappedResult(ctypes.c_void_p(h), ctypes.byref(ov), ctypes.byref(got), False):
                    raise OSError(f"GetOverlappedResult {k32.GetLastError()}")
            feed(buf.raw[:got.value])
    finally:
        k32.CloseHandle(ctypes.c_void_p(ev))
        k32.CloseHandle(ctypes.c_void_p(h))
