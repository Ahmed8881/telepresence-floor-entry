"""Signalling + interaction-event relay for a two-party telepresence session.

One "operator" (the remote person driving the robot) and one "robot" endpoint
(the screen in the room) join a room. The server relays WebRTC signalling and
floor-entry events, and timestamps the events in a session log that can be
exported in a bid / uptake / repair coding scheme for later analysis.
"""
import csv
import io
import json
import re
import time
from collections import defaultdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

ROLES = {"operator", "robot"}
SIGNALS = {"offer", "answer", "ice"}  # relayed, never logged
# relayed and logged; caption *text* is deliberately never stored
EVENTS = {"bid", "uptake", "repair_trigger", "repair_closed", "caption"}
ROOM_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
MAX_MSG = 64 * 1024
MAX_ROOMS = 100
MAX_EVENTS = 10_000  # per room; shortcut: in-memory log, move to SQLite for multi-day studies

app = FastAPI(title="Telepresence Floor Entry", docs_url=None, redoc_url=None)
rooms: dict[str, dict[str, WebSocket]] = defaultdict(dict)
logs: dict[str, list[tuple]] = defaultdict(list)


@app.middleware("http")
async def security_headers(request, call_next):
    resp = await call_next(request)
    resp.headers.update({
        "Content-Security-Policy": "default-src 'self'; connect-src 'self' ws: wss:; media-src 'self' blob:",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "camera=(self), microphone=(self)",
    })
    return resp


def log_event(room, actor, msg):
    if (room not in logs and len(logs) >= MAX_ROOMS * 10) or len(logs[room]) >= MAX_EVENTS:
        return
    detail = msg.get("kind", "") if msg["type"] == "repair_trigger" else ""
    if msg["type"] == "caption":
        detail = str(len(str(msg.get("text", "")).split()))  # word count only
    logs[room].append((round(time.time(), 3), actor, msg["type"], str(detail)[:32]))


@app.websocket("/ws/{room}/{role}")
async def ws(websocket: WebSocket, room: str, role: str):
    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    if (not ROOM_RE.match(room) or role not in ROLES or role in rooms.get(room, {})
            or (room not in rooms and len(rooms) >= MAX_ROOMS)
            or (origin and origin.split("://", 1)[-1] != host)):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    rooms[room][role] = websocket
    peer_role = "robot" if role == "operator" else "operator"
    if peer := rooms[room].get(peer_role):
        await peer.send_json({"type": "peer_joined", "role": role})
    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw) > MAX_MSG:
                continue
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(msg, dict) or msg.get("type") not in SIGNALS | EVENTS:
                continue
            if msg["type"] in EVENTS:
                log_event(room, role, msg)
            if peer := rooms[room].get(peer_role):
                await peer.send_text(raw)
    except WebSocketDisconnect:
        pass
    finally:
        rooms[room].pop(role, None)
        if not rooms[room]:
            del rooms[room]
        elif peer := rooms[room].get(peer_role):
            await peer.send_json({"type": "peer_left", "role": role})


@app.get("/rooms/{room}/log.csv", response_class=PlainTextResponse)
def export_log(room: str):
    if not ROOM_RE.match(room) or room not in logs:
        raise HTTPException(404, "no log for this room")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["t", "actor", "event", "detail"])
    w.writerows(logs[room])
    return PlainTextResponse(buf.getvalue(), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{room}.csv"'})


@app.get("/")
def index():
    return RedirectResponse("/static/index.html")


app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
