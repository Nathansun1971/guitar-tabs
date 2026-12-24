// Guitar Tab Generator page. The tab is drawn by TIME (a note sits where it happens), not in measures:
// the pipeline knows when notes start, not their rhythm.
const $ = (id) => document.getElementById(id);
const SEC_PER_ROW = 5;           // seconds of music per tab line
const NAMES = ["E", "A", "D", "G", "B", "e"];
const GAP = 25;                  // pixels between string lines
const LEFT = 34, TOP = 22;
const STRING_W = [2.2, 1.9, 1.6, 1.2, 0.9, 0.7];  // low E is the thickest string

let data = null;                 // last /api/transcribe result
let labels = {};                 // note index -> {status, expected} after "Check"
let selectedFile = null;
let duration = 0;
let snap = true;                 // draw/play notes at their snapped beat slot (rhythm.py) instead of the raw time
const T = (n) => (snap && n.ts != null ? n.ts : n.t);

// ---------- input card ----------
const capoSel = $("capo");
for (let c = 1; c <= 7; c++) capoSel.add(new Option(`Fret ${c}`, c));

function segValue(id) { return $(id).querySelector("button.on").dataset.v; }
for (const seg of document.querySelectorAll(".seg")) {
  seg.addEventListener("click", (e) => {
    if (e.target.tagName !== "BUTTON") return;
    seg.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b === e.target));
    if (seg.id === "source") stop();
    if (seg.id === "view") setView(e.target.dataset.v);
  });
}

const drop = $("drop");
function pick(file) {
  selectedFile = file;
  if (!file || !file.recorded) $("preview").classList.add("hidden");
  $("dropText").textContent = file ? file.name : "Drop an audio or video file here";
  drop.classList.toggle("has", !!file);
  if (file) $("url").value = "";
}
$("file").addEventListener("change", (e) => pick(e.target.files[0]));
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); pick(e.dataTransfer.files[0]); });
$("url").addEventListener("input", () => { if ($("url").value) pick(null); });

// ---------- record from the mic ----------
// Browsers clean mic audio for calls (noise/echo cancelling, auto volume): that mangles a guitar, so all of it is off.
let rec = null;
$("rec").addEventListener("click", async () => {
  if (rec) return rec.stop();
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
  } catch (e) {
    return setStatus("Couldn't open the microphone. Allow mic access for this page and try again.", true);
  }
  const chunks = [], t0 = Date.now();
  rec = new MediaRecorder(stream);
  rec.ondataavailable = (e) => chunks.push(e.data);
  // level meter: loudest sample in each animation frame
  const actx = new AudioContext(), an = actx.createAnalyser(), buf = new Float32Array(1024);
  actx.createMediaStreamSource(stream).connect(an);
  $("meter").classList.remove("hidden");
  $("preview").classList.add("hidden");
  const tick = () => {
    if (!rec) return;
    an.getFloatTimeDomainData(buf);
    $("level").style.width = Math.min(100, 140 * Math.max(...buf.map(Math.abs))) + "%";
    $("recLabel").textContent = `Stop · ${fmt((Date.now() - t0) / 1000)}`;
    requestAnimationFrame(tick);
  };
  rec.onstop = () => {
    stream.getTracks().forEach((t) => t.stop());
    actx.close();
    rec = null;
    $("rec").classList.remove("on");
    $("recLabel").textContent = "Record again";
    $("meter").classList.add("hidden");
    const blob = new Blob(chunks, { type: chunks[0]?.type || "audio/webm" });
    const file = new File([blob], "recording.webm", { type: blob.type });
    file.recorded = true;
    pick(file);
    $("dropText").textContent = `Mic recording · ${fmt((Date.now() - t0) / 1000)}`;
    $("preview").src = URL.createObjectURL(blob);
    $("preview").classList.remove("hidden");
  };
  rec.start();
  $("rec").classList.add("on");
  setStatus("");
  tick();
});

function setStatus(html, error = false) { $("status").innerHTML = html; $("status").classList.toggle("error", error); }

$("go").addEventListener("click", async () => {
  if (!selectedFile && !$("url").value.trim()) return setStatus("Drop a file or paste a YouTube link first.", true);
  const form = new FormData();
  if (selectedFile) form.append("file", selectedFile);
  form.append("url", $("url").value);
  form.append("capo", capoSel.value);
  form.append("start", $("start").value);
  form.append("hint_fret", $("hintFret").value);
  form.append("hint_whole", $("hintWhole").checked);
  form.append("percussive", $("percussive").checked);
  form.append("end", $("end").value);
  // always Best (YourMT3+ + timbre): on a real tutorial tab Fast scored 32% vs Best 82% (docs/journal.md, Dec 24)
  const quality = "best";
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

// ---------- sheet view: a real tab with rhythm, drawn by alphaTab from the server's alphaTex ----------
let at = null;
function renderSheet() {
  $("gp").disabled = !data.alphatex;
  if (!data.alphatex) return;
  if (!at) {
    at = new alphaTab.AlphaTabApi($("sheet"), {
      core: { fontDirectory: "vendor/alphatab/font/", useWorkers: false },
      display: { staveProfile: alphaTab.StaveProfile.Tab, scale: 0.95 },
      // alphaTab's own player: plays the written tab at ONE steady tempo with a guitar soundfont + a cursor on the sheet
      player: {
        enablePlayer: true, enableCursor: true, enableUserInteraction: true,
        soundFont: "vendor/alphatab/soundfont/sonivox.sf2",
        outputMode: alphaTab.PlayerOutputMode?.WebAudioScriptProcessor ?? 1,  // no extra worklet file needed
      },
    });
    at.playerStateChanged.on((e) => {  // 0 = paused/stopped (incl. the end of the song), 1 = playing
      if (sheetSynth() && e.state === 0 && playing) { playing = false; $("play").textContent = "▶"; }
    });
    // rhythm stems under the fret numbers (the point of this view); no loudness marks (we don't detect dynamics)
    at.settings.notation.rhythmMode = alphaTab.TabRhythmMode?.ShowWithBars ?? 2;
    at.settings.notation.elements.set(alphaTab.NotationElement.EffectDynamics, false);
    at.updateSettings();
  }
  at.tex(data.alphatex);
}
function setView(v) {
  stop();
  $("view").querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.v === v));
  $("sheet-wrap").classList.toggle("hidden", v !== "sheet");
  $("tab").classList.toggle("hidden", v !== "timeline");
  for (const id of ["loop", "snap", "legend"]) if (id !== "legend" || Object.keys(labels).length) $(id).classList.toggle("hidden", v !== "timeline");
  if (v === "timeline") draw();
}
$("notes").addEventListener("change", () => {
  if (!at) return;
  at.settings.display.staveProfile = $("notes").checked ? alphaTab.StaveProfile.ScoreTab : alphaTab.StaveProfile.Tab;
  at.updateSettings();
  at.render();
});
$("gp").addEventListener("click", () => {
  if (!at || !at.score) return;
  const bytes = new alphaTab.exporter.Gp7Exporter().export(at.score, at.settings);  // Guitar Pro 7 (.gp)
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], { type: "application/octet-stream" }));
  a.download = "tab.gp";
  a.click();
});

// ---------- tab drawing ----------
function showResult() {
  $("result").classList.remove("hidden");
  $("check").classList.remove("hidden");
  $("legend").classList.add("hidden");
  $("stats").innerHTML = `<p class="empty">Your score shows up here, and every note on the tab turns green, red or grey.</p>`;
  $("meta").textContent = `${data.quality === "best" ? "Best" : "Fast"} · capo ${data.capo || "none"}` + (data.bpm ? ` · ~${data.bpm} BPM` : "");
  $("audio").src = data.audio;
  renderSheet();
  setView(data.alphatex ? segValue("view") : "timeline");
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
  const H = TOP + GAP * 5 + 24;
  const nRows = Math.max(1, Math.ceil((duration - 0.3) / SEC_PER_ROW));  // a clip of 10.02 s shouldn't get an empty 3rd line
  const xOf = (t, r) => LEFT + 8 + ((t - r * SEC_PER_ROW) / SEC_PER_ROW) * (W - LEFT - 20);
  for (let r = 0; r < nRows; r++) {
    const div = document.createElement("div");
    div.className = "row";
    let svg = `<svg viewBox="0 0 ${W} ${H}" height="${H}">`;
    const r0 = r * SEC_PER_ROW, r1 = r0 + SEC_PER_ROW, inRow = (t) => t >= r0 && t < r1;
    if (data.beats && data.beats.length) {  // beat lines (faint) and bar lines (bold, numbered) from Beat This!
      for (const b of data.beats.filter(inRow)) {
        const x = xOf(b, r);
        svg += `<line class="beat" x1="${x}" y1="${TOP - 4}" x2="${x}" y2="${TOP + GAP * 5 + 4}"/>`;
      }
      data.downbeats.forEach((d, m) => {
        if (!inRow(d)) return;
        const x = xOf(d, r);
        svg += `<line class="bar" x1="${x}" y1="${TOP}" x2="${x}" y2="${TOP + GAP * 5}"/>`
          + `<text class="m-label" x="${x + 4}" y="${H - 5}">${m + 1}</text>`;
      });
    } else {
      for (let k = 0; k <= SEC_PER_ROW; k++) {  // no beats: one faint line per second
        const x = xOf(r0 + k, r);
        svg += `<line class="tick" x1="${x}" y1="${TOP - 8}" x2="${x}" y2="${TOP + GAP * 5 + 8}"/>`
          + (k < SEC_PER_ROW ? `<text class="t-label" x="${x + 3}" y="${H - 5}">${fmt(r0 + k)}</text>` : "");
      }
    }
    for (let s = 5; s >= 0; s--) {
      const y = TOP + (5 - s) * GAP;
      svg += `<text class="s-name" x="12" y="${y + 4}">${NAMES[s]}</text><line class="s-line" x1="${LEFT}" y1="${y}" x2="${W - 6}" y2="${y}" stroke-width="${STRING_W[s]}"/>`;
    }
    for (const n of data.notes) {
      if (T(n) < r * SEC_PER_ROW || T(n) >= (r + 1) * SEC_PER_ROW) continue;
      const lab = labels[n.i];
      let title = n.hit ? "percussive hit (slap)" : `${noteName(n.midi + data.capo)} · ${NAMES[n.string]} string, fret ${n.fret}`;
      if (lab && lab.status === "wrong") title += ` · real tab: ${NAMES[lab.expected[0]]} string, fret ${lab.expected[1]}`;
      if (lab && lab.status === "extra") title += " · not in the real tab";
      const x = xOf(T(n), r), y = TOP + (5 - n.string) * GAP;
      svg += `<g class="note ${n.hit ? "hit" : lab ? lab.status : ""}" data-i="${n.i}"><title>${title}</title>`
        + `<circle cx="${x}" cy="${y}" r="10"/><text x="${x}" y="${y + 0.5}">${n.fret}</text></g>`;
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

// ---------- hero picture: a fretboard, frets placed by the real fret rule ----------
function drawNeck() {
  const svg = $("neck"), W = svg.clientWidth, H = svg.clientHeight;
  if (!W) return;
  const wide = W >= 1000;  // wide: neck sits right of the text; narrow: faint strip behind it
  const h = Math.min(H * 0.4, 260), top = wide ? H * 0.3 : 8, nut = wide ? Math.max(W * 0.6, 770) : W * 0.12, L = (W - nut) * 2.05;  // scale length
  svg.style.opacity = wide ? 1 : 0.22;
  const fx = (n) => nut + L * (1 - 2 ** (-n / 12));   // fret n sits at L(1 - 2^(-n/12)) from the nut
  const sy = (s) => top + h * (0.1 + 0.8 * (5 - s) / 5);
  let g = `<defs><linearGradient id="wd" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3b2419"/><stop offset="1" stop-color="#24150f"/></linearGradient>
    <linearGradient id="fw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e8e2d6"/><stop offset="1" stop-color="#8f877a"/></linearGradient></defs>`;
  g += `<rect x="${nut - 6}" y="${top + h + 14}" width="${W}" height="18" fill="#000" opacity=".25"/>`;  // shadow
  g += `<rect x="${nut}" y="${top}" width="${W}" height="${h}" fill="url(#wd)"/>`;
  g += `<rect x="${nut - 10}" y="${top - 2}" width="10" height="${h + 4}" rx="2" fill="#efe4cc"/>`;  // bone nut
  for (const n of [3, 5, 7, 9, 15, 17]) g += `<circle cx="${(fx(n - 1) + fx(n)) / 2}" cy="${top + h / 2}" r="${h * 0.045}" fill="#e9dcc3" opacity=".8"/>`;
  for (const dy of [-0.2, 0.2]) g += `<circle cx="${(fx(11) + fx(12)) / 2}" cy="${top + h * (0.5 + dy)}" r="${h * 0.045}" fill="#e9dcc3" opacity=".8"/>`;
  for (let n = 1; n <= 20; n++) g += `<rect x="${fx(n) - 2}" y="${top}" width="4" height="${h}" fill="url(#fw)"/>`;
  for (let s = 0; s < 6; s++) g += `<line x1="${nut - 10}" y1="${sy(s)}" x2="${W}" y2="${sy(s)}" stroke="#d9d0c0" stroke-width="${STRING_W[s] * 1.3}" opacity=".85"/>`;
  // a G major shape near the nut, the way the tab view draws finger dots
  for (const [s, f] of [[0, 3], [1, 2], [5, 3]]) {
    const x = (fx(f - 1) + fx(f)) / 2, y = sy(s);
    g += `<circle cx="${x}" cy="${y}" r="${h * 0.075}" fill="#f2b544" style="filter:drop-shadow(0 0 10px rgba(242,181,68,.8))"/>`
      + `<text x="${x}" y="${y + 1}" fill="#2a1708" font-family="JetBrains Mono, monospace" font-weight="700" font-size="${h * 0.08}" text-anchor="middle" dominant-baseline="central">${f}</text>`;
  }
  svg.innerHTML = g;
}
drawNeck();
window.addEventListener("resize", drawNeck);
document.fonts?.ready.then(drawNeck);

const NOTE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
function noteName(m) { return NOTE[m % 12] + (Math.floor(m / 12) - 1); }
function fmt(s) { s = Math.max(0, s); return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`; }

// ---------- playback: the recording, or our tab on a synthesized guitar ----------
const audio = $("audio");
let ctx = null, synthNodes = [], synthStart = 0, synthFrom = 0, playing = false, pos = 0, loop = null, lastRow = -1;
const pluckCache = {};

function speed() { return parseFloat($("speed").value); }
function source() { return segValue("source"); }

let thumpBuf = null;
function thump() {  // a slap: a short burst of noise that dies away fast
  if (thumpBuf) return thumpBuf;
  const sr = ctx.sampleRate, len = Math.floor(sr * 0.12);
  thumpBuf = ctx.createBuffer(1, len, sr);
  const d = thumpBuf.getChannelData(0);
  for (let k = 0, lp = 0; k < len; k++) { lp = 0.6 * lp + 0.4 * (Math.random() * 2 - 1); d[k] = 2.5 * lp * Math.exp(-k / (sr * 0.02)); }
  return thumpBuf;
}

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

// Sheet view + "Our tab" = alphaTab's player (steady tempo). Everything else = the timeline player below.
function sheetSynth() { return at && segValue("view") === "sheet" && source() === "synth"; }

function position() {
  if (!playing) return pos;
  return source() === "audio" ? audio.currentTime : synthFrom + (ctx.currentTime - synthStart) * speed();
}

function play() {
  if (!data) return;
  if (sheetSynth()) {
    at.playbackSpeed = speed();
    at.play();
    playing = true;
    $("play").textContent = "❚❚";
    return;
  }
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
      if (T(n) < from || T(n) >= end) continue;
      const src = ctx.createBufferSource(), g = ctx.createGain();
      src.buffer = n.hit ? thump() : pluck(n.midi + data.capo);
      g.gain.value = 0.25;
      src.connect(g).connect(ctx.destination);
      src.start(synthStart + (T(n) - from) / speed());
      synthNodes.push(src);
    }
  }
  playing = true;
  $("play").textContent = "❚❚";
}

function stop() {
  if (at) at.pause();
  if (playing && !sheetSynth()) pos = position();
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
$("snap").addEventListener("click", () => { snap = !snap; $("snap").classList.toggle("on", snap); if (playing) { stop(); play(); } draw(); });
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
  if (playing) for (const n of data.notes) if (T(n) <= t && t - T(n) < 0.18) document.querySelector(`.note[data-i="${n.i}"]`)?.classList.add("lit");
}

(function frame() {
  if (playing && !sheetSynth()) {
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
  setView("timeline");  // the green/red/grey colors live in the timeline view
  $("legend").classList.remove("hidden");
  const pct = (x) => `${Math.round(x * 100)}%`;
  $("stats").innerHTML =
    `<div class="stat main"><div class="v">${pct(s.end_to_end)}</div><div class="k">notes heard AND on the right string+fret</div></div>` +
    `<div class="stat"><div class="v">${pct(s.heard)}</div><div class="k">of the real notes heard</div></div>` +
    `<div class="stat"><div class="v">${pct(s.placement)}</div><div class="k">of those on the right spot</div></div>` +
    `<div class="stat"><div class="v">${pct(1 - s.precision)}</div><div class="k">of our notes are junk</div></div>` +
    (s.warning ? `<div class="warn">${s.warning}</div>` : "");
});
