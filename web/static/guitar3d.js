// The 3D guitar on the start page. Everything is built here from measurements (in millimetres) of a
// full-size dreadnought: 650 mm scale, 14 frets clear of the body, nothing is a photo or a scan.
// x = across, y = along the neck (0 = where the body starts), z = towards you.
import * as THREE from "./vendor/three.min.js";

const SCALE = 650, NUT = SCALE * (1 - 2 ** (-14 / 12)), SADDLE = NUT - SCALE;
const fretY = (n) => NUT - SCALE * (1 - 2 ** (-n / 12));
const HOLE = { y: -141, r: 50 };
const BOARD_END = fretY(20) - 3, BOARD_Z = 6.5;
const lerp = (a, b, t) => a + (b - a) * t;
const boardW = (y) => lerp(43.5, 57, (NUT - y) / (NUT - BOARD_END));

/* ---------- body outline: right half by hand, left half mirrored ---------- */
const HALF = [[0, 0], [50, -1.5], [96, -13], [130, -42], [146, -88], [144, -138], [138.5, -184], [144, -232],
  [165, -282], [190, -328], [205, -376], [203, -424], [180, -466], [134, -493], [70, -504], [0, -506]];
function outline(n = 420) {
  const left = HALF.slice(1, -1).reverse().map(([x, y]) => [-x, y]);
  const c = new THREE.CatmullRomCurve3([...HALF, ...left].map(([x, y]) => new THREE.Vector3(x, y, 0)), true, "centripetal");
  return c.getSpacedPoints(n).slice(0, n);
}
const RIM = outline();
const rimNormal = RIM.map((p, i) => {
  const a = RIM[(i + RIM.length - 1) % RIM.length], b = RIM[(i + 1) % RIM.length];
  return new THREE.Vector2(-(b.y - a.y), b.x - a.x).normalize();
});
const depthAt = (y) => lerp(98, 118, -y / 506);

/* ---------- small helpers ---------- */
function rng(seed) { return () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646; }
function canvas(w, h, draw) { const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h); return c; }
function texture(c, srgb = true) { const t = new THREE.CanvasTexture(c); if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 16; return t; }
function blur(src, step, len) { const out = new Float32Array(src.length); for (let q = 0; q < src.length; q++) { let sum = 0; for (let e = -len; e <= len; e++) sum += src[q + e * step] ?? 0; out[q] = sum / (2 * len + 1); } return out; }
function grid(rows, cols, at, closed, uv) {  // a sheet of rows x cols points
  const pos = [], uvs = [], idx = [];
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) { const p = at(r, c); pos.push(...p); uvs.push(...uv(p, r, c)); }
  for (let r = 0; r < rows - 1; r++) for (let c = 0; c < (closed ? cols : cols - 1); c++) {
    const a = r * cols + c, b = r * cols + (c + 1) % cols; closed ? idx.push(a, b, a + cols, b, b + cols, a + cols) : idx.push(a, a + cols, b, b, a + cols, b + cols);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}
const planar = (p) => [(p[0] + 215) / 430, (p[1] + 512) / 518];
function extrude(points, depth, bevel, curved = true) {
  const s = new THREE.Shape();
  if (curved) s.setFromPoints(new THREE.CatmullRomCurve3(points.map(([x, y]) => new THREE.Vector3(x, y, 0)), true, "catmullrom", 0.35).getSpacedPoints(160));
  else s.setFromPoints(points.map(([x, y]) => new THREE.Vector2(x, y)));
  return new THREE.ExtrudeGeometry(s, { depth: depth - 2 * bevel, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel, bevelOffset: -bevel, bevelSegments: 5, curveSegments: 24 }).translate(0, 0, bevel);
}

/* ---------- painted surfaces ---------- */
function topPaint() {
  const W = 2560, H = 3084, k = W / 430, X = (x) => (x + 215) * k, Y = (y) => (6 - y) * k;
  return canvas(W, H, (g) => {
    const path = () => { g.beginPath(); RIM.forEach((p, i) => (i ? g.lineTo(X(p.x), Y(p.y)) : g.moveTo(X(p.x), Y(p.y)))); g.closePath(); };
    const glow = g.createRadialGradient(X(0), Y(-300), 0, X(0), Y(-300), 250 * k);
    glow.addColorStop(0, "#3a97d3"); glow.addColorStop(.5, "#1f72b8"); glow.addColorStop(1, "#154c98");
    g.fillStyle = glow; g.fillRect(0, 0, W, H);
    // spruce: tight straight grain, never perfectly even
    const r = rng(7);
    for (let x = -215; x < 215; x += .7 + r() * 1.5) {
      const dark = r() < .6; g.strokeStyle = dark ? `rgba(4,18,48,${.05 + r() * .16})` : `rgba(150,215,255,${.02 + r() * .07})`;
      g.lineWidth = (.25 + r() * .55) * k; const w = (r() - .5) * 2.5;
      g.beginPath(); g.moveTo(X(x), 0); g.bezierCurveTo(X(x + w), H * .3, X(x - w), H * .7, X(x + w * .5), H); g.stroke();
    }
    for (let i = 0; i < 900; i++) {  // silk: short pale flecks across the grain
      const x = r() * W, y = r() * H; g.strokeStyle = `rgba(160,220,255,${r() * .05})`; g.lineWidth = k * (.4 + r());
      g.beginPath(); g.moveTo(x, y); g.lineTo(x + (4 + r() * 12) * k, y + (r() - .5) * 3 * k); g.stroke();
    }
    // the burst: darkness from the distance to the edge, worked out small and blurred so it has no corners
    const w = 172, h = 206, d = new Float32Array(w * h), rim = RIM.filter((_, i) => i % 3 === 0);
    path(); g.save(); g.clip();
    const inside = new Path2D(); RIM.forEach((p, i) => inside[i ? "lineTo" : "moveTo"](X(p.x), Y(p.y)));
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
      const px = (i + .5) * W / w, py = (j + .5) * H / h, x = px / k - 215, y = 6 - py / k;
      if (g.isPointInPath(inside, px, py)) { let m = 1e9; for (const q of rim) { const t = (q.x - x) ** 2 + (q.y - y) ** 2; if (t < m) m = t; } d[j * w + i] = Math.sqrt(m); }
    }
    let soft = d; for (let i = 0; i < 3; i++) soft = blur(blur(soft, 1, 6), w, 6);
    g.drawImage(canvas(w, h, (c) => { const im = c.createImageData(w, h); soft.forEach((v, i) => { const t = Math.min(1, Math.max(0, (v - 12) / 92)), a = 1 - t * t * (3 - 2 * t); im.data.set([4, 7, 30, 250 * a], i * 4); }); c.putImageData(im, 0, 0); }), 0, 0, W, H);
    g.restore(); g.lineJoin = "round";
    // cream and black lines round the edge
    for (const [w, c] of [[6.2, "#0a0a12"], [5.3, "#efe3c8"], [4.3, "#0a0a12"], [3.4, "#efe3c8"]]) { path(); g.strokeStyle = c; g.lineWidth = 2 * w * k; g.stroke(); }
    // rings round the soundhole
    const ring = (rad, w, c) => { g.beginPath(); g.arc(X(0), Y(HOLE.y), rad * k, 0, 7); g.lineWidth = w * k; g.strokeStyle = c; g.stroke(); };
    ring(53, 5, "#0b0d18"); ring(54.5, .9, "#efe3c8");
    ring(60.5, 6.5, "#0b0d18"); ring(58.2, .8, "#efe3c8"); ring(60.5, 1.7, "#efe3c8"); ring(62.8, .8, "#efe3c8");
    ring(68.5, 1.8, "#0b0d18"); ring(68.5, .7, "#efe3c8");
  });
}
function rosewood(w, h, seed, base = "#3a2219") {
  return canvas(w, h, (g) => {
    g.fillStyle = base; g.fillRect(0, 0, w, h); const r = rng(seed);
    for (let i = 0; i < w * 1.1; i++) { const x = r() * w, d = (r() - .5) * 14; g.strokeStyle = r() < .62 ? `rgba(14,6,3,${r() * .3})` : `rgba(150,92,58,${r() * .17})`; g.lineWidth = .6 + r() * 2.4; g.beginPath(); g.moveTo(x, 0); g.bezierCurveTo(x + d, h * .3, x - d, h * .6, x + d * .4, h); g.stroke(); }
    for (let i = 0; i < w * 9; i++) { g.fillStyle = `rgba(8,3,1,${.2 + r() * .4})`; g.fillRect(r() * w, r() * h, 1, 4 + r() * 16); }
  });
}
function backPaint() {  // two matched halves of rosewood with a cream strip down the middle
  const half = rosewood(640, 1542, 31, "#46261a");
  return canvas(1280, 1542, (g, W, H) => {
    g.drawImage(half, 640, 0); g.save(); g.scale(-1, 1); g.drawImage(half, -640, 0); g.restore();
    for (const [w, c] of [[26, "#120a08"], [20, "#eadcbc"], [12, "#2a1510"]]) { g.fillStyle = c; g.fillRect(640 - w / 2, 0, w, H); }
  });
}
function petals(g, cx, cy, s, fill, eye) {
  g.save(); g.translate(cx, cy);
  for (let i = 0; i < 5; i++) { g.save(); g.rotate(i * Math.PI * .4); g.beginPath(); g.moveTo(0, -s * .1); g.bezierCurveTo(-s * .34, -s * .34, -s * .5, -s * .78, -s * .22, -s * .97); g.bezierCurveTo(-s * .08, -s * 1.05, s * .08, -s * 1.05, s * .22, -s * .97); g.bezierCurveTo(s * .5, -s * .78, s * .34, -s * .34, 0, -s * .1); g.fillStyle = fill(g, s); g.fill(); g.restore(); }
  g.beginPath(); g.arc(0, 0, s * .13, 0, 7); g.fillStyle = eye; g.fill(); g.restore();
}

/* ---------- the guitar ---------- */
export function buildGuitar() {
  const root = new THREE.Group(), body = new THREE.Group(); root.add(body);
  const add = (geo, mat, parent = body, cast = true) => { const m = new THREE.Mesh(geo, mat); m.castShadow = cast; m.receiveShadow = true; parent.add(m); return m; };
  const gloss = { clearcoat: 1, clearcoatRoughness: .07 };
  const M = {
    top: new THREE.MeshPhysicalMaterial({ map: texture(topPaint()), roughness: .6, specularIntensity: .25, ...gloss }),
    side: new THREE.MeshPhysicalMaterial({ color: "#070b1f", roughness: .45, side: THREE.DoubleSide, ...gloss }),
    back: new THREE.MeshPhysicalMaterial({ map: texture(backPaint()), roughness: .6, specularIntensity: .25, side: THREE.DoubleSide, ...gloss }),
    cream: new THREE.MeshPhysicalMaterial({ color: "#eadcbc", roughness: .4, ...gloss }),
    black: new THREE.MeshPhysicalMaterial({ color: "#07080e", roughness: .5, specularIntensity: .3, ...gloss }),
    guard: new THREE.MeshPhysicalMaterial({ color: "#04050a", roughness: .5, specularIntensity: .3, clearcoat: .6, clearcoatRoughness: .16 }),
    board: new THREE.MeshStandardMaterial({ map: texture(rosewood(256, 2048, 11)), roughness: .62 }),
    bridge: new THREE.MeshStandardMaterial({ map: texture(rosewood(512, 256, 23, "#35201a")), roughness: .55 }),
    inside: new THREE.MeshStandardMaterial({ map: texture(rosewood(512, 512, 5, "#6b452e")), roughness: .85, side: THREE.DoubleSide }),
    chrome: new THREE.MeshStandardMaterial({ color: "#dfe3e8", metalness: 1, roughness: .14 }),
    fret: new THREE.MeshStandardMaterial({ color: "#d9d6cc", metalness: 1, roughness: .26 }),
    bone: new THREE.MeshPhysicalMaterial({ color: "#f2ead8", roughness: .35, clearcoat: .5 }),
    bronze: new THREE.MeshStandardMaterial({ color: "#dcbd8c", metalness: 1, roughness: .3 }),
    steel: new THREE.MeshStandardMaterial({ color: "#e6e8ea", metalness: 1, roughness: .2 }),
  };
  const N = RIM.length;

  // top: a sheet from the soundhole edge out to the rim, very slightly domed so light rolls across it
  const EDGE = 1.7, dome = (t) => 3.2 * (1 - t ** 3);
  const spoke = RIM.map((p, i) => { const a = Math.atan2(p.y - HOLE.y, p.x); return { hx: Math.cos(a) * HOLE.r, hy: HOLE.y + Math.sin(a) * HOLE.r, x: p.x - rimNormal[i].x * EDGE, y: p.y - rimNormal[i].y * EDGE }; });
  const face = add(grid(40, N, (r, c) => { const t = r / 39, s = spoke[c]; return [lerp(s.hx, s.x, t), lerp(s.hy, s.y, t), dome(t)]; }, true, planar), M.top);
  { const p = face.geometry.attributes.position, m = face.geometry.attributes.normal, v = new THREE.Vector3();  // shade it as one smooth dome, so the sun makes a clean highlight
    for (let i = 0; i < p.count; i++) { v.set(p.getX(i) * 2.6e-4, (p.getY(i) + 250) * 2.2e-4, 1).normalize(); m.setXYZ(i, v.x, v.y, v.z); } }

  // sides and binding: one profile swept round the rim
  const sweep = (profile) => grid(profile.length, N, (r, c) => { const p = RIM[c], n = rimNormal[c], [o, z, rel] = profile[r]; return [p.x + n.x * o, p.y + n.y * o, (rel ? -depthAt(p.y) : 0) + z]; }, true, (p, r, c) => [c / N, r]);
  const arc = (n, f) => Array.from({ length: n }, (_, i) => f(i / (n - 1) * Math.PI / 2));
  add(sweep([...arc(6, (a) => [-EDGE + Math.sin(a) * EDGE, -EDGE + Math.cos(a) * EDGE]), [0, -6]]), M.cream);
  add(sweep([[-.15, -6], [-.15, 6, 1]]), M.side);
  add(sweep([[0, 6, 1], ...arc(6, (a) => [-EDGE + Math.cos(a) * EDGE, EDGE - Math.sin(a) * EDGE, 1])]), M.cream);
  add(grid(30, N, (r, c) => { const t = r / 29, p = RIM[c], n = rimNormal[c]; const y = lerp(p.y - n.y * EDGE, -280, t); return [lerp(p.x - n.x * EDGE, 0, t), y, -depthAt(y) - 7 * (1 - (1 - t) ** 2)]; }, true, planar), M.back);

  // what you see through the hole: the inside of the back, and a paper label
  const deep = add(new THREE.PlaneGeometry(190, 240), M.inside); deep.position.set(0, -165, -95);
  add(new THREE.CylinderGeometry(HOLE.r, HOLE.r, 3, 96, 1, true).rotateX(Math.PI / 2).translate(0, HOLE.y, 1.7), new THREE.MeshStandardMaterial({ color: "#8a6a45", roughness: .8, side: THREE.DoubleSide }));
  const label = add(new THREE.PlaneGeometry(74, 50), new THREE.MeshStandardMaterial({ roughness: .9, map: texture(canvas(740, 500, (g) => {
    g.fillStyle = "#eadfc6"; g.fillRect(0, 0, 740, 500); g.strokeStyle = "#6a5a40"; g.lineWidth = 5; g.strokeRect(26, 26, 688, 448);
    petals(g, 370, 215, 130, () => "#d89a3a", "#8a5414"); g.fillStyle = "#4a3d2a"; g.font = "500 58px Georgia"; g.textAlign = "center"; g.fillText("Tab generator", 370, 428);
  })) })); label.position.set(-8, HOLE.y - 6, -94);

  // pickguard, hugging the soundhole on the treble side
  const arcPts = []; for (let a = -1.13; a <= .98; a += .06) arcPts.push([Math.cos(a) * 57.5, Math.sin(a) * 57.5]);
  const guard = [...arcPts, [38, 62], [62, 40], [84, 8], [100, -30], [108, -66], [106, -92], [92, -109], [66, -115], [38, -115], [27, -108], [24.5, -82]];
  const gs = new THREE.Shape(); gs.moveTo(...arcPts[0]); arcPts.slice(1).forEach((p) => gs.lineTo(...p)); gs.splineThru(guard.slice(arcPts.length).map((p) => new THREE.Vector2(...p))); gs.closePath();
  add(new THREE.ExtrudeGeometry(gs, { depth: .9, bevelEnabled: true, bevelThickness: .5, bevelSize: .5, bevelOffset: -.5, bevelSegments: 3, curveSegments: 40 }).translate(0, HOLE.y, 2.3), M.guard);

  // bridge, saddle, pins
  const br = [[-76, 13], [76, 13], [77, 11], [77, -12], [75, -14], [44, -15], [24, -21], [0, -23.5], [-24, -21], [-44, -15], [-75, -14], [-77, -12], [-77, 11]];
  const bs = new THREE.Shape(); bs.moveTo(-76, 13); bs.lineTo(76, 13); bs.lineTo(77, 12); bs.lineTo(77, -13); bs.lineTo(76, -14); bs.bezierCurveTo(46, -14, 34, -24, 0, -24); bs.bezierCurveTo(-34, -24, -46, -14, -76, -14); bs.lineTo(-77, -13); bs.lineTo(-77, 12); bs.closePath();
  const bg = new THREE.ExtrudeGeometry(bs, { depth: 5.5, bevelEnabled: true, bevelThickness: 1.7, bevelSize: 1.7, bevelOffset: -1.7, bevelSegments: 5, curveSegments: 40 });
  const bp = bg.attributes.position, bu = bg.attributes.uv; for (let i = 0; i < bp.count; i++) bu.setXY(i, (bp.getY(i) + 25) / 40, (bp.getX(i) + 80) / 160);
  const BY = SADDLE - 4; add(bg.translate(0, BY, 4), M.bridge);
  const sad = add(new THREE.CapsuleGeometry(1.4, 72, 6, 12).rotateZ(Math.PI / 2).scale(1, 1, 2.2), M.bone); sad.position.set(0, SADDLE, 11.5); sad.rotation.z = -.045;

  // fretboard: slightly curved across, cream edges
  const crown = (u) => 1.3 * (1 - (2 * u - 1) ** 2);
  const rows = 60, cols = 15;
  add(grid(rows, cols, (r, c) => { const y = lerp(NUT, BOARD_END, r / (rows - 1)), u = c / (cols - 1), w = boardW(y); return [(u - .5) * w, y, BOARD_Z - 1.3 + crown(u)]; }, false, (p, r, c) => [c / (cols - 1), 1 - r / (rows - 1)]), M.board);
  for (const s of [-1, 1]) add(grid(2, 5, (r, c) => { const y = r ? BOARD_END : NUT, w = boardW(y) / 2; const q = s > 0 ? 4 - c : c; return [s * (w + [1.2, 1.2, .9, 0, -1.4][4 - q] * 1), y, [-1, 4.2, 5.1, 5.35, 5.5][4 - q]]; }, false, () => [0, 0]), new THREE.MeshPhysicalMaterial({ color: "#eadcbc", roughness: .4, side: THREE.DoubleSide }));
  const endCap = add(new THREE.BoxGeometry(59, 1.3, 6.5), M.cream); endCap.position.set(0, BOARD_END, 2.7);
  for (let f = 1; f <= 20; f++) { const w = boardW(fretY(f)); const m = add(new THREE.CapsuleGeometry(1.15, w - 2, 4, 10).rotateZ(Math.PI / 2), M.fret); m.position.set(0, fretY(f), BOARD_Z - .35); }
  for (const f of [3, 5, 7, 9, 12, 15, 17]) for (const x of f === 12 ? [-11, 11] : [0]) { const d = add(new THREE.CircleGeometry(2.9, 28), M.bone, body, false); d.position.set(x, (fretY(f) + fretY(f - 1)) / 2, BOARD_Z - 1.3 + crown(.5 + x / 52) + .08); }
  const nut = add(new THREE.BoxGeometry(44.5, 5, 9), M.bone); nut.position.set(0, NUT + 2.5, 4.5);

  // neck: half-round behind the fretboard, swelling into the heel
  const secs = []; for (let i = 0; i <= 40; i++) { const y = lerp(NUT + 6, -2, i / 40), h = Math.max(0, 1 - y / 62); secs.push([y, 14 + 3 * (NUT - y) / NUT + 74 * h ** 2.4, boardW(y) / 2 + 1 - 9 * h ** 2]); }
  add(grid(secs.length, 25, (r, c) => { const [y, d, w] = secs[r], a = Math.PI * c / 24; return [-Math.cos(a) * w, y, -(Math.sin(a) ** .85) * d]; }, false, () => [0, 0]), new THREE.MeshPhysicalMaterial({ color: "#0b0c15", roughness: .5, ...gloss, side: THREE.DoubleSide }));

  // headstock, tipped back 13 degrees
  const head = new THREE.Group(); head.position.set(0, NUT + 4, 2); head.rotation.x = -.23; root.add(head);
  const hs = new THREE.Shape(); hs.moveTo(-22, 0); hs.lineTo(22, 0); hs.bezierCurveTo(23, 14, 30, 20, 31, 34); hs.lineTo(37, 172); hs.bezierCurveTo(37.5, 181, 33, 183, 27, 181); hs.bezierCurveTo(14, 176, 8, 186, 0, 186); hs.bezierCurveTo(-8, 186, -14, 176, -27, 181); hs.bezierCurveTo(-33, 183, -37.5, 181, -37, 172); hs.lineTo(-31, 34); hs.bezierCurveTo(-30, 20, -23, 14, -22, 0);
  add(new THREE.ExtrudeGeometry(hs, { depth: 12, bevelEnabled: true, bevelThickness: 1.2, bevelSize: 1.2, bevelOffset: -1.2, bevelSegments: 4, curveSegments: 30 }).translate(0, 0, -14), M.black, head);
  const pua = add(new THREE.PlaneGeometry(30, 30), new THREE.MeshPhysicalMaterial({ transparent: true, roughness: .3, clearcoat: 1, map: texture(canvas(512, 512, (g) => petals(g, 256, 262, 235, (c, s) => { const q = c.createRadialGradient(0, 0, 0, 0, 0, s); q.addColorStop(.1, "#e39a35"); q.addColorStop(.5, "#f7cf86"); q.addColorStop(1, "#fff3d8"); return q; }, "#c97716"))) }), head, false); pua.position.set(0, 160, -.6);
  const posts = [];
  for (const s of [-1, 1]) for (let i = 0; i < 3; i++) {
    const y = 46 + i * 42, x = s * (21 + i * 1.5), t = new THREE.Group(); t.position.set(x, y, -.8); head.add(t);
    add(new THREE.CylinderGeometry(6.2, 6.8, 1.6, 32).rotateX(Math.PI / 2), M.chrome, t).position.z = .6;
    add(new THREE.CylinderGeometry(3.1, 3.1, 14, 24).rotateX(Math.PI / 2), M.chrome, t).position.z = 6;
    add(new THREE.CylinderGeometry(3.6, 3.1, 2, 24).rotateX(Math.PI / 2), M.chrome, t).position.z = 13;
    add(new THREE.CylinderGeometry(1.9, 1.9, 24, 16).rotateZ(Math.PI / 2), M.chrome, t).position.set(s * 17, 0, -17);
    add(new THREE.SphereGeometry(1, 32, 24).scale(7.5, 9.5, 4.2), M.chrome, t).position.set(s * 32, 0, -17);
    add(new THREE.CapsuleGeometry(7, 8, 6, 20), M.chrome, t).position.set(s * 1, 0, -17);
    posts[s < 0 ? i : 5 - i] = head.localToWorld(new THREE.Vector3(x, y, 8));  // low E, A, D left; G, B, high E right
  }
  head.updateMatrixWorld(true);
  [-1, 1].forEach((s) => { for (let i = 0; i < 3; i++) posts[s < 0 ? i : 5 - i] = head.localToWorld(new THREE.Vector3(s * (21 + i * 1.5) - s * 3.1, 46 + i * 42, 8)); });

  // strings
  const strings = [], R = [1.1, .95, .82, .7, .58, .52];
  const rod = (a, b, r, mat) => { const d = b.clone().sub(a), m = add(new THREE.CylinderGeometry(r, r, d.length(), 8, 1), mat); m.position.copy(a).add(b).multiplyScalar(.5); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize()); return m; };
  for (let i = 0; i < 6; i++) {
    const u = i / 5 - .5, mat = i < 4 ? M.bronze : M.steel, r = R[i];
    const n = new THREE.Vector3(u * 36, NUT + 2.5, 9.3), sd = new THREE.Vector3(u * 54, SADDLE - u * -.045 * -54, 14.7), pin = new THREE.Vector3(u * 54, SADDLE - 12, 11.5);
    const g = new THREE.CylinderGeometry(r, r, 1, 8, 48); const L = n.distanceTo(sd);
    const m = add(g.scale(1, L, 1), mat); m.position.copy(n).add(sd).multiplyScalar(.5); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), n.clone().sub(sd).normalize());
    m.userData = { base: g.attributes.position.array.slice(), L, amp: 0, t0: 0 }; strings.push(m);
    rod(sd, pin, r, mat); rod(n, posts[i], r, mat);
    add(new THREE.TorusGeometry(3.4, r, 6, 20), mat).position.copy(posts[i]).add(new THREE.Vector3(i < 3 ? -3 : 3, 0, 0));
    const p = add(new THREE.SphereGeometry(3.3, 20, 14).scale(1, 1, .75), M.bone); p.position.set(u * 54, SADDLE - 13, 11.8);
    const dot = add(new THREE.CircleGeometry(1.05, 16), M.black, body, false); dot.position.set(u * 54, SADDLE - 13, 14.35);
  }
  root.userData = { strings };
  return root;
}

/* ---------- the window: the sun shines through this picture, so the panes land on the wall AND bend over the guitar ---------- */
function windowLight() {
  const S = 1024, layer = (soft, draw) => {
    let a = Float32Array.from({ length: S * S }, ((px) => (_, i) => px[i * 4 + 3] / 255)(canvas(S, S, draw).getContext("2d").getImageData(0, 0, S, S).data));
    for (let i = 0; i < 3; i++) a = blur(blur(a, 1, soft), S, soft); return a;
  };
  const panes = layer(3, (g) => { g.translate(430, 585); g.rotate(-.16); for (let i = 0; i < 4; i++) for (let j = 0; j < 5; j++) g.fillRect(-424 + i * 216, -638 + j * 214, 196, 194); });
  const palm = layer(7, (g) => {  // fronds hang further from the wall than the frame, so their shadow is softer
    g.lineCap = "round";
    for (const [x, y, a0, n, R] of [[250, 850, -1.1, 15, 360], [800, 190, 2.5, 15, 330]]) for (let i = 0; i < n; i++) for (const side of [-1, 1]) {
      const t = i / n, px = x + Math.cos(a0 + t * .5) * R * t, py = y + Math.sin(a0 + t * .5) * R * t, a = a0 + t * .5 + side * (1.05 - t * .55), len = 170 * Math.sin(Math.PI * (t * .8 + .18));
      g.lineWidth = 15; g.beginPath(); g.moveTo(px, py); g.quadraticCurveTo(px + Math.cos(a) * len * .6, py + Math.sin(a) * len * .6, px + Math.cos(a + side * .25) * len, py + Math.sin(a + side * .25) * len + 14); g.stroke();
    }
  });
  const c = canvas(S, S, (g) => { const im = g.createImageData(S, S); for (let q = 0; q < S * S; q++) { const v = 255 * Math.min(1, panes[q]) * (1 - .85 * Math.min(1, palm[q])); im.data.set([v, v, v, 255], q * 4); } g.putImageData(im, 0, 0); });
  return texture(c, false);
}

/* ---------- behind the panel: a note in cream paint ---------- */
function hiPaint() {
  return canvas(1024, 640, (g) => {
    g.lineCap = g.lineJoin = "round"; const r = rng(3);
    const brush = (pts, w) => {  // a wide brush: many bristles side by side, some running dry before the end
      const c = new THREE.CatmullRomCurve3(pts.map(([x, y]) => new THREE.Vector3(x, y, 0))), P = c.getSpacedPoints(120), T = P.map((_, i) => c.getTangentAt(i / 120));
      for (let b = 0; b < 30; b++) {
        const e = b / 29 * 2 - 1, end = 120 - Math.floor(r() * r() * 16), tone = r() * 18; g.strokeStyle = `rgba(${232 + tone},${216 + tone},${176 + tone},.92)`; g.lineWidth = w / 30 * 2.4;
        g.beginPath(); for (let i = Math.floor(r() * 3); i < end; i++) { const o = e * w / 2 * (1 - .25 * i / 120); i ? g.lineTo(P[i].x - T[i].y * o, P[i].y + T[i].x * o) : g.moveTo(P[i].x - T[i].y * o, P[i].y + T[i].x * o); } g.stroke();
      }
    };
    const dab = (x, y, s) => { g.fillStyle = "#efdfb8"; g.beginPath(); for (let a = 0; a < 6.28; a += .1) { const q = s * (1 + .06 * Math.sin(a * 3 + x)); g.lineTo(x + Math.cos(a) * q, y + Math.sin(a) * q); } g.closePath(); g.lineWidth = 6; g.strokeStyle = "#efdfb8"; g.fill(); g.stroke(); };
    brush([[120, 126], [110, 300], [122, 506]], 50); brush([[346, 104], [336, 300], [346, 494]], 50); brush([[112, 324], [220, 300], [342, 306]], 46);
    brush([[486, 288], [480, 390], [490, 496]], 48); dab(486, 190, 29);
    dab(668, 226, 33); dab(668, 432, 33);
    brush([[790, 110], [886, 210], [896, 350], [800, 530]], 50);
  });
}

/* ---------- the scene: wall, light, and the hands-on part ---------- */
function softboxes() {  // what the lacquer and chrome reflect
  const s = new THREE.Scene(); s.background = new THREE.Color("#0d0f16");
  const box = (w, h, x, y, z, c, k) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(k), side: THREE.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); s.add(m); };
  box(1.8, 9, -10, 5, 2.5, "#fff4e2", 5); box(2, 10, 9, 1, 3, "#cfe2ff", 4); box(12, 3, 0, 10, 2, "#fff0d8", 3); box(14, 6, 0, -9, 4, "#c98a3c", 1); box(6, 6, 3, 3, -9, "#dfeaff", 2.5);
  return s;
}
export function mountGuitar(el, { still = false, onPluck = () => {} } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.toneMapping = THREE.NeutralToneMapping; renderer.toneMappingExposure = 1;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.VSMShadowMap;
  el.append(renderer.domElement);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(24, 1, 100, 6000);
  const pm = new THREE.PMREMGenerator(renderer); scene.environment = pm.fromScene(softboxes(), .03).texture; scene.environmentIntensity = .4;
  // the wall: dark oak planks (photo: ambientCG Wood048, CC0, stained dark and cut into planks)
  const oak = new THREE.TextureLoader().load("oak.jpg", () => wake()); oak.colorSpace = THREE.SRGBColorSpace; oak.anisotropy = 16;
  const back = new THREE.Mesh(new THREE.PlaneGeometry(2600, 2600), new THREE.MeshStandardMaterial({ map: oak, bumpMap: oak, bumpScale: 3, roughness: .78, envMapIntensity: .35 }));
  const hi = new THREE.Mesh(new THREE.PlaneGeometry(1, .625), new THREE.MeshStandardMaterial({ map: texture(hiPaint()), transparent: true, roughness: 1, envMapIntensity: .4 })); hi.receiveShadow = true; scene.add(hi);
  back.position.z = -330; back.receiveShadow = true; scene.add(back);
  const SUN = [-900, 900, 1450], key = new THREE.SpotLight("#ffe8c4", 7.4, 0, .66, .25, 0); key.map = windowLight(); key.castShadow = true;
  Object.assign(key.shadow.camera, { near: 700, far: 4000 }); key.shadow.mapSize.set(2048, 2048); key.shadow.radius = 7; key.shadow.blurSamples = 20; key.shadow.bias = -.0006; key.shadow.normalBias = 2;
  scene.add(key, key.target, new THREE.HemisphereLight("#e6ecff", "#8a5a34", .75));

  const guitar = buildGuitar(), spin = new THREE.Group(), tilt = new THREE.Group(); // tilt = how it hangs; spin = your hand on it
  guitar.position.set(0, 60, 52); spin.add(guitar); tilt.add(spin); scene.add(tilt);
  const strings = guitar.userData.strings;

  const REST = { x: -.06, y: -.34 }; let look = { x: 0, y: 0 }, turn = { x: 0, y: 0 }, vel = { x: 0, y: 0 }, drag = null, raf = 0, last = 0;
  const now = { x: REST.x, y: REST.y };
  function frame(t) {
    const dt = Math.min(.05, (t - last) / 1000 || .016); last = t; let busy = !!drag;
    if (!drag) {  // let go: it coasts, then swings back round to the front
      turn.y += vel.y * dt; turn.x += vel.x * dt; const f = Math.exp(-2.2 * dt); vel.x *= f; vel.y *= f;
      if (Math.abs(vel.y) < .5) { const home = Math.round(turn.y / (2 * Math.PI)) * 2 * Math.PI, k = 1 - Math.exp(-1.6 * dt); turn.y += (home - turn.y) * k; turn.x += -turn.x * k; if (Math.abs(home - turn.y) > .001 || Math.abs(turn.x) > .001) busy = true; else { turn.y = turn.x = 0; } } else busy = true;
    }
    const k = 1 - Math.exp(-(drag ? 22 : 6) * dt), tx = REST.x + look.x + turn.x, ty = REST.y + look.y + turn.y;
    now.x += (tx - now.x) * k; now.y += (ty - now.y) * k; if (Math.abs(tx - now.x) + Math.abs(ty - now.y) > .0005) busy = true;
    spin.rotation.set(now.x, now.y, 0);
    for (const m of strings) { const d = m.userData; if (!d.amp) continue; const a = (t - d.t0) / 1000, e = d.amp * Math.exp(-4 * a); const p = m.geometry.attributes.position, on = e > .05; for (let i = 0; i < p.count; i++) { const y = d.base[i * 3 + 1]; p.setX(i, d.base[i * 3] + (on ? e * Math.sin(a * 95) * Math.cos(Math.PI * y / d.L) : 0)); } p.needsUpdate = true; if (on) busy = true; else d.amp = 0; }
    renderer.render(scene, camera); raf = busy ? requestAnimationFrame(frame) : 0;
  }
  const wake = () => { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } };
  let left = 0, center = .5;  // left = how much of the scene the form covers, in px
  function fit() {
    const w = el.clientWidth, h = el.clientHeight; if (!w || !h) return;
    const size = renderer.getSize(new THREE.Vector2()); if (size.x !== w || size.y !== h) renderer.setSize(w, h);
    const wide = h < 480 && w / h > 1.1, vis = wide ? Math.max(1160 / (w / h), 560) : 1170, unit = vis / h;  // unit = mm per pixel at the guitar
    camera.aspect = w / h; camera.position.set(0, 0, vis / 2 / Math.tan(camera.fov * Math.PI / 360)); camera.updateProjectionMatrix();
    const room = w - left; center = (left + room / 2) / w;
    tilt.rotation.z = wide ? -1.25 : -.36; tilt.scale.setScalar(wide ? 1 : THREE.MathUtils.clamp(room * unit / 780, .42, 1));
    tilt.position.set((center - .5) * w * unit, wide ? 0 : -10, 0);  // the guitar slides along the wall, the wall stays put
    key.position.set(tilt.position.x + SUN[0], SUN[1], SUN[2]); key.target.position.set(tilt.position.x, 0, 0);
    const far = 1 + 330 / camera.position.z, atWall = unit * far; back.scale.setScalar(Math.max(1, w * atWall / 2500));
    const hw = Math.min(200, w * .15); hi.scale.setScalar(hw * atWall); hi.position.set((w * .04 + hw / 2 - w / 2) * atWall, h * .06 * atWall, -329); hi.visible = left < w * .3 && !wide && w > 860;
    wake();
  }
  new ResizeObserver(fit).observe(el);

  if (!still) addEventListener("pointermove", (e) => { if (e.pointerType === "touch" || drag || !el.clientWidth) return; const r = el.getBoundingClientRect(); if (r.bottom < 0) return; look.y = THREE.MathUtils.clamp((e.clientX - r.left - r.width * center) / innerWidth, -1, 1) * .55; look.x = THREE.MathUtils.clamp((e.clientY - r.top - r.height / 2) / innerHeight, -1, 1) * .38; wake(); });
  const ray = new THREE.Raycaster(), pluck = (i) => { const d = strings[i].userData; d.amp = still ? 0 : 2.6 - i * .25; d.t0 = performance.now(); wake(); };
  function stringAt(e) {
    const r = el.getBoundingClientRect(); ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2), camera);
    const inv = guitar.matrixWorld.clone().invert(), o = ray.ray.origin.clone().applyMatrix4(inv), d = ray.ray.direction.clone().transformDirection(inv); if (d.z >= 0) return -1;
    const p = o.addScaledVector(d, (12 - o.z) / d.z); if (p.y > NUT || p.y < SADDLE) return -1; const f = (NUT - p.y) / SCALE, gap = lerp(36, 54, f) / 5, i = Math.round(p.x / gap + 2.5); return i >= 0 && i < 6 && Math.abs(p.x / gap + 2.5 - i) < .48 ? i : -1;
  }
  let over = -1;
  el.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, t: e.timeStamp, far: 0 }; vel = { x: 0, y: 0 }; el.setPointerCapture(e.pointerId); el.classList.add("held"); wake(); });
  el.addEventListener("pointermove", (e) => {
    if (!drag) { const i = stringAt(e); if (i >= 0 && i !== over) pluck(i); over = i; return; }
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y, dt = Math.max(8, e.timeStamp - drag.t) / 1000; drag.far += Math.abs(dx) + Math.abs(dy);
    turn.y += dx * .0085; turn.x = THREE.MathUtils.clamp(turn.x + dy * .004, -.45, .45); vel.y = THREE.MathUtils.clamp(lerp(vel.y, dx * .0085 / dt, .5), -14, 14); vel.x = 0; Object.assign(drag, { x: e.clientX, y: e.clientY, t: e.timeStamp });
  });
  const drop = (e) => { if (!drag) return; if (e.type === "pointerup" && drag.far < 5) { const i = stringAt(e); if (i >= 0) { pluck(i); onPluck(i); } } if (e.timeStamp - drag.t > 90 || still) vel = { x: 0, y: 0 }; drag = null; el.classList.remove("held"); wake(); };
  el.addEventListener("pointerup", drop); el.addEventListener("pointercancel", drop);
  fit();
  return { setLeft: (px) => { left = px; fit(); }, pluck, hi, turnBy: (a) => { turn.y += a; wake(); }, scene, back, key, renderer, wake };
}
