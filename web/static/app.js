// Guitar Tab Generator page. The tab is drawn by TIME (a note sits where it happens), not in measures:
// the pipeline knows when notes start, not their rhythm.
const $ = (id) => document.getElementById(id);
const SEC_PER_ROW = 5;           // seconds of music per tab line
const NAMES = ["E", "A", "D", "G", "B", "e"];
const GAP = 17;                  // pixels between string lines
const LEFT = 30, TOP = 16;

let data = null;                 // last /api/transcribe result
let labels = {};                 // note index -> {status, expected} after "Check"
let selectedFile = null;
let duration = 0;

// ---------- input card ----------
const capoSel = $("capo");
for (let c = 1; c <= 7; c++) capoSel.add(new Option(`Fret ${c}`, c));

function segValue(id) { return $(id).querySelector("button.on").dataset.v; }
for (const seg of document.querySelectorAll(".seg")) {
  seg.addEventListener("click", (e) => {
    if (e.target.tagName !== "BUTTON") return;
    seg.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b === e.target));
    if (seg.id === "source") stop();
  });
}

const drop = $("drop");
function pick(file) {
  selectedFile = file;
  $("dropText").textContent = file ? file.name : "Drop an audio or video file here";
  drop.classList.toggle("has", !!file);
  if (file) $("url").value = "";
}
$("file").addEventListener("change", (e) => pick(e.target.files[0]));
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); pick(e.dataTransfer.files[0]); });
$("url").addEventListener("input", () => { if ($("url").value) pick(null); });

function setStatus(html, error = false) { $("status").innerHTML = html; $("status").classList.toggle("error", error); }

$("go").addEventListener("click", async () => {
  if (!selectedFile && !$("url").value.trim()) return setStatus("Drop a file or paste a YouTube link first.", true);
  const form = new FormData();
  if (selectedFile) form.append("file", selectedFile);
  form.append("url", $("url").value);
  form.append("capo", capoSel.value);
  form.append("start", $("start").value);
  form.append("end", $("end").value);
  const quality = segValue("quality");
  form.append("quality", quality);
  stop();
  $("go").disabled = true;
  const t0 = Date.now();
  const tick = () => setStatus(`<span class="spinner"></span>Listening and picking strings… ${Math.round((Date.now() - t0) / 1000)} s`
    + (quality === "best" ? " (Best takes about a minute)" : ""));
  tick();
  const timer = setInterval(tick, 1000);
  try {
    const r = await fetch("/api/transcribe", { method: "POST", body: form });
    const body = await r.json();
    if (!r.ok) throw new Error(body.detail || "Something went wrong.");
    data = body;
    labels = {};
    setStatus(`Done in ${Math.round((Date.now() - t0) / 1000)} s: ${data.notes.length} notes.`);
    showResult();
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    clearInterval(timer);
    $("go").disabled = false;
  }
});

// ---------- tab drawing ----------
function showResult() {
  $("result").classList.remove("hidden");
  $("check").classList.remove("hidden");
  $("legend").classList.add("hidden");
  $("stats").innerHTML = "";
  $("meta").textContent = `${data.quality === "best" ? "Best" : "Fast"} · capo ${data.capo || "none"}`;
  $("audio").src = data.audio;
  const last = data.notes.length ? data.notes[data.notes.length - 1].t : 0;
  duration = last + 1;
  $("audio").onloadedmetadata = () => { duration = Math.max(duration, $("audio").duration || 0); draw(); };
  draw();
  $("result").scrollIntoView({ behavior: "smooth", block: "start" });
}

let rows = [];
function draw() {
  const box = $("tab");
  box.innerHTML = "";
  rows = [];
  const W = box.clientWidth - 8;
  const H = TOP + GAP * 5 + 20;
  const nRows = Math.max(1, Math.ceil((duration - 0.3) / SEC_PER_ROW));  // a clip of 10.02 s shouldn't get an empty 3rd line
  const xOf = (t, r) => LEFT + 8 + ((t - r * SEC_PER_ROW) / SEC_PER_ROW) * (W - LEFT - 20);
  for (let r = 0; r < nRows; r++) {
    const div = document.createElement("div");
    div.className = "row";
    let svg = `<svg viewBox="0 0 ${W} ${H}" height="${H}">`;
    for (let s = 5; s >= 0; s--) {
      const y = TOP + (5 - s) * GAP;
      svg += `<text class="s-name" x="6" y="${y + 4}">${NAMES[s]}</text><line class="s-line" x1="${LEFT}" y1="${y}" x2="${W - 4}" y2="${y}"/>`;
    }
    svg += `<text class="t-label" x="${LEFT}" y="${H - 3}">${fmt(r * SEC_PER_ROW)}</text>`;
    for (const n of data.notes) {
      if (n.t < r * SEC_PER_ROW || n.t >= (r + 1) * SEC_PER_ROW) continue;
      const lab = labels[n.i];
      let title = `${noteName(n.midi + data.capo)} · ${NAMES[n.string]} string, fret ${n.fret}`;
      if (lab && lab.status === "wrong") title += ` · real tab: ${NAMES[lab.expected[0]]} string, fret ${lab.expected[1]}`;
      if (lab && lab.status === "extra") title += " · not in the real tab";
      svg += `<text class="note ${lab ? lab.status : ""}" data-i="${n.i}" x="${xOf(n.t, r)}" y="${TOP + (5 - n.string) * GAP}"><title>${title}</title>${n.fret}</text>`;
    }
    svg += `<line class="cursor" x1="0" y1="${TOP - 10}" x2="0" y2="${TOP + GAP * 5 + 10}" visibility="hidden"/></svg>`;
    div.innerHTML = svg;
    div.addEventListener("click", (e) => {
      const rect = div.getBoundingClientRect();
      const x = (e.clientX - rect.left) * (W / rect.width);
      seek(Math.max(0, r * SEC_PER_ROW + ((x - LEFT - 8) / (W - LEFT - 20)) * SEC_PER_ROW));
    });
    box.appendChild(div);
    rows.push({ div, cursor: div.querySelector(".cursor"), x: (t) => xOf(t, r) });
  }
  showCursor(position());
}
window.addEventListener("resize", () => data && draw());

const NOTE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
function noteName(m) { return NOTE[m % 12] + (Math.floor(m / 12) - 1); }
function fmt(s) { s = Math.max(0, s); return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`; }

// ---------- playback: the recording, or our tab on a synthesized guitar ----------
const audio = $("audio");
let ctx = null, synthNodes = [], synthStart = 0, synthFrom = 0, playing = false, pos = 0, loop = null, lastRow = -1;
const pluckCache = {};

function speed() { return parseFloat($("speed").value); }
function source() { return segValue("source"); }

function pluck(midi) {  // Karplus-Strong: a burst of noise in a short feedback loop sounds like a plucked string
  if (pluckCache[midi]) return pluckCache[midi];
  const sr = ctx.sampleRate, f = 440 * 2 ** ((midi - 69) / 12), N = Math.round(sr / f), len = Math.floor(sr * 1.8);
  const buf = ctx.createBuffer(1, len, sr), d = buf.getChannelData(0), ring = new Float32Array(N);
  for (let k = 0; k < N; k++) ring[k] = Math.random() * 2 - 1;
  for (let k = 0, j = 0; k < len; k++) {
    const a = ring[j], b = ring[(j + 1) % N];
    d[k] = a * (k > len - 2000 ? (len - k) / 2000 : 1);
    ring[j] = 0.996 * 0.5 * (a + b);
    j = (j + 1) % N;
  }
  return (pluckCache[midi] = buf);
}

function position() {
  if (!playing) return pos;
  return source() === "audio" ? audio.currentTime : synthFrom + (ctx.currentTime - synthStart) * speed();
}

function play() {
  if (!data) return;
  const from = loop && (pos < loop[0] || pos >= loop[1]) ? loop[0] : pos;
  if (source() === "audio") {
    audio.playbackRate = speed();
    audio.currentTime = from;
    audio.play();
  } else {
    ctx = ctx || new AudioContext();
    const end = loop ? loop[1] : Infinity;
    synthStart = ctx.currentTime + 0.05;
    synthFrom = from;
    for (const n of data.notes) {
      if (n.t < from || n.t >= end) continue;
      const src = ctx.createBufferSource(), g = ctx.createGain();
      src.buffer = pluck(n.midi + data.capo);
      g.gain.value = 0.25;
      src.connect(g).connect(ctx.destination);
      src.start(synthStart + (n.t - from) / speed());
      synthNodes.push(src);
    }
  }
  playing = true;
  $("play").textContent = "❚❚";
}

function stop() {
  if (playing) pos = position();
  audio.pause();
  synthNodes.forEach((s) => { try { s.stop(); } catch (e) {} });
  synthNodes = [];
  playing = false;
  $("play").textContent = "▶";
}

function seek(t) {
  const was = playing;
  stop();
  pos = t;
  if (loop && (t < loop[0] || t >= loop[1])) setLoop(false);
  showCursor(t);
  if (was) play();
}

function setLoop(on) {
  if (on) {
    const r = Math.floor(position() / SEC_PER_ROW);
    loop = [r * SEC_PER_ROW, (r + 1) * SEC_PER_ROW];
  } else loop = null;
  $("loop").classList.toggle("on", !!loop);
}

$("play").addEventListener("click", () => (playing ? stop() : play()));
$("speed").addEventListener("change", () => { if (playing) { stop(); play(); } });
$("loop").addEventListener("click", () => setLoop(!loop));
document.addEventListener("keydown", (e) => {
  if (e.code === "Space" && data && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) {
    e.preventDefault();
    playing ? stop() : play();
  }
});

function showCursor(t) {
  const r = Math.floor(t / SEC_PER_ROW);
  rows.forEach((row, k) => {
    row.cursor.setAttribute("visibility", k === r ? "visible" : "hidden");
    row.div.classList.toggle("now", k === r);
    if (k === r) { const x = row.x(t); row.cursor.setAttribute("x1", x); row.cursor.setAttribute("x2", x); }
  });
  if (r !== lastRow && rows[r]) { rows[r].div.scrollIntoView({ block: "nearest", behavior: "smooth" }); lastRow = r; }
  $("time").textContent = fmt(t);
  // light up notes sounding right now
  document.querySelectorAll(".note.lit").forEach((el) => el.classList.remove("lit"));
  if (playing) for (const n of data.notes) if (n.t <= t && t - n.t < 0.18) document.querySelector(`.note[data-i="${n.i}"]`)?.classList.add("lit");
}

(function frame() {
  if (playing) {
    let t = position();
    if (loop && t >= loop[1]) { stop(); pos = loop[0]; play(); t = loop[0]; }
    else if (t >= duration) { stop(); pos = 0; t = 0; }
    showCursor(t);
  }
  requestAnimationFrame(frame);
})();
audio.addEventListener("ended", () => { if (!loop) { stop(); pos = 0; showCursor(0); } });

$("download").addEventListener("click", () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([data.text + "\n"], { type: "text/plain" }));
  a.download = "tab.txt";
  a.click();
});

// ---------- check against the real tab ----------
$("score").addEventListener("click", async () => {
  if (!data) return;
  const r = await fetch("/api/score", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ notes: data.notes, tab_text: $("truth").value, capo: data.capo }),
  });
  const s = await r.json();
  if (!r.ok) { $("stats").innerHTML = `<div class="warn">${s.detail}</div>`; return; }
  labels = s.labels;
  draw();
  $("legend").classList.remove("hidden");
  const pct = (x) => `${Math.round(x * 100)}%`;
  $("stats").innerHTML =
    `<div class="stat main"><div class="v">${pct(s.end_to_end)}</div><div class="k">notes heard AND on the right string+fret</div></div>` +
    `<div class="stat"><div class="v">${pct(s.heard)}</div><div class="k">of the real notes heard</div></div>` +
    `<div class="stat"><div class="v">${pct(s.placement)}</div><div class="k">of those on the right spot</div></div>` +
    `<div class="stat"><div class="v">${pct(1 - s.precision)}</div><div class="k">of our notes are junk</div></div>` +
    (s.warning ? `<div class="warn">${s.warning}</div>` : "");
});
