// Esfera do JARVIS (app novo), reproduzindo a imagem de referência do usuário: uma bola de ~200 fios azul-escuros (com o centro vazio),
// um núcleo escuro com uma estrela de luz, anel ciano no equador, rastros dourados luminosos, partículas e ícones soltos ao redor
// e a sombra suave no chão. Feita para fundo CLARO. A cor não muda por estado; o estado muda só o ritmo, o brilho e os pulsos.
// Canvas 2D em resolução cheia do aparelho (até 3x), sem dependências. 30 fps em repouso, 60 quando algo acontece; para com a aba oculta.
"use strict";
const JarvisSphere = (() => {
  const TAU = Math.PI * 2;
  // spd = giro · glow = intensidade das luzes · pulse = sinais de luz por segundo · fps = quadros/s
  const PRESET = {
    offline: { spd: 0.12, glow: 0.35, pulse: 0.15, fps: 15, alpha: 0.6 },
    idle: { spd: 0.3, glow: 0.85, pulse: 1.1, fps: 30, alpha: 1 },
    listening: { spd: 0.55, glow: 1.0, pulse: 3, fps: 60, alpha: 1 },
    thinking: { spd: 1.3, glow: 1.2, pulse: 9, fps: 60, alpha: 1 },
    speaking: { spd: 0.75, glow: 1.1, pulse: 4.5, fps: 60, alpha: 1 },
    error: { spd: 1.6, glow: 1.0, pulse: 5, fps: 60, alpha: 1 },
  };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const rng = (seed) => () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const R0 = rng(11);
  const unit = () => { let x = R0() * 2 - 1, y = R0() * 2 - 1, z = R0() * 2 - 1; const l = Math.hypot(x, y, z) || 1; return [x / l, y / l, z / l]; };

  // ---- fios da bola: arcos de círculo em 3D, com ondulação, a maioria perto da casca (o centro fica vazio para o núcleo aparecer) ----
  const STR = 260, M = 30, COLS = ["9,38,88", "14,66,132", "22,98,172", "30,130,198"];
  const strands = Array.from({ length: STR }, () => {
    const n = unit(); let u = [-n[1], n[0], 0]; const ul = Math.hypot(u[0], u[1]); if (ul < 1e-3) u = [1, 0, 0]; else u = [u[0] / ul, u[1] / ul, 0];
    const v = [n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0]];
    const a0 = R0() * TAU, span = 1.4 + R0() * 3.4, r = 1 - 0.34 * Math.pow(R0(), 2.2), ph = R0() * TAU, ph2 = R0() * TAU, pts = new Float32Array((M + 1) * 3);
    for (let k = 0; k <= M; k++) {
      const a = a0 + (span * k) / M, rr = r * (1 + 0.05 * Math.sin(k * 0.8 + ph)), dr = 0.07 * Math.sin(k * 0.55 + ph2), c = Math.cos(a), s = Math.sin(a);
      for (let q = 0; q < 3; q++) pts[k * 3 + q] = rr * (c * u[q] + s * v[q]) + dr * n[q];
    }
    return { pts, col: (R0() * COLS.length) | 0, thick: R0() < 0.35 ? 1 : 0 };
  });

  // ---- órbitas luminosas: douradas (rastro que se afina) e ciano ----
  const ORBITS = [
    { r: 1.34, incl: 0.95, node: 0.4, sp: 0.55, ph: 0, len: 4.6, gold: true, w: 1.5 },
    { r: 1.5, incl: 0.5, node: 2.3, sp: -0.42, ph: 1.7, len: 4.2, gold: true, w: 1.3 },
    { r: 1.24, incl: 1.35, node: 3.7, sp: 0.7, ph: 3.1, len: 3.8, gold: true, w: 1.2 },
    { r: 1.58, incl: 1.1, node: 5.1, sp: -0.3, ph: 4.4, len: 3.4, gold: true, w: 1.1 },
    { r: 1.44, incl: 0.22, node: 1.3, sp: 0.38, ph: 2.2, len: 3.4, gold: false, w: 1.2 },
    { r: 1.3, incl: 1.18, node: 2.9, sp: -0.5, ph: 5.2, len: 3.0, gold: false, w: 1.0 },
  ];
  const RING = { r: 1.5, incl: 0.2, node: 0, sp: 0.2 };

  // ---- partículas e ícones soltos ao redor (com fibras que saem da bola) ----
  const KIND = ["dot", "dot", "dot", "ring", "square"], PCOL = ["36,150,190", "233,162,59", "98,128,160", "20,110,170"];
  const bits = Array.from({ length: 96 }, () => {
    const d = unit(), rad = 1.1 + 0.75 * Math.pow(R0(), 1.3);
    return { d, rad, kind: KIND[(R0() * KIND.length) | 0], col: PCOL[(R0() * PCOL.length) | 0], size: 0.7 + R0() * 2.1, ph: R0() * TAU, fibre: R0() < 0.45 };
  });
  const dust = Array.from({ length: 140 }, () => { const d = unit(), rad = 1.0 + 1.0 * R0(); return { d, rad, gold: R0() < 0.4, ph: R0() * TAU }; });

  class Sphere {
    constructor(canvas, opts = {}) {
      this.cv = canvas; this.g = canvas.getContext("2d"); this.onTap = opts.onTap || null;
      this.state = "offline"; this.k = { ...PRESET.offline }; this.pre = PRESET.offline;
      this.t = 0; this.yaw = 0.6; this.vel = 0; this.level = 0; this.pop = 0; this.last = 0; this.running = false; this.liveOn = false; this.alertOn = false;
      this.pulses = []; this.sparks = []; this.ripples = []; this.spawnAcc = 0;
      this.sx = new Float32Array(STR * (M + 1)); this.sy = new Float32Array(STR * (M + 1)); this.sz = new Float32Array(STR * (M + 1));
      this.groups = Array.from({ length: 3 * COLS.length * 2 }, () => ({ buf: new Float32Array(STR * M * 4), n: 0 }));
      this.resize = this.resize.bind(this); this.frame = this.frame.bind(this);
      new ResizeObserver(this.resize).observe(canvas.parentElement || canvas);
      this.resize();
      let down = null;   // arrastar gira a esfera (com inércia)
      canvas.addEventListener("pointerdown", (e) => { down = { x: e.clientX, moved: false }; try { canvas.setPointerCapture(e.pointerId); } catch (x) {} });
      canvas.addEventListener("pointermove", (e) => { if (!down) return; const dx = e.clientX - down.x; if (Math.abs(dx) > 3) down.moved = true; this.vel += dx * 0.01; down.x = e.clientX; this.wake(); });
      const up = (e) => { if (down && !down.moved) { this.ripple(e); if (this.onTap) this.onTap(); } down = null; };
      canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", () => { down = null; });
      document.addEventListener("visibilitychange", () => (document.hidden ? this.stop() : this.start()));
      this.start();
    }
    resize() {
      const box = (this.cv.parentElement || this.cv).getBoundingClientRect(), dpr = Math.min(window.devicePixelRatio || 1, 3);   // até 3x: nítido em tela 4K/AMOLED
      this.w = Math.max(120, Math.round(box.width)); this.h = Math.max(120, Math.round(box.height));
      this.cv.width = Math.round(this.w * dpr); this.cv.height = Math.round(this.h * dpr); this.g.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.cx = this.w / 2; this.cy = this.h * 0.45; this.S = Math.min(this.w, this.h) * 0.265;
      this.draw(); this.wake();
    }
    setState(s) { if (!PRESET[s] || s === this.state) return; this.state = s; this.pre = PRESET[s]; if (s !== "offline") { this.burst(s === "error" ? 14 : 6); this.pop = 1; } this.wake(); }
    setLevel(v) { this.level = Math.max(this.level, Math.min(1, v)); this.wake(); }
    token() { this.level = Math.min(1, this.level + 0.3); this.pop = Math.min(1, this.pop + 0.3); this.burst(2); }
    burst(n = 8) { for (let i = 0; i < n; i++) { this.spark(); this.pulses.push(this.newPulse()); } this.wake(); }
    flash(name, ms) { this.burst(12); this.pop = 1; }
    setLive(on) { this.liveOn = on; this.wake(); }
    alert(on) { this.alertOn = on; this.wake(); }
    ripple(e) { const r = this.cv.getBoundingClientRect(); this.ripples.push({ x: e.clientX - r.left, y: e.clientY - r.top, t: 0 }); this.pop = Math.min(1, this.pop + 0.4); this.wake(); }
    newPulse() { return { s: (R0() * STR) | 0, u: 0, v: 0.7 + R0() * 0.9, big: R0() < 0.25 }; }
    spark() { const d = unit(); this.sparks.push({ d, r: 0.3, v: 0.8 + R0() * 1.2, life: 1, gold: R0() < 0.6 }); }
    snap(t = 2.4) { Object.assign(this.k, this.pre); this.t = t; this.level = 0; this.pop = 0; this.pulses = []; for (let i = 0; i < 10; i++) { const p = this.newPulse(); p.u = R0(); this.pulses.push(p); } this.draw(); }
    wake() { this.idleSince = performance.now(); this.start(); }
    start() { if (this.running || document.hidden) return; this.running = true; this.last = performance.now(); requestAnimationFrame(this.frame); }
    stop() { this.running = false; }

    frame(now) {
      if (!this.running) return;
      const p = this.pre, fps = reduced ? 12 : now - this.idleSince > 4000 ? Math.min(p.fps, 30) : p.fps;
      if (now - this.last < 1000 / fps - 2) { requestAnimationFrame(this.frame); return; }
      const dt = Math.min(0.1, (now - this.last) / 1000); this.last = now;
      this.update(dt, p); this.draw(); requestAnimationFrame(this.frame);
    }
    update(dt, p) {
      const e = 1 - Math.exp(-dt * 5);
      for (const key of ["spd", "glow", "pulse", "alpha"]) this.k[key] += (p[key] - this.k[key]) * e;
      this.t += dt * this.k.spd; this.yaw += (this.k.spd * 0.35 + this.vel) * dt; this.vel *= Math.exp(-dt * 2.5);
      this.level *= Math.exp(-dt * 4); this.pop *= Math.exp(-dt * 3);
      this.spawnAcc += dt * (this.k.pulse + this.level * 8);
      while (this.spawnAcc >= 1) { this.spawnAcc -= 1; if (this.pulses.length < 36) this.pulses.push(this.newPulse()); }
      for (const q of this.pulses) q.u += dt * q.v; this.pulses = this.pulses.filter((q) => q.u < 1);
      for (const s of this.sparks) { s.r += dt * s.v; s.life -= dt * 0.8; } this.sparks = this.sparks.filter((s) => s.life > 0);
      for (const r of this.ripples) r.t += dt * 1.4; this.ripples = this.ripples.filter((r) => r.t < 1);
    }

    draw() {
      const g = this.g, w = this.w, h = this.h, k = this.k, t = this.t, S = this.S * (1 + this.level * 0.04 + this.pop * 0.025), cx = this.cx, cy = this.cy + Math.sin(t * 0.9) * S * 0.015;
      const glow = k.glow * (0.85 + this.level * 0.5 + this.pop * 0.3), A = k.alpha, px = Math.max(1, S / 150);   // px = espessura-base em pixels (acompanha o tamanho)
      g.clearRect(0, 0, w, h); g.globalAlpha = A; g.lineCap = "round"; g.lineJoin = "round";
      // matriz de rotação (giro em Y + inclinação em X)
      const th = this.yaw, ph = 0.38 + Math.sin(t * 0.5) * 0.05, cT = Math.cos(th), sT = Math.sin(th), cP = Math.cos(ph), sP = Math.sin(ph);
      const rot = (x, y, z, o) => { const X = x * cT + z * sT, Z = -x * sT + z * cT; o[0] = X; o[1] = y * cP - Z * sP; o[2] = y * sP + Z * cP; };
      const o = [0, 0, 0], pr = (x, y, z) => { rot(x, y, z, o); const f = 1 + o[2] * 0.09; return [cx + o[0] * S * f, cy + o[1] * S * f, o[2], f]; };

      // sombra no chão
      const fy = cy + S * 1.62, fg = g.createRadialGradient(cx, fy, 0, cx, fy, S * 1.5);
      fg.addColorStop(0, "rgba(28,96,128,0.34)"); fg.addColorStop(0.5, "rgba(28,96,128,0.12)"); fg.addColorStop(1, "rgba(28,96,128,0)");
      g.save(); g.translate(cx, fy); g.scale(1, 0.12); g.translate(-cx, -fy); g.fillStyle = fg; g.fillRect(cx - S * 1.6, fy - S * 1.6, S * 3.2, S * 3.2); g.restore();
      // névoa azul atrás da bola
      const hz = g.createRadialGradient(cx, cy, S * 0.2, cx, cy, S * 1.9);
      hz.addColorStop(0, `rgba(70,160,215,${0.2 * glow})`); hz.addColorStop(1, "rgba(70,160,215,0)"); g.fillStyle = hz; g.fillRect(0, 0, w, h);

      // projeta os fios e separa os segmentos por profundidade e cor
      const m = [cT, 0, sT, sT * sP, cP, -cT * sP, -sT * cP, sP, cT * cP];
      for (const gr of this.groups) gr.n = 0;
      for (let i = 0; i < STR; i++) {
        const st = strands[i], p = st.pts, base = i * (M + 1);
        for (let q = 0; q <= M; q++) {
          const x = p[q * 3], y = p[q * 3 + 1], z = p[q * 3 + 2], X = m[0] * x + m[1] * y + m[2] * z, Y = m[3] * x + m[4] * y + m[5] * z, Z = m[6] * x + m[7] * y + m[8] * z, f = 1 + Z * 0.09;
          this.sx[base + q] = cx + X * S * f; this.sy[base + q] = cy + Y * S * f; this.sz[base + q] = Z;
        }
        for (let q = 0; q < M; q++) {
          const z = (this.sz[base + q] + this.sz[base + q + 1]) / 2, band = z < -0.28 ? 0 : z < 0.32 ? 1 : 2, gr = this.groups[(band * COLS.length + st.col) * 2 + st.thick], b = gr.buf, n = gr.n;
          b[n] = this.sx[base + q]; b[n + 1] = this.sy[base + q]; b[n + 2] = this.sx[base + q + 1]; b[n + 3] = this.sy[base + q + 1]; gr.n += 4;
        }
      }
      const drawBand = (band) => {
        const al = [0.2, 0.5, 0.92][band];
        for (let c = 0; c < COLS.length; c++) for (let th2 = 0; th2 < 2; th2++) {
          const gr = this.groups[(band * COLS.length + c) * 2 + th2]; if (!gr.n) continue;
          g.beginPath(); for (let i = 0; i < gr.n; i += 4) { g.moveTo(gr.buf[i], gr.buf[i + 1]); g.lineTo(gr.buf[i + 2], gr.buf[i + 3]); }
          g.strokeStyle = `rgba(${COLS[c]},${al * A})`; g.lineWidth = px * (th2 ? 1.5 : 0.85) * (band === 2 ? 1.25 : band === 1 ? 1 : 0.8); g.stroke();
        }
      };
      // pequenas partículas e ícones soltos (as de trás antes da bola)
      const drawBits = (front) => {
        for (const b of bits) {
          const sway = 1 + 0.03 * Math.sin(t * 0.8 + b.ph), P = pr(b.d[0] * b.rad * sway, b.d[1] * b.rad * sway, b.d[2] * b.rad * sway);
          if ((P[2] >= -0.15) !== front) continue;
          const a = (0.35 + 0.55 * (P[2] * 0.5 + 0.5)) * A, r = b.size * px * P[3];
          if (b.fibre) { const Q = pr(b.d[0] * 0.98, b.d[1] * 0.98, b.d[2] * 0.98); g.strokeStyle = `rgba(${b.col},${0.28 * a})`; g.lineWidth = px * 0.6; g.beginPath(); g.moveTo(Q[0], Q[1]); g.lineTo(P[0], P[1]); g.stroke(); }
          g.strokeStyle = `rgba(${b.col},${a})`; g.fillStyle = `rgba(${b.col},${a})`; g.lineWidth = px * 0.8;
          if (b.kind === "dot") { g.beginPath(); g.arc(P[0], P[1], r, 0, TAU); g.fill(); }
          else if (b.kind === "ring") { g.beginPath(); g.arc(P[0], P[1], r * 1.5, 0, TAU); g.stroke(); }
          else { g.beginPath(); g.rect(P[0] - r * 1.8, P[1] - r * 1.8, r * 3.6, r * 3.6); g.stroke(); g.globalAlpha = A * 0.5; g.beginPath(); g.moveTo(P[0] - r, P[1]); g.lineTo(P[0] + r, P[1]); g.stroke(); g.globalAlpha = A; }
        }
        g.fillStyle = "rgba(0,0,0,1)";
        for (const d of dust) {
          const a = d.ph + t * 0.25, ca = Math.cos(a), sa = Math.sin(a), P = pr(d.d[0] * d.rad * ca + d.d[2] * d.rad * sa, d.d[1] * d.rad, -d.d[0] * d.rad * sa + d.d[2] * d.rad * ca);
          if ((P[2] >= -0.15) !== front) continue;
          g.fillStyle = d.gold ? `rgba(240,170,60,${0.55 * A})` : `rgba(40,140,185,${0.45 * A})`; g.beginPath(); g.arc(P[0], P[1], px * (0.55 + 0.4 * Math.sin(t * 2 + d.ph)), 0, TAU); g.fill();
        }
      };
      // trilha luminosa de uma órbita (ouro ou ciano), com cauda que se afina; só a metade de trás/da frente conforme `front`
      const trail = (od, front, bundle) => {
        const head = t * od.sp * 1.7 + od.ph, dir = od.sp > 0 ? -1 : 1, ci = Math.cos(od.incl), si = Math.sin(od.incl), node = od.node + t * od.sp * 0.1, cn = Math.cos(node), sn = Math.sin(node);
        const at = (ang, rr) => { const c = Math.cos(ang) * rr, s = Math.sin(ang) * rr; return pr(cn * c + ci * sn * s, -si * s, -sn * c + ci * cn * s); };
        const CH = 9, per = 4;
        for (let c = 0; c < CH; c++) {
          const f0 = c / CH, a = Math.pow(1 - f0, 1.5);
          for (let layer = 0; layer < bundle; layer++) {
            const rr = od.r * (1 + (layer - (bundle - 1) / 2) * 0.03), off = (layer - (bundle - 1) / 2) * 0.12;
            const pts = []; for (let q = 0; q <= per; q++) pts.push(at(head + off + dir * od.len * ((c + q / per) / CH), rr));
            const zz = (pts[0][2] + pts[per][2]) / 2; if ((zz >= 0) !== front) continue;
            const depthA = front ? 1 : 0.5, col = od.gold ? (f0 < 0.3 ? "255,200,70" : "236,132,10") : (f0 < 0.3 ? "70,200,245" : "30,140,205");
            g.beginPath(); g.moveTo(pts[0][0], pts[0][1]); for (let q = 1; q <= per; q++) g.lineTo(pts[q][0], pts[q][1]);
            g.strokeStyle = `rgba(${od.gold ? "255,170,50" : "60,180,235"},${0.26 * a * glow * depthA * A})`; g.lineWidth = px * od.w * 8 * (0.5 + a); g.stroke();
            g.strokeStyle = `rgba(${col},${(0.35 + 0.6 * a) * depthA * A})`; g.lineWidth = px * od.w * (0.9 + 2.2 * a); g.stroke();
          }
        }
        if (front) {   // ponta brilhante
          const P = at(head, od.r); if (P[2] >= 0) {
            const hg = g.createRadialGradient(P[0], P[1], 0, P[0], P[1], px * 9 * glow);
            hg.addColorStop(0, od.gold ? "rgba(255,240,190,0.95)" : "rgba(220,250,255,0.95)"); hg.addColorStop(0.35, od.gold ? "rgba(255,180,60,0.5)" : "rgba(70,200,245,0.5)"); hg.addColorStop(1, "rgba(255,180,60,0)");
            g.fillStyle = hg; g.beginPath(); g.arc(P[0], P[1], px * 9 * glow, 0, TAU); g.fill();
          }
        }
      };
      // anel ciano do equador (volta inteira), metade de trás ou da frente
      const ring = (front) => {
        const ci = Math.cos(RING.incl), si = Math.sin(RING.incl), N = 96, pts = [];
        for (let q = 0; q <= N; q++) { const a = (q / N) * TAU, c = Math.cos(a) * RING.r, s = Math.sin(a) * RING.r; pts.push(pr(c, -si * s, ci * s + 0 * c)); }
        const sub = (f) => { g.beginPath(); let pen = false; for (let q = 0; q < N; q++) { const z = (pts[q][2] + pts[q + 1][2]) / 2; if ((z >= 0) !== f) { pen = false; continue; } if (!pen) { g.moveTo(pts[q][0], pts[q][1]); pen = true; } g.lineTo(pts[q + 1][0], pts[q + 1][1]); } };
        const da = front ? 1 : 0.45;
        sub(front); g.strokeStyle = `rgba(60,190,240,${0.14 * glow * da * A})`; g.lineWidth = px * 9; g.stroke();
        sub(front); g.strokeStyle = `rgba(40,170,228,${0.4 * da * A})`; g.lineWidth = px * 3.2; g.stroke();
        sub(front); g.strokeStyle = `rgba(120,225,255,${0.95 * da * A})`; g.lineWidth = px * 1.1; g.stroke();
        // arco de luz correndo pelo anel
        const a0 = t * 1.3 + this.level * 2, span = 0.9 + this.level * 1.2; g.beginPath(); let pen = false;
        for (let q = 0; q <= 14; q++) { const a = a0 + (q / 14) * span, c = Math.cos(a) * RING.r, s = Math.sin(a) * RING.r, P = pr(c, -si * s, ci * s); if ((P[2] >= 0) !== front) { pen = false; continue; } if (!pen) { g.moveTo(P[0], P[1]); pen = true; } else g.lineTo(P[0], P[1]); }
        g.strokeStyle = `rgba(255,255,255,${0.9 * da * A})`; g.lineWidth = px * 2.2; g.stroke();
        g.strokeStyle = `rgba(80,205,250,${0.5 * da * glow * A})`; g.lineWidth = px * 5; g.stroke();
      };

      // ---------- ordem de desenho: fundo -> centro -> frente ----------
      drawBits(false);
      for (const od of ORBITS) trail(od, false, od.gold ? 4 : 2);
      ring(false);
      drawBand(0);
      drawBand(1);
      // sinais de luz correndo pelos fios
      for (const q of this.pulses) {
        const base = q.s * (M + 1), f = q.u * M, i = Math.min(M - 1, f | 0), u = f - i, x = this.sx[base + i] + (this.sx[base + i + 1] - this.sx[base + i]) * u, y = this.sy[base + i] + (this.sy[base + i + 1] - this.sy[base + i]) * u, z = this.sz[base + i];
        const rr = px * (q.big ? 7 : 4.2) * (0.7 + 0.5 * (z * 0.5 + 0.5)), fade = Math.sin(q.u * Math.PI) * (0.35 + 0.65 * (z * 0.5 + 0.5)), gr = g.createRadialGradient(x, y, 0, x, y, rr * 2.6);
        gr.addColorStop(0, `rgba(255,255,255,${0.95 * fade})`); gr.addColorStop(0.25, `rgba(90,210,255,${0.85 * fade})`); gr.addColorStop(1, "rgba(60,180,240,0)");
        g.fillStyle = gr; g.beginPath(); g.arc(x, y, rr * 2.6, 0, TAU); g.fill();
      }
      drawBand(2);
      this.core(g, cx, cy, S, glow, px, t);   // o "olho" fica na frente da malha, como na referência
      ring(true);
      for (const od of ORBITS) trail(od, true, od.gold ? 4 : 2);
      drawBits(true);
      // faíscas douradas que saem do núcleo
      for (const s of this.sparks) {
        const P = pr(s.d[0] * s.r, s.d[1] * s.r, s.d[2] * s.r), Q = pr(s.d[0] * (s.r - 0.12), s.d[1] * (s.r - 0.12), s.d[2] * (s.r - 0.12)), a = Math.max(0, s.life) * A;
        g.strokeStyle = s.gold ? `rgba(245,170,40,${a})` : `rgba(60,190,240,${a})`; g.lineWidth = px * 1.4; g.beginPath(); g.moveTo(Q[0], Q[1]); g.lineTo(P[0], P[1]); g.stroke();
        g.fillStyle = `rgba(255,255,255,${a})`; g.beginPath(); g.arc(P[0], P[1], px * 1.4, 0, TAU); g.fill();
      }
      for (const r of this.ripples) { g.strokeStyle = `rgba(40,150,215,${0.55 * (1 - r.t)})`; g.lineWidth = px * 1.6; g.beginPath(); g.arc(r.x, r.y, 6 + r.t * S * 0.9, 0, TAU); g.stroke(); }
      if (this.liveOn) { g.strokeStyle = `rgba(40,150,215,${0.25 + 0.15 * Math.sin(t * 3)})`; g.lineWidth = px * 1.2; g.beginPath(); g.arc(cx, cy, S * 1.9, 0, TAU); g.stroke(); }
      if (this.alertOn) { g.strokeStyle = `rgba(240,160,40,${0.4 + 0.3 * Math.sin(t * 4)})`; g.lineWidth = px * 2; g.beginPath(); g.arc(cx, cy, S * 1.95, 0, TAU); g.stroke(); }
      g.globalAlpha = 1;
    }

    // núcleo: esfera azul-marinho com aro de luz e uma estrela brilhante no centro (cresce e pisca com a voz)
    core(g, cx, cy, S, glow, px, t) {
      const A = this.k.alpha, cr = S * (0.4 + this.level * 0.05 + this.pop * 0.03), flick = 1 + Math.sin(t * 6.1) * 0.04 + Math.sin(t * 2.7) * 0.03;
      const body = g.createRadialGradient(cx - cr * 0.2, cy - cr * 0.25, cr * 0.05, cx, cy, cr);
      body.addColorStop(0, "#1c5fb0"); body.addColorStop(0.45, "#0b3a82"); body.addColorStop(0.85, "#082a62"); body.addColorStop(1, "#1f7fcf");
      g.globalAlpha = A; g.fillStyle = body; g.beginPath(); g.arc(cx, cy, cr, 0, TAU); g.fill();
      g.strokeStyle = `rgba(120,215,255,${0.85 * A})`; g.lineWidth = px * 1.6; g.beginPath(); g.arc(cx, cy, cr, 0, TAU); g.stroke();
      g.strokeStyle = `rgba(70,185,240,${0.35 * A})`; g.lineWidth = px * 4.5; g.beginPath(); g.arc(cx, cy, cr * 1.03, 0, TAU); g.stroke();
      // arcos finos dentro do núcleo (dão volume)
      g.lineWidth = px * 0.8;
      for (let i = 0; i < 4; i++) { const a = t * 0.4 * (i % 2 ? -1 : 1) + i * 1.7; g.strokeStyle = `rgba(110,200,255,${0.35 * A})`; g.beginPath(); g.ellipse(cx, cy, cr * (0.55 + 0.1 * i), cr * (0.2 + 0.12 * i), a, 0, TAU * 0.8); g.stroke(); }
      // estrela
      const sr = cr * 1.5 * flick * (0.85 + glow * 0.25), sg = g.createRadialGradient(cx, cy, 0, cx, cy, sr);
      sg.addColorStop(0, "rgba(255,255,255,1)"); sg.addColorStop(0.12, "rgba(190,240,255,0.95)"); sg.addColorStop(0.4, "rgba(70,190,250,0.4)"); sg.addColorStop(1, "rgba(40,150,230,0)");
      g.fillStyle = sg; g.beginPath(); g.arc(cx, cy, sr, 0, TAU); g.fill();
      const L = cr * (1.35 + glow * 0.5 + this.level * 0.9);
      for (let i = 0; i < 4; i++) {
        const a = t * 0.12 + (i * Math.PI) / 2, len = L * (i % 2 ? 0.62 : 1), x = Math.cos(a) * len, y = Math.sin(a) * len, lg = g.createLinearGradient(cx - x, cy - y, cx + x, cy + y);
        lg.addColorStop(0, "rgba(255,255,255,0)"); lg.addColorStop(0.5, `rgba(255,255,255,${0.95 * A})`); lg.addColorStop(1, "rgba(255,255,255,0)");
        g.strokeStyle = lg; g.lineWidth = px * (i % 2 ? 1 : 1.7); g.beginPath(); g.moveTo(cx - x, cy - y); g.lineTo(cx + x, cy + y); g.stroke();
      }
    }
  }
  return { mount: (canvas, opts) => new Sphere(canvas, opts) };
})();
