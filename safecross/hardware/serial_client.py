"""Serial link to the optional ESP32 warning display (FR-13, Section 11).

The hardware is a thin output layer: it only mirrors decisions made here.
Every failure (no pyserial, port missing, cable pulled) is caught; the
dashboard keeps running and reports "hardware disconnected".
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable, List, Optional

from .protocol import build_command, encode

log = logging.getLogger(__name__)

try:  # pyserial is optional
    import serial  # type: ignore
    from serial.tools import list_ports  # type: ignore
except Exception:  # pragma: no cover - environment dependent
    serial = None
    list_ports = None


def available_ports() -> List[str]:
    if list_ports is None:
        return []
    try:
        return [p.device for p in list_ports.comports()]
    except Exception:  # pragma: no cover
        return []


class SerialClient:
    """Sends warning commands when the warning changes, plus a periodic heartbeat."""

    def __init__(self, port: str = "", baudrate: int = 115200, enabled: bool = False, refresh_seconds: float = 2.0,
                 reconnect_seconds: float = 3.0, max_message_chars: int = 48,
                 serial_factory: Optional[Callable] = None):
        self.port = port
        self.baudrate = baudrate
        self.enabled = enabled
        self.refresh_seconds = refresh_seconds
        self.reconnect_seconds = reconnect_seconds
        self.max_chars = max_message_chars
        self._factory = serial_factory or (lambda: serial.Serial(self.port, self.baudrate, timeout=0.1, write_timeout=0.2))
        self._ser = None
        self._last_code: Optional[str] = None
        self._last_message: Optional[str] = None
        self._last_sent = 0.0
        self._last_attempt = -1e9
        self._seq = 0
        self._lock = threading.Lock()
        self.last_error = ""
        self.sent_count = 0

    @classmethod
    def from_config(cls, cfg: dict) -> "SerialClient":
        return cls(port=cfg.get("port", ""), baudrate=int(cfg.get("baudrate", 115200)), enabled=bool(cfg.get("enabled")),
                   refresh_seconds=float(cfg.get("refresh_seconds", 2.0)),
                   reconnect_seconds=float(cfg.get("reconnect_seconds", 3.0)),
                   max_message_chars=int(cfg.get("max_message_chars", 48)))

    @property
    def connected(self) -> bool:
        return self._ser is not None

    @property
    def status(self) -> str:
        if not self.enabled:
            return "disabled"
        return "connected" if self.connected else "hardware disconnected"

    def connect(self) -> bool:
        if not self.enabled:
            return False
        if serial is None and self._factory is None:
            self.last_error = "pyserial not installed"
            return False
        self._last_attempt = time.monotonic()
        try:
            self._ser = self._factory()
            self.last_error = ""
            log.info("Connected to ESP32 on %s", self.port)
            if hasattr(self._ser, "reset_input_buffer"):
                try:
                    self._ser.reset_input_buffer()
                except Exception:
                    pass
            self._last_code = None  # force a resend of the current state
            return True
        except Exception as exc:
            self._ser = None
            self.last_error = f"{type(exc).__name__}: {exc}"
            return False

    def close(self) -> None:
        with self._lock:
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:
                    pass
            self._ser = None

    def send_state(self, code: str, message: Optional[str] = None, force: bool = False) -> bool:
        """Send if the state changed or a heartbeat is due. Never raises."""
        if not self.enabled:
            return False
        now = time.monotonic()
        with self._lock:
            if self._ser is None:
                if now - self._last_attempt < self.reconnect_seconds:
                    return False
                if not self.connect():
                    return False
            due = force or code != self._last_code or message != self._last_message or (
                now - self._last_sent >= self.refresh_seconds)
            if not due:
                return False
            try:
                self._seq += 1
                self._ser.write(encode(build_command(code, message, self._seq, self.max_chars)))
                if hasattr(self._ser, "flush"):
                    self._ser.flush()
                self._last_code, self._last_message, self._last_sent = code, message, now
                self.sent_count += 1
                return True
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                log.warning("Serial write failed (%s); marking hardware disconnected", self.last_error)
                try:
                    self._ser.close()
                except Exception:
                    pass
                self._ser = None
                return False
