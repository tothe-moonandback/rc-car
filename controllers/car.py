"""
The car's brain on the laptop side: one place that decides what gets sent.

Rules enforced here:
  * Only the active mode (camera / voice / remote) can drive.
  * Emergency stop latches: nothing moves again until you press Resume.
  * Switching modes, losing the link, or a silent source sends Stop.
  * A heartbeat re-sends the current command so the Arduino's watchdog
    knows the laptop is still alive.
"""
import threading
import time
from collections import deque

import config

MOTION = {"F": "Forward", "B": "Backward", "L": "Left", "R": "Right", "S": "Stop"}
MODES = ("remote", "camera", "voice")
NEEDS_REFRESH = ("remote", "camera")   # sources that must keep sending (see SOURCE_TIMEOUT)


class Car:
    def __init__(self, link):
        self.link = link
        self.link.on_lost = self._on_link_lost
        self._lock = threading.RLock()      # RLock: link.write may call back into us
        self.mode = "remote"
        self.command = "S"
        self.speed = config.DEFAULT_SPEED
        self.estopped = False
        self._last_source_time = 0.0
        self._log = deque(maxlen=config.LOG_SIZE)
        self._log_id = 0
        self._running = True
        self._hb = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self._hb.start()
        self.log("system", f"Started in {'Simulation' if link.mock else 'Bluetooth'} mode")

    # ------------------------------------------------------------ logging
    def log(self, source, text):
        with self._lock:
            self._log_id += 1
            self._log.append({"id": self._log_id, "t": time.strftime("%H:%M:%S"),
                              "source": source, "text": text})

    # ------------------------------------------------------------ driving
    def drive(self, cmd, source):
        """Request a motion command (F/B/L/R/S) or a speed nudge (+/-).
        Returns True if it was accepted."""
        with self._lock:
            if source != self.mode:
                return False                 # not the active mode: ignore
            if cmd in ("+", "-"):
                step = config.SPEED_STEP if cmd == "+" else -config.SPEED_STEP
                self.set_speed(self.speed + step, source)
                return True
            if cmd not in MOTION:
                return False
            if self.estopped and cmd != "S":
                return False                 # latched: only Stop gets through
            self._last_source_time = time.monotonic()
            if cmd != self.command:
                self.command = cmd
                self.log(source, f"{MOTION[cmd]} ({cmd})")
                self.link.write(cmd)
            return True

    def set_speed(self, value, source="remote"):
        value = max(config.MIN_SPEED, min(config.MAX_SPEED, int(value)))
        with self._lock:
            if value == self.speed:
                return
            self.speed = value
            self.log(source, f"Speed {value}")
            self.link.write(f"V{value}\n")

    def stop(self, reason, source="system"):
        """Unconditional stop, from any source."""
        with self._lock:
            changed = self.command != "S"
            self.command = "S"
            self.link.write("S")
            if changed or source == "estop":   # don't spam the log when already stopped
                self.log(source, f"Stop: {reason}" if reason else "Stop")

    def emergency_stop(self):
        with self._lock:
            self.estopped = True
            self.stop("EMERGENCY STOP", source="estop")

    def resume(self):
        with self._lock:
            self.estopped = False
            self.log("system", "Emergency stop released")

    def set_mode(self, mode):
        if mode not in MODES:
            return False
        with self._lock:
            if mode == self.mode:
                return True
            self.stop(f"switching to {mode} mode")
            self.mode = mode
            self.log("system", f"Mode: {mode}")
        return True

    def on_connected(self):
        """Sync the Arduino with our state right after (re)connecting."""
        with self._lock:
            self.command = "S"
            self.link.write(f"V{self.speed}\n")
            self.link.write("S")

    # ------------------------------------------------------------ safety
    def _on_link_lost(self, message):
        with self._lock:
            self.command = "S"
            self.log("bluetooth", message)

    def _heartbeat_loop(self):
        while self._running:
            time.sleep(config.HEARTBEAT_INTERVAL)
            with self._lock:
                # Active source went quiet while moving? Stop.
                if (self.command != "S" and self.mode in NEEDS_REFRESH and
                        time.monotonic() - self._last_source_time > config.SOURCE_TIMEOUT):
                    self.stop(f"no input from {self.mode}")
                    continue
                if self.link.ready:
                    self.link.write(self.command)

    def shutdown(self):
        self._running = False
        with self._lock:
            self.stop("app closing")
        self.link.disconnect()

    # ------------------------------------------------------------ UI state
    def snapshot(self):
        with self._lock:
            return {
                "mode": self.mode,
                "command": self.command,
                "command_name": MOTION.get(self.command, self.command),
                "speed": self.speed,
                "estopped": self.estopped,
                "bt_status": self.link.status,
                "bt_port": self.link.port,
                "bt_error": self.link.error,
                "mock": self.link.mock,
                "last_tx": self.link.last_tx,
                "log": list(self._log),
            }
