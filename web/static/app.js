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
for (let c = 1; c <= 7; c++) capoSel.add(new Option(`a capo on fret ${c}`, c));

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
// tell screen readers which option is on, not only sighted people
function pressed(box) { box.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.classList.contains("on"))); }
for (const seg of document.querySelectorAll(".seg")) {
  pressed(seg);
  new MutationObserver(() => { slide(seg); pressed(seg); }).observe(seg, { subtree: true, attributeFilter: ["class"] });
  new ResizeObserver(() => slide(seg)).observe(seg);  // also fires when a hidden toolbar first shows
}

// the flower turns only while the tab is being made: motion means "working"
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const flower = document.querySelector(".flower");
let spin = null;
let strumming = null;
function busy(on) {
  document.body.classList.toggle("busy", on);
  clearInterval(strumming);
  if (on) { strumGuitar(); strumming = setInterval(strumGuitar, 1600); }  // the guitar plays while we listen
  if (still) return;
  if (on) spin = flower.animate([{ transform: "rotate(0deg)" }, { transform: "rotate(360deg)" }], { duration: 2400, iterations: Infinity });
  else if (spin) { spin.cancel(); spin = null; }
}

const drop = $("drop");
function pick(file) {
  selectedFile = file;
  if (!file || !file.recorded) $("preview").classList.add("hidden");
  $("dropText").textContent = file ? file.name : "Drop a recording here";
  drop.classList.toggle("has", !!file);
  if (file) strumGuitar();  // got it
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

// "From" and "to" take what people type: 1:05, 1.05 or just 65 -> "m:ss" for the server ("" = not set)
function clock(id) {
  const [, m, sec] = $(id + "At").value.trim().match(/^(?:(\d{1,3})[:.])?(\d{1,4})$/) || [];
  if (!sec) return "";
  const t = (+m || 0) * 60 + +sec;
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}
for (const id of ["start", "end"]) $(id + "At").addEventListener("change", (e) => {
  const bad = e.target.value.trim() && !clock(id);
  e.target.setAttribute("aria-invalid", !!bad);
  if (bad) setStatus("Write the time like 1:05.", true); else { e.target.value = clock(id); setStatus(""); }
});

function setStatus(text, error = false) {
  $("status").textContent = text;
  $("status").classList.toggle("error", error);
  $("url").setAttribute("aria-invalid", error);
}

$("go").addEventListener("click", async () => {
  if (!selectedFile && !$("url").value.trim()) {
    setStatus("Drop a file or paste a YouTube link first.", true);
    return $("url").focus();
  }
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
  // the sentence is read out once; the seconds are hidden from screen readers so they aren't read out every second
  setStatus($("fullSong").checked ? "Separating the guitar, then picking strings. A couple of minutes." : "Listening and picking strings. About a minute.");
  const clockEl = document.createElement("span");
  clockEl.setAttribute("aria-hidden", "true");
  $("status").append(clockEl);
  const tick = () => { clockEl.textContent = ` ${fmt((Date.now() - t0) / 1000)}`; };
  tick();
  const timer = setInterval(tick, 1000);
  try {
    const r = await fetch("/api/transcribe", { method: "POST", body: form });
    const body = await r.json();
    if (!r.ok) throw new Error(body.detail || "Something went wrong.");
    data = body;
    labels = {};
    setStatus("");
    showResult();
    glide($("page"));
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    clearInterval(timer);
    $("go").disabled = false;
    busy(false);
  }
});

// One page: the form on top, a tab right below it. The example (a finished result saved as a file, tools/make_example.py,
// so it works without the listening models) is there from the start; your own tab takes its place.
async function loadExample() {
  if (data) return;
  try {
    const r = await fetch("example/greensleeves.json");
    if (!r.ok) throw new Error(r.status);
    const example = await r.json();
    if (data) return;  // your own tab got here first
    data = example;
    labels = example.labels || {};
    showResult();
  } catch (e) { console.warn("Couldn't load the example:", e); if (!data) { $("page").classList.add("hidden"); $("cue").classList.add("hidden"); } }
}
addEventListener("load", () => setTimeout(loadExample, 600));  // the form and the guitar go first
const glide = (el) => el.scrollIntoView({ behavior: still ? "auto" : "smooth" });
$("cue").addEventListener("click", (e) => { e.preventDefault(); glide($("page")); });
$("again").addEventListener("click", () => { stop(); glide($("start")); });
const atForm = () => $("start").getBoundingClientRect().bottom > innerHeight / 2;  // is the form what you're looking at?

// ---------- sheet view: a real tab with rhythm, drawn by alphaTab from the server's alphaTex ----------
function setPlayIcon(on) {  // pause bars while playing, a triangle otherwise
  $("play").innerHTML = on ? '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2.5 1.5h3.2v11H2.5zM8.3 1.5h3.2v11H8.3z"/></svg>' : '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M3 1.5v11l9.5-5.5z"/></svg>';
  $("play").setAttribute("aria-label", on ? "Pause" : "Play");
}

// sheet colours: navy ink on cream paper; PDF/print goes to black on white
const SHEET_PAPER = { mainGlyphColor: "#14213d", secondaryGlyphColor: "#4a5876", scoreInfoColor: "#14213d",
  staffLineColor: "#a89f8b", barSeparatorColor: "#6b6757", barNumberColor: "#6a6048" };
const SHEET_PRINT = { mainGlyphColor: "#000000", secondaryGlyphColor: "#666666", scoreInfoColor: "#000000",
  staffLineColor: "#a5a5a5", barSeparatorColor: "#222222", barNumberColor: "#c80000" };
let at = null;
function renderSheet() {
  $("gp").disabled = $("pdf").disabled = !data.alphatex;
  if (!data.alphatex) return;
  if (!at) {
    at = new alphaTab.AlphaTabApi($("sheet"), {
      core: { fontDirectory: "vendor/alphatab/font/", useWorkers: false },
      display: { staveProfile: alphaTab.StaveProfile.Tab, scale: innerWidth < 640 ? 0.95 : 1.1, resources: SHEET_PAPER },
      // alphaTab's own player: plays the written tab at ONE steady tempo with a guitar soundfont + a cursor on the sheet
      player: {
        enablePlayer: true, enableCursor: true, enableUserInteraction: true,
        soundFont: "vendor/alphatab/soundfont/sonivox.sf2",
        scrollMode: alphaTab.ScrollMode?.Off ?? 0,  // follow() scrolls: it knows about the fretboard and player bars
        outputMode: alphaTab.PlayerOutputMode?.WebAudioScriptProcessor ?? 1,  // no extra worklet file needed
      },
    });
    at.playerStateChanged.on((e) => {  // 0 = paused/stopped (incl. the end of the song), 1 = playing
      if (mode === "sheet" && e.state === 0 && playing) { playing = false; mode = null; setPlayIcon(false); }
    });
    at.playerPositionChanged.on((e) => {  // alphaTab playing: tick -> beat -> recording seconds, for the fretboard
      if (mode !== "sheet") return;
      const t = timeAtBeat(e.currentTick / 960);
      if (t != null) { sheetTime = t; showLive(t); setTime(t); }
      follow(sheetBar(e.currentTick));
    });
    at.beatMouseDown.on((b) => { const t = timeAtBeat(b.absolutePlaybackStart / 960); if (t != null) seek(t); });  // click a note: go there
    // rhythm stems under the fret numbers (the point of this view); no loudness marks (we don't detect dynamics)
    at.settings.notation.rhythmMode = alphaTab.TabRhythmMode?.ShowWithBars ?? 2;
    at.settings.notation.elements.set(alphaTab.NotationElement.EffectDynamics, false);
    // our font for every text alphaTab draws (title, effects, fret numbers) instead of its Georgia/Arial defaults
    const res = at.settings.display.resources, inter = (f) => new f.constructor("Figtree, sans-serif", f.size * 1.12, alphaTab.model.FontStyle?.Plain ?? 0, f.weight);
    for (const [k, f] of res.elementFonts) res.elementFonts.set(k, inter(f));
    if (res.tablatureFont) res.tablatureFont = inter(res.tablatureFont);
    at.settings.notation.elements.set(alphaTab.NotationElement.ScoreTitle, false);  // the page already shows it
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
  $("notesBox").classList.toggle("hidden", v !== "sheet");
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
  if (!at || !at.score) return;
  const shown = at.settings.notation.elements;
  shown.set(alphaTab.NotationElement.ScoreTitle, true);  // the PDF has no page around it, so it needs the title
  at.print(undefined, { display: { resources: SHEET_PRINT } });  // a print-ready page; "Save as PDF" in the dialog
  shown.set(alphaTab.NotationElement.ScoreTitle, false);
});

// ---------- tab drawing ----------
function showResult() {
  stop();
  $("page").classList.remove("waiting", "hidden");
  $("page").classList.toggle("sample", !!data.example);
  $("cue").classList.remove("hidden");
  $("cueText").textContent = data.example ? "Scroll down for an example" : "Your tab is below";
  $("title").textContent = data.title || "Your tab";
  $("legend").classList.add("hidden");
  $("stats").innerHTML = `<p class="empty">Paste the real tab on the left. You'll see how many notes were heard, and how many landed on the right string and fret.</p>`;
  $("meta").textContent = [data.example && (data.about || "Example, played by a synthesized guitar"), data.full_song && "Guitar separated from the band",
    data.capo ? `Capo ${data.capo}` : !data.about && "No capo", data.bpm && `about ${data.bpm} BPM`, !data.about && `${data.notes.length} notes`].filter(Boolean).join(" · ");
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
  setTime(0);
  showLive(0);
  renderSheet();
  setView(data.alphatex ? segValue("view") : "timeline");
  const last = data.notes.length ? data.notes[data.notes.length - 1].t : 0;
  duration = last + 1;
  media().onloadedmetadata = () => { duration = Math.max(duration, media().duration || 0); draw(); };
  draw();
}

let rows = [];
function draw() {
  const box = $("tab");
  box.innerHTML = "";
  rows = [];
  const pad = getComputedStyle(box), W = box.clientWidth - parseFloat(pad.paddingLeft) - parseFloat(pad.paddingRight);
  $("total").textContent = fmt(duration);
  $("seek").max = duration;
  if (W < 100) return;  // hidden: drawn when the timeline is opened
  const H = TOP + GAP * 5 + 24;
  const nRows = Math.max(1, Math.ceil((duration - 0.3) / SEC_PER_ROW));  // a clip of 10.02 s shouldn't get an empty 3rd line
  const xOf = (t, r) => LEFT + 8 + ((t - r * SEC_PER_ROW) / SEC_PER_ROW) * (W - LEFT - 20);
  for (let r = 0; r < nRows; r++) {
    const div = document.createElement("div");
    div.className = "row";
    let svg = `<svg role="img" aria-label="Tab line ${r + 1} of ${nRows}" viewBox="0 0 ${W} ${H}" height="${H}">`;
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
      if (inRow(ct)) svg += `<text class="chord-label" x="${xOf(ct, r) > W - 60 ? W - 8 : xOf(ct, r) - 4}" text-anchor="${xOf(ct, r) > W - 60 ? "end" : "start"}" y="${TOP - 18}">${c.name}</text>`;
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
        + (lab && lab.status === "wrong" ? `<rect x="${x - 9.5}" y="${y - 9.5}" width="19" height="19" rx="4"/>` : `<circle cx="${x}" cy="${y}" r="10"/>`)  // a square, so it doesn't rely on red vs green
        + `<text x="${x}" y="${y + 0.5}">${n.fret}</text></g>`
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

// ---------- the form is a panel over the wall: drag its edge to slide it either way ----------
const NARROW = matchMedia("(max-width: 860px)");  // phones stack the two instead
const SPLIT = 11 / 21;  // where it starts, as a share of the window
let split = SPLIT, gliding = 0, keepFlower = null;
function layoutPanel() {
  const w = $("start").clientWidth, x = split * w, min = Math.min(440, w * .5);
  if (!w) return;
  $("panel").style.width = NARROW.matches ? "" : `${Math.max(min, x)}px`;
  $("panel").style.transform = NARROW.matches ? "" : `translateX(${Math.min(0, x - min)}px)`;  // too narrow to read: slide away, don't squash
  $("panel").inert = !NARROW.matches && x < 1;
  $("grip").style.left = `${x}px`;
  $("grip").classList.toggle("end", split > .99);
  $("grip").setAttribute("aria-valuenow", Math.round(split * 100));
  guitar3d?.setLeft(NARROW.matches ? 0 : x);
  keepFlower?.(NARROW.matches ? w : x);
}
function slideTo(to) {  // glide to a resting place; the guitar gets a strum when it has the wall to itself
  cancelAnimationFrame(gliding);
  const from = split, t0 = performance.now(), ms = still ? 1 : 420;
  const step = (t) => {
    const k = Math.min(1, Math.max(0, (t - t0) / ms));
    split = from + (to - from) * (1 - (1 - k) ** 4);
    layoutPanel();
    if (k < 1) gliding = requestAnimationFrame(step);
    else if (to === 0 && from > 0) strumGuitar();
  };
  gliding = requestAnimationFrame(step);
}
function settle() {  // let go: near an edge it tucks away, otherwise it stops where the form still fits
  const w = $("start").clientWidth, min = Math.min(440, w * .5) / w;
  slideTo(split < min * .6 ? 0 : split < min ? min : split > .88 ? 1 : split);
}
$("grip").addEventListener("pointerdown", (e) => {
  e.preventDefault();
  $("grip").setPointerCapture(e.pointerId);
  cancelAnimationFrame(gliding);
  const off = e.clientX - split * innerWidth, x0 = e.clientX;
  let moved = false;
  document.body.classList.add("sliding");
  const move = (m) => { moved ||= Math.abs(m.clientX - x0) > 3; split = Math.min(1, Math.max(0, (m.clientX - off) / $("start").clientWidth)); layoutPanel(); };
  const up = () => {
    $("grip").removeEventListener("pointermove", move);
    document.body.classList.remove("sliding");
    if (moved) settle(); else if (split < .01 || split > .99) slideTo(SPLIT);  // a click brings a tucked-away panel back
  };
  $("grip").addEventListener("pointermove", move);
  $("grip").addEventListener("lostpointercapture", up, { once: true });
});
$("grip").addEventListener("dblclick", () => slideTo(SPLIT));
$("grip").addEventListener("keydown", (e) => {
  const to = { ArrowLeft: split - .1, ArrowRight: split + .1, Home: 0, End: 1, Enter: SPLIT }[e.key];
  if (to === undefined) return;
  e.preventDefault();
  const min = Math.min(440, innerWidth * .5) / innerWidth;
  slideTo(to < min - .001 ? (e.key === "ArrowRight" ? min : 0) : Math.min(1, to));
});
new ResizeObserver(layoutPanel).observe($("start"));

// ---------- the start page's guitar (guitar3d.js): follows the cursor, drag to spin it, click a string to hear it ----------
const OPEN = [40, 45, 50, 55, 59, 64];
let guitar3d = null;
function strumGuitar() { for (let s = 0; s < 6; s++) setTimeout(() => guitar3d?.pluck(s), s * 35); }
import("./guitar3d.js?v=12").then(({ mountGuitar }) => {
  guitar3d = mountGuitar($("guitar"), { still, onPluck(s) {
    ctx = ctx || new AudioContext();
    const src = ctx.createBufferSource(), vol = ctx.createGain();
    src.buffer = pluck(OPEN[s]);
    vol.gain.value = 0.3;
    src.connect(vol).connect(guitarBody());
    src.start();
  } });
  layoutPanel();
  $("guitar").classList.add("ready");
}).catch((e) => { console.warn("3D guitar unavailable, showing the picture instead:", e); $("guitar").classList.add("flat"); });

// ---------- a puakenikeni that tags along behind the cursor, but only on the form's side: over the guitar it follows up and down. Stop, reach for it, and a page from a botany book opens. ----------
{
  const flower = $("pua"), book = $("book"), LEASH = 64;  // px it keeps from the cursor
  const at = { x: 0, y: 0, a: 0 }, goal = { x: 0, y: 0 };
  let raf = 0, last = 0, met = false, edge = Infinity;  // edge = as far right as it may go
  const place = () => { flower.style.transform = `translate(${at.x}px, ${at.y}px) rotate(${at.a}deg)`; };
  const wake = () => { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } };
  const fence = (x) => Math.min(edge, Math.max(36, x));
  keepFlower = (side) => {  // the panel's edge moved: push the flower along with it
    edge = side < 1 ? -60 : side - 26;  // petals just touch the edge
    flower.inert = side < 1;
    flower.style.left = met ? "" : `${side - 84}px`;
    if (met) { goal.x = fence(goal.x); at.x = Math.min(at.x, edge); place(); wake(); }
  };
  const frame = (t) => {
    const dt = Math.min(.05, (t - last) / 1000), k = 1 - Math.exp(-7 * dt), dx = (goal.x - at.x) * k, dy = (goal.y - at.y) * k;
    last = t; at.x += dx; at.y += dy; at.a += (dx + dy * .3) * .9;  // rolls the way it drifts
    place();
    const moving = Math.hypot(goal.x - at.x, goal.y - at.y) > .4;
    flower.classList.toggle("moving", Math.hypot(dx, dy) / dt > 260);  // on the run it never gets in the way of a click
    raf = moving ? requestAnimationFrame(frame) : 0;
  };
  const under = (y) => Math.min(y, $("start").getBoundingClientRect().bottom - $("grip").parentElement.offsetHeight + $("grip").offsetHeight - 30);  // it stays with the form when you scroll down
  addEventListener("scroll", () => { if (met && !book.open) { goal.y = under(goal.y); at.y = under(at.y); place(); wake(); } }, { passive: true });
  addEventListener("pointermove", (e) => {
    if (still || e.pointerType === "touch" || book.open || !$("start").clientWidth) return;
    if (!met) { met = true; const r = flower.getBoundingClientRect(); at.x = goal.x = r.x + r.width / 2; at.y = goal.y = r.y + r.height / 2; flower.style.left = ""; flower.classList.add("free"); }
    if (e.clientX > edge + 26) { goal.x = edge; goal.y = under(e.clientY); return wake(); }  // you're at the guitar: wait at the edge, level with you
    const dx = e.clientX - goal.x, dy = e.clientY - goal.y, d = Math.hypot(dx, dy);
    if (d <= LEASH) return;  // close enough to touch: it waits for you
    goal.x = fence(e.clientX - dx / d * LEASH); goal.y = under(e.clientY - dy / d * LEASH);
    wake();
  });
  flower.addEventListener("click", async () => {
    if (!$("pages").children.length) {
      try {
        const r = await fetch("puakenikeni/page.html?v=3");
        if (!r.ok) throw new Error(r.status);
        $("pages").innerHTML = await r.text();
      } catch { return; }
    }
    goal.x = at.x; goal.y = at.y;
    book.showModal();
    book.scrollTop = 0;
  });
  $("shut").addEventListener("click", () => book.close());
  book.addEventListener("click", (e) => { if (e.target === book) book.close(); });  // clicking beside the book
}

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
    $("sheet").classList.add("own-cursor");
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
function sheetBeat(tick) {  // where alphaTab drew the beat playing at this tick
  if (!sheetBeats.length) return null;
  let k = 0;
  while (k < sheetBeats.length - 1 && sheetBeats[k + 1].absolutePlaybackStart <= tick) k++;
  return at.renderer.boundsLookup && at.renderer.boundsLookup.findBeat(sheetBeats[k]);
}
function sheetBar(tick) {  // top and bottom of that beat's line, in window pixels
  const bb = sheetBeat(tick), surf = $("sheet").querySelector(".at-surface");
  if (!bb || !surf) return null;
  const bar = bb.barBounds.masterBarBounds.realBounds, y = surf.getBoundingClientRect().top + bar.y;
  return { top: y, bottom: y + bar.h };
}
let followed = null;  // the line we last scrolled to: scroll once per line, so the user can still scroll away
function follow(line) {
  if (!playing || !line || atForm()) return;  // you scrolled up to the form: leave the page where it is
  const key = Math.round(line.top + window.scrollY);
  if (key === followed) return;
  followed = key;
  const stage = $("stage"), top = getComputedStyle(stage).position === "sticky" ? stage.offsetHeight : 0;
  const bottom = innerHeight - document.querySelector(".dock").offsetHeight;
  if (line.top >= top && line.bottom + (line.bottom - line.top) * 0.6 <= bottom) return;  // still in view, next line peeking
  window.scrollBy({ top: line.top - top - 44, behavior: still ? "auto" : "smooth" });
}
function sheetCursor(tick) {
  const el = $("sheetCursor"), bb = el && sheetBeat(tick);
  if (!bb) return;
  const bar = bb.barBounds.masterBarBounds.realBounds, surf = $("sheet").querySelector(".at-surface");
  el.style.left = (surf.offsetLeft + bb.visualBounds.x + bb.visualBounds.w / 2 - 1) + "px";
  el.style.top = (surf.offsetTop + bar.y) + "px";
  el.style.height = bar.h + "px";
  el.classList.remove("hidden");
  follow(sheetBar(tick));
}

addEventListener("scroll", () => $("stage").classList.toggle("stuck", $("stage").getBoundingClientRect().top < 1), { passive: true });  // needs a backing only once the sheet slides under it

// Point at the sheet: the note you would jump to lights up, so it's clear that the notes can be clicked.
$("sheet").addEventListener("pointermove", (e) => {
  if (e.pointerType === "touch" || !at) return;
  let el = $("sheet").querySelector(".sheet-hover");
  if (!el) { el = document.createElement("div"); el.className = "sheet-hover"; $("sheet").append(el); }
  const surf = $("sheet").querySelector(".at-surface"), box = surf?.getBoundingClientRect();
  const beat = box && at.boundsLookup?.getBeatAtPos(e.clientX - box.left, e.clientY - box.top), bb = beat && at.boundsLookup.findBeat(beat);
  el.hidden = !bb;
  if (!bb) return;
  const bar = bb.barBounds.masterBarBounds.realBounds, v = bb.visualBounds;
  Object.assign(el.style, { left: `${surf.offsetLeft + v.x - 5}px`, width: `${v.w + 10}px`, top: `${surf.offsetTop + bar.y}px`, height: `${bar.h}px` });
});
$("sheet").addEventListener("pointerleave", () => { const el = $("sheet").querySelector(".sheet-hover"); if (el) el.hidden = true; });

function stop() {
  if (playing) pos = position();
  followed = null;
  $("sheet").classList.remove("own-cursor");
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
  if (at && segValue("view") === "sheet") { const x = beatAt(t); if (x != null) { at.tickPosition = Math.max(0, x * 960); sheetCursor(Math.max(0, x * 960)); } }
  showCursor(t);
  if (was) play();
}

function setLoop(on) {
  if (on) {
    const r = Math.floor(position() / SEC_PER_ROW);
    loop = [r * SEC_PER_ROW, (r + 1) * SEC_PER_ROW];
  } else loop = null;
  $("loop").classList.toggle("on", !!loop);
  $("loop").setAttribute("aria-pressed", !!loop);
}

function setTime(t) {
  $("time").textContent = fmt(t);
  const s = $("seek");
  if (!scrubbing) s.value = t;
  s.style.setProperty("--p", `${100 * s.value / s.max}%`);
}
let scrubbing = false;
$("seek").addEventListener("input", () => { scrubbing = true; $("seek").style.setProperty("--p", `${100 * $("seek").value / $("seek").max}%`); $("time").textContent = fmt(+$("seek").value); });
$("seek").addEventListener("change", () => { scrubbing = false; seek(+$("seek").value); });

$("play").addEventListener("click", () => (playing ? stop() : play()));
$("speed").addEventListener("change", () => { if (playing) { stop(); play(); } });
$("loop").addEventListener("click", () => setLoop(!loop));
$("snap").addEventListener("click", () => { snap = !snap; $("snap").classList.toggle("on", snap); $("snap").setAttribute("aria-pressed", snap); if (playing) { stop(); play(); } draw(); });
document.addEventListener("keydown", (e) => {
  const el = document.activeElement, typing = ["TEXTAREA", "SELECT"].includes(el.tagName) || (el.tagName === "INPUT" && el.type !== "range");
  if (e.code === "Space" && data && !atForm() && !typing) {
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
  if (segValue("view") === "timeline" && r !== lastRow && rows[r]) { follow(rows[r].div.getBoundingClientRect()); lastRow = r; }
  setTime(t);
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

const NOTE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
function noteName(m) { return NOTE[m % 12] + (Math.floor(m / 12) - 1); }

// ---------- live fretboard: the notes ringing right now, as finger dots (+ the chord name) ----------
const LIVE_FRETS = 15, HOLD = 1.2;  // show frets 0-15; a note stays lit for HOLD s or until its string plays again
let liveKey = "";
function liveGeometry(svg = $("liveNeck")) {
  const W = svg.clientWidth || 600, H = svg.clientHeight || 150;
  const nut = 52, L = (W - nut - 8) / (1 - 2 ** (-LIVE_FRETS / 12));  // left of the nut: string names + open-string rings
  const fx = (n) => nut + L * (1 - 2 ** (-n / 12));  // real fret spacing: frets get closer up the neck
  const sy = (s) => 14 + (H - 44) * (5 - s) / 5;  // the bottom 16 px hold the fret numbers
  return { svg, W, H, nut, fx, sy };
}
// A pearl inlay in the shape of a five-petal flower, centred on (x, y).
const pearlFlower = (x, y, r) => [0, 72, 144, 216, 288].map((a) =>
  `<ellipse cx="${x}" cy="${y - r * .56}" rx="${r * .36}" ry="${r * .5}" fill="url(#pearl)" transform="rotate(${a} ${x} ${y})"/>`).join("")
  + `<circle cx="${x}" cy="${y}" r="${r * .16}" fill="#3a2418"/>`;
function drawLiveNeck(el = $("liveNeck")) {  // a real piece of wood (photo: ambientCG Wood027, CC0) with metal frets, shell inlays and strings on top
  const { svg, W, H, nut, fx, sy } = liveGeometry(el), h = H - 24, mid = 4 + h / 2, w = W - nut - 4;
  const stops = (list) => list.map(([o, c, a = 1]) => `<stop offset="${o}" stop-color="${c}" stop-opacity="${a}"/>`).join("");
  let g = `<defs>
    <clipPath id="board"><rect x="${nut}" y="4" width="${w}" height="${h}" rx="2"/></clipPath>
    <linearGradient id="curve" x1="0" y1="0" x2="0" y2="1">${stops([[0, "#000", .5], [.14, "#000", .1], [.36, "#ffe9cc", .13], [.6, "#000", 0], [1, "#000", .55]])}</linearGradient>
    <linearGradient id="fret" x1="0" y1="0" x2="1" y2="0">${stops([[0, "#4d4a47"], [.22, "#a7a5a1"], [.45, "#fbfaf6"], [.62, "#c4c1bb"], [1, "#45413e"]])}</linearGradient>
    <linearGradient id="fretShade" x1="0" y1="0" x2="0" y2="1">${stops([[0, "#000", .5], [.3, "#000", 0], [.62, "#000", .05], [1, "#000", .55]])}</linearGradient>
    <linearGradient id="bone" x1="0" y1="0" x2="1" y2="0">${stops([[0, "#b9a983"], [.35, "#fbf4e0"], [1, "#cfc09a"]])}</linearGradient>
    <linearGradient id="steel" x1="0" y1="0" x2="0" y2="1">${stops([[0, "#8d9096"], [.35, "#ffffff"], [1, "#6d7076"]])}</linearGradient>
    <linearGradient id="bronze" x1="0" y1="0" x2="0" y2="1">${stops([[0, "#8a6230"], [.35, "#f6dca4"], [.6, "#c49350"], [1, "#5f3f1c"]])}</linearGradient>
    <pattern id="winding" width="1.6" height="8" patternUnits="userSpaceOnUse" patternTransform="skewX(-14)"><rect width=".6" height="8" fill="#3b2510" opacity=".6"/></pattern>
    <radialGradient id="pearl" cx=".35" cy=".3" r=".9">${stops([[0, "#ffffff"], [.4, "#ece8dc"], [.7, "#cfd6cf"], [1, "#b3a99a"]])}</radialGradient>
  </defs>`;
  g += `<g clip-path="url(#board)"><image href="fretboard.jpg" x="${nut}" y="4" width="${w}" height="${h}" preserveAspectRatio="xMidYMid slice"/><rect x="${nut}" y="4" width="${w}" height="${h}" fill="url(#curve)"/></g>`;
  const size = (n, max) => Math.min(max, (fx(n) - fx(n - 1)) * .3);  // on a phone the frets are narrow, so the inlays shrink too
  const dot = (n) => { const x = (fx(n - 1) + fx(n)) / 2, r = size(n, 5); return `<circle cx="${x}" cy="${mid}" r="${r + .6}" fill="#0d0604" opacity=".7"/><circle cx="${x}" cy="${mid}" r="${r}" fill="url(#pearl)"/>`; };
  const thick = W < 500 ? 2.6 : 4;  // fret wire
  for (const n of [3, 5, 7, 9, 15]) if (n <= LIVE_FRETS) g += dot(n);
  const twelve = (fx(11) + fx(12)) / 2;
  for (const y of [(sy(1) + sy(2)) / 2, (sy(3) + sy(4)) / 2]) g += pearlFlower(twelve, y, size(12, 9.5) * (W < 500 ? 1.3 : 1));
  for (let n = 1; n <= LIVE_FRETS; n++) {
    const x = Math.min(fx(n), W - 7);
    g += `<rect x="${x + 1}" y="4" width="${thick}" height="${h}" fill="#000" opacity=".38"/><rect x="${x - thick / 2}" y="4" width="${thick}" height="${h}" rx="1" fill="url(#fret)"/><rect x="${x - thick / 2}" y="4" width="${thick}" height="${h}" rx="1" fill="url(#fretShade)"/>`;
    if ([3, 5, 7, 9, 12, 15].includes(n)) g += `<text x="${(fx(n - 1) + fx(n)) / 2}" y="${H - 3}" fill="#b9c3d6" font-size="12" font-family="JetBrains Mono, monospace" text-anchor="middle">${n}</text>`;
  }
  g += `<rect x="${nut}" y="4" width="5" height="${h}" fill="#000" opacity=".35"/><rect x="${nut - 7}" y="3" width="8" height="${h + 2}" rx="1.5" fill="url(#bone)"/>`;  // bone nut
  for (let s = 0; s < 6; s++) {
    const y = sy(s), t = STRING_W[s] + .5, x = nut - 7, len = W - 4 - x;
    g += `<rect x="${nut}" y="${y + 3}" width="${W - 4 - nut}" height="${t}" fill="#000" opacity=".5"/>`  // its shadow on the wood
      + `<rect x="${x}" y="${y - t / 2}" width="${len}" height="${t}" fill="url(#${s < 4 ? "bronze" : "steel"})"/>`
      + (s < 4 ? `<rect x="${x}" y="${y - t / 2}" width="${len}" height="${t}" fill="url(#winding)"/>` : "")  // low four are wound
      + `<text x="4" y="${y + 4}" fill="#b9c3d6" font-size="12" font-family="JetBrains Mono, monospace">${NAMES[s]}</text>`;
  }
  g += `<g id="liveDots"></g>`;
  svg.innerHTML = g;
  liveKey = "";
}
function ringingAt(notes, at, t) {  // started before t, less than HOLD ago, and their string hasn't been played again since
  const ringing = {};
  for (const n of notes) {
    if (n.hit || at(n) > t + 0.02 || t - at(n) > HOLD) continue;
    if (!ringing[n.string] || at(n) >= at(ringing[n.string])) ringing[n.string] = n;
  }
  return Object.values(ringing);
}
const DOT = { right: "#8fd9b0", wrong: "#ff8475", extra: "#c3c8d2" };  // after a check against the real tab; plain cream before
function fingerDots(ringing, at, t, { fx, sy, nut }, marks = {}) {
  let g = "";
  for (const n of ringing) {
    const op = Math.max(0.65, 1 - Math.max(0, t - at(n)) / HOLD), status = marks[n.i]?.status, color = DOT[status] || "#f3dc9c";
    // a fading dot sits on a solid disc, so the string never shows through the number
    const x = n.fret === 0 ? nut - 16 : (fx(n.fret - 1) + fx(n.fret)) / 2, y = sy(n.string);
    const shape = (r, look) => status === "wrong" ? `<rect x="${x - r}" y="${y - r}" width="${2 * r}" height="${2 * r}" rx="3" ${look}/>` : `<circle cx="${x}" cy="${y}" r="${r}" ${look}/>`;
    g += n.fret === 0
      ? shape(8, `fill="none" stroke="${color}" stroke-width="2" opacity="${op}"`)
      : shape(12, `fill="#1b0f0a" opacity=".85"`) + `<g opacity="${op}">${shape(11, `fill="${color}"`)}`
        + `<text x="${x}" y="${y + 0.5}" fill="#2c1a0e" font-size="13" font-weight="700" font-family="JetBrains Mono, monospace" text-anchor="middle" dominant-baseline="central">${n.fret}</text></g>`;
  }
  return g;
}
function showLive(t) {
  if (!data) return;
  const ringing = ringingAt(shown(), T, t);
  const key = ringing.map((n) => n.i).sort().join(",");
  // chord name now / next
  const ch = (data.chords || []).filter((c) => (snap ? c.ts : c.ts) <= t + 0.02);
  const first = (data.chords || [])[0];  // before the first chord: already show it, so you can get your hand ready
  const cur = ch.length ? ch[ch.length - 1].name : first ? first.name : "";
  const nxt = (data.chords || []).find((c) => c.ts > t + 0.02 && (ch.length || c !== first));
  $("chordNow").textContent = cur;
  $("chordNext").textContent = nxt ? `Next ${nxt.name}` : "";
  if (key === liveKey) return;
  liveKey = key;
  const dots = $("liveDots");
  if (dots) dots.innerHTML = fingerDots(ringing, T, t, liveGeometry(), labels);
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
  const s = await r.json().catch(() => ({ detail: "The scorer didn't answer. Is the server running?" }));
  if (!r.ok) { $("stats").innerHTML = `<p class="warn"></p>`; $("stats").firstChild.textContent = s.detail; return; }
  labels = s.labels;
  draw();
  setView("timeline");  // the green/red/grey colors live in the timeline view
  $("legend").classList.remove("hidden");
  const pct = (x) => `${Math.round(x * 100)}%`;
  $("stats").innerHTML =
    `<div class="stat main"><div class="v">${pct(s.end_to_end)}</div><div class="k">of the notes heard and on the right string and fret</div></div>` +
    `<div class="stat"><div class="v">${pct(s.heard)}</div><div class="k">of the real notes heard</div></div>` +
    `<div class="stat"><div class="v">${pct(s.placement)}</div><div class="k">of those on the right spot</div></div>` +
    `<div class="stat"><div class="v">${pct(1 - s.precision)}</div><div class="k">of our notes aren't in the real tab</div></div>` +
    (s.warning ? `<div class="warn">${s.warning}</div>` : "");
});
