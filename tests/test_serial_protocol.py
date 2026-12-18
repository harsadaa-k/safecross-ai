"""FR-13 / T-11: serial protocol validation and disconnect handling (no hardware needed)."""
import json

import pytest

from safecross.hardware.protocol import ProtocolError, build_command, decode, encode
from safecross.hardware.serial_client import SerialClient


def test_encode_is_single_ascii_json_line():
    data = encode(build_command("CROSSING_OCCUPIED", seq=3))
    assert data.endswith(b"\n") and data.count(b"\n") == 1
    cmd = json.loads(data)
    assert cmd == {"type": "warning", "code": "CROSSING_OCCUPIED", "message": "PEDESTRIAN CROSSING SLOW/STOP",
                   "priority": "HIGH", "buzzer": 1, "seq": 3}


def test_status_type_for_clear_and_idle():
    assert build_command("CLEAR")["type"] == "status"
    assert build_command("IDLE")["type"] == "status"
    assert build_command("CLEAR")["buzzer"] == 0


def test_unknown_code_rejected():
    with pytest.raises(ProtocolError):
        build_command("SAFE_TO_CROSS")
    with pytest.raises(ProtocolError):
        decode('{"type":"warning","code":"BOGUS","message":"X"}')


def test_message_truncated_and_ascii():
    cmd = build_command("SPEED_CAUTION", "REDUCE SPEED – CROSSING AHEAD AND SOME VERY LONG EXTRA TEXT", max_chars=20)
    assert len(cmd["message"]) <= 20
    cmd["message"].encode("ascii")


def test_roundtrip():
    line = encode(build_command("SPEED_CAUTION", seq=9))
    assert decode(line)["code"] == "SPEED_CAUTION"


def test_malformed_lines_rejected():
    for bad in ["not json", '{"type":"warning"}', '{"type":"x","code":"CLEAR","message":"A"}',
                '{"type":"status","code":"CLEAR","message":""}']:
        with pytest.raises(ProtocolError):
            decode(bad)


class FakeSerial:
    def __init__(self, fail_after=None):
        self.lines = []
        self.fail_after = fail_after
        self.closed = False

    def write(self, data):
        if self.fail_after is not None and len(self.lines) >= self.fail_after:
            raise OSError("device unplugged")
        self.lines.append(data)

    def flush(self):
        pass

    def close(self):
        self.closed = True


def test_sends_only_on_change_or_heartbeat(monkeypatch):
    fake = FakeSerial()
    c = SerialClient(enabled=True, refresh_seconds=100.0, serial_factory=lambda: fake)
    assert c.send_state("IDLE")
    assert not c.send_state("IDLE")  # no flooding every frame
    assert c.send_state("SPEED_CAUTION")
    assert len(fake.lines) == 2


def test_heartbeat_resend(monkeypatch):
    import safecross.hardware.serial_client as sc

    now = [1000.0]
    monkeypatch.setattr(sc.time, "monotonic", lambda: now[0])
    fake = FakeSerial()
    c = SerialClient(enabled=True, refresh_seconds=2.0, serial_factory=lambda: fake)
    c.send_state("IDLE")
    now[0] += 2.5
    assert c.send_state("IDLE")
    assert len(fake.lines) == 2


def test_disconnect_is_handled_without_exception():
    fake = FakeSerial(fail_after=1)
    c = SerialClient(enabled=True, reconnect_seconds=999, serial_factory=lambda: fake)
    assert c.send_state("IDLE")
    assert not c.send_state("CROSSING_OCCUPIED")   # write fails -> no exception
    assert c.status == "hardware disconnected"
    assert "unplugged" in c.last_error


def test_missing_port_is_handled():
    def boom():
        raise OSError("could not open port COM99")

    c = SerialClient(enabled=True, serial_factory=boom)
    assert not c.send_state("IDLE")
    assert c.status == "hardware disconnected"


def test_disabled_client_never_sends():
    c = SerialClient(enabled=False, serial_factory=lambda: FakeSerial())
    assert not c.send_state("IDLE")
    assert c.status == "disabled"
