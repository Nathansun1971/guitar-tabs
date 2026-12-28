// Guitar Tab Generator page. The tab is drawn by TIME (a note sits where it happens), not in measures:
// the pipeline knows when notes start, not their rhythm.
const $ = (id) => document.getElementById(id);
const SEC_PER_ROW = 5;           // seconds of music per tab line
const NAMES = ["E", "A", "D", "G", "B", "e"];
const GAP = 25;                  // pixels between string lines
const LEFT = 34, TOP = 42;               // TOP leaves room for chord names above the strings
const STRING_W = [2.2, 1.9, 1.6, 1.2, 0.9, 0.7];  // low E is the thickest string

let data = null;                 // last /api/transcribe result
let labels = {};                 // note index -> {status, expected} after "Check"
let selectedFile = null;
let duration = 0;
let snap = true;                 // draw/play notes at their snapped beat slot (rhythm.py) instead of the raw time
const T = (n) => (snap && n.ts != null ? n.ts : n.t);
let part = "both";               // Parts switch: "both", "strum" (3+ notes at once) or "line" (single notes) — layers.py
const shown = () => data.notes.filter((n) => part === "both" || n.hit || n.layer === part);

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
    if (seg.id === "part") setPart(e.target.dataset.v);
  });
}

// sliding pill: each segmented control draws one highlight that glides to whichever button has .on
function slide(seg) {
  const b = seg.querySelector("button.on");
  if (!b || !b.offsetWidth) return;
  seg.style.setProperty("--x", b.offsetLeft + "px");
  seg.style.setProperty("--w", b.offsetWidth + "px");
  requestAnimationFrame(() => seg.classList.add("ready"));  // no glide on the very first placement
}
for (const seg of document.querySelectorAll(".seg")) {
  new MutationObserver(() => slide(seg)).observe(seg, { subtree: true, attributeFilter: ["class"] });
  new ResizeObserver(() => slide(seg)).observe(seg);  // also fires when a hidden toolbar first shows
}

// the flower turns slowly, and spins up while the tab is being made
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const spin = still ? null : document.querySelector(".flower").animate(
  [{ transform: "rotate(0deg)" }, { transform: "rotate(360deg)" }], { duration: 24000, iterations: Infinity });
function busy(on) {
  document.body.classList.toggle("busy", on);
  if (!spin) return;
  const from = spin.playbackRate, to = on ? 10 : 1, t0 = performance.now();
  const step = (now) => {  // ease the speed change over 0.8 s instead of jumping
    const k = Math.min(1, (now - t0) / 800);
    spin.updatePlaybackRate(from + (to - from) * (1 - (1 - k) ** 3));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

const drop = $("drop");
function pick(file) {
  selectedFile = file;
  if (!file || !file.recorded) $("preview").classList.add("hidden");
  $("dropText").textContent = file ? file.name : "Drop a recording here";
  drop.classList.toggle("has", !!file);
  if (file && !still) document.querySelector(".guitar").animate(  // a little hop: got it
    [{ transform: "rotate(-24deg)" }, { transform: "translateY(-6px) rotate(-10deg)" }, { transform: "rotate(-24deg)" }],
    { duration: 420, easing: "cubic-bezier(.22, 1, .36, 1)" });
  if (file) $("url").value = "";
}
$("file").addEventListener("change", (e) => pick(e.target.files[0]));
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", (e) => { if (!drop.contains(e.relatedTarget)) drop.classList.remove("over"); });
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

// Start/End: a minutes box and a seconds box -> "m:ss" for the server ("" = not set)
function clock(id) {
  const m = $(id + "M").value.trim(), s = $(id + "S").value.trim();
  return m || s ? `${+m || 0}:${String(+s || 0).padStart(2, "0")}` : "";
}
for (const id of ["start", "end"]) {
  for (const k of ["M", "S"]) $(id + k).addEventListener("input", (e) => {  // digits only; seconds stop at 59
    let v = e.target.value.replace(/\D/g, "");
    if (k === "S" && +v > 59) v = "59";
    e.target.value = v;
    if (k === "M" && v.length === 2) $(id + "S").focus();  // two minute digits typed: jump to seconds
  });
  $(id + "S").addEventListener("keydown", (e) => { if (e.key === "Backspace" && !e.target.value) $(id + "M").focus(); });
}
console.assert((() => { $("startM").value = "1"; $("startS").value = "5"; const r = clock("start"); $("startM").value = $("startS").value = ""; return r === "1:05" && clock("start") === ""; })(), "clock()");

function setStatus(html, error = false) { $("status").innerHTML = html; $("status").classList.toggle("error", error); }

$("go").addEventListener("click", async () => {
  if (!selectedFile && !$("url").value.trim()) return setStatus("Drop a file or paste a YouTube link first.", true);
  const form = new FormData();
  if (selectedFile) form.append("file", selectedFile);
  form.append("url", $("url").value);
  form.append("capo", capoSel.value);
  form.append("start", clock("start"));
  form.append("hint_fret", $("hintFret").value);
  form.append("hint_whole", $("hintWhole").checked);
  form.append("percussive", $("percussive").checked);
  form.append("full_song", $("fullSong").checked);
  form.append("end", clock("end"));
  // always Best (YourMT3+ + timbre): on a real tutorial tab Fast scored 32% vs Best 82% (docs/journal.md, Dec 24)
  const quality = "best";
  form.append("quality", quality);
  stop();
  $("go").disabled = true;
  busy(true);
  const t0 = Date.now();
  const tick = () => setStatus(`<span class="spinner"></span>Listening and picking strings… ${Math.round((Date.now() - t0) / 1000)} s`
    + ($("fullSong").checked ? " (full song: separating the guitar first, a couple of minutes)" : " (about a minute)"));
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
    busy(false);
  }
});

// ---------- sheet view: a real tab with rhythm, drawn by alphaTab from the server's alphaTex ----------
function setPlayIcon(on) {  // pause bars while playing, a triangle otherwise
  $("play").innerHTML = on ? '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2.5 1.5h3.2v11H2.5zM8.3 1.5h3.2v11H8.3z"/></svg>' : '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M3 1.5v11l9.5-5.5z"/></svg>';
  $("play").setAttribute("aria-label", on ? "Pause" : "Play");
}

// sheet colours: light ink on the navy panel; PDF/print goes back to black on white
const SHEET_DARK = { mainGlyphColor: "#e9eef6", secondaryGlyphColor: "#a3b1c6", scoreInfoColor: "#e9eef6",
  staffLineColor: "#33445f", barSeparatorColor: "#56688a", barNumberColor: "#7d8ca3" };
const SHEET_PRINT = { mainGlyphColor: "#000000", secondaryGlyphColor: "#666666", scoreInfoColor: "#000000",
  staffLineColor: "#a5a5a5", barSeparatorColor: "#222222", barNumberColor: "#c80000" };
let at = null;
function renderSheet() {
  $("gp").disabled = $("pdf").disabled = !data.alphatex;
  if (!data.alphatex) return;
  if (!at) {
    at = new alphaTab.AlphaTabApi($("sheet"), {
      core: { fontDirectory: "vendor/alphatab/font/", useWorkers: false },
      display: { staveProfile: alphaTab.StaveProfile.Tab, scale: 0.95, resources: SHEET_DARK },
      // alphaTab's own player: plays the written tab at ONE steady tempo with a guitar soundfont + a cursor on the sheet
      player: {
        enablePlayer: true, enableCursor: true, enableUserInteraction: true,
        soundFont: "vendor/alphatab/soundfont/sonivox.sf2",
        outputMode: alphaTab.PlayerOutputMode?.WebAudioScriptProcessor ?? 1,  // no extra worklet file needed
      },
    });
    at.playerStateChanged.on((e) => {  // 0 = paused/stopped (incl. the end of the song), 1 = playing
      if (mode === "sheet" && e.state === 0 && playing) { playing = false; mode = null; setPlayIcon(false); }
    });
    at.playerPositionChanged.on((e) => {  // alphaTab playing: tick -> beat -> recording seconds, for the fretboard
      if (mode !== "sheet") return;
      const t = timeAtBeat(e.currentTick / 960);
      if (t != null) { sheetTime = t; showLive(t); $("time").textContent = fmt(t); }
    });
    // rhythm stems under the fret numbers (the point of this view); no loudness marks (we don't detect dynamics)
    at.settings.notation.rhythmMode = alphaTab.TabRhythmMode?.ShowWithBars ?? 2;
    at.settings.notation.elements.set(alphaTab.NotationElement.EffectDynamics, false);
    // Inter for every text alphaTab draws (title, effects, fret numbers) instead of its Georgia/Arial defaults
    const res = at.settings.display.resources, inter = (f) => new f.constructor("Inter, sans-serif", f.size, f.style, f.weight);
    for (const [k, f] of res.elementFonts) res.elementFonts.set(k, inter(f));
    if (res.tablatureFont) res.tablatureFont = inter(res.tablatureFont);
    at.updateSettings();
    at.renderFinished.on(() => {
      collectSheetBeats();
      if (!$("sheetCursor")) { const c = document.createElement("div"); c.id = "sheetCursor"; c.className = "sheet-cursor hidden"; $("sheet").appendChild(c); }
    });
  }
  at.tex(data.alphatex);
}
function setPart(p) {
  stop();
  part = data.texes && data.texes[p] ? p : "both";
  $("part").querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.v === part));
  data.alphatex = (data.texes && data.texes[part]) || data.alphatex;
  if (at) at.tex(data.alphatex);
  draw();
  liveKey = "";
  showLive(position());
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

$("pdf").addEventListener("click", () => {
  if (at && at.score) at.print(undefined, { display: { resources: SHEET_PRINT } });  // a print-ready page; "Save as PDF" in the dialog
});

// ---------- tab drawing ----------
function showResult() {
  $("result").classList.remove("hidden");
  $("check").classList.remove("hidden");
  $("legend").classList.add("hidden");
  $("stats").innerHTML = `<p class="empty">Paste the real tab to score it.</p>`;
  $("meta").textContent = `${data.full_song ? "Full song · " : ""}${data.quality === "best" ? "Best" : "Fast"} · capo ${data.capo || "none"}` + (data.bpm ? ` · ~${data.bpm} BPM` : "");
  $("audio").src = data.audio;
  $("videoBox").classList.toggle("hidden", !data.video);
  $("stage").classList.toggle("with-video", !!data.video);
  if (data.video) { video.src = data.video; video.muted = false; } else video.removeAttribute("src");
  pos = 0;
  drawLiveNeck();
  // Parts switch only when the song really has both strums and single-note lines
  $("partBox").classList.toggle("hidden", !(data.texes && Object.keys(data.texes).length > 1));
  part = "both";
  $("part").querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.v === "both"));
  renderSheet();
  setView(data.alphatex ? segValue("view") : "timeline");
  const last = data.notes.length ? data.notes[data.notes.length - 1].t : 0;
  duration = last + 1;
  media().onloadedmetadata = () => { duration = Math.max(duration, media().duration || 0); draw(); };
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
    for (const c of data.chords || []) {  // chord names above the strings, where each chord starts
      const ct = snap ? c.ts : c.ts;  // shortcut: chord times are always the snapped ones (no raw time for a chord)
      if (inRow(ct)) svg += `<text class="chord-label" x="${xOf(ct, r) - 4}" y="${TOP - 18}">${c.name}</text>`;
    }
    for (let s = 5; s >= 0; s--) {
      const y = TOP + (5 - s) * GAP;
      svg += `<text class="s-name" x="12" y="${y + 4}">${NAMES[s]}</text><line class="s-line" x1="${LEFT}" y1="${y}" x2="${W - 6}" y2="${y}" stroke-width="${STRING_W[s]}"/>`;
    }
    for (const n of shown()) {
      if (T(n) < r * SEC_PER_ROW || T(n) >= (r + 1) * SEC_PER_ROW) continue;
      const lab = labels[n.i];
      let title = n.hit ? "percussive hit (slap)" : `${noteName(n.midi + data.capo)} · ${NAMES[n.string]} string, fret ${n.fret}`;
      if (lab && lab.status === "wrong") title += ` · real tab: ${NAMES[lab.expected[0]]} string, fret ${lab.expected[1]}`;
      if (lab && lab.status === "extra") title += " · not in the real tab";
      if (n.legato) title += n.legato === "h" ? " · hammer-on (don't pick it)" : " · pull-off (don't pick it)";
      const x = xOf(T(n), r), y = TOP + (5 - n.string) * GAP;
      svg += `<g class="note ${n.hit ? "hit" : lab ? lab.status : ""}" data-i="${n.i}"><title>${title}</title>`
        + `<circle cx="${x}" cy="${y}" r="10"/><text x="${x}" y="${y + 0.5}">${n.fret}</text></g>`
        + (n.legato ? `<text class="legato" x="${x - 13}" y="${y - 12}">${n.legato}</text>` : "");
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

// ---------- playback: the recording (or your video), or our tab on a synthesized guitar ----------
const audio = $("audio"), video = $("video");
let ctx = null, synthNodes = [], synthStart = 0, synthFrom = 0, playing = false, pos = 0, loop = null, lastRow = -1;
// which player is running right now: "sheet" (alphaTab), "audio" (the recording/video) or "synth" (timeline synth).
// Remembered at play() time: the Recording/Our tab buttons flip BEFORE stop() runs, so stop() can't ask them.
let mode = null;
const pluckCache = {};

function speed() { return parseFloat($("speed").value); }
function source() { return segValue("source"); }
function media() { return data && data.video ? video : audio; }  // the recording: the video if you uploaded one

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
  const sr = ctx.sampleRate, f = 440 * 2 ** ((midi - 69) / 12), N = Math.round(sr / f), len = Math.floor(sr * 2.5);
  const buf = ctx.createBuffer(1, len, sr), d = buf.getChannelData(0), ring = new Float32Array(N);
  for (let k = 0, lp = 0; k < N; k++) ring[k] = lp = 0.5 * lp + 0.5 * (Math.random() * 2 - 1);  // softer pick: smoothed noise
  const P = Math.max(1, Math.round(N * 0.13)), first = ring.slice();  // picked ~1/8 of the way from the bridge
  for (let k = 0; k < N; k++) ring[k] = first[k] - first[(k + N - P) % N];
  const t60 = 4.5 - 3 * Math.min(1, (midi - 40) / 40);  // low strings ring ~4.5 s, high ones ~1.5 s
  const loss = 10 ** (-3 / (f * t60));
  for (let k = 0, j = 0; k < len; k++) {
    const a = ring[j], b = ring[(j + 1) % N];
    d[k] = a * (k > len - 2000 ? (len - k) / 2000 : 1);
    ring[j] = loss * 0.5 * (a + b);
    j = (j + 1) % N;
  }
  return (pluckCache[midi] = buf);
}

const STRUM_STEP = 0.014;  // s between strings in a strum (real strums sweep 6 strings in ~50-100 ms)
function strumTimes(notes) {
  // notes the server marked "d"/"u" (direction read from the timing) -> Map(note -> {t, gain}): evenly swept in
  // that direction from the strum's first note; up strums a bit lighter, like a real wrist
  const out = new Map(), marked = notes.filter(n => n.dir).sort((a, b) => T(a) - T(b));
  for (let k = 0; k < marked.length;) {
    let j = k;
    while (j + 1 < marked.length && T(marked[j + 1]) - T(marked[k]) <= 0.08 && marked[j + 1].dir === marked[k].dir) j++;
    const group = marked.slice(k, j + 1), down = group[0].dir === "d", t0 = T(group[0]);  // earliest note
    group.sort((a, b) => down ? a.string - b.string : b.string - a.string);
    group.forEach((n, i) => out.set(n, { t: t0 + i * STRUM_STEP, gain: (down ? 0.24 : 0.17) * (1 - 0.05 * i) }));
    k = j + 1;
  }
  return out;
}

let bodyIn = null;
function guitarBody() {  // where every synth note goes: wooden-body resonances + a little room, so it's not a bare beep
  if (bodyIn) return bodyIn;
  bodyIn = ctx.createGain();
  let node = bodyIn;
  for (const [freq, gain, q] of [[100, 6, 1.2], [210, 4, 1.5], [420, 2, 2], [3000, -3, 0.7]]) {
    const bq = ctx.createBiquadFilter();
    bq.type = "peaking"; bq.frequency.value = freq; bq.gain.value = gain; bq.Q.value = q;
    node = node.connect(bq);
  }
  const top = ctx.createBiquadFilter();
  top.type = "lowpass"; top.frequency.value = 6000;
  node = node.connect(top);
  const room = ctx.createConvolver(), sr = ctx.sampleRate, ir = ctx.createBuffer(2, sr, sr), wet = ctx.createGain();
  for (let c = 0; c < 2; c++) { const x = ir.getChannelData(c); for (let k = 0; k < sr; k++) x[k] = (Math.random() * 2 - 1) * Math.exp(-k / (sr * 0.18)); }
  room.buffer = ir; wet.gain.value = 0.12;
  node.connect(ctx.destination);
  node.connect(room).connect(wet).connect(ctx.destination);
  return bodyIn;
}

// Sheet view + "Our tab" = alphaTab's player (steady tempo). Everything else = the players below.
function sheetSynth() { return at && segValue("view") === "sheet" && source() === "synth"; }

// recording seconds <-> beat position (beats_used from the server; between beats: straight line)
function beatAt(t) {
  const b = data && data.beats_used;
  if (!b || b.length < 2) return null;
  let i = 0;
  while (i < b.length - 2 && b[i + 1] <= t) i++;
  return i + (t - b[i]) / (b[i + 1] - b[i]);
}
function timeAtBeat(x) {
  const b = data && data.beats_used;
  if (!b || b.length < 2) return null;
  const i = Math.max(0, Math.min(b.length - 2, Math.floor(x)));
  return b[i] + (x - i) * (b[i + 1] - b[i]);
}

let sheetTime = 0;  // where alphaTab's player is, in recording seconds (from its tick position)
function position() {
  if (!playing) return pos;
  if (mode === "sheet") return sheetTime;
  return mode === "audio" ? media().currentTime : synthFrom + (ctx.currentTime - synthStart) * speed();
}

function play() {
  if (!data) return;
  if (sheetSynth()) {
    mode = "sheet";
    $("sheetCursor")?.classList.add("hidden");  // alphaTab draws its own cursor while its player runs
    at.playbackSpeed = speed();
    at.play();
    playing = true;
    setPlayIcon(true);
    return;
  }
  const from = loop && (pos < loop[0] || pos >= loop[1]) ? loop[0] : pos;
  if (source() === "audio") {
    mode = "audio";
    const m = media();
    m.muted = false;
    m.playbackRate = speed();
    m.currentTime = from;
    m.play();
  } else {
    mode = "synth";
    ctx = ctx || new AudioContext();
    const end = loop ? loop[1] : Infinity;
    synthStart = ctx.currentTime + 0.05;
    synthFrom = from;
    const onString = {};  // the note still ringing on each string: a new note on that string stops it, like a real guitar
    const strumAt = strumTimes(shown());
    for (const n of [...shown()].sort((a, b) => T(a) - T(b))) {
      if (T(n) < from || T(n) >= end) continue;
      const st = strumAt.get(n);  // strummed: the pick sweeps the strings one after another
      const src = ctx.createBufferSource(), g = ctx.createGain();
      const when = synthStart + ((st ? st.t : T(n)) - from) / speed();
      src.buffer = n.hit ? thump() : pluck(n.midi + data.capo);
      g.gain.value = n.legato ? 0.17 : st ? st.gain : 0.25;  // hammer-on / pull-off: softer, no pick
      src.connect(g).connect(guitarBody());
      src.start(when, n.legato ? 0.012 : 0);  // skipping the first 12 ms drops the noisy pick attack
      if (!n.hit) {
        const old = onString[n.string];
        if (old) { old.g.gain.setTargetAtTime(0, when, 0.012); old.src.stop(when + 0.1); }
        onString[n.string] = { src, g };
      }
      synthNodes.push(src);
    }
    if (data.video) {  // your video plays along, silent, so you can watch your hands against our tab
      video.muted = true;
      video.playbackRate = speed();
      video.currentTime = from;
      video.play();
    }
  }
  playing = true;
  setPlayIcon(true);
}

// the sheet's beats in time order, with where alphaTab drew them (rebuilt after every render)
let sheetBeats = [];
function collectSheetBeats() {
  sheetBeats = [];
  const bars = at && at.score ? at.score.tracks[0].staves[0].bars : [];
  for (const bar of bars) for (const b of bar.voices[0].beats) sheetBeats.push(b);
  sheetBeats.sort((a, b) => a.absolutePlaybackStart - b.absolutePlaybackStart);
}
function sheetCursor(tick) {
  const el = $("sheetCursor");
  if (!el || !sheetBeats.length) return;
  let k = 0;
  while (k < sheetBeats.length - 1 && sheetBeats[k + 1].absolutePlaybackStart <= tick) k++;
  const bb = at.renderer.boundsLookup && at.renderer.boundsLookup.findBeat(sheetBeats[k]);
  if (!bb) return;
  const bar = bb.barBounds.masterBarBounds.realBounds, surf = $("sheet").querySelector(".at-surface");
  el.style.left = (surf.offsetLeft + bb.visualBounds.x + bb.visualBounds.w / 2 - 1) + "px";
  el.style.top = (surf.offsetTop + bar.y) + "px";
  el.style.height = bar.h + "px";
  el.classList.remove("hidden");
}

function stop() {
  if (playing && mode !== "sheet") pos = position();
  if (at) at.pause();
  audio.pause();
  video.pause();
  synthNodes.forEach((s) => { try { s.stop(); } catch (e) {} });
  synthNodes = [];
  playing = false;
  mode = null;
  setPlayIcon(false);
}

function seek(t) {
  const was = playing;
  stop();
  pos = t;
  if (loop && (t < loop[0] || t >= loop[1])) setLoop(false);
  if (data.video) video.currentTime = t;  // show that moment in your video
  if (at && segValue("view") === "sheet") { const x = beatAt(t); if (x != null) sheetCursor(Math.max(0, x * 960)); }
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
  if (segValue("view") === "timeline" && r !== lastRow && rows[r]) { rows[r].div.scrollIntoView({ block: "nearest", behavior: "smooth" }); lastRow = r; }
  $("time").textContent = fmt(t);
  // light up notes sounding right now
  document.querySelectorAll(".note.lit").forEach((el) => el.classList.remove("lit"));
  if (playing) for (const n of shown()) if (T(n) <= t && t - T(n) < 0.18) document.querySelector(`.note[data-i="${n.i}"]`)?.classList.add("lit");
  showLive(t);
}

let lastSheetSync = 0;
(function frame(now) {
  if (playing && mode !== "sheet") {
    let t = position();
    if (loop && t >= loop[1]) { stop(); pos = loop[0]; play(); t = loop[0]; }
    else if (t >= duration) { stop(); pos = 0; t = 0; }
    showCursor(t);
    // Sheet view + Recording: our own cursor on the sheet follows the recording (alphaTab's only follows its player)
    if (at && segValue("view") === "sheet" && now - lastSheetSync > 50) {
      const x = beatAt(t);
      if (x != null) { sheetCursor(Math.max(0, x * 960)); lastSheetSync = now; }  // alphaTab: 960 ticks per beat
    }
  }
  requestAnimationFrame(frame);
})(0);
for (const m of [audio, video]) m.addEventListener("ended", () => { if (!loop && mode === "audio") { stop(); pos = 0; showCursor(0); } });

// ---------- live fretboard: the notes ringing right now, as finger dots (+ the chord name) ----------
const LIVE_FRETS = 15, HOLD = 1.2;  // show frets 0-15; a note stays lit for HOLD s or until its string plays again
let liveKey = "";
function liveGeometry() {
  const svg = $("liveNeck"), W = svg.clientWidth || 600, H = svg.clientHeight || 150;
  const nut = 52, L = (W - nut - 8) / (1 - 2 ** (-LIVE_FRETS / 12));  // left of the nut: string names + open-string rings
  const fx = (n) => nut + L * (1 - 2 ** (-n / 12));  // real fret spacing: frets get closer up the neck
  const sy = (s) => 14 + (H - 28) * (5 - s) / 5;
  return { svg, W, H, nut, fx, sy };
}
function drawLiveNeck() {
  const { svg, W, H, nut, fx, sy } = liveGeometry();
  let g = `<rect x="${nut}" y="4" width="${W - nut - 4}" height="${H - 8}" rx="6" fill="#142139"/>`;  // board
  g += `<rect x="${nut - 5}" y="2" width="4" height="${H - 4}" rx="2" fill="#a3b1c6"/>`;  // nut
  for (const n of [3, 5, 7, 9, 15]) if (n <= LIVE_FRETS) g += `<circle cx="${(fx(n - 1) + fx(n)) / 2}" cy="${H / 2}" r="3.5" fill="#25344f"/>`;
  for (const dy of [-0.22, 0.22]) g += `<circle cx="${(fx(11) + fx(12)) / 2}" cy="${H * (0.5 + dy)}" r="3.5" fill="#25344f"/>`;
  for (let n = 1; n <= LIVE_FRETS; n++) {
    g += `<line x1="${fx(n)}" y1="4" x2="${fx(n)}" y2="${H - 4}" stroke="#2c3d5a" stroke-width="1.5"/>`;
    if ([3, 5, 7, 9, 12, 15].includes(n)) g += `<text x="${(fx(n - 1) + fx(n)) / 2}" y="${H}" fill="#7d8ca3" font-size="9" font-family="JetBrains Mono, monospace" text-anchor="middle">${n}</text>`;
  }
  for (let s = 0; s < 6; s++) g += `<line x1="${nut - 5}" y1="${sy(s)}" x2="${W - 4}" y2="${sy(s)}" stroke="#8d9bb2" stroke-width="${STRING_W[s]}" opacity=".7"/>`
    + `<text x="4" y="${sy(s) + 4}" fill="#7d8ca3" font-size="11" font-weight="500" font-family="JetBrains Mono, monospace">${NAMES[s]}</text>`;
  g += `<g id="liveDots"></g>`;
  svg.innerHTML = g;
  liveKey = "";
}
function showLive(t) {
  if (!data) return;
  // ringing notes: started before t, less than HOLD ago, and their string hasn't been played again since
  const ringing = {};
  for (const n of shown()) {
    if (n.hit || T(n) > t + 0.02 || t - T(n) > HOLD) continue;
    if (!ringing[n.string] || T(n) >= T(ringing[n.string])) ringing[n.string] = n;
  }
  const key = Object.values(ringing).map((n) => n.i).sort().join(",");
  // chord name now / next
  const ch = (data.chords || []).filter((c) => (snap ? c.ts : c.ts) <= t + 0.02);
  const cur = ch.length ? ch[ch.length - 1].name : (data.chords && data.chords[0] ? "" : "");
  const nxt = (data.chords || []).find((c) => c.ts > t + 0.02);
  $("chordNow").textContent = cur;
  $("chordNext").textContent = nxt ? `next: ${nxt.name}` : "";
  if (key === liveKey) return;
  liveKey = key;
  const { fx, sy, nut } = liveGeometry(), dots = $("liveDots");
  if (!dots) return;
  let g = "";
  for (const n of Object.values(ringing)) {
    const age = Math.max(0, t - T(n)), op = Math.max(0.35, 1 - age / HOLD);
    const x = n.fret === 0 ? nut - 16 : (fx(n.fret - 1) + fx(n.fret)) / 2, y = sy(n.string);
    g += n.fret === 0
      ? `<circle cx="${x}" cy="${y}" r="8" fill="none" stroke="#f1b24a" stroke-width="2" opacity="${op}"/>`
      : `<g opacity="${op}"><circle cx="${x}" cy="${y}" r="10" fill="#f1b24a"/>`
        + `<text x="${x}" y="${y + 0.5}" fill="#1d1405" font-size="11" font-weight="600" font-family="JetBrains Mono, monospace" text-anchor="middle" dominant-baseline="central">${n.fret}</text></g>`;
  }
  dots.innerHTML = g;
}
window.addEventListener("resize", () => { if (data) { drawLiveNeck(); showLive(position()); } });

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
