// Esfera do JARVIS (app novo): é a PRÓPRIA imagem de referência do usuário (`esfera.png`, recortada e sem fundo), com vida por cima:
// flutua e respira, inclina com o toque, o núcleo pulsa com a voz, um arco de luz corre pelo anel ciano e brilhos piscam nos rastros dourados.
// A imagem não é redesenhada nem "interpretada": o visual é 100% o do modelo. Para mais nitidez, basta trocar `esfera.png` por uma versão maior
// com a MESMA composição (proporção 376x372, núcleo no centro). Canvas 2D em resolução cheia do aparelho (até 3x).
"use strict";
const JarvisSphere = (() => {
  const TAU = Math.PI * 2;
  const PRESET = {   // spd = ritmo da animação · glow = brilho do núcleo e do anel · fps = quadros/s
    offline: { spd: 0.4, glow: 0.3, fps: 15, alpha: 0.55 },
    idle: { spd: 0.8, glow: 0.8, fps: 30, alpha: 1 },
    listening: { spd: 1.2, glow: 1.0, fps: 60, alpha: 1 },
    thinking: { spd: 2.6, glow: 1.25, fps: 60, alpha: 1 },
    speaking: { spd: 1.5, glow: 1.1, fps: 60, alpha: 1 },
    error: { spd: 3, glow: 1.0, fps: 60, alpha: 1 },
  };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  // pontos na imagem (fração da largura/altura do recorte): núcleo, anel do equador e brilhos nos rastros
  const CORE = [0.505, 0.505], RING = { cx: 0.5, cy: 0.505, rx: 0.4, ry: 0.052, rot: -0.02 };
  const GLINTS = [[0.62, 0.3], [0.77, 0.4], [0.33, 0.74], [0.26, 0.64], [0.7, 0.18], [0.84, 0.55], [0.2, 0.45], [0.58, 0.82], [0.4, 0.22], [0.9, 0.3]];

  class Sphere {
    constructor(canvas, opts = {}) {
      this.cv = canvas; this.g = canvas.getContext("2d"); this.onTap = opts.onTap || null;
      this.img = new Image(); this.ready = false; this.img.onload = () => { this.ready = true; this.draw(); this.wake(); }; this.img.src = "/pwa/esfera.png?v=1";
      this.state = "offline"; this.k = { ...PRESET.offline }; this.pre = PRESET.offline;
      this.t = 0; this.last = 0; this.running = false; this.level = 0; this.pop = 0; this.look = [0, 0]; this.sway = [0, 0]; this.ripples = []; this.arcs = [0, 2.4]; this.liveOn = false; this.alertOn = false;
      this.resize = this.resize.bind(this); this.frame = this.frame.bind(this);
      new ResizeObserver(this.resize).observe(canvas.parentElement || canvas);
      this.resize();
      addEventListener("pointermove", (e) => { const r = this.cv.getBoundingClientRect(); this.look = [Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / r.width * 2)), Math.max(-1, Math.min(1, (e.clientY - r.top - r.height / 2) / r.height * 2))]; this.wake(); }, { passive: true });
      canvas.addEventListener("pointerup", (e) => { this.ripple(e); if (this.onTap) this.onTap(); });
      document.addEventListener("visibilitychange", () => (document.hidden ? this.stop() : this.start()));
      this.start();
    }
    resize() {
      const box = (this.cv.parentElement || this.cv).getBoundingClientRect(), dpr = Math.min(window.devicePixelRatio || 1, 3);
      this.w = Math.max(120, Math.round(box.width)); this.h = Math.max(120, Math.round(box.height));
      this.cv.width = Math.round(this.w * dpr); this.cv.height = Math.round(this.h * dpr); this.g.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.draw(); this.wake();
    }
    setState(s) { if (!PRESET[s] || s === this.state) return; this.state = s; this.pre = PRESET[s]; if (s !== "offline") this.pop = 1; this.wake(); }
    setLevel(v) { this.level = Math.max(this.level, Math.min(1, v)); this.wake(); }
    token() { this.level = Math.min(1, this.level + 0.3); this.pop = Math.min(1, this.pop + 0.3); this.wake(); }
    burst() { this.pop = 1; this.wake(); }
    flash() { this.pop = 1; this.wake(); }
    setLive(on) { this.liveOn = on; this.wake(); }
    alert(on) { this.alertOn = on; this.wake(); }
    ripple(e) { const r = this.cv.getBoundingClientRect(); this.ripples.push({ x: e.clientX - r.left, y: e.clientY - r.top, t: 0 }); this.pop = Math.min(1, this.pop + 0.4); this.wake(); }
    snap(t = 2) { Object.assign(this.k, this.pre); this.t = t; this.draw(); }
    wake() { this.idleSince = performance.now(); this.start(); }
    start() { if (this.running || document.hidden) return; this.running = true; this.last = performance.now(); requestAnimationFrame(this.frame); }
    stop() { this.running = false; }

    frame(now) {
      if (!this.running) return;
      const p = this.pre, fps = reduced ? 12 : now - this.idleSince > 4000 ? Math.min(p.fps, 30) : p.fps;
      if (now - this.last < 1000 / fps - 2) { requestAnimationFrame(this.frame); return; }
      const dt = Math.min(0.1, (now - this.last) / 1000); this.last = now;
      const e = 1 - Math.exp(-dt * 5);
      for (const key of ["spd", "glow", "alpha"]) this.k[key] += (p[key] - this.k[key]) * e;
      this.t += dt * this.k.spd; this.level *= Math.exp(-dt * 4); this.pop *= Math.exp(-dt * 3);
      this.sway[0] += (this.look[0] - this.sway[0]) * (1 - Math.exp(-dt * 3)); this.sway[1] += (this.look[1] - this.sway[1]) * (1 - Math.exp(-dt * 3));
      this.arcs[0] += dt * (1.3 + this.k.spd * 0.9); this.arcs[1] -= dt * (0.9 + this.k.spd * 0.6);
      for (const r of this.ripples) r.t += dt * 1.4; this.ripples = this.ripples.filter((r) => r.t < 1);
      this.draw(); requestAnimationFrame(this.frame);
    }

    draw() {
      const g = this.g, w = this.w, h = this.h, k = this.k, t = this.t, A = k.alpha;
      g.clearRect(0, 0, w, h);
      if (!this.ready) return;
      const side = Math.min(w, h), iw = side * 1.0, ih = iw * (this.img.height / this.img.width);
      const breathe = 1 + 0.012 * Math.sin(t * 1.3) + this.pop * 0.025 + this.level * 0.045;
      const ox = this.sway[0] * side * 0.018, oy = Math.sin(t * 1.1) * side * 0.008 + this.sway[1] * side * 0.012;
      const cx = w / 2 + ox, cy = h / 2 + oy, rot = Math.sin(t * 0.5) * 0.012 + this.sway[0] * 0.015;
      g.save(); g.globalAlpha = A; g.translate(cx, cy); g.rotate(rot); g.scale(breathe, breathe);
      g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high";
      g.drawImage(this.img, -iw / 2, -ih / 2, iw, ih);
      const px = (fx, fy) => [(fx - 0.5) * iw, (fy - 0.5) * ih], glow = k.glow * (0.85 + this.level * 0.6 + this.pop * 0.3);
      // núcleo: halo que respira e estrela que cresce com a voz
      const [kx, ky] = px(CORE[0], CORE[1]), cr = iw * 0.14 * (0.9 + 0.1 * Math.sin(t * 2.2) + this.level * 0.4);
      const hg = g.createRadialGradient(kx, ky, 0, kx, ky, cr * 1.6);
      hg.addColorStop(0, `rgba(255,255,255,${Math.min(1, 0.32 * glow)})`); hg.addColorStop(0.25, `rgba(150,220,255,${0.22 * glow})`); hg.addColorStop(1, "rgba(90,190,255,0)");
      g.fillStyle = hg; g.beginPath(); g.arc(kx, ky, cr * 1.6, 0, TAU); g.fill();
      const L = iw * (0.13 + 0.05 * glow + this.level * 0.12) * (1 + 0.05 * Math.sin(t * 6));
      for (let i = 0; i < 4; i++) {
        const a = t * 0.15 + (i * Math.PI) / 2, len = L * (i % 2 ? 0.62 : 1), x = Math.cos(a) * len, y = Math.sin(a) * len, lg = g.createLinearGradient(kx - x, ky - y, kx + x, ky + y);
        lg.addColorStop(0, "rgba(255,255,255,0)"); lg.addColorStop(0.5, `rgba(255,255,255,${Math.min(1, 0.85 * glow)})`); lg.addColorStop(1, "rgba(255,255,255,0)");
        g.strokeStyle = lg; g.lineWidth = Math.max(1, iw * (i % 2 ? 0.0025 : 0.004)); g.lineCap = "round"; g.beginPath(); g.moveTo(kx - x, ky - y); g.lineTo(kx + x, ky + y); g.stroke();
      }
      // arcos de luz correndo pelo anel ciano (dois, em sentidos opostos; mais rápidos quando o Jarvis está ativo)
      const [rx0, ry0] = px(RING.cx, RING.cy);
      g.save(); g.translate(rx0, ry0); g.rotate(RING.rot);
      for (let n = 0; n < 2; n++) {
        const a0 = this.arcs[n], span = 0.7 + this.level * 1.1 + (this.state === "thinking" ? 0.5 : 0);
        g.beginPath(); for (let q = 0; q <= 18; q++) { const a = a0 + (q / 18) * span, x = Math.cos(a) * RING.rx * iw, y = Math.sin(a) * RING.ry * ih; q ? g.lineTo(x, y) : g.moveTo(x, y); }
        g.strokeStyle = `rgba(90,200,250,${0.35 * glow})`; g.lineWidth = iw * 0.011; g.stroke();
        g.strokeStyle = `rgba(255,255,255,${0.85 * Math.min(1, glow)})`; g.lineWidth = iw * 0.0035; g.stroke();
      }
      g.restore();
      // brilhos que piscam nos rastros dourados e nas partículas
      for (let i = 0; i < GLINTS.length; i++) {
        const tw = 0.5 + 0.5 * Math.sin(t * (1.6 + (i % 4) * 0.5) + i * 1.9); if (tw < 0.55) continue;
        const [gx, gy] = px(GLINTS[i][0], GLINTS[i][1]), r = iw * (0.006 + 0.012 * tw), gold = i % 3 !== 0, a = (tw - 0.5) * 1.6 * Math.min(1, glow);
        const gg = g.createRadialGradient(gx, gy, 0, gx, gy, r * 3); gg.addColorStop(0, `rgba(255,255,255,${a})`); gg.addColorStop(0.35, gold ? `rgba(255,205,90,${a * 0.7})` : `rgba(120,220,255,${a * 0.7})`); gg.addColorStop(1, "rgba(255,200,80,0)");
        g.fillStyle = gg; g.beginPath(); g.arc(gx, gy, r * 3, 0, TAU); g.fill();
        g.strokeStyle = `rgba(255,255,255,${a})`; g.lineWidth = Math.max(0.8, iw * 0.002); g.beginPath(); g.moveTo(gx - r * 2.2, gy); g.lineTo(gx + r * 2.2, gy); g.moveTo(gx, gy - r * 2.2); g.lineTo(gx, gy + r * 2.2); g.stroke();
      }
      g.restore();
      for (const r of this.ripples) { g.strokeStyle = `rgba(40,150,215,${0.5 * (1 - r.t)})`; g.lineWidth = Math.max(1, side * 0.004); g.beginPath(); g.arc(r.x, r.y, 6 + r.t * side * 0.4, 0, TAU); g.stroke(); }
      if (this.liveOn) { g.strokeStyle = `rgba(40,150,215,${0.2 + 0.12 * Math.sin(t * 3)})`; g.lineWidth = Math.max(1, side * 0.003); g.beginPath(); g.ellipse(w / 2, h / 2, side * 0.5, side * 0.5, 0, 0, TAU); g.stroke(); }
      if (this.alertOn) { g.strokeStyle = `rgba(240,160,40,${0.4 + 0.3 * Math.sin(t * 4)})`; g.lineWidth = Math.max(1.5, side * 0.005); g.beginPath(); g.ellipse(w / 2, h / 2, side * 0.5, side * 0.5, 0, 0, TAU); g.stroke(); }
      g.globalAlpha = 1;
    }
  }
  return { mount: (canvas, opts) => new Sphere(canvas, opts) };
})();
