// Esfera holográfica do JARVIS (Canvas 2D, sem dependências): nuvem de partículas ligada por fios finos, órbitas douradas e azuis
// com satélites e ícones, anel equatorial, núcleo brilhante com raios e poeira flutuando. Reage ao uso do app: cada estado muda cor,
// rotação, velocidade das órbitas e brilho; token/burst/flash/alert/ripple/level vêm do app (faíscas, ondas, pulsos no núcleo).
// Custo: ~280 pontos, ~330 fios, 7 órbitas por quadro; 12 fps offline, 30 em repouso, 60 só quando algo acontece; para com a aba oculta.
"use strict";
const JarvisOrb = (() => {
  const COLORS = {
    offline: [84, 112, 128], idle: [40, 190, 255], listening: [255, 128, 40],
    thinking: [255, 204, 51], speaking: [56, 255, 176], error: [255, 70, 90],
  };
  // cor das órbitas "de destaque" (no repouso, dourado; nos outros estados, a que contrasta com a cor principal)
  const ACCENT = {
    offline: [110, 130, 142], idle: [255, 198, 84], listening: [70, 200, 255],
    thinking: [150, 214, 255], speaking: [255, 224, 110], error: [255, 170, 64],
  };
  // spin = rad/s · spawn = sinais/s · glow = brilho do núcleo · fps = taxa de quadros · ring = velocidade das órbitas · wave = ondas/s do núcleo
  const PRESET = {
    offline: { spin: 0.04, spawn: 0.25, glow: 0.24, fps: 12, ring: 0.05, wave: 0 },
    idle: { spin: 0.12, spawn: 1.6, glow: 0.62, fps: 30, ring: 0.2, wave: 0 },
    listening: { spin: 0.2, spawn: 4, glow: 0.85, fps: 60, ring: 0.6, wave: 0 },
    thinking: { spin: 0.8, spawn: 16, glow: 0.95, fps: 60, ring: 1.7, wave: 0 },
    speaking: { spin: 0.3, spawn: 8, glow: 1, fps: 60, ring: 0.75, wave: 2.2 },
    error: { spin: 0.08, spawn: 7, glow: 0.95, fps: 60, ring: 0.3, wave: 0 },
  };
  const SHELL = 230, INNER = 56, DUST = 64, NEIGHBORS = 2, MAX_PULSES = 48, MAX_SPARKS = 80, TAU = Math.PI * 2;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let seed = 11;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);

  // Pontos na esfera de Fibonacci (uniformes, com leve variação de raio) + um miolo irregular + poeira em volta
  function buildGraph() {
    const nodes = [];
    for (let i = 0; i < SHELL; i++) {
      const y = 1 - (i / (SHELL - 1)) * 2, r = Math.sqrt(1 - y * y), th = i * 2.399963229728653, k = 0.965 + rnd() * 0.05;
      nodes.push([Math.cos(th) * r * k, y * k, Math.sin(th) * r * k]);
    }
    for (let i = 0; i < INNER; i++) {
      const u = rnd() * 2 - 1, th = rnd() * TAU, s = Math.sqrt(1 - u * u), rad = 0.18 + rnd() * 0.5;
      nodes.push([Math.cos(th) * s * rad, u * rad, Math.sin(th) * s * rad]);
    }
    const seen = new Set(), edges = [];
    nodes.forEach((p, i) => {
      const near = nodes.map((q, j) => [j, (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2]).filter(([j]) => j !== i)
        .sort((a, b) => a[1] - b[1]).slice(0, NEIGHBORS);
      for (const [j] of near) { const k = i < j ? i + "," + j : j + "," + i; if (!seen.has(k)) { seen.add(k); edges.push([i, j]); } }
    });
    const stars = nodes.map((_, i) => i).filter(() => rnd() < 0.16);                    // pontos que cintilam
    const twinkle = nodes.map(() => rnd() * TAU);
    const dust = [];
    for (let i = 0; i < DUST; i++) {
      const u = rnd() * 2 - 1, th = rnd() * TAU, s = Math.sqrt(1 - u * u), rad = 1.08 + rnd() * 0.55;
      dust.push({ p: [Math.cos(th) * s * rad, u * rad, Math.sin(th) * s * rad], sp: (rnd() - 0.5) * 0.5, ph: rnd() * TAU, gold: rnd() < 0.4 });
    }
    return { nodes, edges, stars, twinkle, dust };
  }
  const GRAPH = buildGraph();

  // Órbitas: círculos inclinados em torno da esfera (par dourado/azul), cada uma com satélites; alguns são "ícones" quadradinhos
  const ORBITS = [
    { r: 1.3, incl: 0.95, node: 0.0, sp: 0.55, gold: true, sats: [{ a: 0.4, glyph: 0 }, { a: 3.5, glyph: -1 }] },
    { r: 1.18, incl: -0.7, node: 1.1, sp: -0.4, gold: false, sats: [{ a: 1.6, glyph: 1 }] },
    { r: 1.42, incl: 1.25, node: 2.2, sp: 0.32, gold: true, sats: [{ a: 2.2, glyph: -1 }, { a: 5.2, glyph: 2 }] },
    { r: 1.34, incl: 0.35, node: 3.3, sp: -0.62, gold: false, sats: [{ a: 4.1, glyph: -1 }] },
    { r: 1.24, incl: -1.1, node: 4.4, sp: 0.48, gold: true, sats: [{ a: 0.9, glyph: 3 }] },
    { r: 1.5, incl: 0.7, node: 5.5, sp: 0.25, gold: false, sats: [{ a: 3.0, glyph: -1 }, { a: 5.9, glyph: 4 }] },
  ];
  const RING = { r: 1.16, incl: 0, node: 0, sp: 0.8 };   // anel equatorial, mais forte, com um arco de luz que corre por ele

  class Orb {
    constructor(canvas, opts = {}) {
      this.cv = canvas; this.ctx = canvas.getContext("2d"); this.onTap = opts.onTap || null; this.light = !!opts.light; this.fixed = !!opts.fixed; this.W = this.light ? "8,52,170" : "255,255,255"; const L0 = () => { if (this.fixed) { this.color = [...COLORS.idle]; this.accent = [...ACCENT.idle]; } if (this.light) { this.color = [14, 118, 255]; this.accent = [238, 165, 24]; } };   // light = fundo branco (app novo): brilho vira azul-escuro e a luz não é aditiva this.liveOn = false;
      this.state = "offline"; this.color = [...COLORS.offline]; this.accent = [...ACCENT.offline]; this.pre = PRESET.offline;
      this.yaw = 0; this.tilt = 0.4; this.vel = 0; this.level = 0; this.pulses = []; this.spawnAcc = 0; this.sparks = []; this.waves = []; this.waveAcc = 0;
      this.ripples = []; this.alertOn = false; this.flashUntil = 0; this.flashColor = null; this.shake = 0;
      this.orbitPhase = 0; this.last = 0; this.running = false; this.t = 0; this.pop = 0;
      this.proj = GRAPH.nodes.map(() => [0, 0, 0, 0]); L0();
      this.resize = this.resize.bind(this); this.frame = this.frame.bind(this);
      new ResizeObserver(this.resize).observe(canvas.parentElement || canvas);
      this.resize();
      // arrastar gira a esfera (com inércia); tocar faz uma onda
      let down = null;
      canvas.addEventListener("pointerdown", (e) => { down = { x: e.clientX, t: performance.now(), moved: false }; canvas.setPointerCapture(e.pointerId); });
      canvas.addEventListener("pointermove", (e) => { if (!down) return; const dx = e.clientX - down.x; if (Math.abs(dx) > 3) down.moved = true; this.vel += dx * 0.012; down.x = e.clientX; this.wake(); });
      const up = (e) => { if (down && !down.moved) { this.ripple(e); if (this.onTap) this.onTap(); } down = null; };   // toque (sem arrastar) = onda + ação do app
      canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", () => { down = null; });
      document.addEventListener("visibilitychange", () => (document.hidden ? this.stop() : this.start()));
      this.start();
    }

    resize() {
      const box = (this.cv.parentElement || this.cv).getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.w = Math.max(120, Math.round(box.width)); this.h = Math.max(120, Math.round(box.height));
      this.cv.width = Math.round(this.w * dpr); this.cv.height = Math.round(this.h * dpr);
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.cx = this.w / 2; this.cy0 = this.h * 0.47; this.R = Math.min(this.w, this.h) * 0.32;
      this.wake();
    }

    setState(s) { if (!PRESET[s] || s === this.state) return; this.state = s; this.pre = PRESET[s]; this.wake(); if (s !== "offline") { this.burst(s === "error" ? 18 : 8); this.pop = 1; } if (s === "error") this.shake = 1; }
    setLevel(v) { this.level = Math.max(this.level, Math.min(1, v)); }   // volume da sua voz no microfone
    token() { this.level = Math.min(1, this.level + 0.35); this.burst(2); this.pop = Math.min(1, this.pop + 0.35); }
    burst(n = 8) { for (let i = 0; i < n; i++) { this.spawn(1.4 + Math.random()); this.spark(); } this.wake(); }
    flash(name, ms = 900) { this.flashColor = COLORS[name] || null; this.flashUntil = performance.now() + ms; this.burst(14); this.pop = 1; }
    setLive(on) { this.liveOn = on; this.wake(); }   // conversa ao vivo ligada: anel extra que respira com a sua voz
    alert(on) { if (this.alertOn !== on) { this.alertOn = on; this.wake(); } }
    ripple(e) {
      const r = this.cv.getBoundingClientRect();
      this.ripples.push({ x: e.clientX - r.left, y: e.clientY - r.top, t: 0 });
      this.burst(10); this.pop = 1;
    }
    wake() { this.idleSince = performance.now(); this.start(); }

    spawn(speed = 1) {
      if (this.pulses.length >= MAX_PULSES) return;
      const e = (Math.random() * GRAPH.edges.length) | 0;
      this.pulses.push({ e, t: 0, dir: Math.random() < 0.5 ? 1 : -1, sp: (0.55 + Math.random() * 0.9) * speed, big: Math.random() < 0.12 });
    }
    spark() {   // faísca que sai do núcleo e some além da esfera
      if (this.sparks.length >= MAX_SPARKS) return;
      const u = Math.random() * 2 - 1, th = Math.random() * TAU, s = Math.sqrt(1 - u * u);
      this.sparks.push({ d: [Math.cos(th) * s, u, Math.sin(th) * s], r: 0.12, v: 0.8 + Math.random() * 1.1, life: 1, gold: Math.random() < 0.4 });
    }

    start() { if (this.running || document.hidden) return; this.running = true; this.last = performance.now(); requestAnimationFrame(this.frame); }
    stop() { this.running = false; }

    frame(now) {
      if (!this.running) return;
      requestAnimationFrame(this.frame);
      const pre = this.pre;
      const fps = reduced ? Math.min(pre.fps, 15) : pre.fps;
      if (now - this.last < 1000 / fps - 2) return;
      const dt = Math.min((now - this.last) / 1000, 0.12); this.last = now; this.t += dt;
      this.update(dt, now);
      this.draw(now);
    }

    update(dt, now) {
      const pre = this.pre, k = Math.min(1, dt * 4), calm = reduced ? 0.15 : 1;
      let target = this.flashUntil > now && this.flashColor ? this.flashColor : COLORS[this.state], acc = ACCENT[this.state];
      if (this.fixed && !this.light) { target = this.state === "offline" ? COLORS.offline : COLORS.idle; acc = this.state === "offline" ? ACCENT.offline : ACCENT.idle; }   // paleta da referência (azul + dourado) sem trocar por estado
      if (this.light) { target = this.state === "offline" ? [110, 140, 185] : [14, 118, 255]; acc = this.state === "offline" ? [150, 165, 190] : [238, 165, 24]; }   // app novo: azul forte e dourado, a cor não muda por estado
      for (let i = 0; i < 3; i++) { this.color[i] += (target[i] - this.color[i]) * k; this.accent[i] += (acc[i] - this.accent[i]) * k; }
      this.vel *= Math.pow(0.12, dt);
      this.yaw += (calm * pre.spin + this.vel) * dt;
      this.orbitPhase += calm * pre.ring * (1 + this.level * 1.5) * dt;
      this.level = Math.max(0, this.level - dt * 1.6);
      this.pop = Math.max(0, this.pop - dt * 2.4);
      this.shake = Math.max(0, this.shake - dt * 1.8);
      this.spawnAcc += pre.spawn * dt * (1 + this.level);
      while (this.spawnAcc >= 1) { this.spawnAcc -= 1; this.spawn(); }
      for (const p of this.pulses) p.t += p.sp * dt * (0.5 + pre.glow * 0.5);
      this.pulses = this.pulses.filter((p) => p.t < 1);
      for (const s of this.sparks) { s.r += s.v * dt; s.life -= dt * 0.75; }
      this.sparks = this.sparks.filter((s) => s.life > 0);
      if (pre.wave) { this.waveAcc += (pre.wave + this.level * 2) * dt; while (this.waveAcc >= 1) { this.waveAcc -= 1; this.waves.push({ t: 0 }); } }
      for (const w of this.waves) w.t += dt * 0.9;
      this.waves = this.waves.filter((w) => w.t < 1);
      for (const r of this.ripples) r.t += dt * 1.4;
      this.ripples = this.ripples.filter((r) => r.t < 1);
    }

    // ponto 3D (esfera unitária) -> tela [x, y, profundidade 0..1, escala]
    toScreen(x0, y0, z0, out, S) {
      const cy = Math.cos(this.yaw), sy = Math.sin(this.yaw), ct = Math.cos(this.tilt), st = Math.sin(this.tilt), f = this.R * 3.2;
      const x = x0 * cy + z0 * sy, zz = -x0 * sy + z0 * cy, y = y0 * ct - zz * st, z = y0 * st + zz * ct;
      const s = f / (f - z * this.R);
      out[0] = this.cx + x * S * s; out[1] = this.cy + y * S * s; out[2] = Math.max(0, Math.min(1, (z + 1.6) / 3.2)); out[3] = s;
      return out;
    }

    project(S) { GRAPH.nodes.forEach((n, i) => this.toScreen(n[0], n[1], n[2], this.proj[i], S)); }

    draw(now) {
      const g = this.ctx, [r, gC, b] = this.color.map(Math.round), [ar, ag, ab] = this.accent.map(Math.round), pre = this.pre;
      const rgb = (a) => `rgba(${r},${gC},${b},${a})`, gold = (a) => `rgba(${ar},${ag},${ab},${a})`;
      const glow = pre.glow * (0.8 + this.level * 0.5 + this.pop * 0.25);
      const shake = this.shake > 0 ? (Math.random() - 0.5) * this.shake * 5 : 0;
      this.cy = this.cy0 + Math.sin(this.t * 0.9) * this.R * 0.022 + shake;   // a esfera flutua levemente, como um holograma
      const S = this.R * (1 + Math.sin(this.t * 1.3) * 0.012 + this.level * 0.05 + this.pop * 0.035);
      g.clearRect(0, 0, this.w, this.h);
      this.project(S);
      g.globalCompositeOperation = this.light ? "source-over" : "lighter";

      // reflexo no "chão" e halo
      const floor = g.createRadialGradient(this.cx, this.cy + S * 1.62, 0, this.cx, this.cy + S * 1.62, S * 1.1);
      floor.addColorStop(0, rgb(0.16 * glow)); floor.addColorStop(1, rgb(0));
      if (!this.light) { g.save(); g.translate(0, this.cy + S * 1.62); g.scale(1, 0.18); g.translate(0, -(this.cy + S * 1.62)); g.fillStyle = floor;
      g.fillRect(this.cx - S * 1.2, this.cy + S * 1.62 - S * 1.2, S * 2.4, S * 2.4); g.restore(); }
      const halo = g.createRadialGradient(this.cx, this.cy, 0, this.cx, this.cy, S * 1.9);
      halo.addColorStop(0, rgb((this.light ? 0.2 : 0.42) * glow)); halo.addColorStop(0.4, rgb((this.light ? 0.06 : 0.14) * glow)); halo.addColorStop(1, rgb(0));
      g.fillStyle = halo; g.fillRect(0, 0, this.w, this.h);

      this.orbits(g, rgb, gold, S, glow, now);   // metade de trás das órbitas fica atrás da malha
      this.mesh(g, rgb, S, glow, now);
      this.core(g, rgb, S, glow, now);

      // faíscas (saem do núcleo e atravessam a esfera)
      for (const s of this.sparks) {
        const p = this.toScreen(s.d[0] * s.r, s.d[1] * s.r, s.d[2] * s.r, [0, 0, 0, 0], S), q = this.toScreen(s.d[0] * (s.r - 0.1), s.d[1] * (s.r - 0.1), s.d[2] * (s.r - 0.1), [0, 0, 0, 0], S);
        const a = Math.max(0, Math.min(1, s.life)) * 0.9; g.strokeStyle = s.gold ? gold(a) : rgb(a); g.lineWidth = 1.2;
        g.beginPath(); g.moveTo(q[0], q[1]); g.lineTo(p[0], p[1]); g.stroke();
        g.fillStyle = `rgba(${this.W},${a})`; g.beginPath(); g.arc(p[0], p[1], 1.3, 0, TAU); g.fill();
      }
      // ondas que saem do núcleo quando ele fala
      for (const w of this.waves) { g.strokeStyle = rgb(0.5 * (1 - w.t)); g.lineWidth = 1.4; g.beginPath(); g.arc(this.cx, this.cy, S * (0.25 + w.t * 1.35), 0, TAU); g.stroke(); }
      // ondas do toque
      for (const rp of this.ripples) { g.strokeStyle = rgb(0.5 * (1 - rp.t)); g.lineWidth = 1.5; g.beginPath(); g.arc(rp.x, rp.y, 6 + rp.t * S * 0.9, 0, TAU); g.stroke(); }

      this.overlays(g, rgb, S, now);
      g.globalCompositeOperation = "source-over";
    }

    // Malha: fios finos em 3 faixas de profundidade, pontos, estrelas que cintilam, sinais viajando e poeira
    mesh(g, rgb, S, glow, now) {
      const bands = [[], [], []];
      for (const [a, c] of GRAPH.edges) { const d = (this.proj[a][2] + this.proj[c][2]) / 2; bands[d < 0.42 ? 0 : d < 0.62 ? 1 : 2].push([a, c]); }
      const L = this.light, alphas = L ? [0.16, 0.38, 0.85] : [0.1, 0.22, 0.46];   // no fundo claro: mais contraste entre fundo, meio e frente da esfera
      bands.forEach((list, i) => {
        g.beginPath();
        for (const [a, c] of list) { g.moveTo(this.proj[a][0], this.proj[a][1]); g.lineTo(this.proj[c][0], this.proj[c][1]); }
        g.strokeStyle = rgb(Math.min(1, alphas[i] * (0.65 + glow * 0.55))); g.lineWidth = (i === 2 ? 0.9 : 0.7) * (L ? 1.5 : 1); g.stroke();
      });
      // pontos (3 faixas: um desenho por faixa)
      const dots = [[], [], []];
      this.proj.forEach((P, i) => dots[P[2] < 0.42 ? 0 : P[2] < 0.62 ? 1 : 2].push(i));
      dots.forEach((list, k) => {
        g.fillStyle = rgb(L ? [0.3, 0.6, 1][k] : 0.32 + k * 0.28); g.beginPath();
        for (const i of list) { const P = this.proj[i], rad = (i >= SHELL ? 1.15 : 1.35) * (0.6 + k * 0.4) * P[3] * (L ? 1.25 + k * 0.2 : 1); g.moveTo(P[0] + rad, P[1]); g.arc(P[0], P[1], rad, 0, TAU); }
        g.fill();
      });
      // estrelas que cintilam (brilho + cruz), só as da frente
      for (const i of GRAPH.stars) {
        const P = this.proj[i]; if (P[2] < 0.45) continue;
        const tw = 0.5 + 0.5 * Math.sin(this.t * 2.4 + GRAPH.twinkle[i]), rad = (1.6 + tw * 2.2) * P[3];
        g.fillStyle = `rgba(${this.W},${0.35 + tw * 0.5})`; g.beginPath(); g.arc(P[0], P[1], rad * 0.55, 0, TAU); g.fill();
        g.strokeStyle = rgb(0.25 + tw * 0.4); g.lineWidth = 0.7; g.beginPath();
        g.moveTo(P[0] - rad * 2, P[1]); g.lineTo(P[0] + rad * 2, P[1]); g.moveTo(P[0], P[1] - rad * 2); g.lineTo(P[0], P[1] + rad * 2); g.stroke();
      }
      // sinais viajando pelos fios
      for (const p of this.pulses) {
        const [a, c] = GRAPH.edges[p.e], A = this.proj[p.dir > 0 ? a : c], B = this.proj[p.dir > 0 ? c : a];
        const x = A[0] + (B[0] - A[0]) * p.t, y = A[1] + (B[1] - A[1]) * p.t, depth = A[2] + (B[2] - A[2]) * p.t;
        const rad = (p.big ? 6 : 3.4) * (0.6 + depth * 0.7), fade = Math.sin(p.t * Math.PI);
        const gr = g.createRadialGradient(x, y, 0, x, y, rad * 2.4);
        gr.addColorStop(0, `rgba(${this.W},${0.75 * fade})`); gr.addColorStop(0.22, rgb(0.9 * fade)); gr.addColorStop(1, rgb(0));
        g.fillStyle = gr; g.beginPath(); g.arc(x, y, rad * 2.4, 0, TAU); g.fill();
      }
      // poeira flutuando em volta (dourada e azul)
      const tmp = [0, 0, 0, 0], gd = this.accent.map(Math.round);
      for (const gold of [false, true]) {
        g.fillStyle = gold ? `rgba(${gd[0]},${gd[1]},${gd[2]},0.55)` : rgb(0.5); g.beginPath();
        for (const d of GRAPH.dust) {
          if (d.gold !== gold) continue;
          const a = d.sp * this.t, ca = Math.cos(a), sa = Math.sin(a), bob = Math.sin(this.t * 0.8 + d.ph) * 0.03;
          this.toScreen(d.p[0] * ca + d.p[2] * sa, d.p[1] + bob, -d.p[0] * sa + d.p[2] * ca, tmp, S);
          const rad = (0.6 + 0.9 * (0.5 + 0.5 * Math.sin(this.t * 1.7 + d.ph))) * tmp[3];
          g.moveTo(tmp[0] + rad, tmp[1]); g.arc(tmp[0], tmp[1], rad, 0, TAU);
        }
        g.fill();
      }
    }

    // Núcleo: brilho branco-azulado com raios em cruz que cintilam e crescem com a voz
    core(g, rgb, S, glow, now) {
      const flick = 1 + Math.sin(this.t * 7.3) * 0.04 + Math.sin(this.t * 3.1) * 0.03, cr = S * (0.19 + this.level * 0.12 + this.pop * 0.06) * (0.7 + glow * 0.4) * flick;
      const core = g.createRadialGradient(this.cx, this.cy, 0, this.cx, this.cy, cr * 2.4);
      core.addColorStop(0, `rgba(${this.W},0.95)`); core.addColorStop(0.14, rgb(0.95)); core.addColorStop(0.5, rgb(0.24)); core.addColorStop(1, rgb(0));
      g.fillStyle = core; g.beginPath(); g.arc(this.cx, this.cy, cr * 2.4, 0, TAU); g.fill();
      const len = cr * (2.6 + glow * 1.6 + this.level * 2), rot = this.t * 0.15;   // raios (lens flare)
      g.lineCap = "round";
      for (let i = 0; i < 4; i++) {
        const a = rot + (i * Math.PI) / 2 + (i % 2 ? 0 : 0), L = len * (i % 2 ? 0.65 : 1), x = Math.cos(a) * L, y = Math.sin(a) * L;
        const lg = g.createLinearGradient(this.cx - x, this.cy - y, this.cx + x, this.cy + y);
        lg.addColorStop(0, rgb(0)); lg.addColorStop(0.5, `rgba(${this.W},${0.5 + this.pop * 0.3})`); lg.addColorStop(1, rgb(0));
        g.strokeStyle = lg; g.lineWidth = i % 2 ? 0.8 : 1.3; g.beginPath(); g.moveTo(this.cx - x, this.cy - y); g.lineTo(this.cx + x, this.cy + y); g.stroke();
      }
    }

    // Órbitas inclinadas (douradas e azuis) com satélites, ícones e o anel equatorial com um arco de luz
    orbits(g, rgb, gold, S, glow, now) {
      const P = [0, 0, 0, 0], N = 72, drawOrbit = (o, col, width, alphaBack, alphaFront, extra) => {
        const ci = Math.cos(o.incl), si = Math.sin(o.incl), cn = Math.cos(o.node), sn = Math.sin(o.node);
        const u = [cn, 0, -sn], v = [ci * sn, -si, ci * cn], back = [], front = [], pts = [];
        for (let k = 0; k <= N; k++) {
          const th = (k / N) * TAU, c = Math.cos(th) * o.r, s = Math.sin(th) * o.r;
          pts.push(this.toScreen(u[0] * c + v[0] * s, u[1] * c + v[1] * s, u[2] * c + v[2] * s, [0, 0, 0, 0], S));
        }
        for (let k = 0; k < N; k++) (pts[k][2] + pts[k + 1][2] < 1.0 ? back : front).push(k);
        const path = (list) => { g.beginPath(); for (const k of list) { g.moveTo(pts[k][0], pts[k][1]); g.lineTo(pts[k + 1][0], pts[k + 1][1]); } };
        const lw = this.light ? width * 1.5 : width;
        g.lineWidth = lw; g.strokeStyle = col(alphaBack * (this.light ? 0.9 : 1) * (0.6 + glow * 0.6)); path(back); g.stroke();
        if (this.light) { path(front); g.lineWidth = lw + 3; g.strokeStyle = "rgba(255,250,250,0.8)"; g.stroke(); }   // contorno branco: a parte da frente se destaca sobre a malha
        g.lineWidth = lw; g.strokeStyle = col(Math.min(1, alphaFront * (this.light ? 1.25 : 1)) * (0.6 + glow * 0.6)); path(front); g.stroke();
        if (extra) extra(u, v);
      };
      const place = (o, ang, out) => {
        const ci = Math.cos(o.incl), si = Math.sin(o.incl), cn = Math.cos(o.node), sn = Math.sin(o.node), c = Math.cos(ang) * o.r, s = Math.sin(ang) * o.r;
        return this.toScreen(cn * c + ci * sn * s, -si * s, -sn * c + ci * cn * s, out, S);
      };
      const ph = this.orbitPhase;
      ORBITS.forEach((o0, idx) => {
        const o = { ...o0, node: o0.node + ph * 0.12 * Math.sign(o0.sp || 1), incl: o0.incl + Math.sin(this.t * 0.3 + idx) * 0.06 }, col = o0.gold ? gold : rgb;
        drawOrbit(o, col, o0.gold ? 1.25 : 1.1, 0.12, 0.62, () => {
          for (const sat of o0.sats) {
            const ang = sat.a + ph * o0.sp * 2.2;
            for (let j = 5; j >= 1; j--) {   // rastro
              place(o, ang - Math.sign(o0.sp) * j * 0.07, P);
              g.fillStyle = col(0.5 * (1 - j / 6) * (0.4 + P[2] * 0.6)); g.beginPath(); g.arc(P[0], P[1], (1.9 - j * 0.2) * P[3], 0, TAU); g.fill();
            }
            place(o, ang, P);
            const depth = 0.45 + P[2] * 0.75;
            if (sat.glyph < 0) {   // satélite: ponto com halo
              const gr = g.createRadialGradient(P[0], P[1], 0, P[0], P[1], 7 * depth);
              gr.addColorStop(0, `rgba(${this.W},0.95)`); gr.addColorStop(0.3, col(0.9)); gr.addColorStop(1, col(0));
              g.fillStyle = gr; g.beginPath(); g.arc(P[0], P[1], 7 * depth, 0, TAU); g.fill();
            } else this.icon(g, P[0], P[1], 5.2 * depth * P[3], sat.glyph, col, P[2]);
          }
        });
      });
      // anel equatorial (mais grosso, com brilho e arco de luz correndo)
      const ring = { ...RING }, a0 = ph * RING.sp * 2;
      drawOrbit(ring, rgb, 2.2, 0.28, 0.95, () => {
        const steps = 14, span = 0.9 + this.level * 1.2;
        g.lineWidth = 2.6; g.beginPath();
        for (let k = 0; k <= steps; k++) { place(ring, a0 + (k / steps) * span, P); k ? g.lineTo(P[0], P[1]) : g.moveTo(P[0], P[1]); }
        g.strokeStyle = `rgba(${this.W},${0.45 + glow * 0.3})`; g.stroke();
      });
    }

    // ícone em miniatura (quadradinho com um símbolo), como os do holograma
    icon(g, x, y, s, glyph, col, depth) {
      const a = 0.4 + depth * 0.55;
      g.strokeStyle = col(a); g.lineWidth = 0.9; g.fillStyle = col(a * 0.18);
      g.beginPath(); g.roundRect ? g.roundRect(x - s, y - s, s * 2, s * 2, s * 0.3) : g.rect(x - s, y - s, s * 2, s * 2); g.fill(); g.stroke();
      g.beginPath();
      if (glyph === 0) { g.arc(x, y, s * 0.35, 0, TAU); }                                                         // círculo
      else if (glyph === 1) { g.moveTo(x - s * 0.5, y); g.lineTo(x + s * 0.5, y); g.moveTo(x, y - s * 0.5); g.lineTo(x, y + s * 0.5); }   // cruz
      else if (glyph === 2) { g.moveTo(x, y - s * 0.5); g.lineTo(x + s * 0.5, y + s * 0.4); g.lineTo(x - s * 0.5, y + s * 0.4); g.closePath(); }   // triângulo
      else if (glyph === 3) { g.moveTo(x - s * 0.5, y + s * 0.2); g.lineTo(x - s * 0.15, y - s * 0.2); g.lineTo(x + s * 0.15, y + s * 0.2); g.lineTo(x + s * 0.5, y - s * 0.2); }   // pulso
      else { g.rect(x - s * 0.3, y - s * 0.3, s * 0.6, s * 0.6); }                                                // quadrado
      g.stroke();
    }

    // anéis de status: arco de atividade, "ouvindo" e alerta
    overlays(g, rgb, S, now) {
      const a = this.t * this.pre.ring;
      g.lineCap = "round";
      g.beginPath(); g.lineWidth = 2.2; g.strokeStyle = rgb(0.5);
      const sweep = 0.4 + this.level * 1.8 + (this.state === "thinking" ? 1.2 : 0);
      g.arc(this.cx, this.cy, S * 1.62, -a * 1.7, -a * 1.7 + sweep); g.stroke();
      if (this.liveOn) {   // "estou ouvindo": anel fino ao redor, que cresce e brilha com o volume da sua voz
        const k = 0.5 + 0.5 * Math.sin(this.t * 2.2);
        g.beginPath(); g.lineWidth = 1.2 + this.level * 3; g.strokeStyle = rgb(0.25 + 0.2 * k + this.level * 0.5);
        g.setLineDash([3, 7]); g.arc(this.cx, this.cy, S * (1.74 + this.level * 0.05), 0, TAU); g.stroke(); g.setLineDash([]);
      }
      if (this.alertOn) {   // alerta: anel laranja pulsando quando há uma aprovação esperando
        const k = 0.5 + 0.5 * Math.sin(now / 160);
        g.beginPath(); g.lineWidth = 2; g.strokeStyle = `rgba(255,128,40,${0.25 + k * 0.6})`; g.arc(this.cx, this.cy, S * 1.7 + k * 4, 0, TAU); g.stroke();
      }
    }
  }

  return { mount: (canvas, opts) => new Orb(canvas, opts), COLORS };
})();
