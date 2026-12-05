import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

sys.path.insert(0, str(Path(__file__).parent.parent))
import server  # noqa: E402


@pytest.fixture
def client():
    server.rooms.clear()
    server.logs.clear()
    return TestClient(server.app)


def test_signals_relayed_and_events_logged(client):
    with client.websocket_connect("/ws/r1/operator") as op, client.websocket_connect("/ws/r1/robot") as robot:
        assert op.receive_json() == {"type": "peer_joined", "role": "robot"}
        op.send_json({"type": "offer", "sdp": "x"})
        assert robot.receive_json()["type"] == "offer"
        op.send_json({"type": "bid"})
        assert robot.receive_json()["type"] == "bid"
        robot.send_json({"type": "uptake"})
        assert op.receive_json()["type"] == "uptake"
        op.send_json({"type": "repair_trigger", "kind": "audio"})
        robot.receive_json()
        robot.send_json({"type": "caption", "text": "can you hear me now"})
        assert op.receive_json()["text"] == "can you hear me now"
    rows = client.get("/rooms/r1/log.csv").text.strip().splitlines()
    assert rows[0] == "t,actor,event,detail"
    events = [r.split(",")[1:] for r in rows[1:]]
    assert events == [["operator", "bid", ""], ["robot", "uptake", ""],
                      ["operator", "repair_trigger", "audio"], ["robot", "caption", "5"]]
    assert "hear" not in client.get("/rooms/r1/log.csv").text  # caption text never stored


def test_unknown_and_malformed_messages_dropped(client):
    with client.websocket_connect("/ws/r2/operator") as op, client.websocket_connect("/ws/r2/robot") as robot:
        op.receive_json()
        op.send_text("not json")
        op.send_json({"type": "exec", "cmd": "rm -rf /"})
        op.send_json(["bid"])
        op.send_json({"type": "bid"})
        assert robot.receive_json() == {"type": "bid"}  # first thing through is the valid message


@pytest.mark.parametrize("path", ["/ws/bad%20room/operator", "/ws/r3/admin"])
def test_invalid_room_or_role_rejected(client, path):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(path) as ws:
            ws.receive_json()


def test_duplicate_role_rejected(client):
    with client.websocket_connect("/ws/r4/operator"):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws/r4/operator") as ws:
                ws.receive_json()


def test_cross_origin_rejected(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/r5/operator", headers={"origin": "https://evil.example"}) as ws:
            ws.receive_json()


def test_log_export_404_and_security_headers(client):
    assert client.get("/rooms/nope/log.csv").status_code == 404
    r = client.get("/static/index.html")
    assert r.status_code == 200
    assert "default-src 'self'" in r.headers["content-security-policy"]
