
// ---------- demo site only (web/demo): one note in four places, and the copy button ----------
$("hear").addEventListener("click", (e) => { e.preventDefault(); glide($("page")); if (data && !playing) play(); });
{
  const G3 = 55, SPOTS = [[3, 0], [2, 5], [1, 10], [0, 15]];  // [string, fret]; every one of them sounds MIDI note 55
  const HAND = ["Open string. No fretting finger at all.", "5th fret. A comfortable spot.", "10th fret. Up the neck, and rounder.", "15th fret. Same note, but a long way to reach."];
  const neck = $("fourNeck");
  const drawFour = () => {
    if (!neck.clientWidth) return;
    drawLiveNeck(neck);
    neck.innerHTML = neck.innerHTML.replace(/id="(\w+)"/g, 'id="four-$1"').replace(/url\(#(\w+)\)/g, "url(#four-$1)");  // two boards on one page: keep their ids apart
    const { fx, sy, nut } = liveGeometry(neck);
    neck.insertAdjacentHTML("beforeend", SPOTS.map(([s, f], i) => {
      const x = f ? (fx(f - 1) + fx(f)) / 2 : nut - 16, y = sy(s);
      return `<g class="spot" data-i="${i}" tabindex="0" role="button" aria-label="${NAMES[s]} string, ${f ? `fret ${f}` : "open"}"><circle cx="${x}" cy="${y}" r="14"/><text x="${x}" y="${y + .5}">${f}</text></g>`;
    }).join(""));
  };
  const hit = (el) => {
    const i = +el.dataset.i;
    ctx = ctx || new AudioContext(); ctx.resume();
    const src = ctx.createBufferSource(), vol = ctx.createGain();
    src.buffer = pluck(G3); vol.gain.value = .3; src.connect(vol).connect(guitarBody()); src.start();
    neck.querySelectorAll(".spot").forEach((g) => g.classList.toggle("on", g === el));
    $("said").textContent = `${NAMES[SPOTS[i][0]]} string: ${HAND[i]}`;
  };
  neck.addEventListener("click", (e) => { const g = e.target.closest(".spot"); if (g) hit(g); });
  neck.addEventListener("keydown", (e) => { const g = e.target.closest(".spot"); if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); e.stopPropagation(); hit(g); } });
  new ResizeObserver(drawFour).observe(neck);
}
$("copy").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("cmd").textContent); $("copy").textContent = "Copied"; }
  catch { getSelection().selectAllChildren($("cmd")); $("copy").textContent = "Press Cmd+C"; }
  setTimeout(() => { $("copy").textContent = "Copy"; }, 2000);
});

// the demo songs: pick one, hear the original or our tab, and see the player's hand above ours
snap = false;  // both hands on the recording's own clock, so they can be compared note by note
sheetSynth = () => false;  // "Our tab" keeps the player's timing too, so you can flip between the two mid-song
$("songs").addEventListener("click", async (e) => {
  const key = e.target.dataset.v;
  if (!key || !data || key === data.id) return;
  stop();
  setLoop(false);
  const r = await fetch(`songs/${key}.json`).catch(() => null);
  if (!r?.ok || segValue("songs") !== key) return;  // offline, or they already picked another one
  data = await r.json();
  labels = data.labels;
  showResult();
});
{
  let was = false;
  $("source").addEventListener("click", () => { was = playing; }, true);  // before the app's own handler stops the music
  $("source").addEventListener("click", (e) => { if (was && e.target.dataset.v) play(); });

  const neck = $("realNeck"), ours = showLive, at = (n) => n.t;
  let key = "", drawn = null;
  const board = () => {
    drawLiveNeck(neck);
    neck.innerHTML = neck.innerHTML.replace(/id="(\w+)"/g, 'id="real-$1"').replace(/url\(#(\w+)\)/g, "url(#real-$1)");
    key = "";
  };
  showLive = (t) => {
    ours(t);
    if (!data?.real) return;
    if (drawn !== neck.clientWidth) { drawn = neck.clientWidth; board(); }
    const now = ringingAt(data.real, at, t), k = now.map((n) => n.i).join();
    if (k === key) return;
    key = k;
    $("real-liveDots").innerHTML = fingerDots(now, at, t, liveGeometry(neck));
  };
}
