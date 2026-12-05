"use strict";
const $ = (id) => document.getElementById(id);
const REPAIR_TEXT = {
  audio: "The remote participant didn't hear that. Please repeat.",
  visibility: "The remote participant can't see. Please show it to the camera.",
  reference: "The remote participant isn't sure what you're referring to.",
};
let ws, pc, localStream, role;

$("join").addEventListener("submit", async (e) => {
  e.preventDefault();
  const room = $("room").value.trim();
  role = document.querySelector("input[name=role]:checked").value;
  try {
    localStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
  } catch (err) {
    alert("Camera/microphone access is needed: " + err.message);
    return;
  }
  $("self").srcObject = localStream;
  $("join").hidden = true;
  $("session").hidden = false;
  $(role + "-panel").hidden = false;
  $("log-link").href = `/rooms/${encodeURIComponent(room)}/log.csv`;
  if (role === "operator") startMicMeter(localStream);
  connect(room);
});

function send(msg) { if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg)); }
function status(text) { $("status").textContent = text; }

function newPeerConnection() {
  if (pc) pc.close();
  pc = new RTCPeerConnection({ iceServers: [{ urls: "stun:stun.l.google.com:19302" }] });
  localStream.getTracks().forEach((t) => pc.addTrack(t, localStream));
  pc.onicecandidate = (e) => e.candidate && send({ type: "ice", candidate: e.candidate });
  pc.ontrack = (e) => { $("remote").srcObject = e.streams[0]; status("Connected."); };
}

function connect(room) {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/${encodeURIComponent(room)}/${role}`);
  ws.onclose = (e) => status(e.code === 1008 ? "Could not join: room name invalid or that role is taken." : "Disconnected.");
  newPeerConnection();
  ws.onmessage = async ({ data }) => {
    const msg = JSON.parse(data);
    switch (msg.type) {
      case "peer_joined":  // whoever was waiting makes the offer
        newPeerConnection();
        await pc.setLocalDescription(await pc.createOffer());
        send({ type: "offer", sdp: pc.localDescription });
        break;
      case "offer":
        await pc.setRemoteDescription(msg.sdp);
        await pc.setLocalDescription(await pc.createAnswer());
        send({ type: "answer", sdp: pc.localDescription });
        break;
      case "answer": await pc.setRemoteDescription(msg.sdp); break;
      case "ice": await pc.addIceCandidate(msg.candidate).catch(() => {}); break;
      case "peer_left": $("remote").srcObject = null; newPeerConnection(); status("The other side left."); break;
      case "bid": showBanner("bid-banner"); chime(); break;
      case "repair_trigger":
        $("repair-text").textContent = REPAIR_TEXT[msg.kind] || REPAIR_TEXT.audio;
        showBanner("repair-banner"); chime(); break;
      case "uptake": status("The room acknowledged you. Go ahead."); break;
      case "repair_closed": status("The room has responded to your repair request."); break;
      case "caption": addCaption(msg.text); break;
    }
  };
}

// ---- operator side: entering talk, repairs, mic feedback ----
$("bid").addEventListener("click", () => { send({ type: "bid" }); status("Your request to speak was sent."); });
document.querySelectorAll("[data-repair]").forEach((b) =>
  b.addEventListener("click", () => { send({ type: "repair_trigger", kind: b.dataset.repair }); status("Repair request sent."); }));
document.addEventListener("keydown", (e) => {
  if (role !== "operator" || e.target.tagName === "INPUT" || e.ctrlKey || e.metaKey || e.altKey) return;
  const key = e.key.toLowerCase();
  if (key === "b") $("bid").click();
  const repair = { h: "audio", v: "visibility", r: "reference" }[key];
  if (repair) document.querySelector(`[data-repair=${repair}]`).click();
});

function startMicMeter(stream) {
  const ctx = new AudioContext();
  const analyser = ctx.createAnalyser();
  ctx.createMediaStreamSource(stream).connect(analyser);
  const buf = new Float32Array(analyser.fftSize);
  let quietSince = null;
  setInterval(() => {
    analyser.getFloatTimeDomainData(buf);
    const rms = Math.sqrt(buf.reduce((s, v) => s + v * v, 0) / buf.length);
    const level = Math.min(1, rms * 4);
    $("mic").value = level;
    // only nudge after a sustained very-low level, to avoid nagging during silence between turns
    quietSince = level < 0.02 ? (quietSince ?? Date.now()) : null;
    $("mic-hint").textContent = quietSince && Date.now() - quietSince > 8000 ? "Your mic seems muted or very quiet." : "";
  }, 200);
}

function addCaption(text) {
  const li = document.createElement("li");
  li.textContent = String(text).slice(0, 500);  // textContent, never innerHTML
  $("captions").append(li);
  while ($("captions").children.length > 6) $("captions").firstElementChild.remove();
}

// ---- robot side: making bids and repairs noticeable in the room ----
function showBanner(id) { $(id).hidden = false; }
$("uptake").addEventListener("click", () => { $("bid-banner").hidden = true; send({ type: "uptake" }); });
$("repair-done").addEventListener("click", () => { $("repair-banner").hidden = true; send({ type: "repair_closed" }); });

function chime() {
  const ctx = new AudioContext(), osc = ctx.createOscillator(), gain = ctx.createGain();
  osc.frequency.value = 880;
  gain.gain.setValueAtTime(0.15, ctx.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.4);
  osc.connect(gain).connect(ctx.destination);
  osc.start(); osc.stop(ctx.currentTime + 0.4);
}

let recognizer;
$("caption-toggle").addEventListener("change", (e) => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { alert("Live captions need a browser with the Web Speech API (e.g. Chrome or Edge)."); e.target.checked = false; return; }
  if (!e.target.checked) { recognizer?.stop(); recognizer = null; return; }
  recognizer = new SR();
  recognizer.continuous = true;
  recognizer.lang = navigator.language || "en-US";
  recognizer.onresult = (ev) => {
    const r = ev.results[ev.results.length - 1];
    if (r.isFinal) send({ type: "caption", text: r[0].transcript.trim() });
  };
  recognizer.onend = () => recognizer && recognizer.start();  // keep listening until toggled off
  recognizer.start();
});
