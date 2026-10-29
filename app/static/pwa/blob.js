// Ícone vivo do JARVIS (app novo): uma REDE NEURAL 3D. Nós (esferinhas) em volume, "meio redondo" e irregular, ligados em 3D,
// girando com perspectiva de verdade (perto = maior e escuro, longe = menor e claro), órbitas ao redor com satélites e pulsos de luz
// que correm pelas conexões. Só dois tons de azul (escuro e claro); a cor NUNCA muda. O ponteiro/dedo inclina a rede (paralaxe).
// Modo "claude": os mesmos nós se reorganizam, de frente, na forma do mascote (cabeça e tentáculos), que pisca e olha para o toque.
// Canvas 2D, sem dependências. 30 fps em repouso, 60 quando algo acontece; para com a aba oculta.
"use strict";
const JarvisBlob = (() => {
  const N = 96, TAU = Math.PI * 2, DARK = "#3b8cff", LIGHT = "#a8dcff", F = 6;   // F = distância da câmera (perspectiva suave)
  // wob = deformação · spd = velocidade (giro) · rate = pulsos de luz por segundo · fps = quadros/s
  const PRESET = {
    offline: { wob: 0.02, spd: 0.2, rate: 0.3, fps: 15, alpha: 0.5 },
    idle: { wob: 0.05, spd: 0.55, rate: 1.8, fps: 30, alpha: 1 },
    listening: { wob: 0.07, spd: 1.0, rate: 4, fps: 60, alpha: 1 },
    thinking: { wob: 0.1, spd: 2.4, rate: 11, fps: 60, alpha: 1 },
    speaking: { wob: 0.09, spd: 1.3, rate: 6, fps: 60, alpha: 1 },
    error: { wob: 0.14, spd: 3, rate: 7, fps: 60, alpha: 1 },
  };
  const RINGS = [{ r: 1.3, tilt: 1.1, w: 0.5, ph: 0 }, { r: 1.42, tilt: 0.35, w: -0.38, ph: 2.1 }, { r: 1.22, tilt: 1.85, w: 0.3, ph: 4.2 }];
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const smooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  const hash = (i) => { const s = Math.sin(i * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };

  // Mascote: domo em cima, 5 tentáculos balançando embaixo. Raio normalizado ~1 (y para baixo).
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
      this.nodes = Array.from({ length: N }, (_, i) => {
        const y = 1 - (2 * (i + 0.5)) / N, rr = Math.sqrt(1 - y * y), ph = i * 2.399963, d = [Math.cos(ph) * rr, y, Math.sin(ph) * rr];
        const rho = 0.34 + 0.66 * Math.pow(hash(i), 0.55);                       // alguns nós no centro, a maioria perto da casca
        const thm = i * 2.399963, rhm = Math.sqrt((i + 0.5) / N) * 0.93;          // posição no disco do mascote
        return { d, rho, ph: hash(i + 9) * TAU, thm, rhm, zm: (hash(i + 31) - 0.5) * 0.7 * Math.sqrt(Math.max(0, 1 - rhm * rhm)), flash: 0, big: i % 5 === 0 };
      });
      this.beams = []; this.edges = []; this.spawnIn = 0; this.P = [];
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
    burst() { this.pulse = 1; this.fire(10); this.wake(); }
    greet() { this.wave = 1; this.fire(8); this.wake(); }
    glitch() {}   // (efeito de uma versão anterior; mantido para não quebrar chamadas)
    snap(t = 1.3) {   // desenha já no estado final (capturas de tela e prévias sem animação)
      Object.assign(this.k, PRESET[this.state]); this.morph = this.mode === "claude" ? 1 : 0; this.t = t; this.level = 0; this.pulse = 0; this.blink = 0;
      this.draw(); this.fire(8); for (const b of this.beams) b.u = 0.15 + Math.random() * 0.7; this.draw();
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
      for (const n of this.nodes) n.flash = Math.max(0, n.flash - dt * 2.2);
      for (const b of this.beams) { b.u += dt * b.v; if (b.u >= 1) { this.nodes[b.b].flash = 1; b.dead = true; } }
      if (this.beams.some((b) => b.dead)) this.beams = this.beams.filter((b) => !b.dead);
    }
    fire(n) {   // dispara pulsos de luz por conexões existentes
      for (let i = 0; i < n && this.beams.length < 48 && this.edges.length; i++) {
        const [a, b] = this.edges[(Math.random() * this.edges.length) | 0];
        this.nodes[a].flash = 1; this.beams.push(Math.random() < 0.5 ? { a, b, u: 0, v: 1.0 + Math.random() } : { a: b, b: a, u: 0, v: 1.0 + Math.random() });
      }
    }

    // posição 3D (unidades: raio da rede = 1) de um nó, já com a forma irregular, a respiração e a transformação em mascote
    place(n) {
      const k = this.k, t = this.t, m = this.morph, amp = k.wob + this.level * 0.1 + this.pulse * 0.06, [dx, dy, dz] = n.d;
      const shape = 1 + 0.17 * Math.sin(2.3 * dx + 1.3) + 0.13 * Math.sin(2.9 * dy + 0.4 * dz + 0.5) + 0.1 * Math.cos(2.1 * dz - 1.1)
        + amp * (Math.sin(3 * dx + t * 1.3 + n.ph) * 0.6 + Math.sin(3.4 * dy - t * 1.7) * 0.45 + Math.sin(2.7 * dz + t * 0.9) * 0.4);
      const breathe = 1 + 0.025 * Math.sin(t * 0.9) + this.pulse * 0.04, s = n.rho * shape * breathe * (1 + 0.04 * Math.sin(t * 0.8 + n.ph));
      let x = dx * s, y = dy * s, z = dz * s;
      if (m > 0.001) {   // mascote de frente: mesmo nó, posição no disco com a silhueta do mascote
        const r = mascot(n.thm, t) * n.rhm * 1.2 * (1 + amp * 0.5 * Math.sin(t * 1.3 + n.ph));
        x += (Math.cos(n.thm) * r - x) * m; y += (Math.sin(n.thm) * r - y) * m; z += (n.zm - z) * m;
      }
      return [x, y, z];
    }

    draw() {
      const g = this.g, w = this.w, h = this.h, R = Math.min(w, h) / 2, cx = w / 2, cy = h / 2, k = this.k, t = this.t, m = this.morph, U = R * 0.56;
      g.clearRect(0, 0, w, h);
      g.globalAlpha = k.alpha; g.lineJoin = "round"; g.lineCap = "round";
      // câmera: giro lento + inclinação pelo toque; no mascote, quase de frente
      const yaw = (t * 0.32 + this.look[0] * 0.5) * (1 - m) + this.look[0] * 0.28 * m, pit = (0.34 * Math.sin(t * 0.21) + this.look[1] * 0.38) * (1 - m) + this.look[1] * 0.16 * m;
      const cY = Math.cos(yaw), sY = Math.sin(yaw), cP = Math.cos(pit), sP = Math.sin(pit);
      const cam = (x, y, z) => { const x1 = x * cY + z * sY, z1 = -x * sY + z * cY; return [x1, y * cP - z1 * sP, y * sP + z1 * cP]; };
      const proj = (x, y, z) => { const s = F / (F - z); return { x: cx + x * s * U, y: cy + y * s * U, z, s }; };
      const depth = (z) => Math.max(0.12, Math.min(1, 0.55 + z * 0.45));   // 0 = longe, 1 = perto

      // halo de luz atrás (a única "sombra": só azul claro bem suave)
      const hg = g.createRadialGradient(cx, cy, 0, cx, cy, R * 0.95);
      hg.addColorStop(0, "rgba(98,180,255,0.20)"); hg.addColorStop(0.55, "rgba(98,180,255,0.08)"); hg.addColorStop(1, "rgba(98,180,255,0)");
      g.fillStyle = hg; g.fillRect(0, 0, w, h);

      // órbitas ao redor (contornos) e seus satélites; metade de trás desenhada antes, a da frente depois
      const ringPts = RINGS.map((rg, ri) => {
        const a1 = rg.tilt + Math.sin(t * 0.4 + rg.ph) * 0.25, a2 = t * rg.w + rg.ph, c1 = Math.cos(a1), s1 = Math.sin(a1), c2 = Math.cos(a2), s2 = Math.sin(a2), r = rg.r * (1 + 0.02 * Math.sin(t + ri));
        const at = (a) => { let x = Math.cos(a) * r, y = Math.sin(a) * r, z = 0; const y1 = y * c1 - z * s1, z1 = y * s1 + z * c1; const x2 = x * c2 + z1 * s2, z2 = -x * s2 + z1 * c2; const q = cam(x2, y1, z2); return proj(q[0], q[1], q[2]); };
        const pts = []; for (let i = 0; i <= 72; i++) pts.push(at((i / 72) * TAU));
        return { pts, sat: at(t * (1.1 + ri * 0.35) + ri * 2) };
      });
      const ringAlpha = k.alpha * (1 - 0.55 * m);
      const strokeRings = (front) => {
        g.strokeStyle = LIGHT;
        for (const rp of ringPts) for (let i = 0; i < 72; i++) {
          const a = rp.pts[i], b = rp.pts[i + 1], z = (a.z + b.z) / 2;
          if ((z >= 0) !== front) continue;
          g.globalAlpha = ringAlpha * (0.18 + 0.5 * depth(z)); g.lineWidth = Math.max(0.8, R * 0.0065 * a.s);
          g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke();
        }
      };
      strokeRings(false);
      for (const rp of ringPts) if (rp.sat.z < 0) this.satellite(g, rp.sat, R, ringAlpha);

      if (m > 0.02) {   // silhueta do mascote (corpo e contorno), atrás da rede
        g.beginPath();
        for (let i = 0; i <= 180; i++) { const th = (i / 180) * TAU, r = mascot(th, t) * 1.2 * 1.02, c = cam(Math.cos(th) * r, Math.sin(th) * r, 0), q = proj(c[0], c[1], c[2]); i ? g.lineTo(q.x, q.y) : g.moveTo(q.x, q.y); }
        g.closePath(); g.fillStyle = LIGHT; g.globalAlpha = k.alpha * 0.16 * m; g.fill();
        g.strokeStyle = DARK; g.lineWidth = Math.max(1.6, R * 0.02); g.globalAlpha = k.alpha * 0.9 * m; g.stroke();
      }
      // nós e ligações, em 3D, do fundo para a frente
      const raw = this.nodes.map((n) => this.place(n));
      const P = raw.map((q) => { const c = cam(q[0], q[1], q[2]); return proj(c[0], c[1], c[2]); });
      this.P = P;
      const thr = 0.66 * (1 - m) + 0.4 * m, thr2 = thr * thr, items = [], edges = [];
      for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) {
        const dx = raw[i][0] - raw[j][0], dy = raw[i][1] - raw[j][1], dz = raw[i][2] - raw[j][2], d2 = dx * dx + dy * dy + dz * dz;
        if (d2 > thr2) continue;
        edges.push([i, j]); items.push({ z: (P[i].z + P[j].z) / 2 - 0.001, e: [i, j], f: 1 - d2 / thr2 });
      }
      this.edges = edges;
      for (let i = 0; i < N; i++) items.push({ z: P[i].z, n: i });
      items.sort((a, b) => a.z - b.z);
      for (const it of items) {
        if (it.e) {
          const a = P[it.e[0]], b = P[it.e[1]], d = depth(it.z), near = it.z > -0.1;
          g.globalAlpha = k.alpha * it.f * (0.15 + 0.7 * d); g.strokeStyle = near ? DARK : LIGHT; g.lineWidth = Math.max(0.8, R * 0.0075 * (a.s + b.s) / 2);
          g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke();
        } else this.drawNode(g, it.n, P[it.n], R, depth(it.z), k.alpha);
      }
      // pulsos de luz viajando pelas conexões (com brilho)
      for (const b of this.beams) {
        const a = P[b.a], c = P[b.b], x = a.x + (c.x - a.x) * b.u, y = a.y + (c.y - a.y) * b.u, s = a.s + (c.s - a.s) * b.u, r = R * 0.03 * s;
        const gr = g.createRadialGradient(x, y, 0, x, y, r * 3.2);
        gr.addColorStop(0, "rgba(98,180,255,0.9)"); gr.addColorStop(0.35, "rgba(98,180,255,0.35)"); gr.addColorStop(1, "rgba(98,180,255,0)");
        g.globalAlpha = k.alpha; g.fillStyle = gr; g.beginPath(); g.arc(x, y, r * 3.2, 0, TAU); g.fill();
        g.fillStyle = "#fffafa"; g.beginPath(); g.arc(x, y, r * 0.55, 0, TAU); g.fill();
      }
      strokeRings(true);
      for (const rp of ringPts) if (rp.sat.z >= 0) this.satellite(g, rp.sat, R, ringAlpha);
      if (this.morph > 0.55) this.eyes(g, cx, cy, R, (this.morph - 0.55) / 0.45);
      g.globalAlpha = 1;
    }
    satellite(g, p, R, a) {
      const r = R * 0.02 * p.s;
      g.globalAlpha = a; g.fillStyle = DARK; g.strokeStyle = LIGHT; g.lineWidth = Math.max(1, R * 0.007);
      g.beginPath(); g.arc(p.x, p.y, r, 0, TAU); g.fill(); g.stroke();
    }
    drawNode(g, i, p, R, d, alpha) {   // esferinha: corpo escuro com brilho claro (perto = grande e nítida; longe = pequena e clara)
      const n = this.nodes[i], f = n.flash, r = R * (n.big ? 0.026 : 0.017) * p.s * (1 + 0.9 * f);
      g.globalAlpha = alpha * (0.35 + 0.65 * d);
      if (f > 0.05) {   // clarão ao receber o pulso
        const hg = g.createRadialGradient(p.x, p.y, 0, p.x, p.y, r * 3.4);
        hg.addColorStop(0, `rgba(98,180,255,${0.55 * f})`); hg.addColorStop(1, "rgba(98,180,255,0)");
        g.fillStyle = hg; g.beginPath(); g.arc(p.x, p.y, r * 3.4, 0, TAU); g.fill();
      }
      const gr = g.createRadialGradient(p.x - r * 0.35, p.y - r * 0.4, r * 0.05, p.x, p.y, r);
      gr.addColorStop(0, d > 0.45 || f > 0.2 ? "#bfe3ff" : LIGHT); gr.addColorStop(0.45, f > 0.2 ? LIGHT : (d > 0.45 ? "#2c7bf0" : LIGHT)); gr.addColorStop(1, f > 0.2 ? "#2c7bf0" : (d > 0.45 ? DARK : "#4a9bf0"));
      g.fillStyle = gr; g.beginPath(); g.arc(p.x, p.y, r, 0, TAU); g.fill();
    }
    eyes(g, cx, cy, R, a) {   // olhos do mascote: seguem o toque, piscam; no cumprimento o olho esquerdo pisca duas vezes
      const ex = R * 0.26, ey = cy - R * 0.1, lx = this.look[0] * R * 0.05, ly = this.look[1] * R * 0.04, open = 1 - this.blink;
      for (const s of [-1, 1]) {
        const wink = s === -1 && this.wave > 0.1 ? Math.abs(Math.sin(this.wave * 9)) : 1;
        g.save(); g.globalAlpha = a * this.k.alpha; g.fillStyle = "#fffafa"; g.strokeStyle = DARK; g.lineWidth = Math.max(1.5, R * 0.02);
        g.beginPath(); g.ellipse(cx + s * ex, ey, R * 0.095, Math.max(R * 0.014, R * 0.12 * open * wink), 0, 0, TAU); g.fill(); g.stroke();
        g.fillStyle = "#06143a"; g.beginPath(); g.ellipse(cx + s * ex + lx, ey + ly, R * 0.05, Math.max(R * 0.01, R * 0.07 * open * wink), 0, 0, TAU); g.fill();
        g.restore();
      }
    }
  }
  return { mount: (canvas) => new Blob(canvas) };
})();
