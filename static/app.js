// RC car dashboard client.
// One WebSocket carries commands up and state down; REST is used for Bluetooth setup.

const $ = (id) => document.getElementById(id);
const CMD_NAMES = { F: "Forward", B: "Backward", L: "Left", R: "Right", S: "Stop", "+": "Faster", "-": "Slower" };

let ws = null;
let state = null;
let lastLogId = -1;
let lastHeard = "";
let draggingSpeed = false;

// ------------------------------------------------------------ websocket
function connectWs() {
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.onmessage = (e) => render(JSON.parse(e.data));
  ws.onclose = () => {
    setBadge("lost", "server offline");
    setTimeout(connectWs, 1000);      // keep trying until the server is back
  };
}

function send(msg) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
}

// ------------------------------------------------------------ rendering
function setBadge(status, text) {
  const b = $("btBadge");
  b.className = "badge " + status;
  b.textContent = text || status;
}

function render(s) {
  const modeChanged = !state || state.mode !== s.mode;
  state = s;

  // Bluetooth
  const labels = { mock: "simulation", connected: "connected", connecting: "connecting...",
                   disconnected: "disconnected", lost: "link lost" };
  setBadge(s.bt_status, labels[s.bt_status]);
  $("btBadge").title = s.bt_error || "";
  $("mockToggle").checked = s.mock;
  $("connectBtn").disabled = s.mock || s.bt_status === "connecting";
  $("reconnectBtn").disabled = s.mock || !s.bt_port || s.bt_status === "connected";
  $("disconnectBtn").disabled = s.mock || s.bt_status !== "connected";
  $("portSelect").disabled = s.mock;

  // Car
  $("cmdName").textContent = s.command_name;
  $("modeName").textContent = s.mode;
  $("lastTx").textContent = s.last_tx || "-";
  if (!draggingSpeed) $("speedSlider").value = s.speed;
  $("speedVal").textContent = s.speed;
  document.body.classList.toggle("estopped", s.estopped);
  $("resumeBtn").hidden = !s.estopped;
  $("estopBtn").textContent = s.estopped ? "STOPPED (latched)" : "EMERGENCY STOP";

  if (modeChanged) showMode(s.mode);

  // Camera
  $("camStatus").textContent = s.camera.error || s.camera.status;
  $("camGesture").textContent = s.camera.gesture;
  $("camFps").textContent = s.camera.fps;

  // Voice
  const v = s.voice;
  $("voiceStatus").textContent = v.error || v.status;
  $("micDot").className = "dot " + v.status;
  $("muteBtn").textContent = v.muted ? "Unmute" : "Mute";
  const heardKey = JSON.stringify(v.heard[0] || "");
  if (heardKey !== lastHeard) {
    lastHeard = heardKey;
    $("heardList").innerHTML = v.heard.map((h) =>
      `<li><span class="t">${h.t}</span><span>"${esc(h.text)}"</span>` +
      `<span class="src">${h.action === "ignored" ? "ignored" : "&rarr; " + (CMD_NAMES[h.action] || h.action)}</span></li>`
    ).join("");
  }

  // Command log (only redraw when something new arrived)
  const newest = s.log.length ? s.log[s.log.length - 1].id : 0;
  if (newest !== lastLogId) {
    lastLogId = newest;
    $("log").innerHTML = s.log.slice().reverse().map((e) =>
      `<li><span class="t">${e.t}</span><span class="src">${e.source}</span><span>${esc(e.text)}</span></li>`
    ).join("");
  }
}

function esc(t) {
  return String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function showMode(mode) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.mode === mode));
  document.querySelectorAll(".mode-view").forEach((v) => v.classList.toggle("active", v.id === "view-" + mode));
  // Only pull the video stream while the camera tab is open
  $("feed").src = mode === "camera" ? "/video_feed?t=" + Date.now() : "";
  releaseAll();
}

// ------------------------------------------------------------ remote driving
// Hold-to-drive: while a direction is held we re-send it every 200 ms.
// If those refreshes stop (tab closed, phone lost Wi-Fi), the server stops the car.
let held = null;
let holdTimer = null;

function press(cmd) {
  if (cmd === "S") { releaseAll(); send({ type: "drive", cmd: "S" }); return; }
  held = cmd;
  send({ type: "drive", cmd });
  clearInterval(holdTimer);
  holdTimer = setInterval(() => held && send({ type: "drive", cmd: held }), 200);
  highlight();
}

function release() {
  if (!held) return;
  held = null;
  clearInterval(holdTimer);
  send({ type: "drive", cmd: "S" });
  highlight();
}

function releaseAll() {
  keysDown.length = 0;
  release();
}

function highlight() {
  document.querySelectorAll(".pad").forEach((p) => p.classList.toggle("held", p.dataset.cmd === held));
}

document.querySelectorAll(".pad").forEach((pad) => {
  pad.addEventListener("pointerdown", (e) => { e.preventDefault(); pad.setPointerCapture(e.pointerId); press(pad.dataset.cmd); });
  ["pointerup", "pointercancel", "lostpointercapture"].forEach((ev) =>
    pad.addEventListener(ev, () => { if (held === pad.dataset.cmd) release(); }));
  pad.addEventListener("contextmenu", (e) => e.preventDefault());   // long-press menu on phones
});

// Keyboard: last pressed key wins, releasing it falls back to any key still held
// (e.code is the physical key, so WASD also works with the Arabic layout on)
const KEYS = { KeyW: "F", ArrowUp: "F", KeyS: "B", ArrowDown: "B", KeyA: "L", ArrowLeft: "L", KeyD: "R", ArrowRight: "R" };
const keysDown = [];

window.addEventListener("keydown", (e) => {
  if (e.target.tagName === "SELECT") return;
  if (e.code === "Space") { e.preventDefault(); estop(); return; }
  const cmd = KEYS[e.code];
  if (!cmd || !state || state.mode !== "remote") return;
  e.preventDefault();
  if (e.repeat || keysDown.includes(cmd)) return;
  keysDown.push(cmd);
  press(cmd);
});

window.addEventListener("keyup", (e) => {
  const cmd = KEYS[e.code];
  const i = keysDown.indexOf(cmd);
  if (i === -1) return;
  keysDown.splice(i, 1);
  if (keysDown.length) press(keysDown[keysDown.length - 1]);
  else release();
});

// Switching apps / tabs while holding a key would otherwise never fire keyup
window.addEventListener("blur", releaseAll);
document.addEventListener("visibilitychange", () => document.hidden && releaseAll());

// ------------------------------------------------------------ sidebar controls
function estop() { releaseAll(); send({ type: "estop" }); }
$("estopBtn").addEventListener("click", estop);
$("resumeBtn").addEventListener("click", () => send({ type: "resume" }));

const slider = $("speedSlider");
let speedTimer = null;
slider.addEventListener("input", () => {
  draggingSpeed = true;
  $("speedVal").textContent = slider.value;
  clearTimeout(speedTimer);                          // throttle: one update per 100 ms
  speedTimer = setTimeout(() => send({ type: "speed", value: +slider.value }), 100);
});
slider.addEventListener("change", () => {
  send({ type: "speed", value: +slider.value });
  draggingSpeed = false;
});
// Arrow keys shouldn't nudge the slider while you're driving with them
slider.addEventListener("keydown", (e) => { if (e.key.startsWith("Arrow")) e.preventDefault(); });

document.querySelectorAll(".tab").forEach((t) =>
  t.addEventListener("click", () => send({ type: "mode", mode: t.dataset.mode })));

$("muteBtn").addEventListener("click", () => send({ type: "mute", muted: !state.voice.muted }));

// ------------------------------------------------------------ bluetooth setup
async function api(path, body) {
  const r = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return r.json();
}

function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(t._timer);
  t._timer = setTimeout(() => (t.hidden = true), 3500);
}

async function refreshPorts() {
  const { ports, selected } = await api("/api/ports");
  const sel = $("portSelect");
  sel.innerHTML = ports.length
    ? ports.map((p) => `<option value="${esc(p.device)}">${esc(p.device)}${p.likely_hc05 ? "  (likely HC-05)" : ""}</option>`).join("")
    : `<option value="">No ports found</option>`;
  if (selected && ports.some((p) => p.device === selected)) sel.value = selected;
}

$("refreshPorts").addEventListener("click", refreshPorts);

$("connectBtn").addEventListener("click", async () => {
  const port = $("portSelect").value;
  if (!port) return toast("Pick a port first");
  toast(`Opening ${port}... (first connect on a Mac can take ~5 s)`);
  const r = await api("/api/connect", { port });
  toast(r.message);
});

$("reconnectBtn").addEventListener("click", async () => {
  toast("Reconnecting...");
  const r = await api("/api/reconnect", {});
  toast(r.message);
});

$("disconnectBtn").addEventListener("click", () => api("/api/disconnect", {}));
$("mockToggle").addEventListener("change", (e) => api("/api/mock", { enabled: e.target.checked }));

// ------------------------------------------------------------ legends
async function loadLegends() {
  const cfg = await api("/api/config");
  const pretty = (s) => s.replace(/_/g, " ");
  $("gestureLegend").innerHTML = Object.entries(cfg.gestures)
    .filter(([g, c]) => c && g !== "unknown")
    .map(([g, c]) => `<span>${pretty(g)} &rarr; <b>${CMD_NAMES[c]}</b></span>`).join("");
  $("voiceLegend").innerHTML = Object.entries(cfg.voice)
    .map(([w, c]) => `<span>"${w}" &rarr; <b>${CMD_NAMES[c]}</b></span>`).join("");
  slider.min = cfg.min_speed;
  slider.max = cfg.max_speed;
}

refreshPorts();
loadLegends();
connectWs();
