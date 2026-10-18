// Rede neural do JARVIS: uma esfera de nós e sinais (Canvas 2D, sem dependências) cercada por anéis de HUD.
// Reage ao uso do app: cada estado muda cor, rotação, ritmo dos sinais e brilho; token/burst/flash/alert/ripple vêm do app.
// Custo: ~150 nós e ~200 arestas por quadro; 12 fps offline, 30 em repouso, 60 só quando algo acontece; para com a aba oculta.
"use strict";
const JarvisOrb = (() => {
  const COLORS = {
    offline: [84, 112, 128], idle: [24, 168, 255], listening: [255, 128, 40],
    thinking: [255, 204, 51], speaking: [56, 255, 176], error: [255, 70, 90],
  };
  // spin = rad/s · spawn = sinais/s · glow = brilho do núcleo · fps = taxa de quadros · ring = velocidade dos anéis
  const PRESET = {
    offline: { spin: 0.04, spawn: 0.25, glow: 0.22, fps: 12, ring: 0.03 },
    idle: { spin: 0.13, spawn: 1.4, glow: 0.55, fps: 30, ring: 0.1 },
    listening: { spin: 0.2, spawn: 4, glow: 0.8, fps: 60, ring: 0.45 },
    thinking: { spin: 0.85, spawn: 16, glow: 0.9, fps: 60, ring: 1.2 },
    speaking: { spin: 0.32, spawn: 8, glow: 1, fps: 60, ring: 0.55 },
    error: { spin: 0.08, spawn: 7, glow: 0.95, fps: 60, ring: 0.2 },
  };
  const SHELL = 112, INNER = 38, NEIGHBORS = 3, MAX_PULSES = 70;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Pontos na esfera de Fibonacci (distribuição uniforme) + um núcleo interno irregular (o "cérebro")
  function buildGraph() {
    const nodes = [];
    for (let i = 0; i < SHELL; i++) {
      const y = 1 - (i / (SHELL - 1)) * 2, r = Math.sqrt(1 - y * y), th = i * 2.399963229728653;
      nodes.push([Math.cos(th) * r, y, Math.sin(th) * r]);
    }
    let seed = 7;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    for (let i = 0; i < INNER; i++) {
      const u = rnd() * 2 - 1, th = rnd() * Math.PI * 2, s = Math.sqrt(1 - u * u), rad = 0.25 + rnd() * 0.42;
      nodes.push([Math.cos(th) * s * rad, u * rad, Math.sin(th) * s * rad]);
    }
    const seen = new Set(), edges = [];
    nodes.forEach((p, i) => {
      const near = nodes.map((q, j) => [j, (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2]).filter(([j]) => j !== i)
        .sort((a, b) => a[1] - b[1]).slice(0, NEIGHBORS);
      for (const [j] of near) { const k = i < j ? i + "," + j : j + "," + i; if (!seen.has(k)) { seen.add(k); edges.push([i, j]); } }
    });
    return { nodes, edges };
  }
  const GRAPH = buildGraph();

  class Orb {
    constructor(canvas, opts = {}) {
      this.cv = canvas; this.ctx = canvas.getContext("2d"); this.onTap = opts.onTap || null; this.liveOn = false;
      this.state = "offline"; this.color = [...COLORS.offline]; this.pre = PRESET.offline;
      this.yaw = 0; this.tilt = 0.38; this.vel = 0; this.level = 0; this.pulses = []; this.spawnAcc = 0;
      this.ripples = []; this.alertOn = false; this.flashUntil = 0; this.flashColor = null;
      this.last = 0; this.running = false; this.t = 0;
      this.proj = GRAPH.nodes.map(() => [0, 0, 0, 0]);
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
      this.cx = this.w / 2; this.cy = this.h * 0.47; this.R = Math.min(this.w, this.h) * 0.315;
      this.wake();
    }

    setState(s) { if (!PRESET[s] || s === this.state) return; this.state = s; this.pre = PRESET[s]; this.wake(); if (s !== "offline") this.burst(s === "error" ? 18 : 8); }
    setLevel(v) { this.level = Math.max(this.level, Math.min(1, v)); }   // volume da sua voz no microfone
    token() { this.level = Math.min(1, this.level + 0.35); this.burst(2); }
    burst(n = 8) { for (let i = 0; i < n; i++) this.spawn(1.4 + Math.random()); this.wake(); }
    flash(name, ms = 900) { this.flashColor = COLORS[name] || null; this.flashUntil = performance.now() + ms; this.burst(14); }
    setLive(on) { this.liveOn = on; this.wake(); }   // conversa ao vivo ligada: anel extra que respira com a sua voz
    alert(on) { if (this.alertOn !== on) { this.alertOn = on; this.wake(); } }
    ripple(e) {
      const r = this.cv.getBoundingClientRect();
      this.ripples.push({ x: e.clientX - r.left, y: e.clientY - r.top, t: 0 });
      this.burst(10);
    }
    wake() { this.idleSince = performance.now(); this.start(); }

    spawn(speed = 1) {
      if (this.pulses.length >= MAX_PULSES) return;
      const e = (Math.random() * GRAPH.edges.length) | 0;
      this.pulses.push({ e, t: 0, dir: Math.random() < 0.5 ? 1 : -1, sp: (0.55 + Math.random() * 0.9) * speed, big: Math.random() < 0.12 });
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
      const pre = this.pre, k = Math.min(1, dt * 4);
      const target = this.flashUntil > now && this.flashColor ? this.flashColor : COLORS[this.state];
      for (let i = 0; i < 3; i++) this.color[i] += (target[i] - this.color[i]) * k;
      this.vel *= Math.pow(0.12, dt);
      this.yaw += ((reduced ? 0.15 : 1) * pre.spin + this.vel) * dt;
      this.level = Math.max(0, this.level - dt * 1.6);
      this.spawnAcc += pre.spawn * dt * (1 + this.level);
      while (this.spawnAcc >= 1) { this.spawnAcc -= 1; this.spawn(); }
      for (const p of this.pulses) p.t += p.sp * dt * (0.5 + pre.glow * 0.5);
      this.pulses = this.pulses.filter((p) => p.t < 1);
      for (const r of this.ripples) r.t += dt * 1.4;
      this.ripples = this.ripples.filter((r) => r.t < 1);
    }

    project() {
      const R = this.R, f = R * 3.2, cy = Math.cos(this.yaw), sy = Math.sin(this.yaw), ct = Math.cos(this.tilt), st = Math.sin(this.tilt);
      const breathe = 1 + Math.sin(this.t * 1.3) * 0.012 + this.level * 0.05;
      GRAPH.nodes.forEach((n, i) => {
        const x = n[0] * cy + n[2] * sy, z0 = -n[0] * sy + n[2] * cy, y = n[1] * ct - z0 * st, z = n[1] * st + z0 * ct;
        const s = f / (f - z * R), P = this.proj[i];
        P[0] = this.cx + x * R * s * breathe; P[1] = this.cy + y * R * s * breathe; P[2] = (z + 1) / 2; P[3] = s;
      });
    }

    draw(now) {
      const g = this.ctx, [r, gC, b] = this.color.map(Math.round), pre = this.pre;
      const rgb = (a) => `rgba(${r},${gC},${b},${a})`;
      g.clearRect(0, 0, this.w, this.h);
      this.project();
      g.globalCompositeOperation = "lighter";

      // halo e núcleo
      const glow = pre.glow * (0.8 + this.level * 0.5);
      const halo = g.createRadialGradient(this.cx, this.cy, 0, this.cx, this.cy, this.R * 1.9);
      halo.addColorStop(0, rgb(0.45 * glow)); halo.addColorStop(0.4, rgb(0.15 * glow)); halo.addColorStop(1, rgb(0));
      g.fillStyle = halo; g.fillRect(0, 0, this.w, this.h);

      this.rings(g, rgb, now);

      // arestas em 3 faixas de profundidade (poucos traços de desenho)
      const bands = [[], [], []];
      for (const [a, c] of GRAPH.edges) { const d = (this.proj[a][2] + this.proj[c][2]) / 2; bands[d < 0.4 ? 0 : d < 0.7 ? 1 : 2].push([a, c]); }
      const alphas = [0.16, 0.34, 0.62];
      bands.forEach((list, i) => {
        g.beginPath();
        for (const [a, c] of list) { g.moveTo(this.proj[a][0], this.proj[a][1]); g.lineTo(this.proj[c][0], this.proj[c][1]); }
        g.strokeStyle = rgb(alphas[i] * (0.65 + glow * 0.55)); g.lineWidth = i === 2 ? 1.25 : 0.9; g.stroke();
      });

      // sinais viajando pelas arestas
      for (const p of this.pulses) {
        const [a, c] = GRAPH.edges[p.e], A = this.proj[p.dir > 0 ? a : c], B = this.proj[p.dir > 0 ? c : a];
        const x = A[0] + (B[0] - A[0]) * p.t, y = A[1] + (B[1] - A[1]) * p.t, depth = A[2] + (B[2] - A[2]) * p.t;
        const rad = (p.big ? 6.5 : 3.6) * (0.6 + depth * 0.7), fade = Math.sin(p.t * Math.PI);
        const gr = g.createRadialGradient(x, y, 0, x, y, rad * 2.4);
        gr.addColorStop(0, `rgba(255,255,255,${0.75 * fade})`); gr.addColorStop(0.22, rgb(0.9 * fade)); gr.addColorStop(1, rgb(0));
        g.fillStyle = gr; g.beginPath(); g.arc(x, y, rad * 2.4, 0, 6.2832); g.fill();
      }

      // nós
      for (let i = 0; i < this.proj.length; i++) {
        const P = this.proj[i], inner = i >= SHELL, rad = (inner ? 1.6 : 1.9) * (0.5 + P[2] * 1.1) * P[3];
        g.fillStyle = rgb((inner ? 0.55 : 0.4) + P[2] * 0.55);
        g.beginPath(); g.arc(P[0], P[1], rad, 0, 6.2832); g.fill();
      }

      // núcleo (o "reator")
      const cr = this.R * (0.2 + this.level * 0.12 + Math.sin(this.t * 2.1) * 0.012) * (0.7 + glow * 0.4);
      const core = g.createRadialGradient(this.cx, this.cy, 0, this.cx, this.cy, cr * 2.2);
      core.addColorStop(0, "rgba(255,255,255,0.85)"); core.addColorStop(0.16, rgb(0.95)); core.addColorStop(0.5, rgb(0.25)); core.addColorStop(1, rgb(0));
      g.fillStyle = core; g.beginPath(); g.arc(this.cx, this.cy, cr * 2.2, 0, 6.2832); g.fill();

      // ondas do toque
      for (const rp of this.ripples) {
        g.strokeStyle = rgb(0.5 * (1 - rp.t)); g.lineWidth = 1.5; g.beginPath(); g.arc(rp.x, rp.y, 6 + rp.t * this.R * 0.9, 0, 6.2832); g.stroke();
      }
      g.globalCompositeOperation = "source-over";
    }

    // Anéis de HUD: segmentados, com marcas e arcos que giram em velocidades e sentidos diferentes
    rings(g, rgb, now) {
      const pre = this.pre, a = this.t * pre.ring, R = this.R;
      g.lineCap = "round";
      const dash = (rad, width, alpha, segs, gap, rot) => {
        g.beginPath(); g.lineWidth = width; g.strokeStyle = rgb(alpha);
        const step = (Math.PI * 2) / segs;
        for (let i = 0; i < segs; i++) { const s = rot + i * step; g.moveTo(this.cx + Math.cos(s) * rad, this.cy + Math.sin(s) * rad); g.arc(this.cx, this.cy, rad, s, s + step * (1 - gap)); }
        g.stroke();
      };
      dash(R * 1.28, 1.4, 0.34, 4, 0.55, a * 0.9);
      dash(R * 1.42, 0.8, 0.2, 36, 0.6, -a * 0.4);
      dash(R * 1.16, 0.7, 0.16, 90, 0.5, a * 0.15);
      // arco "de carga" que acompanha o nível de atividade
      g.beginPath(); g.lineWidth = 2.4; g.strokeStyle = rgb(0.55);
      const sweep = 0.5 + this.level * 1.8 + (this.state === "thinking" ? 1.2 : 0);
      g.arc(this.cx, this.cy, R * 1.35, -a * 1.7, -a * 1.7 + sweep); g.stroke();
      if (this.liveOn) {   // "estou ouvindo": anel fino ao redor, que cresce e brilha com o volume da sua voz
        const k = 0.5 + 0.5 * Math.sin(this.t * 2.2);
        g.beginPath(); g.lineWidth = 1.2 + this.level * 3; g.strokeStyle = rgb(0.25 + 0.2 * k + this.level * 0.5);
        g.setLineDash([3, 7]); g.arc(this.cx, this.cy, R * (1.66 + this.level * 0.05), 0, 6.2832); g.stroke(); g.setLineDash([]);
      }
      // alerta: anel dourado pulsando quando há uma aprovação esperando
      if (this.alertOn) {
        const k = 0.5 + 0.5 * Math.sin(now / 160);
        g.beginPath(); g.lineWidth = 2; g.strokeStyle = `rgba(255,128,40,${0.25 + k * 0.6})`; g.arc(this.cx, this.cy, R * 1.55 + k * 4, 0, 6.2832); g.stroke();
      }
    }
  }

  return { mount: (canvas, opts) => new Orb(canvas, opts), COLORS };
})();
