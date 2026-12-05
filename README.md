<div align="center">

# 🖥️🙋 Telepresence Floor Entry

**A browser telepresence prototype that helps the remote participant get heard in group talk. It has floor bids, repair requests, live captions and mic feedback, and it logs every interaction in a bid / uptake / repair coding scheme.**

[![CI](https://github.com/Ahmed8881/telepresence-floor-entry/actions/workflows/ci.yml/badge.svg)](https://github.com/Ahmed8881/telepresence-floor-entry/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-WebSocket-009688)
![WebRTC](https://img.shields.io/badge/WebRTC-peer--to--peer-orange)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

---

## The problem

Telepresence robots give remote students and colleagues a body in the room. But **being there is not enough**: presence does not guarantee participation.

- Small breakdowns, such as a misheard word, an object outside the camera's view or an unclear "this one", **cascade into the operator being ignored**. This is especially true when they are outnumbered (1 remote vs. 3 local) and when the task can be finished without them. Repairs in larger groups reach closure less often. The authors call for designs that *lower audio and visual grounding costs* and *help the operator enter multi-party talk* ([Nashit et al., CHI EA '26](https://doi.org/10.1145/3772363.3799382)).
- Remote students feel present but not fully included. Technical limits and classroom norms get in the way ([Elmimouni & Šabanović, CHI EA '25](https://doi.org/10.1145/3706599.3720031)).
- Recommended features include **captioning** ([Navigating the Cyborg Classroom, TACCESS '24](https://doi.org/10.1145/3672569)) and **on-screen mic level gauges** ([Elmimouni et al., IJHCS '24](https://doi.org/10.1016/j.ijhcs.2024.103318)).

## What this prototype does

| Feature | Side | Design implication it puts into practice |
|---|---|---|
| ✋ **Floor bid** (button or <kbd>B</kbd>) → pulsing banner and chime in the room | Operator → room | Help the operator enter multi-party talk without having to shout over the room |
| **"Go ahead" acknowledgement** | Room → operator | Makes uptake explicit, so a bid can't be silently ignored |
| 🔊👁❓ **Typed repair requests**: didn't hear / can't see / which one? (<kbd>H</kbd> <kbd>V</kbd> <kbd>R</kbd>) | Operator → room | Lower the cost of starting a repair. The three types mirror the audio, visibility and reference repair triggers in the CHI EA '26 coding |
| **"Done" on repair** | Room → operator | Records repair closure, which tends to fail in larger groups |
| 💬 **Live captions** of room speech (Web Speech API) | Room → operator | Lower audio grounding costs, and add accessibility for d/Deaf and hard-of-hearing operators |
| 🎚️ **Mic level gauge** with a sustained-silence hint | Operator | Operators often can't tell how loud they sound in the room |
| 📊 **Session log export** (`t, actor, event, detail`) | Researcher | Ready for analysis with the bid / uptake / repair scheme |

```mermaid
sequenceDiagram
  participant O as Remote operator (browser)
  participant S as FastAPI relay + logger
  participant R as Robot screen (in the room)
  O->>S: offer / answer / ice (relayed, not logged)
  S->>R: WebRTC signalling
  O-->>R: peer-to-peer audio + video
  O->>S: bid
  S->>R: bid → banner + chime
  R->>S: uptake ("Go ahead")
  S->>O: uptake
  O->>S: repair_trigger(kind=audio)
  S->>R: "Please repeat"
  R->>S: repair_closed
  Note over S: each event is timestamped in the session log.<br/>Caption text is relayed, never stored.
```

## Quick start

```bash
git clone https://github.com/Ahmed8881/telepresence-floor-entry && cd telepresence-floor-entry
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn server:app --port 8000
```

Open <http://localhost:8000> in two browser windows (Chrome or Edge for captions). Join the same room, one window as **Remote operator** and the other as **Robot**. Camera and mic work on `localhost`. For two machines, serve over HTTPS (e.g. behind a reverse proxy).

```bash
python -m pytest -q                                 # server tests
curl localhost:8000/rooms/demo/log.csv              # export a session log
```

## Proposed study (protocol, not yet conducted)

This replicates and extends the CHI EA '26 setup.

**RQ:** Do explicit floor bids and typed repair requests increase uptake of the operator's contributions and repair closure, especially in 1-to-3 groups?

- **Design:** 2 × 2 mixed design. Group size (1:1 vs. 1:3) between subjects; *baseline video* vs. *floor-entry features* within subjects. Collaborative task: a mock-gallery treasure hunt that needs information only the operator has, so the operator can't be skipped.
- **Measures:**
  - Behavioural: from the exported log plus video coding, measure bid uptake rate, time to uptake, repair closure rate, and ignored bids.
  - Self-report: social presence and perceived inclusion.
  - Interviews with operators and local participants.
- **Participants:** about 32 groups. The robot side can run on a tablet mounted on a telepresence robot.
- **Ethics:** informed consent from everyone in the room, captions never stored, logs keep events only, and REB approval before running.

## Security and privacy

- **Data minimisation:** the server stores events only. Caption *text* is relayed peer to peer and never logged; only its word count is kept. Media flows peer to peer over WebRTC (DTLS-SRTP) and never touches the server.
- **Input validation:** room names are allow-listed (`[A-Za-z0-9_-]{1,32}`), with two fixed roles per room and no duplicates. Message types are allow-listed, messages are capped at 64 KB, and malformed JSON is dropped.
- **Abuse limits:** concurrent rooms and per-room log size are capped. Cross-origin WebSocket connections are rejected.
- **Browser hardening:** strict Content-Security-Policy (no inline script), `nosniff`, `no-referrer` and a `Permissions-Policy`. All remote text is rendered with `textContent`, never `innerHTML`.
- **Supply chain:** pinned dependencies, Dependabot, and CI with a read-only token. See [SECURITY.md](SECURITY.md).

## Limitations

- **No authentication.** Anyone who knows a room name can join an empty role or download its log. Use unguessable room names, and add auth before any real deployment.
- Logs are kept **in memory** and lost on restart. Export after each session.
- Only two parties: one operator and one robot screen. Multi-robot meetings would need an SFU.
- Captions depend on the browser's speech service, which in Chrome sends audio to Google. **Disclose this to participants.**
- It doesn't drive a physical robot yet. The "robot" is a browser on the robot's screen; motion control would be a separate ROS bridge.

## Author

**Muhammad Ahmed Butt**: [GitHub](https://github.com/Ahmed8881) · [Portfolio](https://ahmed-butt.vercel.app/)
MIT licensed.
