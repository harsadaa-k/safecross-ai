"""PC -> ESP32 serial protocol (Section 11.3).

One JSON object per line, newline-terminated, ASCII only::

    {"type":"warning","code":"CROSSING_OCCUPIED","message":"PEDESTRIAN CROSSING","priority":"HIGH","buzzer":1,"seq":7}
    {"type":"status","code":"CLEAR","message":"CROSSING CLEAR","priority":"LOW","buzzer":0,"seq":8}

``type`` is "warning" for active warnings and "status" for IDLE/CLEAR. The
ESP32 validates the fields, ignores unknown codes and shows a neutral
"SYSTEM NOT CONNECTED" state if no line arrives within its timeout, so the
PC re-sends the current state every ``refresh_seconds`` as a heartbeat.
"""
from __future__ import annotations

import json
from typing import Dict

from ..warnings.message_builder import to_ascii
from ..warnings.rules import WARNING_RULES, is_active_warning, rule

KNOWN_CODES = frozenset(WARNING_RULES)
MAX_LINE_BYTES = 200


class ProtocolError(ValueError):
    pass


def build_command(code: str, message: str | None = None, seq: int = 0, max_chars: int = 48) -> Dict:
    if code not in KNOWN_CODES:
        raise ProtocolError(f"Unknown warning code {code!r}")
    r = rule(code)
    text = to_ascii(message if message is not None else r.short_message)[:max_chars]
    return {
        "type": "warning" if is_active_warning(code) else "status",
        "code": code,
        "message": text,
        "priority": r.priority.upper(),
        "buzzer": 1 if r.buzzer else 0,
        "seq": int(seq) % 100000,
    }


def encode(command: Dict) -> bytes:
    validate(command)
    line = json.dumps(command, separators=(",", ":"), ensure_ascii=True) + "\n"
    data = line.encode("ascii")
    if len(data) > MAX_LINE_BYTES:
        raise ProtocolError(f"Encoded command is {len(data)} bytes (> {MAX_LINE_BYTES})")
    return data


def decode(line: bytes | str) -> Dict:
    if isinstance(line, bytes):
        line = line.decode("ascii", errors="strict")
    try:
        cmd = json.loads(line.strip())
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"Invalid JSON: {exc}") from exc
    validate(cmd)
    return cmd


def validate(cmd: Dict) -> Dict:
    if not isinstance(cmd, dict):
        raise ProtocolError("Command must be a JSON object")
    if cmd.get("type") not in ("warning", "status"):
        raise ProtocolError(f"Invalid type {cmd.get('type')!r}")
    if cmd.get("code") not in KNOWN_CODES:
        raise ProtocolError(f"Unknown code {cmd.get('code')!r}")
    msg = cmd.get("message")
    if not isinstance(msg, str) or not msg or "\n" in msg:
        raise ProtocolError("message must be a non-empty single-line string")
    try:
        msg.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ProtocolError("message must be ASCII") from exc
    return cmd
