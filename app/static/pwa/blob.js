// Ícone vivo do JARVIS (app novo): uma "esfera glitch" azul (esfera com meridianos girando e falhas de imagem em faixas) que respira conforme o que acontece.
// A cor NUNCA muda (decisão do usuário). Modo "claude": a forma vira o mascote do Claude (cabeça e tentáculos), pisca e olha para o toque.
// Canvas 2D, sem dependências. ~96 pontos por quadro; 30 fps em repouso, 60 quando algo acontece; para com a aba oculta.
"use strict";
const JarvisBlob = (() => {
  const N = 96, TAU = Math.PI * 2;
  // wob = deformação · spd = velocidade · glow = brilho externo · swirl = brilho interno girando · fps = quadros/s
  const PRESET = {
    offline: { wob: 0.012, spd: 0.25, glow: 0.18, swirl: 0.0, fps: 15, alpha: 0.55 },
    idle: { wob: 0.03, spd: 0.6, glow: 0.5, swirl: 0.25, fps: 30, alpha: 1 },
    listening: { wob: 0.05, spd: 1.1, glow: 0.8, swirl: 0.4, fps: 60, alpha: 1 },
    thinking: { wob: 0.07, spd: 2.4, glow: 0.9, swirl: 1.0, fps: 60, alpha: 1 },
    speaking: { wob: 0.06, spd: 1.4, glow: 1.0, swirl: 0.55, fps: 60, alpha: 1 },
    error: { wob: 0.1, spd: 3.2, glow: 0.7, swirl: 0.2, fps: 60, alpha: 1 },
  };
  const GLITCH = { offline: [6, 12], idle: [3, 6], listening: [2, 4], thinking: [0.6, 1.5], speaking: [1.5, 3], error: [0.3, 0.8] };   // intervalo (s) entre falhas
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const smooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

  // Forma 1: esfera. Forma 2: mascote (domo em cima, tentáculos ondulando embaixo). Raio normalizado ~1.
  function core(th) {
    return 1;   // esfera (círculo perfeito; a deformação vem só do ruído suave)
  }
  function mascot(th, t) {
    const down = smooth(-0.1, 0.55, Math.sin(th));                       // 0 no domo, 1 na parte de baixo
    const dome = 0.94 + 0.05 * Math.cos(th * 2);
    const lobes = 0.5 + 0.5 * Math.cos(11 * (th - Math.PI / 2) + Math.sin(t * 2.2 + th * 3) * 0.7);   // 5 tentáculos balançando
    const tent = 0.7 + 0.42 * Math.pow(lobes, 1.6);
    return (dome * (1 - down) + tent * down) * (1 + 0.1 * Math.abs(Math.cos(th)));
  }

  class Blob {
    constructor(canvas) {
      this.cv = canvas; this.g = canvas.getContext("2d");
      this.state = "idle"; this.mode = "core"; this.morph = 0; this.level = 0; this.pulse = 0; this.k = { ...PRESET.idle };
      this.t = 0; this.gl = 0; this.nextGl = 2; this.glSeed = 1; this.tmp = document.createElement("canvas"); this.last = 0; this.running = false; this.look = [0, 0]; this.blinkAt = 2.5; this.blink = 0; this.wave = 0;
      this.frame = this.frame.bind(this);
      this.resize();
      addEventListener("resize", () => this.resize());
      document.addEventListener("visibilitychange", () => (document.hidden ? this.stop() : this.start()));
      addEventListener("pointermove", (e) => this.aim(e.clientX, e.clientY), { passive: true });
      this.start();
    }
    resize() {
      const dpr = Math.min(devicePixelRatio || 1, 2), r = this.cv.getBoundingClientRect();
      this.w = r.width; this.h = r.height;
      this.cv.width = Math.round(r.width * dpr); this.cv.height = Math.round(r.height * dpr);
      this.g.setTransform(dpr, 0, 0, dpr, 0, 0); this.draw(); this.wake();   // redesenha já: mudar o tamanho apaga o canvas
    }
    aim(x, y) {
      const r = this.cv.getBoundingClientRect();
      this.look = [Math.max(-1, Math.min(1, (x - r.left - r.width / 2) / r.width * 2)), Math.max(-1, Math.min(1, (y - r.top - r.height / 2) / r.height * 2))];
    }
    setState(s) { this.state = PRESET[s] ? s : "idle"; this.wake(); }
    setMode(m) { this.mode = m === "claude" ? "claude" : "core"; this.wake(); }
    setLevel(v) { this.level = Math.max(this.level * 0.5, Math.min(1, v)); this.wake(); }
    token() { this.pulse = Math.min(1, this.pulse + 0.35); this.wake(); }
    burst() { this.pulse = 1; this.wake(); }
    greet() { this.wave = 1; this.wake(); }
    glitch(d = 0.22) { this.gl = d; this.glSeed = Math.random() * 1000; this.wake(); }
    snap(t = 1.3, gl = false) {   // desenha já no estado final (capturas de tela e prévias sem animação)
      const p = PRESET[this.state]; Object.assign(this.k, p); this.morph = this.mode === "claude" ? 1 : 0; this.t = t; this.level = 0; this.pulse = 0; this.blink = 0; this.gl = gl ? 0.2 : 0; this.draw();
    }
    wake() { this.idleSince = performance.now(); this.start(); }
    start() { if (this.running || document.hidden) return; this.running = true; this.last = performance.now(); requestAnimationFrame(this.frame); }
    stop() { this.running = false; }

    frame(now) {
      if (!this.running) return;
      const p = PRESET[this.state], fps = reduced ? 12 : (now - this.idleSince > 4000 ? Math.min(p.fps, 30) : p.fps);
      if (now - this.last < 1000 / fps - 2) { requestAnimationFrame(this.frame); return; }
      const dt = Math.min(0.1, (now - this.last) / 1000); this.last = now;
      this.update(dt, p); this.draw(); requestAnimationFrame(this.frame);
    }
    update(dt, p) {
      const e = 1 - Math.exp(-dt * 6);
      for (const key of ["wob", "spd", "glow", "swirl", "alpha"]) this.k[key] += (p[key] - this.k[key]) * e;
      this.t += dt * this.k.spd;
      this.morph += ((this.mode === "claude" ? 1 : 0) - this.morph) * (1 - Math.exp(-dt * 3.2));
      this.level *= Math.exp(-dt * 5); this.pulse *= Math.exp(-dt * 4); this.wave *= Math.exp(-dt * 0.9);
      this.blinkAt -= dt;
      if (this.blinkAt <= 0) { this.blink = 1; this.blinkAt = 2.2 + Math.random() * 3.5; }
      this.blink = Math.max(0, this.blink - dt * 7);
      this.gl = Math.max(0, this.gl - dt); this.nextGl -= dt;
      if (this.nextGl <= 0) { const r = GLITCH[this.state] || GLITCH.idle; this.glitch(0.1 + Math.random() * 0.2); this.nextGl = r[0] + Math.random() * (r[1] - r[0]); }
    }

    path(R, cx, cy) {
      const k = this.k, amp = k.wob + this.level * 0.09 + this.pulse * 0.05, m = this.morph, t = this.t, pts = [];
      for (let i = 0; i < N; i++) {
        const th = (i / N) * TAU;
        let r = core(th) * (1 - m) + (m > 0.001 ? mascot(th, t) : 0) * m;
        r *= 1 + amp * (1 - 0.6 * (1 - m)) * (Math.sin(3 * th + t * 1.3) * 0.55 + Math.sin(5 * th - t * 1.9 + 1.7) * 0.3 + Math.sin(2 * th + t * 0.8 + 4) * 0.45);
        r *= 0.62 + 0.016 * Math.sin(t * 0.9) + this.pulse * 0.025;                     // respiração
        pts.push([cx + Math.cos(th) * r * R, cy + Math.sin(th) * r * R * (1 + m * 0.02)]);
      }
      return pts;
    }
    trace(g, pts) {
      const n = pts.length; g.beginPath();
      g.moveTo((pts[0][0] + pts[n - 1][0]) / 2, (pts[0][1] + pts[n - 1][1]) / 2);
      for (let i = 0; i < n; i++) { const a = pts[i], b = pts[(i + 1) % n]; g.quadraticCurveTo(a[0], a[1], (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); }
      g.closePath();
    }

    draw() {
      const g = this.g, w = this.w, h = this.h, R = Math.min(w, h) / 2, cx = w / 2, cy = h / 2, k = this.k, t = this.t;
      g.clearRect(0, 0, w, h);
      g.globalAlpha = k.alpha;
      const pts = this.path(R, cx, cy);
      // brilho externo (azul, sempre o mesmo)
      g.save(); this.trace(g, pts);
      g.shadowColor = `rgba(30,140,255,${0.35 + 0.5 * k.glow})`; g.shadowBlur = R * (0.16 + 0.16 * k.glow + this.pulse * 0.1);
      g.fillStyle = "#1470ff"; g.fill(); g.restore();
      // corpo: gradiente radial profundo -> brilhante
      this.trace(g, pts);
      const body = g.createRadialGradient(cx - R * 0.25, cy - R * 0.3, R * 0.05, cx, cy, R * 0.95);
      body.addColorStop(0, "#8fdcff"); body.addColorStop(0.28, "#2d9bff"); body.addColorStop(0.7, "#0b55e6"); body.addColorStop(1, "#062a9c");
      g.fillStyle = body; g.fill();
      g.save(); this.trace(g, pts); g.clip();
      // luz interna girando (vira mais intensa pensando)
      const sw = k.swirl;
      for (let i = 0; i < 3; i++) {
        const a = t * (0.7 + i * 0.35) + i * 2.1, rr = R * (0.28 + 0.12 * i), x = cx + Math.cos(a) * rr, y = cy + Math.sin(a * 1.3) * rr * 0.8;
        const gr = g.createRadialGradient(x, y, 0, x, y, R * (0.5 + 0.1 * i));
        gr.addColorStop(0, `rgba(150,225,255,${0.55 * sw})`); gr.addColorStop(1, "rgba(150,225,255,0)");
        g.fillStyle = gr; g.fillRect(0, 0, w, h);
      }
      // reflexo de vidro no alto e brilho de borda
      const spec = g.createLinearGradient(0, cy - R * 0.9, 0, cy - R * 0.1);
      spec.addColorStop(0, "rgba(255,255,255,0.55)"); spec.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = spec; g.beginPath(); g.ellipse(cx - R * 0.08, cy - R * 0.52, R * 0.52, R * 0.2, -0.18, 0, TAU); g.fill();
      if (this.morph < 0.9) {   // meridianos e paralelos girando: dá volume de esfera
        const a = (1 - this.morph) * 0.32, rr = R * 0.62;
        g.lineWidth = Math.max(1, R * 0.007); g.strokeStyle = `rgba(200,238,255,${a})`;
        for (let i = 0; i < 5; i++) { const w = Math.abs(Math.cos(t * 0.45 + (i * Math.PI) / 5)); g.beginPath(); g.ellipse(cx, cy, Math.max(0.5, rr * w), rr, 0, 0, TAU); g.stroke(); }
        for (let i = -2; i <= 2; i++) { const y = (i / 3) * rr, w = Math.sqrt(Math.max(0, 1 - (y / rr) ** 2)) * rr; g.beginPath(); g.ellipse(cx, cy + y, w, w * 0.16, 0, 0, TAU); g.stroke(); }
      }
      g.restore();
      this.trace(g, pts); g.lineWidth = Math.max(1.5, R * 0.016); g.strokeStyle = "rgba(190,235,255,0.65)"; g.stroke();
      if (this.morph > 0.55) this.eyes(g, cx, cy, R, (this.morph - 0.55) / 0.45);
      g.globalAlpha = 1;
      if (this.gl > 0) this.glitchFx(g);
    }
    glitchFx(g) {   // falha de imagem: faixas horizontais deslocadas e um "eco" azul claro; a cor base não muda
      const cv = this.cv, W = cv.width, H = cv.height, tc = this.tmp; tc.width = W; tc.height = H;
      const tg = tc.getContext("2d"); tg.drawImage(cv, 0, 0);
      let seed = this.glSeed; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
      const k = Math.min(1, this.gl / 0.15), n = 3 + Math.floor(rnd() * 4);
      g.save(); g.setTransform(1, 0, 0, 1, 0, 0);
      for (let i = 0; i < n; i++) {
        const y = H * (0.2 + rnd() * 0.6), h = H * (0.02 + rnd() * 0.07), dx = (rnd() - 0.5) * W * 0.16 * k;
        g.clearRect(0, y, W, h); g.drawImage(tc, 0, y, W, h, dx, y, W, h);
      }
      g.globalCompositeOperation = "lighter"; g.globalAlpha = 0.28 * k;
      g.drawImage(tc, W * 0.012 * k, 0); g.restore();
    }
    eyes(g, cx, cy, R, a) {   // olhos do mascote: seguem o toque, piscam; no cumprimento o olho esquerdo pisca duas vezes
      const ex = R * 0.26, ey = cy - R * 0.1, lx = this.look[0] * R * 0.05, ly = this.look[1] * R * 0.04, open = 1 - this.blink;
      for (const s of [-1, 1]) {
        const wink = s === -1 && this.wave > 0.1 ? Math.abs(Math.sin(this.wave * 9)) : 1;
        g.save(); g.globalAlpha = a * this.k.alpha; g.fillStyle = "#04195e";
        g.beginPath(); g.ellipse(cx + s * ex + lx, ey + ly, R * 0.075, Math.max(R * 0.012, R * 0.1 * open * wink), 0, 0, TAU); g.fill();
        g.fillStyle = "rgba(255,255,255,0.9)"; g.beginPath(); g.arc(cx + s * ex + lx - R * 0.022, ey + ly - R * 0.03, R * 0.02, 0, TAU); g.fill();
        g.restore();
      }
    }
  }
  return { mount: (canvas) => new Blob(canvas) };
})();
