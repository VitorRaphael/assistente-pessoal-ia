// Ícone vivo do JARVIS (app novo): uma REDE NEURAL "meio redonda" (silhueta irregular que respira), com contornos ao redor.
// Só dois tons de azul, o claro e o escuro; a cor NUNCA muda (decisão do usuário). Pulsos de luz correm pelas conexões.
// Modo "claude": os mesmos nós se reorganizam na forma do mascote (cabeça e tentáculos), que pisca e olha para o toque.
// Canvas 2D, sem dependências. 30 fps em repouso, 60 quando algo acontece; para com a aba oculta.
"use strict";
const JarvisBlob = (() => {
  const N = 48, TAU = Math.PI * 2, DARK = "#0b47c9", LIGHT = "#62b4ff";
  // wob = deformação · spd = velocidade · rate = pulsos de luz por segundo · fps = quadros/s
  const PRESET = {
    offline: { wob: 0.02, spd: 0.25, rate: 0.3, fps: 15, alpha: 0.5 },
    idle: { wob: 0.05, spd: 0.6, rate: 1.6, fps: 30, alpha: 1 },
    listening: { wob: 0.07, spd: 1.1, rate: 3.5, fps: 60, alpha: 1 },
    thinking: { wob: 0.09, spd: 2.2, rate: 9, fps: 60, alpha: 1 },
    speaking: { wob: 0.08, spd: 1.4, rate: 5, fps: 60, alpha: 1 },
    error: { wob: 0.13, spd: 3, rate: 6, fps: 60, alpha: 1 },
  };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const smooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

  // Mascote: domo em cima, 5 tentáculos balançando embaixo. Raio normalizado ~1.
  function mascot(th, t) {
    const down = smooth(-0.1, 0.55, Math.sin(th));
    const dome = 0.94 + 0.05 * Math.cos(th * 2);
    const lobes = 0.5 + 0.5 * Math.cos(11 * (th - Math.PI / 2) + Math.sin(t * 2.2 + th * 3) * 0.7);
    const tent = 0.7 + 0.42 * Math.pow(lobes, 1.6);
    return (dome * (1 - down) + tent * down) * (1 + 0.1 * Math.abs(Math.cos(th)));
  }

  class Blob {
    constructor(canvas) {
      this.cv = canvas; this.g = canvas.getContext("2d");
      this.state = "idle"; this.mode = "core"; this.morph = 0; this.level = 0; this.pulse = 0; this.k = { ...PRESET.idle };
      this.t = 0; this.last = 0; this.running = false; this.look = [0, 0]; this.blinkAt = 2.5; this.blink = 0; this.wave = 0;
      // nós: posição polar em um disco (espiral áurea = distribuição uniforme) + fase própria para flutuar
      this.nodes = Array.from({ length: N }, (_, i) => ({ th: i * 2.399963, rho: Math.sqrt((i + 0.5) / N) * 0.93, ph: (i * 7.31) % TAU, flash: 0 }));
      this.beams = []; this.spawnIn = 0; this.edges = [];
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
    token() { this.pulse = Math.min(1, this.pulse + 0.35); this.fire(2); this.wake(); }
    burst() { this.pulse = 1; this.fire(8); this.wake(); }
    greet() { this.wave = 1; this.fire(6); this.wake(); }
    snap(t = 1.3) {   // desenha já no estado final (capturas de tela e prévias sem animação)
      Object.assign(this.k, PRESET[this.state]); this.morph = this.mode === "claude" ? 1 : 0; this.t = t; this.level = 0; this.pulse = 0; this.blink = 0;
      this.draw(); this.fire(10); for (const b of this.beams) b.u = 0.2 + Math.random() * 0.6; this.draw();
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
      for (const key of ["wob", "spd", "rate", "alpha"]) this.k[key] += (p[key] - this.k[key]) * e;
      this.t += dt * this.k.spd;
      this.morph += ((this.mode === "claude" ? 1 : 0) - this.morph) * (1 - Math.exp(-dt * 3.2));
      this.level *= Math.exp(-dt * 5); this.pulse *= Math.exp(-dt * 4); this.wave *= Math.exp(-dt * 0.9);
      this.blinkAt -= dt;
      if (this.blinkAt <= 0) { this.blink = 1; this.blinkAt = 2.2 + Math.random() * 3.5; }
      this.blink = Math.max(0, this.blink - dt * 7);
      this.spawnIn -= dt;
      if (this.spawnIn <= 0) { this.fire(1); this.spawnIn = (0.4 + Math.random() * 1.2) / Math.max(0.2, this.k.rate + this.level * 6); }
      for (const n of this.nodes) n.flash = Math.max(0, n.flash - dt * 2.4);
      for (const b of this.beams) { b.u += dt * b.v; if (b.u >= 1) { this.nodes[b.b].flash = 1; b.dead = true; } }
      if (this.beams.some((b) => b.dead)) this.beams = this.beams.filter((b) => !b.dead);
    }
    fire(n) {   // dispara pulsos de luz por conexões existentes
      for (let i = 0; i < n && this.beams.length < 40 && this.edges.length; i++) {
        const [a, b] = this.edges[(Math.random() * this.edges.length) | 0];
        this.nodes[a].flash = 1; this.beams.push(Math.random() < 0.5 ? { a, b, u: 0, v: 1.1 + Math.random() } : { a: b, b: a, u: 0, v: 1.1 + Math.random() });
      }
    }

    // raio da silhueta (em unidades de R): quase redondo, mas irregular, e pode virar o mascote
    rad(th, extra = 0) {
      const k = this.k, amp = k.wob + this.level * 0.09 + this.pulse * 0.05, m = this.morph, t = this.t;
      let r = 1 * (1 - m) + (m > 0.001 ? mascot(th, t) : 0) * m;
      r *= 1 + (0.07 * (1 - m)) * Math.sin(2 * th + 0.7) + amp * (Math.sin(3 * th + t * 1.3 + extra) * 0.55 + Math.sin(5 * th - t * 1.9 + 1.7 + extra) * 0.3 + Math.sin(2 * th + t * 0.8 + 4) * 0.45);
      return r * (0.62 + 0.016 * Math.sin(t * 0.9) + this.pulse * 0.025);
    }
    outline(g, R, cx, cy, grow, extra) {   // contorno fechado e suave
      const pts = [];
      for (let i = 0; i < 72; i++) { const th = (i / 72) * TAU, r = this.rad(th, extra) * grow; pts.push([cx + Math.cos(th) * r * R, cy + Math.sin(th) * r * R]); }
      const n = pts.length; g.beginPath(); g.moveTo((pts[0][0] + pts[n - 1][0]) / 2, (pts[0][1] + pts[n - 1][1]) / 2);
      for (let i = 0; i < n; i++) { const a = pts[i], b = pts[(i + 1) % n]; g.quadraticCurveTo(a[0], a[1], (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); }
      g.closePath();
    }

    draw() {
      const g = this.g, w = this.w, h = this.h, R = Math.min(w, h) / 2, cx = w / 2, cy = h / 2, k = this.k, t = this.t, m = this.morph;
      g.clearRect(0, 0, w, h);
      g.globalAlpha = k.alpha; g.lineJoin = "round"; g.lineCap = "round";
      // contorno externo (claro), mais solto e com outro ritmo: dá a ideia de camadas ao redor
      this.outline(g, R, cx, cy, 1.1 + 0.012 * Math.sin(t * 1.1), 2.3);
      g.lineWidth = Math.max(1, R * 0.008); g.strokeStyle = LIGHT; g.globalAlpha = k.alpha * 0.75; g.setLineDash([R * 0.05, R * 0.035]); g.stroke(); g.setLineDash([]);
      g.globalAlpha = k.alpha;
      // corpo: leve preenchimento claro e contorno escuro
      this.outline(g, R, cx, cy, 1, 0);
      g.fillStyle = LIGHT; g.globalAlpha = k.alpha * (0.1 + 0.2 * m); g.fill(); g.globalAlpha = k.alpha;
      g.lineWidth = Math.max(1.6, R * 0.022); g.strokeStyle = DARK; g.stroke();
      // nós
      const P = this.nodes.map((n) => {
        const th = n.th + Math.sin(t * 0.5 + n.ph) * 0.1, rho = n.rho * (1 + 0.05 * Math.sin(t * 0.8 + n.ph * 2));
        const r = this.rad(th) * rho * (1 - 0.04 * (1 - m));
        return [cx + Math.cos(th) * r * R, cy + Math.sin(th) * r * R];
      });
      // conexões entre vizinhos (a distância máxima acompanha o tamanho da rede)
      const maxD = R * (0.27 + 0.1 * m), maxD2 = maxD * maxD, edges = [];
      g.lineWidth = Math.max(1, R * 0.009);
      for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) {
        const dx = P[i][0] - P[j][0], dy = P[i][1] - P[j][1], d2 = dx * dx + dy * dy;
        if (d2 > maxD2) continue;
        edges.push([i, j]);
        g.globalAlpha = k.alpha * (1 - d2 / maxD2) * 0.8; g.strokeStyle = DARK;
        g.beginPath(); g.moveTo(P[i][0], P[i][1]); g.lineTo(P[j][0], P[j][1]); g.stroke();
      }
      this.edges = edges; g.globalAlpha = k.alpha;
      // pulsos de luz
      for (const b of this.beams) {
        const x = P[b.a][0] + (P[b.b][0] - P[b.a][0]) * b.u, y = P[b.a][1] + (P[b.b][1] - P[b.a][1]) * b.u;
        g.fillStyle = LIGHT; g.beginPath(); g.arc(x, y, R * 0.022, 0, TAU); g.fill();
        g.strokeStyle = LIGHT; g.lineWidth = Math.max(1.5, R * 0.014); g.beginPath(); g.moveTo(x, y);
        g.lineTo(x + (P[b.a][0] - P[b.b][0]) * 0.14, y + (P[b.a][1] - P[b.b][1]) * 0.14); g.stroke();
      }
      for (let i = 0; i < N; i++) {
        const f = this.nodes[i].flash, r = R * (0.016 + 0.014 * (i % 3 === 0) + 0.02 * f);
        g.fillStyle = f > 0.15 ? LIGHT : DARK; g.beginPath(); g.arc(P[i][0], P[i][1], r, 0, TAU); g.fill();
        if (f > 0.15) { g.strokeStyle = DARK; g.lineWidth = Math.max(1, R * 0.008); g.stroke(); }
      }
      if (this.morph > 0.55) this.eyes(g, cx, cy, R, (this.morph - 0.55) / 0.45);
      g.globalAlpha = 1;
    }
    eyes(g, cx, cy, R, a) {   // olhos do mascote: seguem o toque, piscam; no cumprimento o olho esquerdo pisca duas vezes
      const ex = R * 0.26, ey = cy - R * 0.1, lx = this.look[0] * R * 0.05, ly = this.look[1] * R * 0.04, open = 1 - this.blink;
      for (const s of [-1, 1]) {
        const wink = s === -1 && this.wave > 0.1 ? Math.abs(Math.sin(this.wave * 9)) : 1;
        g.save(); g.globalAlpha = a * this.k.alpha; g.fillStyle = "#fffafa"; g.strokeStyle = DARK; g.lineWidth = Math.max(1.5, R * 0.02);
        g.beginPath(); g.ellipse(cx + s * ex, ey, R * 0.095, Math.max(R * 0.014, R * 0.12 * open * wink), 0, 0, TAU); g.fill(); g.stroke();
        g.fillStyle = DARK; g.beginPath(); g.ellipse(cx + s * ex + lx, ey + ly, R * 0.05, Math.max(R * 0.01, R * 0.07 * open * wink), 0, 0, TAU); g.fill();
        g.restore();
      }
    }
  }
  return { mount: (canvas) => new Blob(canvas) };
})();
