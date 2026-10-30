// Esfera do JARVIS (app novo): recriação em código (vetorial, nítida em qualquer tamanho) da imagem de referência do usuário.
// Bola de ~230 fios finos azul-marinho com o centro vazio e RAIOS saindo do núcleo como uma íris; núcleo escuro com aro de luz e estrela;
// anel ciano duplo no equador; rastros dourados de fios paralelos que brilham e se afinam; trilhas ciano; aglomerados de nós/ícones
// ligados por linhas; faíscas laranja; sombra suave no chão. Para fundo CLARO. A cor não muda por estado; o estado muda ritmo, brilho e pulsos.
// Canvas 2D em resolução cheia do aparelho (até 3x). 30 fps em repouso, 60 quando algo acontece; para com a aba oculta.
"use strict";
const JarvisSphere = (() => {
  const TAU = Math.PI * 2;
  const PRESET = {   // spd = giro · glow = intensidade das luzes · pulse = sinais de luz por segundo · fps = quadros/s
    offline: { spd: 0.15, glow: 0.35, pulse: 0.2, fps: 15, alpha: 0.6 },
    idle: { spd: 0.5, glow: 0.9, pulse: 1.6, fps: 30, alpha: 1 },
    listening: { spd: 0.8, glow: 1.05, pulse: 3.5, fps: 60, alpha: 1 },
    thinking: { spd: 1.8, glow: 1.25, pulse: 10, fps: 60, alpha: 1 },
    speaking: { spd: 1.0, glow: 1.15, pulse: 5, fps: 60, alpha: 1 },
    error: { spd: 2.2, glow: 1.0, pulse: 6, fps: 60, alpha: 1 },
  };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const rng = (seed) => () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const R0 = rng(23);
  const unit = () => { let x = R0() * 2 - 1, y = R0() * 2 - 1, z = R0() * 2 - 1; const l = Math.hypot(x, y, z) || 1; return [x / l, y / l, z / l]; };
  const perp = (n) => { let u = [-n[1], n[0], 0]; const l = Math.hypot(u[0], u[1]); u = l < 1e-3 ? [1, 0, 0] : [u[0] / l, u[1] / l, 0]; return [u, [n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0]]]; };

  // ---- fios da bola: (a) arcos longos na casca, (b) arcos internos, (c) raios curvos do núcleo à casca (a íris) ----
  const STR = 230, M = 24, COLS = ["7,28,68", "11,46,100", "18,76,142", "30,112,176", "52,170,214"];
  const strands = [];
  for (let i = 0; i < STR; i++) {
    const kind = i < 130 ? 0 : i < 165 ? 1 : 2, pts = new Float32Array((M + 1) * 3), n = unit();
    if (kind < 2) {
      const [u, v] = perp(n), a0 = R0() * TAU, span = (kind ? 1.2 : 1.8) + R0() * (kind ? 2.4 : 3.2), r = kind ? 0.55 + 0.35 * R0() : 1 - 0.1 * Math.pow(R0(), 1.4), ph = R0() * TAU, ph2 = R0() * TAU, amp = kind ? 0.05 : 0.03;
      for (let k = 0; k <= M; k++) {
        const a = a0 + (span * k) / M, rr = r * (1 + amp * Math.sin(k * 0.7 + ph)), dr = 0.05 * Math.sin(k * 0.5 + ph2), c = Math.cos(a), s = Math.sin(a);
        for (let q = 0; q < 3; q++) pts[k * 3 + q] = rr * (c * u[q] + s * v[q]) + dr * n[q];
      }
    } else {   // raio da íris: do núcleo (r~0.32) até a casca, com uma curva leve
      const [u] = perp(n), bend = (R0() - 0.5) * 0.35, r0 = 0.3 + 0.05 * R0(), r1 = 0.9 + 0.08 * R0();
      for (let k = 0; k <= M; k++) { const f = k / M, rr = r0 + (r1 - r0) * f, b = bend * Math.sin(f * Math.PI); for (let q = 0; q < 3; q++) pts[k * 3 + q] = n[q] * rr + u[q] * b; }
    }
    const rc = R0();
    strands.push({ pts, kind, col: kind === 2 ? 2 + ((R0() * 3) | 0) : rc < 0.07 ? 4 : (R0() * 4) | 0, thick: kind !== 2 && R0() < 0.28 ? 1 : 0 });
  }
  // brilhos (pontinhos ciano) sobre os fios
  const glints = Array.from({ length: 90 }, () => ({ s: (R0() * 130) | 0, k: 1 + ((R0() * (M - 2)) | 0), ph: R0() * TAU, sp: 1 + R0() * 2.5, big: R0() < 0.15 }));

  // ---- órbitas luminosas: ouro (fios paralelos, cauda que se afina) e ciano ----
  const ORBITS = [
    { r: 1.22, incl: 1.0, node: 0.5, sp: 0.5, ph: 0.2, len: 4.8, gold: true },
    { r: 1.34, incl: 0.6, node: 2.4, sp: -0.4, ph: 1.9, len: 4.4, gold: true },
    { r: 1.16, incl: 1.38, node: 3.8, sp: 0.62, ph: 3.3, len: 4.0, gold: true },
    { r: 1.42, incl: 1.12, node: 5.2, sp: -0.3, ph: 4.6, len: 3.6, gold: true },
    { r: 1.3, incl: 0.3, node: 1.2, sp: 0.42, ph: 2.4, len: 3.8, gold: false },
    { r: 1.2, incl: 1.2, node: 2.8, sp: -0.55, ph: 5.4, len: 3.4, gold: false },
    { r: 1.26, incl: 0.8, node: 4.3, sp: 0.35, ph: 0.9, len: 3.0, gold: false },
  ];
  const RINGS = [{ r: 1.4, incl: 0.15, w: 1 }, { r: 1.36, incl: 0.18, w: 0.7 }];

  // ---- nós, ícones e linhas ao redor: aglomerados (como no canto superior direito da referência) e avulsos ----
  const KIND = ["dot", "dot", "dot", "ring", "square"], PCOL = ["28,140,184", "233,162,59", "88,120,156", "16,100,160"];
  const bits = [], links = [];
  for (let c = 0; c < 9; c++) {
    const cd = unit(), cr = 1.3 + 0.35 * R0(), first = bits.length, cnt = 8 + ((R0() * 8) | 0), [u, v] = perp(cd);
    for (let i = 0; i < cnt; i++) {
      const a = R0() * TAU, d = 0.05 + 0.2 * Math.pow(R0(), 0.8), q = [0, 1, 2].map((j) => cd[j] * cr + (u[j] * Math.cos(a) + v[j] * Math.sin(a)) * d);
      bits.push({ p: q, kind: KIND[(R0() * KIND.length) | 0], col: PCOL[(R0() * PCOL.length) | 0], size: 0.7 + R0() * 1.8, ph: R0() * TAU });
    }
    for (let i = first; i < bits.length; i++) {   // liga cada nó ao mais próximo do aglomerado
      let best = -1, bd = 9; for (let j = first; j < bits.length; j++) if (j !== i) { const d2 = (bits[i].p[0] - bits[j].p[0]) ** 2 + (bits[i].p[1] - bits[j].p[1]) ** 2 + (bits[i].p[2] - bits[j].p[2]) ** 2; if (d2 < bd) { bd = d2; best = j; } }
      if (best >= 0) links.push([i, best]);
    }
  }
  for (let i = 0; i < 80; i++) { const d = unit(), rad = 1.15 + 0.7 * Math.pow(R0(), 1.2); bits.push({ p: d.map((x) => x * rad), kind: KIND[(R0() * KIND.length) | 0], col: PCOL[(R0() * PCOL.length) | 0], size: 0.6 + R0() * 1.6, ph: R0() * TAU, tether: R0() < 0.4 }); }
  const dust = Array.from({ length: 160 }, () => { const d = unit(), rad = 1.0 + 1.1 * R0(); return { d, rad, gold: R0() < 0.45, ph: R0() * TAU }; });
  const sparks0 = Array.from({ length: 34 }, () => ({ d: unit(), rad: 1.35 + 0.7 * R0(), ph: R0() * TAU }));   // faíscas laranja

  class Sphere {
    constructor(canvas, opts = {}) {
      this.cv = canvas; this.g = canvas.getContext("2d"); this.onTap = opts.onTap || null;
      this.state = "offline"; this.k = { ...PRESET.offline }; this.pre = PRESET.offline;
      this.t = 0; this.yaw = 0.6; this.vel = 0; this.level = 0; this.pop = 0; this.last = 0; this.running = false; this.liveOn = false; this.alertOn = false;
      this.pulses = []; this.sparks = []; this.ripples = []; this.spawnAcc = 0; this.look = [0, 0];
      const n = STR * (M + 1); this.sx = new Float32Array(n); this.sy = new Float32Array(n); this.sz = new Float32Array(n);
      this.groups = Array.from({ length: 3 * COLS.length * 2 }, () => ({ buf: new Float32Array(STR * M * 4), n: 0 }));
      this.resize = this.resize.bind(this); this.frame = this.frame.bind(this);
      new ResizeObserver(this.resize).observe(canvas.parentElement || canvas);
      this.resize();
      let down = null;   // arrastar gira a esfera (com inércia)
      canvas.addEventListener("pointerdown", (e) => { down = { x: e.clientX, moved: false }; try { canvas.setPointerCapture(e.pointerId); } catch (x) {} });
      canvas.addEventListener("pointermove", (e) => { if (!down) return; const dx = e.clientX - down.x; if (Math.abs(dx) > 3) down.moved = true; this.vel += dx * 0.01; down.x = e.clientX; this.wake(); });
      const up = (e) => { if (down && !down.moved) { this.ripple(e); if (this.onTap) this.onTap(); } down = null; };
      canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", () => { down = null; });
      addEventListener("pointermove", (e) => { const r = this.cv.getBoundingClientRect(); this.look = [Math.max(-1, Math.min(1, (e.clientY - r.top - r.height / 2) / r.height * 2)), 0]; }, { passive: true });
      document.addEventListener("visibilitychange", () => (document.hidden ? this.stop() : this.start()));
      this.start();
    }
    resize() {
      const box = (this.cv.parentElement || this.cv).getBoundingClientRect(), dpr = Math.min(window.devicePixelRatio || 1, 3);   // até 3x: nítido em tela 4K/AMOLED
      this.w = Math.max(120, Math.round(box.width)); this.h = Math.max(120, Math.round(box.height));
      this.cv.width = Math.round(this.w * dpr); this.cv.height = Math.round(this.h * dpr); this.g.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.cx = this.w / 2; this.cy = this.h * 0.45; this.S = Math.min(this.w, this.h) * 0.29;
      this.draw(); this.wake();
    }
    setState(s) { if (!PRESET[s] || s === this.state) return; this.state = s; this.pre = PRESET[s]; if (s !== "offline") { this.burst(s === "error" ? 14 : 6); this.pop = 1; } this.wake(); }
    setLevel(v) { this.level = Math.max(this.level, Math.min(1, v)); this.wake(); }
    token() { this.level = Math.min(1, this.level + 0.3); this.pop = Math.min(1, this.pop + 0.3); this.burst(2); }
    burst(n = 8) { for (let i = 0; i < n; i++) { this.spark(); this.pulses.push(this.newPulse()); } this.wake(); }
    flash() { this.burst(12); this.pop = 1; }
    setLive(on) { this.liveOn = on; this.wake(); }
    alert(on) { this.alertOn = on; this.wake(); }
    ripple(e) { const r = this.cv.getBoundingClientRect(); this.ripples.push({ x: e.clientX - r.left, y: e.clientY - r.top, t: 0 }); this.pop = Math.min(1, this.pop + 0.4); this.wake(); }
    newPulse() { return { s: (R0() * STR) | 0, u: 0, v: 0.6 + R0() * 0.9, big: R0() < 0.25 }; }
    spark() { this.sparks.push({ d: unit(), r: 0.35, v: 0.8 + R0() * 1.2, life: 1, gold: R0() < 0.6 }); }
    snap(t = 2.4) { Object.assign(this.k, this.pre); this.t = t; this.level = 0; this.pop = 0; this.pulses = []; for (let i = 0; i < 12; i++) { const p = this.newPulse(); p.u = R0(); this.pulses.push(p); } this.draw(); }
    wake() { this.idleSince = performance.now(); this.start(); }
    start() { if (this.running || document.hidden) return; this.running = true; this.last = performance.now(); requestAnimationFrame(this.frame); }
    stop() { this.running = false; }

    frame(now) {
      if (!this.running) return;
      const p = this.pre, fps = reduced ? 12 : now - this.idleSince > 4000 ? Math.min(p.fps, 30) : p.fps;
      if (now - this.last < 1000 / fps - 2) { requestAnimationFrame(this.frame); return; }
      const dt = Math.min(0.1, (now - this.last) / 1000); this.last = now;
      const e = 1 - Math.exp(-dt * 5);
      for (const key of ["spd", "glow", "pulse", "alpha"]) this.k[key] += (p[key] - this.k[key]) * e;
      this.t += dt * this.k.spd; this.yaw += (this.k.spd * 0.3 + this.vel) * dt; this.vel *= Math.exp(-dt * 2.5);
      this.level *= Math.exp(-dt * 4); this.pop *= Math.exp(-dt * 3);
      this.spawnAcc += dt * (this.k.pulse + this.level * 8);
      while (this.spawnAcc >= 1) { this.spawnAcc -= 1; if (this.pulses.length < 40) this.pulses.push(this.newPulse()); }
      for (const q of this.pulses) q.u += dt * q.v; this.pulses = this.pulses.filter((q) => q.u < 1);
      for (const s of this.sparks) { s.r += dt * s.v; s.life -= dt * 0.8; } this.sparks = this.sparks.filter((s) => s.life > 0);
      for (const r of this.ripples) r.t += dt * 1.4; this.ripples = this.ripples.filter((r) => r.t < 1);
      this.draw(); requestAnimationFrame(this.frame);
    }

    draw() {
      const g = this.g, w = this.w, h = this.h, k = this.k, t = this.t, S = this.S * (1 + this.level * 0.035 + this.pop * 0.02), cx = this.cx, cy = this.cy + Math.sin(t * 1.3) * S * 0.012;
      const glow = k.glow * (0.85 + this.level * 0.5 + this.pop * 0.3), A = k.alpha, px = Math.max(0.8, S / 150);   // px = espessura-base (acompanha o tamanho)
      g.clearRect(0, 0, w, h); g.globalAlpha = A; g.lineCap = "round"; g.lineJoin = "round";
      const th = this.yaw, ph = 0.4 + Math.sin(t * 0.45) * 0.05 + this.look[0] * 0.08, cT = Math.cos(th), sT = Math.sin(th), cP = Math.cos(ph), sP = Math.sin(ph);
      const m = [cT, 0, sT, sT * sP, cP, -cT * sP, -sT * cP, sP, cT * cP], o = [0, 0, 0];
      const pr = (x, y, z) => { o[0] = m[0] * x + m[1] * y + m[2] * z; o[1] = m[3] * x + m[4] * y + m[5] * z; o[2] = m[6] * x + m[7] * y + m[8] * z; const f = 1 + o[2] * 0.09; return [cx + o[0] * S * f, cy + o[1] * S * f, o[2], f]; };

      // sombra no chão e névoa azul
      const fy = cy + S * 1.72, fg = g.createRadialGradient(cx, fy, 0, cx, fy, S * 1.5);
      fg.addColorStop(0, "rgba(30,96,128,0.3)"); fg.addColorStop(0.5, "rgba(30,96,128,0.1)"); fg.addColorStop(1, "rgba(30,96,128,0)");
      g.save(); g.translate(cx, fy); g.scale(1, 0.1); g.translate(-cx, -fy); g.fillStyle = fg; g.fillRect(cx - S * 1.6, fy - S * 1.6, S * 3.2, S * 3.2); g.restore();
      const hz = g.createRadialGradient(cx, cy, S * 0.2, cx, cy, S * 1.9);
      hz.addColorStop(0, `rgba(70,160,215,${0.16 * glow})`); hz.addColorStop(1, "rgba(70,160,215,0)"); g.fillStyle = hz; g.fillRect(0, 0, w, h);

      // fios: projeta e separa por profundidade (longe/meio/perto) e cor
      for (const gr of this.groups) gr.n = 0;
      for (let i = 0; i < STR; i++) {
        const st = strands[i], p = st.pts, base = i * (M + 1);
        for (let q = 0; q <= M; q++) {
          const x = p[q * 3], y = p[q * 3 + 1], z = p[q * 3 + 2], X = m[0] * x + m[1] * y + m[2] * z, Y = m[3] * x + m[4] * y + m[5] * z, Z = m[6] * x + m[7] * y + m[8] * z, f = 1 + Z * 0.09;
          this.sx[base + q] = cx + X * S * f; this.sy[base + q] = cy + Y * S * f; this.sz[base + q] = Z;
        }
        for (let q = 0; q < M; q++) {
          const z = (this.sz[base + q] + this.sz[base + q + 1]) / 2, band = z < -0.3 ? 0 : z < 0.3 ? 1 : 2, gr = this.groups[(band * COLS.length + st.col) * 2 + st.thick], b = gr.buf, n = gr.n;
          b[n] = this.sx[base + q]; b[n + 1] = this.sy[base + q]; b[n + 2] = this.sx[base + q + 1]; b[n + 3] = this.sy[base + q + 1]; gr.n += 4;
        }
      }
      const drawBand = (band) => {
        const al = [0.24, 0.55, 0.95][band];
        for (let c = 0; c < COLS.length; c++) for (let tk = 0; tk < 2; tk++) {
          const gr = this.groups[(band * COLS.length + c) * 2 + tk]; if (!gr.n) continue;
          g.beginPath(); for (let i = 0; i < gr.n; i += 4) { g.moveTo(gr.buf[i], gr.buf[i + 1]); g.lineTo(gr.buf[i + 2], gr.buf[i + 3]); }
          g.strokeStyle = `rgba(${COLS[c]},${Math.min(1, al * A * (c === 4 ? 0.9 : 1))})`; g.lineWidth = px * (tk ? 1.2 : 0.8) * (band === 2 ? 1.2 : band === 1 ? 1 : 0.85); g.stroke();
        }
      };
      // nós, ícones e linhas ao redor
      const bitPos = (b) => { const sway = 1 + 0.025 * Math.sin(t * 0.8 + b.ph); return pr(b.p[0] * sway, b.p[1] * sway, b.p[2] * sway); };
      const drawBits = (front) => {
        const P = bits.map(bitPos);
        g.lineWidth = px * 0.5; g.beginPath(); let any = false;
        for (const [i, j] of links) if ((P[i][2] + P[j][2]) / 2 >= -0.15 === front) { g.moveTo(P[i][0], P[i][1]); g.lineTo(P[j][0], P[j][1]); any = true; }
        if (any) { g.strokeStyle = `rgba(60,130,170,${0.42 * A})`; g.stroke(); }
        for (let i = 0; i < bits.length; i++) {
          const b = bits[i], Q = P[i]; if ((Q[2] >= -0.15) !== front) continue;
          const a = (0.4 + 0.55 * (Q[2] * 0.5 + 0.5)) * A, r = b.size * px * Q[3];
          if (b.tether) { const T = pr(b.p[0] * 0.7, b.p[1] * 0.7, b.p[2] * 0.7); g.strokeStyle = `rgba(${b.col},${0.3 * a})`; g.lineWidth = px * 0.5; g.beginPath(); g.moveTo(T[0], T[1]); g.lineTo(Q[0], Q[1]); g.stroke(); }
          g.strokeStyle = `rgba(${b.col},${a})`; g.fillStyle = `rgba(${b.col},${a})`; g.lineWidth = px * 0.7;
          if (b.kind === "dot") { g.beginPath(); g.arc(Q[0], Q[1], r, 0, TAU); g.fill(); }
          else if (b.kind === "ring") { g.beginPath(); g.arc(Q[0], Q[1], r * 1.5, 0, TAU); g.stroke(); }
          else { g.beginPath(); g.rect(Q[0] - r * 1.7, Q[1] - r * 1.7, r * 3.4, r * 3.4); g.stroke(); g.beginPath(); g.moveTo(Q[0] - r, Q[1]); g.lineTo(Q[0] + r, Q[1]); g.stroke(); }
        }
        for (const d of dust) {
          const a = d.ph + t * 0.22, ca = Math.cos(a), sa = Math.sin(a), Q = pr(d.d[0] * d.rad * ca + d.d[2] * d.rad * sa, d.d[1] * d.rad, -d.d[0] * d.rad * sa + d.d[2] * d.rad * ca);
          if ((Q[2] >= -0.15) !== front) continue;
          g.fillStyle = d.gold ? `rgba(240,170,60,${0.55 * A})` : `rgba(40,150,195,${0.45 * A})`; g.beginPath(); g.arc(Q[0], Q[1], px * (0.5 + 0.35 * Math.sin(t * 2 + d.ph)), 0, TAU); g.fill();
        }
        if (front) for (const s of sparks0) {   // faíscas laranja (riscos curtos que giram devagar)
          const Q = pr(s.d[0] * s.rad, s.d[1] * s.rad, s.d[2] * s.rad), a = 0.35 + 0.5 * Math.sin(t * 2.2 + s.ph), L = px * 3.2;
          if (a < 0.1) continue; g.strokeStyle = `rgba(245,150,40,${a * A})`; g.lineWidth = px * 0.9; g.beginPath(); g.moveTo(Q[0] - L * Math.cos(s.ph), Q[1] - L * Math.sin(s.ph)); g.lineTo(Q[0] + L * Math.cos(s.ph), Q[1] + L * Math.sin(s.ph)); g.stroke();
        }
      };
      // trilha luminosa (fios paralelos que brilham e se afinam). `front` escolhe a metade de trás ou da frente.
      const trail = (od, front) => {
        const head = t * od.sp * 1.5 + od.ph, dir = od.sp > 0 ? -1 : 1, ci = Math.cos(od.incl), si = Math.sin(od.incl), node = od.node + t * od.sp * 0.09, cn = Math.cos(node), sn = Math.sin(node);
        const at = (ang, rr) => { const c = Math.cos(ang) * rr, s = Math.sin(ang) * rr; return pr(cn * c + ci * sn * s, -si * s, -sn * c + ci * cn * s); };
        const H = od.gold ? 6 : 3, CH = 12, per = 3;
        for (let c = 0; c < CH; c++) {
          const f0 = c / CH, a = Math.pow(1 - f0, 1.25);
          for (let hl = 0; hl < H; hl++) {
            const rr = od.r * (1 + (hl - (H - 1) / 2) * 0.016), off = (hl - (H - 1) / 2) * 0.05 + Math.sin(hl * 2.1) * 0.03;
            const pts = []; for (let q = 0; q <= per; q++) pts.push(at(head + off + dir * od.len * ((c + q / per) / CH), rr));
            const zz = (pts[0][2] + pts[per][2]) / 2; if ((zz >= 0) !== front) continue;
            const dA = front ? 1 : 0.5, col = od.gold ? (f0 < 0.2 ? "255,240,150" : f0 < 0.55 ? "255,186,40" : "236,128,10") : (f0 < 0.22 ? "190,245,255" : f0 < 0.55 ? "70,205,245" : "30,140,205");
            g.beginPath(); g.moveTo(pts[0][0], pts[0][1]); for (let q = 1; q <= per; q++) g.lineTo(pts[q][0], pts[q][1]);
            if (hl === (H >> 1)) { g.strokeStyle = `rgba(${od.gold ? "255,176,40" : "50,190,245"},${0.38 * a * glow * dA * A})`; g.lineWidth = px * 10 * (0.4 + a); g.stroke(); }
            g.strokeStyle = `rgba(${col},${(0.55 + 0.45 * a) * dA * A})`; g.lineWidth = px * (0.9 + 1.5 * a); g.stroke();
          }
        }
        if (front) {   // ponta brilhante com estrelinha
          const P = at(head, od.r); if (P[2] >= 0) {
            const rr = px * 9 * glow, hg = g.createRadialGradient(P[0], P[1], 0, P[0], P[1], rr);
            hg.addColorStop(0, "rgba(255,255,255,0.98)"); hg.addColorStop(0.3, od.gold ? "rgba(255,200,70,0.6)" : "rgba(90,215,250,0.6)"); hg.addColorStop(1, "rgba(255,190,70,0)");
            g.fillStyle = hg; g.beginPath(); g.arc(P[0], P[1], rr, 0, TAU); g.fill();
            g.strokeStyle = "rgba(255,255,255,0.9)"; g.lineWidth = px * 0.7; g.beginPath(); g.moveTo(P[0] - rr * 0.9, P[1]); g.lineTo(P[0] + rr * 0.9, P[1]); g.moveTo(P[0], P[1] - rr * 0.9); g.lineTo(P[0], P[1] + rr * 0.9); g.stroke();
          }
        }
      };
      // anel ciano duplo do equador, com pontos, quadradinhos e arcos de luz correndo
      const ring = (front) => {
        const N = 120;
        RINGS.forEach((rg, ri) => {
          const ci = Math.cos(rg.incl), si = Math.sin(rg.incl), pts = [];
          for (let q = 0; q <= N; q++) { const a = (q / N) * TAU, c = Math.cos(a) * rg.r, s = Math.sin(a) * rg.r; pts.push(pr(c, -si * s, ci * s)); }
          const sub = () => { g.beginPath(); let pen = false; for (let q = 0; q < N; q++) { const z = (pts[q][2] + pts[q + 1][2]) / 2; if ((z >= 0) !== front) { pen = false; continue; } if (!pen) { g.moveTo(pts[q][0], pts[q][1]); pen = true; } g.lineTo(pts[q + 1][0], pts[q + 1][1]); } };
          const da = front ? 1 : 0.45;
          sub(); g.strokeStyle = `rgba(60,190,240,${0.13 * glow * da * A * rg.w})`; g.lineWidth = px * 6; g.stroke();
          sub(); g.strokeStyle = `rgba(40,168,226,${0.85 * da * A * rg.w})`; g.lineWidth = px * 0.95; g.stroke();
          sub(); g.strokeStyle = `rgba(200,245,255,${0.9 * da * A * rg.w})`; g.lineWidth = px * 0.35; g.stroke();
          if (ri === 0) {
            for (let q = 0; q < 30; q++) { const a = (q / 30) * TAU + t * 0.1, c = Math.cos(a) * rg.r, s = Math.sin(a) * rg.r, P = pr(c, -si * s, ci * s); if ((P[2] >= 0) !== front) continue; g.fillStyle = `rgba(40,170,228,${0.85 * da * A})`; g.beginPath(); g.arc(P[0], P[1], px * (q % 5 ? 0.8 : 1.5), 0, TAU); g.fill(); }
            for (const dirn of [1, -1]) {   // arco de luz correndo
              const a0 = dirn * t * 1.4 + (dirn < 0 ? 2.4 : 0), span = 0.7 + this.level * 1.1; g.beginPath(); let pen = false;
              for (let q = 0; q <= 16; q++) { const a = a0 + (q / 16) * span, c = Math.cos(a) * rg.r, s = Math.sin(a) * rg.r, P = pr(c, -si * s, ci * s); if ((P[2] >= 0) !== front) { pen = false; continue; } if (!pen) { g.moveTo(P[0], P[1]); pen = true; } else g.lineTo(P[0], P[1]); }
              g.strokeStyle = `rgba(80,205,250,${0.5 * da * glow * A})`; g.lineWidth = px * 4.5; g.stroke(); g.strokeStyle = `rgba(255,255,255,${0.95 * da * A})`; g.lineWidth = px * 1.5; g.stroke();
            }
          }
        });
      };

      // ---------- ordem: fundo -> centro -> frente ----------
      drawBits(false);
      for (const od of ORBITS) trail(od, false);
      ring(false);
      drawBand(0);
      this.core(g, cx, cy, S, glow, px, t);   // o centro fica DENTRO da bola: os fios do meio e da frente passam por cima dele
      drawBand(1);
      // brilhos sobre os fios
      for (const gl of glints) {
        const base = gl.s * (M + 1) + gl.k, z = this.sz[base]; if (z < -0.05) continue;
        const tw = 0.5 + 0.5 * Math.sin(t * gl.sp + gl.ph), a = (0.25 + 0.75 * tw) * (0.4 + 0.6 * z) * A, r = px * (gl.big ? 2.2 : 1.1) * (0.7 + tw * 0.6);
        const gg = g.createRadialGradient(this.sx[base], this.sy[base], 0, this.sx[base], this.sy[base], r * 3); gg.addColorStop(0, `rgba(210,250,255,${a})`); gg.addColorStop(0.4, `rgba(70,200,245,${a * 0.6})`); gg.addColorStop(1, "rgba(70,200,245,0)");
        g.fillStyle = gg; g.beginPath(); g.arc(this.sx[base], this.sy[base], r * 3, 0, TAU); g.fill();
      }
      // sinais de luz correndo pelos fios
      for (const q of this.pulses) {
        const base = q.s * (M + 1), f = q.u * M, i = Math.min(M - 1, f | 0), u = f - i, x = this.sx[base + i] + (this.sx[base + i + 1] - this.sx[base + i]) * u, y = this.sy[base + i] + (this.sy[base + i + 1] - this.sy[base + i]) * u, z = this.sz[base + i];
        const rr = px * (q.big ? 6 : 3.6) * (0.7 + 0.5 * (z * 0.5 + 0.5)), fade = Math.sin(q.u * Math.PI) * (0.35 + 0.65 * (z * 0.5 + 0.5)), gr = g.createRadialGradient(x, y, 0, x, y, rr * 2.6);
        gr.addColorStop(0, `rgba(255,255,255,${0.95 * fade})`); gr.addColorStop(0.25, `rgba(90,210,255,${0.85 * fade})`); gr.addColorStop(1, "rgba(60,180,240,0)");
        g.fillStyle = gr; g.beginPath(); g.arc(x, y, rr * 2.6, 0, TAU); g.fill();
      }
      drawBand(2);
      ring(true);
      for (const od of ORBITS) trail(od, true);
      drawBits(true);
      for (const s of this.sparks) {   // faíscas que saem do núcleo
        const P = pr(s.d[0] * s.r, s.d[1] * s.r, s.d[2] * s.r), Q = pr(s.d[0] * (s.r - 0.12), s.d[1] * (s.r - 0.12), s.d[2] * (s.r - 0.12)), a = Math.max(0, s.life) * A;
        g.strokeStyle = s.gold ? `rgba(245,170,40,${a})` : `rgba(60,190,240,${a})`; g.lineWidth = px * 1.2; g.beginPath(); g.moveTo(Q[0], Q[1]); g.lineTo(P[0], P[1]); g.stroke();
        g.fillStyle = `rgba(255,255,255,${a})`; g.beginPath(); g.arc(P[0], P[1], px * 1.2, 0, TAU); g.fill();
      }
      for (const r of this.ripples) { g.strokeStyle = `rgba(40,150,215,${0.55 * (1 - r.t)})`; g.lineWidth = px * 1.4; g.beginPath(); g.arc(r.x, r.y, 6 + r.t * S * 0.9, 0, TAU); g.stroke(); }
      if (this.liveOn) { g.strokeStyle = `rgba(40,150,215,${0.22 + 0.12 * Math.sin(t * 3)})`; g.lineWidth = px; g.beginPath(); g.arc(cx, cy, S * 2.0, 0, TAU); g.stroke(); }
      if (this.alertOn) { g.strokeStyle = `rgba(240,160,40,${0.4 + 0.3 * Math.sin(t * 4)})`; g.lineWidth = px * 1.6; g.beginPath(); g.arc(cx, cy, S * 2.05, 0, TAU); g.stroke(); }
      g.globalAlpha = 1;
    }

    // núcleo vivo: não é um disco colado; é o ponto onde os raios da íris se encontram. Um halo suave sem borda, fibras onduladas que
    // continuam os raios e giram em sentidos opostos, arcos de luz quebrados no lugar de um aro fechado e uma estrela que respira.
    core(g, cx, cy, S, glow, px, t) {
      const A = this.k.alpha, lv = this.level, cr = S * (0.34 + lv * 0.04 + this.pop * 0.025), br = 1 + Math.sin(t * 1.7) * 0.05 + Math.sin(t * 4.3) * 0.02 + lv * 0.12;
      const halo = g.createRadialGradient(cx, cy, 0, cx, cy, cr * 1.7);   // névoa azul que nasce do centro e se dissolve nos fios
      halo.addColorStop(0, `rgba(90,185,250,${0.7 * A})`); halo.addColorStop(0.4, `rgba(30,110,205,${0.28 * A})`); halo.addColorStop(0.75, `rgba(40,150,225,${0.04 * glow * A})`); halo.addColorStop(1, "rgba(40,150,225,0)");
      g.fillStyle = halo; g.beginPath(); g.arc(cx, cy, cr * 1.7, 0, TAU); g.fill();
      g.lineCap = "round";
      const N = 28;   // fibras: cada uma é uma curva ondulada (feita "à mão"), todas partem do centro e se afinam ao se afastar
      for (let i = 0; i < N; i++) {
        const dir = i % 2 ? 1 : -1, a0 = (i / N) * TAU + dir * t * (0.12 + (i % 5) * 0.03), len = cr * (0.7 + 0.5 * ((i * 37) % 11) / 11) * br;
        const w1 = Math.sin(t * 1.3 + i * 1.7) * 0.22, w2 = Math.cos(t * 0.9 + i * 2.3) * 0.18, sw = (0.35 + 0.15 * ((i * 13) % 7) / 7) * dir;
        let px0 = cx + Math.cos(a0) * cr * 0.1, py0 = cy + Math.sin(a0) * cr * 0.1;
        const steps = 7; g.beginPath(); g.moveTo(px0, py0);
        for (let k = 1; k <= steps; k++) {
          const f = k / steps, a = a0 + sw * f * f + (k % 2 ? w1 : w2) * f, r = cr * 0.1 + len * f;
          const x = cx + Math.cos(a) * r, y = cy + Math.sin(a) * r, mx = (px0 + x) / 2 + Math.sin(t * 2 + i + k) * px * 0.9, my = (py0 + y) / 2 + Math.cos(t * 2 + i + k) * px * 0.9;
          g.quadraticCurveTo(mx, my, x, y); px0 = x; py0 = y;
        }
        const grd = g.createRadialGradient(cx, cy, cr * 0.1, cx, cy, cr * 1.2);
        grd.addColorStop(0, `rgba(170,230,255,${0.8 * A})`); grd.addColorStop(0.5, `rgba(60,160,235,${0.55 * A})`); grd.addColorStop(1, "rgba(30,100,190,0)");
        g.strokeStyle = grd; g.lineWidth = px * (i % 3 ? 0.55 : 1.0); g.stroke();
      }
      for (let i = 0; i < 5; i++) {   // arcos de luz quebrados, cada um no seu ritmo, no lugar de um aro fechado
        const r = cr * (0.55 + i * 0.17) * br, a = t * (0.5 + i * 0.22) * (i % 2 ? -1 : 1) + i * 1.3, span = 0.9 + 0.5 * Math.sin(t * 0.8 + i);
        g.strokeStyle = `rgba(${i % 2 ? "140,222,255" : "80,185,245"},${(0.7 - i * 0.08) * A})`; g.lineWidth = px * (1.6 - i * 0.2);
        g.beginPath(); g.arc(cx, cy, r, a, a + span); g.stroke();
        g.beginPath(); g.arc(cx, cy, r, a + 2.6, a + 2.6 + span * 0.45); g.stroke();
      }
      for (let i = 0; i < 3; i++) {   // ondas de energia que nascem no coração e se abrem até a íris (mais rápidas quando algo acontece)
        const ph = ((t * (0.35 + glow * 0.25 + lv * 0.5) + i / 3) % 1), rr = cr * (0.2 + ph * 1.25), fa = Math.sin(ph * Math.PI) * (0.5 + 0.3 * glow) * A;
        g.strokeStyle = `rgba(150,225,255,${fa})`; g.lineWidth = px * (2.2 - ph * 1.6); g.beginPath(); g.arc(cx, cy, rr, 0, TAU); g.stroke();
      }
      const sr = cr * 1.7 * br * (0.85 + glow * 0.25), sg = g.createRadialGradient(cx, cy, 0, cx, cy, sr);   // coração de luz
      sg.addColorStop(0, "rgba(255,255,255,1)"); sg.addColorStop(0.16, "rgba(225,250,255,0.97)"); sg.addColorStop(0.45, "rgba(90,205,255,0.55)"); sg.addColorStop(1, "rgba(40,150,230,0)");
      g.fillStyle = sg; g.beginPath(); g.arc(cx, cy, sr, 0, TAU); g.fill();
      const hot = g.createRadialGradient(cx, cy, 0, cx, cy, cr * 0.42 * br); hot.addColorStop(0, "rgba(255,255,255,1)"); hot.addColorStop(0.5, "rgba(255,255,255,0.85)"); hot.addColorStop(1, "rgba(200,240,255,0)");
      g.fillStyle = hot; g.beginPath(); g.arc(cx, cy, cr * 0.42 * br, 0, TAU); g.fill();
      const L = cr * (1.7 + glow * 0.5 + lv * 1.0);
      for (let i = 0; i < 6; i++) {   // raios de luz que oscilam em comprimento, cada um com vida própria
        const a = t * 0.12 * (i % 2 ? -1 : 1) + (i * Math.PI) / 3, len = L * (0.45 + 0.4 * (0.5 + 0.5 * Math.sin(t * 1.9 + i * 2.1))) * (i % 2 ? 0.7 : 1), x = Math.cos(a) * len, y = Math.sin(a) * len;
        const lg = g.createLinearGradient(cx - x, cy - y, cx + x, cy + y);
        lg.addColorStop(0, "rgba(255,255,255,0)"); lg.addColorStop(0.5, `rgba(255,255,255,${0.9 * A})`); lg.addColorStop(1, "rgba(255,255,255,0)");
        g.strokeStyle = lg; g.lineWidth = px * (i % 2 ? 0.9 : 1.9); g.beginPath(); g.moveTo(cx - x, cy - y); g.lineTo(cx + x, cy + y); g.stroke();
      }
    }
  }
  return { mount: (canvas, opts) => new Sphere(canvas, opts) };
})();
