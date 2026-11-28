/* "Vignette Bloom" — повний Canvas2D-пайплайн ASCII/mosaic-ефекту як фон сайту.
   1 фон → 2 сітка/семплінг → 3 фігури renderMode → 4 кольорокорекція → 5 pfx → 6 світло → 7 маска → 8 анімація.
   Фото: data-src у <canvas id="bg-canvas"> (за замовчуванням static/img/bg.webp). Параметри — об'єкт CFG нижче. */
(function () {
  "use strict";
  const CFG = {
    renderMode: "mosaic", bgMode: "blur", bgBlur: 22, bgOpacity: 62, bgColor: "#0a0a0a",
    cellSize: 14, coverage: 100, invert: false, styleBlend: "source-over",
    charSet: "standard", customChars: "", brightness: 6, contrast: 112, edgeEmphasis: 0, density: 0,
    toneCurve: [{ x: 0, y: 0 }, { x: 1, y: 1 }],
    tint: "#3ca6ff", tintOpacity: 0, overlayBlend: "multiply", saturation: 100, grayscale: 0,
    blurType: "off", blurAmount: 35,
    pfx: {
      vignette: { enabled: false, intensity: 10 }, scanLines: { enabled: false, intensity: 40 },
      chromatic: { enabled: false, intensity: 15 }, bloom: { enabled: true, intensity: 16 },
      filmGrain: { enabled: false, intensity: 30 }, glitch: { enabled: false, intensity: 20 },
      pixelate: { enabled: false, intensity: 15 }, halftone: { enabled: false, intensity: 20 },
      filmDust: { enabled: false, intensity: 20 },
    },
    animated: true, animStyle: "wave",
    animSpeed: { enabled: true, intensity: 100 }, animIntensity: { enabled: true, intensity: 60 },
    lights: { enabled: false, points: [] },
    mask: { enabled: false, invert: false, dataUrl: null },
  };

  const canvas = document.getElementById("bg-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const reduce = !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
  const TAU = Math.PI * 2;
  const mk = (w, h) => { const c = document.createElement("canvas"); c.width = Math.max(1, w | 0); c.height = Math.max(1, h | 0); return c; };
  const clamp = (v, a = 0, b = 1) => (v < a ? a : v > b ? b : v);
  const hash = (x, y, s = 0) => { const h = Math.sin(x * 127.1 + y * 311.7 + s * 74.7) * 43758.5453; return h - Math.floor(h); };

  let W = 0, H = 0, cols = 0, rows = 0, cs = 16, N = 0;
  let source = null, photo = null, bg = null, reveal = null;
  let cR, cG, cB, cL, edge, hR, hG, hB;      // дані комірок (після кольорокорекції) та половинки для halfblocks
  let lut = new Uint8Array(256), tint = [0, 0, 0];
  let wk = null, sm = null, rc = null, raf = 0, last = 0, frameNo = 0, t0 = performance.now(), grain = null;
  let px = 0.5, py = 0.42, ptx = 0.5, pty = 0.42;
  addEventListener("pointermove", (e) => { ptx = e.clientX / innerWidth; pty = e.clientY / innerHeight; }, { passive: true });

  /* ---------- допоміжне: LUT кривої, tint, кольорокорекція (крок 4) ---------- */
  function prepare() {
    const pts = CFG.toneCurve.slice().sort((a, b) => a.x - b.x);
    for (let i = 0; i < 256; i++) {
      const x = i / 255; let y = x;
      for (let k = 0; k < pts.length - 1; k++) {
        if (x >= pts[k].x && x <= pts[k + 1].x) { const f = (x - pts[k].x) / ((pts[k + 1].x - pts[k].x) || 1); y = pts[k].y + (pts[k + 1].y - pts[k].y) * f; break; }
      }
      lut[i] = Math.round(clamp(y) * 255);
    }
    const h = CFG.tint.replace("#", ""); tint = [0, 2, 4].map((o) => parseInt(h.slice(o, o + 2), 16) / 255);
  }
  const BLEND = { multiply: (a, b) => a * b, screen: (a, b) => 1 - (1 - a) * (1 - b), overlay: (a, b) => (a < 0.5 ? 2 * a * b : 1 - 2 * (1 - a) * (1 - b)), normal: (a, b) => b };
  function adjust(r, g, b) {
    const B = CFG.brightness / 100, C = CFG.contrast / 100, S = CFG.saturation / 100, G = CFG.grayscale / 100;
    let v = [r / 255, g / 255, b / 255].map((x) => clamp((x * (1 + B) - 0.5) * C + 0.5));
    const l = 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
    v = v.map((x) => { x = clamp(l + (x - l) * S); return x + (l - x) * G; });
    v = v.map((x) => lut[Math.round(clamp(x) * 255)] / 255);
    if (CFG.tintOpacity > 0) { const f = BLEND[CFG.overlayBlend] || BLEND.multiply, o = CFG.tintOpacity / 100; v = v.map((x, i) => x + (f(x, tint[i]) - x) * o); }
    return v.map((x) => clamp(x) * 255);
  }

  /* ---------- джерело зображення ---------- */
  function proceduralSource() {
    const c = mk(640, 360), g = c.getContext("2d");
    const sky = g.createLinearGradient(0, 0, 0, 360);
    sky.addColorStop(0, "#0c1026"); sky.addColorStop(0.55, "#58406a"); sky.addColorStop(0.72, "#f4a060"); sky.addColorStop(0.73, "#1a1420"); sky.addColorStop(1, "#0b0b10");
    g.fillStyle = sky; g.fillRect(0, 0, 640, 360);
    const sun = g.createRadialGradient(430, 255, 0, 430, 255, 190);
    sun.addColorStop(0, "rgba(255,220,160,.95)"); sun.addColorStop(1, "rgba(255,160,90,0)"); g.fillStyle = sun; g.fillRect(0, 0, 640, 360);
    [["#2a2036", 250, 40], ["#1b1626", 280, 30], ["#100e18", 310, 24]].forEach(([col, base, amp], k) => {
      g.fillStyle = col; g.beginPath(); g.moveTo(0, 360);
      for (let x = 0; x <= 640; x += 16) g.lineTo(x, base - amp * (0.6 + 0.4 * Math.sin(x * 0.015 + k * 2)) - amp * 0.5 * Math.sin(x * 0.05 + k));
      g.lineTo(640, 360); g.fill();
    });
    return c;
  }
  function loadSource(done) {
    const src = canvas.dataset.src;
    if (!src) { source = proceduralSource(); return done(); }
    const img = new Image();
    img.onload = () => { source = img; done(); };
    img.onerror = () => { source = proceduralSource(); done(); };
    img.src = src;
  }

  /* ---------- крок 1–2: фон, сітка, семплінг ---------- */
  function build() {
    W = canvas.width = innerWidth; H = canvas.height = innerHeight;
    cs = W < 700 ? Math.round(CFG.cellSize * 0.75) : CFG.cellSize;
    cols = Math.ceil(W / cs); rows = Math.ceil(H / cs); N = cols * rows;
    const sw = source.naturalWidth || source.width, sh = source.naturalHeight || source.height;
    const k = Math.max(W / sw, H / sh);
    photo = mk(W, H);
    const pc = photo.getContext("2d");
    pc.imageSmoothingQuality = "high";
    pc.drawImage(source, (sw - W / k) / 2, (sh - H / k) / 2, W / k, H / k, 0, 0, W, H);
    // краї фото майже чорні: піднімаємо тіні, щоб фон криш весь екран, а не виглядав вставленою плямою
    const pd = pc.getImageData(0, 0, W, H), pxd = pd.data;
    for (let p = 0; p < pxd.length; p += 4) { pxd[p] = 36 + pxd[p] * 0.86; pxd[p + 1] = 36 + pxd[p + 1] * 0.86; pxd[p + 2] = 36 + pxd[p + 2] * 0.86; }
    pc.putImageData(pd, 0, 0);

    // сітка: колонки × (рядки*2) — подвійна вертикальна деталь для halfblocks
    const smp = mk(cols, rows * 2), sc = smp.getContext("2d", { willReadFrequently: true });
    sc.imageSmoothingQuality = "high"; sc.drawImage(photo, 0, 0, cols, rows * 2);
    const d = sc.getImageData(0, 0, cols, rows * 2).data;
    hR = new Float32Array(N * 2); hG = new Float32Array(N * 2); hB = new Float32Array(N * 2);
    for (let p = 0; p < N * 2; p++) { const a = adjust(d[p * 4], d[p * 4 + 1], d[p * 4 + 2]); hR[p] = a[0]; hG[p] = a[1]; hB[p] = a[2]; }
    cR = new Float32Array(N); cG = new Float32Array(N); cB = new Float32Array(N); cL = new Float32Array(N); edge = new Float32Array(N);
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      const a = (2 * j) * cols + i, b = a + cols, idx = j * cols + i;
      cR[idx] = (hR[a] + hR[b]) / 2; cG[idx] = (hG[a] + hG[b]) / 2; cB[idx] = (hB[a] + hB[b]) / 2;
      cL[idx] = (0.2126 * cR[idx] + 0.7152 * cG[idx] + 0.0722 * cB[idx]) / 255;
    }
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      const idx = j * cols + i, R = i < cols - 1 ? cL[idx + 1] : cL[idx], D = j < rows - 1 ? cL[idx + cols] : cL[idx];
      edge[idx] = Math.abs(cL[idx] - R) + Math.abs(cL[idx] - D);
    }

    // фон за ефектом (bgMode / bgBlur / bgOpacity)
    bg = mk(W, H);
    const bc = bg.getContext("2d");
    if (CFG.bgMode === "blur") { try { bc.filter = `blur(${CFG.bgBlur}px)`; } catch (_) {} bc.globalAlpha = CFG.bgOpacity / 100; bc.drawImage(photo, 0, 0); }
    else if (CFG.bgMode === "original") { bc.globalAlpha = CFG.bgOpacity / 100; bc.drawImage(photo, 0, 0); }
    else if (CFG.bgMode === "solid") { bc.drawImage(photo, 0, 0); bc.globalAlpha = CFG.bgOpacity / 100; bc.fillStyle = CFG.bgColor; bc.fillRect(0, 0, W, H); }

    wk = mk(W, H); sm = mk(Math.ceil(W / 6), Math.ceil(H / 6));
    // крок 7: маска-«розкриття» назад до чистого фото
    reveal = null;
    if (CFG.mask.enabled && CFG.mask.dataUrl) {
      const mi = new Image();
      mi.onload = () => {
        const r = mk(W, H), rctx = r.getContext("2d"), m = mk(W, H);
        m.getContext("2d").drawImage(mi, 0, 0, W, H);
        rctx.drawImage(photo, 0, 0); rctx.globalCompositeOperation = CFG.mask.invert ? "destination-out" : "destination-in"; rctx.drawImage(m, 0, 0);
        reveal = r;
      };
      mi.src = CFG.mask.dataUrl;
    }
  }

  /* ---------- крок 3: фігури renderMode ---------- */
  const CHARSETS = { standard: " .:-=+*#%@", blocks: " ░▒▓█", binary: " 01", minimal: " .oO@" };
  const MATRIX = "ｱｲｳｴｵｶｷｸｹｺ0123456789:.=*+-<>";
  const poly = (c, pts) => { c.beginPath(); c.moveTo(pts[0], pts[1]); for (let k = 2; k < pts.length; k += 2) c.lineTo(pts[k], pts[k + 1]); c.closePath(); };
  const ngon = (c, cx, cy, r, n, rot) => { c.beginPath(); for (let k = 0; k < n; k++) { const a = rot + (k * TAU) / n; k ? c.lineTo(cx + Math.cos(a) * r, cy + Math.sin(a) * r) : c.moveTo(cx + Math.cos(a) * r, cy + Math.sin(a) * r); } c.closePath(); };
  const MODES = {
    mosaic(c, o) { const gap = 2 + (1 - (o.w * 0.5 + 0.5)) * o.A * 2.2; c.fillStyle = o.col; c.beginPath(); c.arc(o.cx, o.cy, Math.max(0.5, (o.s - gap) / 2), 0, TAU); c.fill(); },
    pixel(c, o) { c.fillStyle = o.col; c.fillRect(o.x, o.y, o.s + 0.5, o.s + 0.5); },
    dots(c, o) { const r = o.s * 0.5 * Math.sqrt(o.L) * o.dens * (1 + o.w * o.A * 0.2); if (r < 0.3) return; c.fillStyle = o.col; c.beginPath(); c.arc(o.cx, o.cy, r, 0, TAU); c.fill(); },
    cross(c, o) { const l = (o.s * 0.9 * o.dens * (0.35 + 0.65 * o.L)) / 2, th = Math.max(1.2, o.s * 0.16); c.fillStyle = o.col; c.fillRect(o.cx - l, o.cy - th / 2, l * 2, th); c.fillRect(o.cx - th / 2, o.cy - l, th, l * 2); },
    diamond(c, o) { const r = o.s * 0.55 * o.dens * (0.3 + 0.7 * o.L); c.fillStyle = o.col; poly(c, [o.cx, o.cy - r, o.cx + r, o.cy, o.cx, o.cy + r, o.cx - r, o.cy]); c.fill(); },
    lines(c, o) { const h = Math.max(1, o.s * 0.8 * o.L * o.dens); c.fillStyle = o.col; c.fillRect(o.x, o.cy - h / 2, o.s + 0.5, h); },
    diagonal(c, o) { c.strokeStyle = o.col; c.lineWidth = Math.max(1, o.s * 0.2 * (0.4 + o.L)); c.beginPath(); c.moveTo(o.x, o.y + o.s); c.lineTo(o.x + o.s, o.y); c.stroke(); },
    rings(c, o) { const r = o.s * 0.45 * o.dens * (0.3 + 0.7 * o.L); c.strokeStyle = o.col; c.lineWidth = Math.max(1, o.s * 0.1); c.beginPath(); c.arc(o.cx, o.cy, r, 0, TAU); c.stroke(); },
    hearts(c, o) { const r = o.s * 0.45 * o.dens * (0.4 + 0.6 * o.L), x = o.cx, y = o.cy; c.fillStyle = o.col; c.beginPath(); c.moveTo(x, y + r * 0.9); c.bezierCurveTo(x + r * 1.4, y - r * 0.1, x + r * 0.7, y - r * 1.1, x, y - r * 0.35); c.bezierCurveTo(x - r * 0.7, y - r * 1.1, x - r * 1.4, y - r * 0.1, x, y + r * 0.9); c.fill(); },
    stars(c, o) { const R = o.s * 0.55 * o.dens * (0.4 + 0.6 * o.L); c.fillStyle = o.col; c.beginPath(); for (let k = 0; k < 10; k++) { const a = -Math.PI / 2 + (k * Math.PI) / 5, r = k % 2 ? R * 0.45 : R; k ? c.lineTo(o.cx + Math.cos(a) * r, o.cy + Math.sin(a) * r) : c.moveTo(o.cx + Math.cos(a) * r, o.cy + Math.sin(a) * r); } c.closePath(); c.fill(); },
    hexagons(c, o) { c.fillStyle = o.col; ngon(c, o.cx + (o.j & 1 ? o.s / 2 : 0), o.cy, o.s * 0.58 * o.dens, 6, Math.PI / 6); c.fill(); },
    triangles(c, o) {
      const x = o.x, y = o.y, s = o.s, f = hash(o.i, o.j, 2) > 0.5;
      c.fillStyle = o.col; poly(c, f ? [x, y, x + s, y, x, y + s] : [x, y, x + s, y + s, x, y + s]); c.fill();
      c.fillStyle = `rgb(${(o.r * 0.9) | 0},${(o.g * 0.9) | 0},${(o.b * 0.9) | 0})`; poly(c, f ? [x + s, y, x + s, y + s, x, y + s] : [x, y, x + s, y, x + s, y + s]); c.fill();
    },
    bubbles(c, o) { const r = o.s * 0.46 * o.dens * (0.35 + 0.65 * o.L); c.fillStyle = o.col; c.globalAlpha = 0.35; c.beginPath(); c.arc(o.cx, o.cy, r, 0, TAU); c.fill(); c.globalAlpha = 1; c.strokeStyle = o.col; c.lineWidth = 1; c.stroke(); c.fillStyle = "rgba(255,255,255,.55)"; c.beginPath(); c.arc(o.cx - r * 0.35, o.cy - r * 0.35, r * 0.2, 0, TAU); c.fill(); },
    hatch(c, o) { const d = 1 - o.L, x = o.x, y = o.y, s = o.s; c.strokeStyle = o.col; c.lineWidth = 1; c.beginPath(); if (d > 0.12) { c.moveTo(x, y + s); c.lineTo(x + s, y); } if (d > 0.4) { c.moveTo(x, y); c.lineTo(x + s, y + s); } if (d > 0.65) { c.moveTo(x, o.cy); c.lineTo(x + s, o.cy); } if (d > 0.85) { c.moveTo(o.cx, y); c.lineTo(o.cx, y + s); } c.stroke(); },
    halfblocks(c, o) { const k = 2 * o.j * cols + o.i, m = o.mod, h = o.s / 2; c.fillStyle = `rgb(${Math.min(255, hR[k] * m) | 0},${Math.min(255, hG[k] * m) | 0},${Math.min(255, hB[k] * m) | 0})`; c.fillRect(o.x, o.y, o.s + 0.5, h + 0.3); const q = k + cols; c.fillStyle = `rgb(${Math.min(255, hR[q] * m) | 0},${Math.min(255, hG[q] * m) | 0},${Math.min(255, hB[q] * m) | 0})`; c.fillRect(o.x, o.y + h, o.s + 0.5, h + 0.3); },
    characters(c, o) { const set = CFG.charSet === "custom" && CFG.customChars ? CFG.customChars : CHARSETS[CFG.charSet] || CHARSETS.standard, ch = set[Math.floor(clamp(o.L) * (set.length - 1))]; if (ch === " ") return; c.fillStyle = o.col; c.fillText(ch, o.cx, o.cy); },
    hexdump(c, o) { const ch = "0123456789ABCDEF"[Math.floor(clamp(o.L * 0.8 + hash(o.i, o.j, Math.floor(o.t)) * 0.2) * 15)]; c.globalAlpha = 0.45 + 0.55 * o.L; c.fillStyle = o.col; c.fillText(ch, o.cx, o.cy); c.globalAlpha = 1; },
    braille(c, o) { c.fillStyle = o.col; const r = Math.max(0.7, o.s * 0.09); for (let dx = 0; dx < 2; dx++) for (let dy = 0; dy < 4; dy++) if (o.L > hash(o.i * 2 + dx, o.j * 4 + dy, 5)) { c.beginPath(); c.arc(o.x + o.s * (0.3 + dx * 0.4), o.y + o.s * (0.12 + dy * 0.25), r, 0, TAU); c.fill(); } },
    dither(c, o) { const h = o.s / 2, T = [0, 0.5, 0.75, 0.25]; c.fillStyle = o.col; for (let k = 0; k < 4; k++) if (o.L > T[k]) c.fillRect(o.x + (k & 1) * h, o.y + (k >> 1) * h, h + 0.3, h + 0.3); },
    matrix(c, o) {
      const sp = 0.6 + hash(o.i, 0, 3) * 0.9, trail = 8 + hash(o.i, 0, 5) * 10, len = rows + trail, head = (o.t * sp * 5 + hash(o.i, 0, 9) * len) % len, d = head - o.j;
      let I = d >= 0 && d < trail ? 1 - d / trail : 0; I = Math.max(I, o.L * 0.12); if (I < 0.03) return;
      c.fillStyle = d >= 0 && d < 1.2 ? `rgba(220,255,220,${I})` : `rgba(40,${(160 + 95 * I) | 0},70,${I})`;
      c.fillText(MATRIX[Math.floor(hash(o.i, o.j, Math.floor(o.t * 3 + o.j)) * MATRIX.length)], o.cx, o.cy);
    },
    voxel(c, o) { const x = o.x, y = o.y, s = o.s; c.fillStyle = o.col; c.fillRect(x, y, s, s); c.fillStyle = "rgba(255,255,255,.28)"; poly(c, [x, y, x + s, y, x + s * 0.75, y + s * 0.3, x + s * 0.25, y + s * 0.3]); c.fill(); c.fillStyle = "rgba(0,0,0,.28)"; poly(c, [x + s, y, x + s, y + s, x + s * 0.75, y + s * 0.7, x + s * 0.75, y + s * 0.3]); c.fill(); },
    lego(c, o) { c.fillStyle = o.col; c.fillRect(o.x + 0.5, o.y + 0.5, o.s - 1, o.s - 1); c.fillStyle = "rgba(0,0,0,.25)"; c.beginPath(); c.arc(o.cx + 0.8, o.cy + 0.8, o.s * 0.28, 0, TAU); c.fill(); c.fillStyle = "rgba(255,255,255,.28)"; c.beginPath(); c.arc(o.cx, o.cy, o.s * 0.28, 0, TAU); c.fill(); },
    disco(c, o) { const hue = (hash(o.i, o.j) * 360 + o.t * 60) % 360; c.fillStyle = `hsl(${hue | 0},80%,${(20 + 60 * o.L) | 0}%)`; c.beginPath(); c.arc(o.cx, o.cy, o.s * 0.5 * (0.5 + 0.5 * o.L) * o.dens, 0, TAU); c.fill(); if (hash(o.i, o.j, Math.floor(o.t * 6)) > 0.97) { c.fillStyle = "#fff"; c.fillRect(o.cx - 1, o.cy - 1, 2, 2); } },
    mixed(c, o) { const m = ["mosaic", "dots", "diamond", "cross"][Math.floor(hash(o.i, o.j, 3) * 4)]; MODES[m](c, o); },
    contour(c, o) { const K = 0.14, a = Math.floor(cL[o.idx] / K), R = o.i < cols - 1 ? cL[o.idx + 1] : cL[o.idx], D = o.j < rows - 1 ? cL[o.idx + cols] : cL[o.idx]; c.strokeStyle = o.col; c.lineWidth = 1.4; c.beginPath(); if (Math.floor(R / K) !== a) { c.moveTo(o.x + o.s, o.y); c.lineTo(o.x + o.s, o.y + o.s); } if (Math.floor(D / K) !== a) { c.moveTo(o.x, o.y + o.s); c.lineTo(o.x + o.s, o.y + o.s); } c.stroke(); },
  };
  const TEXT_MODES = { characters: 1, hexdump: 1, matrix: 1 };

  /* ---------- крок 8: анімація ---------- */
  function waveAt(i, j, t) {
    switch (CFG.animStyle) {
      case "pulse": return Math.sin(t * 2 + (i + j) * 0.02);
      case "shimmer": return Math.sin(t * 3 + hash(i, j) * TAU);
      case "ripple": return Math.sin(Math.hypot(i - cols / 2, (j - rows / 2) * 1.2) * 0.45 - t * 2.4);
      case "flicker": return hash(i, j, Math.floor(t * 8)) * 2 - 1;
      default: return Math.sin(i * 0.32 + j * 0.21 - t * 1.6);
    }
  }

  /* ---------- крок 5–7: пост-ефекти, світло, маска ---------- */
  const copyTo = (dst, src) => { const d = dst.getContext("2d"); d.globalCompositeOperation = "source-over"; d.clearRect(0, 0, dst.width, dst.height); d.drawImage(src, 0, 0); };
  function applyBlur() {
    if (CFG.blurType === "off") return;
    copyTo(wk, canvas); ctx.clearRect(0, 0, W, H);
    try { ctx.filter = `blur(${(CFG.blurAmount / 100) * 12}px)`; } catch (_) {}
    ctx.drawImage(wk, 0, 0); ctx.filter = "none";
  }
  function post(t) {
    const P = CFG.pfx, on = (k) => P[k] && P[k].enabled, I = (k) => P[k].intensity / 100;
    ctx.save();
    if (on("pixelate")) { const f = Math.max(2, Math.round(2 + I("pixelate") * 14)), p = mk(Math.ceil(W / f), Math.ceil(H / f)); p.getContext("2d").drawImage(canvas, 0, 0, p.width, p.height); ctx.imageSmoothingEnabled = false; ctx.clearRect(0, 0, W, H); ctx.drawImage(p, 0, 0, W, H); ctx.imageSmoothingEnabled = true; }
    if (on("chromatic")) {
      const o = I("chromatic") * 8; copyTo(wk, canvas); rc = rc || mk(W, H);
      const rx = rc.getContext("2d"); ctx.clearRect(0, 0, W, H); ctx.globalCompositeOperation = "lighter";
      [["#f00", -o], ["#0f0", 0], ["#00f", o]].forEach(([col, dx]) => {
        rx.globalCompositeOperation = "source-over"; rx.clearRect(0, 0, W, H); rx.drawImage(wk, 0, 0);
        rx.globalCompositeOperation = "multiply"; rx.fillStyle = col; rx.fillRect(0, 0, W, H);
        rx.globalCompositeOperation = "destination-in"; rx.drawImage(wk, 0, 0); ctx.drawImage(rc, dx, 0);
      });
      ctx.globalCompositeOperation = "source-over";
    }
    if (on("glitch") && hash(Math.floor(t * 10), 1) > 1 - I("glitch") * 0.6) {
      copyTo(wk, canvas);
      for (let k = 0; k < 1 + Math.floor(I("glitch") * 6); k++) { const sy = hash(frameNo, k, 4) * H, sh = 6 + hash(frameNo, k, 5) * 40, dx = (hash(frameNo, k, 6) - 0.5) * I("glitch") * 120; ctx.drawImage(wk, 0, sy, W, sh, dx, sy, W, sh); }
    }
    if (on("bloom")) { sm.getContext("2d").clearRect(0, 0, sm.width, sm.height); sm.getContext("2d").drawImage(canvas, 0, 0, sm.width, sm.height); ctx.globalCompositeOperation = "lighter"; ctx.globalAlpha = I("bloom") * 0.8; ctx.drawImage(sm, 0, 0, W, H); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over"; }
    if (on("halftone")) { const p = mk(6, 6), g = p.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, 6, 6); g.fillStyle = "#000"; g.beginPath(); g.arc(3, 3, 1.7, 0, TAU); g.fill(); ctx.globalCompositeOperation = "multiply"; ctx.globalAlpha = I("halftone") * 0.7; ctx.fillStyle = ctx.createPattern(p, "repeat"); ctx.fillRect(0, 0, W, H); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over"; }
    if (on("scanLines")) { const p = mk(1, 3), g = p.getContext("2d"); g.fillStyle = "rgba(0,0,0,.55)"; g.fillRect(0, 1, 1, 1); ctx.globalAlpha = I("scanLines") * 0.8; ctx.fillStyle = ctx.createPattern(p, "repeat"); ctx.fillRect(0, 0, W, H); ctx.globalAlpha = 1; }
    if (on("filmGrain")) {
      if (!grain || frameNo % 3 === 0) { grain = mk(128, 128); const g = grain.getContext("2d"), im = g.createImageData(128, 128); for (let p = 0; p < im.data.length; p += 4) { const v = (Math.random() * 255) | 0; im.data[p] = im.data[p + 1] = im.data[p + 2] = v; im.data[p + 3] = 255; } g.putImageData(im, 0, 0); }
      ctx.globalCompositeOperation = "overlay"; ctx.globalAlpha = I("filmGrain") * 0.6; ctx.fillStyle = ctx.createPattern(grain, "repeat"); ctx.fillRect(0, 0, W, H); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
    }
    if (on("filmDust")) { ctx.fillStyle = "rgba(255,255,255,.6)"; const f = Math.floor(t * 12); for (let k = 0; k < Math.floor(I("filmDust") * 30); k++) ctx.fillRect(hash(k, f, 1) * W, hash(k, f, 2) * H, 1 + hash(k, f, 3) * 2, 1 + hash(k, f, 4) * 2); }
    if (on("vignette")) { const g = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.25, W / 2, H / 2, Math.hypot(W, H) * 0.55); g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(1, `rgba(0,0,0,${Math.min(1, I("vignette") * 1.6)})`); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H); }
    ctx.restore();
  }
  function lights() {
    if (!CFG.lights.enabled) return;
    ctx.save(); ctx.globalCompositeOperation = "screen";
    CFG.lights.points.forEach((p) => {
      const x = p.x * W, y = p.y * H, r = (p.radius <= 2 ? p.radius * Math.min(W, H) : p.radius) || 120, a = clamp((p.intensity == null ? 50 : p.intensity) / 100);
      const g = ctx.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, `rgba(255,236,200,${a})`); g.addColorStop(1, "rgba(255,236,200,0)"); ctx.fillStyle = g; ctx.fillRect(x - r, y - r, r * 2, r * 2);
    });
    ctx.restore();
  }

  /* ---------- кадр ---------- */
  const o = { x: 0, y: 0, cx: 0, cy: 0, s: 16, i: 0, j: 0, idx: 0, col: "", r: 0, g: 0, b: 0, L: 0, w: 0, A: 0, t: 0, dens: 1, mod: 1 };
  function frame(now) {
    frameNo++;
    const speed = CFG.animSpeed.enabled ? CFG.animSpeed.intensity / 100 : 1;
    const A = CFG.animated ? (CFG.animIntensity.enabled ? CFG.animIntensity.intensity / 100 : 0.6) : 0;
    const t = CFG.animated ? ((now - t0) / 1000) * speed : 0;
    ctx.globalCompositeOperation = "source-over"; ctx.globalAlpha = 1; ctx.clearRect(0, 0, W, H);
    // повільний "дихаючий" дрейф фото-шару, щоб фон жив, а не був вставленою картинкою
    const zoom = 1.07 + (CFG.animated && !reduce ? Math.sin(t * 0.07) * 0.02 : 0);
    const ox = (W - W * zoom) / 2 + (CFG.animated && !reduce ? Math.sin(t * 0.05) * W * 0.012 : 0);
    const oy = (H - H * zoom) / 2 + (CFG.animated && !reduce ? Math.cos(t * 0.043) * H * 0.012 : 0);
    ctx.drawImage(bg, ox, oy, W * zoom, H * zoom);
    const draw = MODES[CFG.renderMode] || MODES.mosaic, cov = CFG.coverage / 100, ee = CFG.edgeEmphasis / 100;
    ctx.globalCompositeOperation = CFG.styleBlend;
    if (TEXT_MODES[CFG.renderMode]) { ctx.font = `${Math.round(cs * 1.05)}px ui-monospace, Consolas, "Courier New", monospace`; ctx.textAlign = "center"; ctx.textBaseline = "middle"; }
    o.s = cs; o.dens = 1 + CFG.density / 100; o.A = A; o.t = t;
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      if (cov < 1 && hash(i, j, 7) > cov) continue;
      const idx = j * cols + i, w = waveAt(i, j, t), mod = 1 + w * A * 0.35;
      let L = clamp(cL[idx] + edge[idx] * ee * 1.5); if (CFG.invert) L = 1 - L;
      o.x = i * cs; o.y = j * cs; o.cx = o.x + cs / 2; o.cy = o.y + cs / 2; o.i = i; o.j = j; o.idx = idx; o.w = w; o.mod = mod;
      o.r = Math.min(255, cR[idx] * mod); o.g = Math.min(255, cG[idx] * mod); o.b = Math.min(255, cB[idx] * mod);
      o.L = clamp(L * mod); o.col = `rgb(${o.r | 0},${o.g | 0},${o.b | 0})`;
      draw(ctx, o);
    }
    ctx.globalCompositeOperation = "source-over"; ctx.globalAlpha = 1;
    applyBlur(); post(t); lights();
    if (CFG.animated && !reduce) {
      px += (ptx - px) * 0.06; py += (pty - py) * 0.06;
      const r = Math.min(W, H) * 0.45, gx = px * W, gy = py * H;
      const g = ctx.createRadialGradient(gx, gy, 0, gx, gy, r);
      g.addColorStop(0, "rgba(255,255,255,.07)"); g.addColorStop(1, "rgba(255,255,255,0)");
      ctx.save(); ctx.globalCompositeOperation = "screen"; ctx.fillStyle = g; ctx.fillRect(0, 0, W, H); ctx.restore();
    }
    if (reveal) ctx.drawImage(reveal, 0, 0);
    markReady();
  }

  /* ---------- продуктивність: адаптивна частота, паузи, кеш кадру між сторінками ---------- */
  // Слабкі пристрої / режим економії трафіку: один статичний кадр без анімації.
  const lowEnd = !!((navigator.connection && navigator.connection.saveData) ||
    (navigator.deviceMemory && navigator.deviceMemory <= 2) ||
    (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 2));
  const SLOW_FRAME_MS = 14;   // кадр дорожчий — знижуємо до ~15 к/с
  const MAX_FRAME_MS = 26;    // ще дорожчий — зупиняємо анімацію, лишається статичний фон
  let gap = 33, ema = 0, count = 0, ready = false, scrolling = false, leaving = false, scrollTimer = 0;

  function markReady() {
    if (ready) return;
    ready = true;
    canvas.classList.add("ready"); document.documentElement.classList.add("bg-ready");
  }
  // Зменшений кадр для наступного ПОВНОГО завантаження сторінки (base.html ставить його фоном до першого
  // рендеру). При переходах без перезавантаження (PJAX) канвас узагалі не перестворюється.
  function saveFrame() {
    if (!ready) return;
    try {
      const w = 480, h = Math.max(1, Math.round((w * H) / W)), c = mk(w, h);
      c.getContext("2d").drawImage(canvas, 0, 0, w, h);
      sessionStorage.setItem("bgFrame", c.toDataURL("image/jpeg", 0.55));
    } catch (_) {}
  }
  addEventListener("pageswap", () => { leaving = true; });
  addEventListener("pagehide", () => { leaving = true; saveFrame(); });
  addEventListener("pageshow", (e) => { if (e.persisted) leaving = false; });
  // Під час прокрутки не перемальовуємо фон: під ним десятки backdrop-filter, і це найдорожче.
  addEventListener("scroll", () => {
    scrolling = true; clearTimeout(scrollTimer);
    scrollTimer = setTimeout(() => { scrolling = false; }, 140);
  }, { passive: true, capture: true });
  function loop(now) {
    raf = requestAnimationFrame(loop);
    if (leaving || scrolling || document.hidden || now - last < gap) return;
    last = now;
    const t1 = performance.now();
    frame(now);
    const dt = performance.now() - t1;
    if (++count > 8) ema = ema ? ema * 0.85 + dt * 0.15 : dt;   // перші кадри (JIT-прогрів) не рахуємо
    if (count >= 30) {
      if (ema > MAX_FRAME_MS) { cancelAnimationFrame(raf); raf = 0; return; }   // занадто важко для пристрою
      gap = ema > SLOW_FRAME_MS ? 66 : 33;
    }
  }
  function start() {
    cancelAnimationFrame(raf); prepare(); build();
    gap = 33; ema = 0; count = 0;
    if (reduce || lowEnd || !CFG.animated) frame(t0); else raf = requestAnimationFrame(loop);
  }
  let rt; addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(start, 200); });
  window.BgMosaic = { cfg: CFG, restart: start, draw: frame, modes: Object.keys(MODES) };   // у консолі: BgMosaic.cfg.renderMode="dots"; BgMosaic.restart()
  // Важку збірку фону відкладаємо до простою: так вона не гальмує перший рендер.
  const idle = window.requestIdleCallback || ((fn) => setTimeout(fn, 60));
  idle(() => loadSource(start), { timeout: 400 });
})();
