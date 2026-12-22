"""
Serial link to the HC-05, plus a mock mode for testing without the car.

The HC-05 shows up on the laptop as a virtual serial port once it's paired
(macOS: /dev/cu.HC-05..., Windows: COMx). We just write bytes to it.
"""
import glob
import sys
import threading

import serial
import serial.tools.list_ports

import config


def _is_outgoing_bluetooth(hwid):
    """Windows makes two COM ports per HC-05 with the same name. The outgoing one
    (the one we need) has the module's address in its ID, the incoming one has zeros."""
    hwid = (hwid or "").upper()
    if not hwid.startswith("BTHENUM"):
        return False
    address = hwid.rsplit("&", 1)[-1].split("_")[0]
    return len(address) == 12 and address.strip("0") != ""


def list_ports():
    """Return [{"device": ..., "description": ..., "likely_hc05": bool}]."""
    found = {}
    outgoing = set()
    for p in serial.tools.list_ports.comports():
        found[p.device] = p.description or ""
        if _is_outgoing_bluetooth(p.hwid):
            outgoing.add(p.device)
    # macOS: make sure Bluetooth serial ports show up even if comports() misses them.
    # Always use /dev/cu.* on Mac; /dev/tty.* blocks waiting for a carrier signal.
    if sys.platform == "darwin":
        for dev in glob.glob("/dev/cu.*"):
            found.setdefault(dev, "")
    ports = []
    for dev, desc in sorted(found.items()):
        if dev.startswith("/dev/tty.") and sys.platform == "darwin":
            continue
        name = (dev + " " + desc).lower()
        ports.append({
            "device": dev,
            "description": desc,
            "likely_hc05": "hc-05" in name or "hc05" in name or dev in outgoing,
        })
    # Put the likely HC-05 first so it's the default pick
    ports.sort(key=lambda p: not p["likely_hc05"])
    return ports


class BluetoothLink:
    """
    status is one of: "mock", "disconnected", "connecting", "connected", "lost".
    on_lost(message) is called (once) when a real connection dies.
    """

    def __init__(self, on_lost=None):
        self._ser = None
        self._lock = threading.Lock()
        self.on_lost = on_lost
        self.mock = config.START_IN_MOCK
        self.status = "mock" if self.mock else "disconnected"
        self.port = config.DEFAULT_SERIAL_PORT
        self.error = ""
        self.last_tx = ""          # last bytes sent, shown in the UI

    # ------------------------------------------------------------ public API
    @property
    def ready(self):
        return self.status in ("mock", "connected")

    def set_mock(self, enabled):
        if enabled:
            self.disconnect()
            self.mock = True
            self.status = "mock"
        else:
            self.mock = False
            self.status = "disconnected"
        self.error = ""

    def connect(self, port):
        """Open the port. Blocking: the first open on macOS can take a few seconds
        while the Mac sets up the Bluetooth link. Returns (ok, message)."""
        self.disconnect()
        self.mock = False
        self.port = port
        self.status = "connecting"
        self.error = ""
        try:
            ser = serial.Serial(port, config.SERIAL_BAUD, timeout=1,
                                write_timeout=config.SERIAL_WRITE_TIMEOUT)
        except (serial.SerialException, OSError, ValueError) as e:
            self.status = "disconnected"
            self.error = str(e)
            return False, f"Could not open {port}: {e}"
        with self._lock:
            self._ser = ser
        self.status = "connected"
        return True, f"Connected to {port} @ {config.SERIAL_BAUD} baud"

    def disconnect(self):
        with self._lock:
            ser, self._ser = self._ser, None
        if ser:
            try:
                ser.write(b"S")      # best effort stop before closing
                ser.flush()
            except Exception:
                pass
            try:
                ser.close()
            except Exception:
                pass
        if not self.mock:
            self.status = "disconnected"

    def write(self, data: str):
        """Send a command string. Returns True on success. Never raises."""
        if self.mock:
            self.last_tx = data.strip()
            return True
        with self._lock:
            ser = self._ser
            if ser is None:
                return False
            try:
                ser.write(data.encode("ascii"))
                self.last_tx = data.strip()
                return True
            except (serial.SerialException, OSError) as e:
                # Link died: drop the port and report it once
                err = str(e) or type(e).__name__
                self._ser = None
                try:
                    ser.close()
                except Exception:
                    pass
        self.status = "lost"
        self.error = err
        if self.on_lost:
            self.on_lost(f"Bluetooth link lost ({err}). The car's watchdog will stop it.")
        return False
