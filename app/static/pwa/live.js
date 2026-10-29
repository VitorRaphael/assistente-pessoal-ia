// Conversa ao vivo: o microfone fica aberto, o app detecta quando você começa e termina de falar, manda a frase em WAV 16 kHz sem perdas
// e toca a resposta frase por frase, sem pausa. Se você falar por cima, a voz para na hora (barge-in).
"use strict";
const JarvisLive = (() => {
  const SR = 16000, FRAME_MS = 20;
  const PREROLL = 18;          // 360 ms guardados antes da detecção: a primeira sílaba não é cortada
  const START_FRAMES = 4;      // 80 ms acima do limiar para considerar que começou a fala
  const END_SILENCE = 70;      // 1,4 s de silêncio fecham a frase (600 ms cortava quem pausa para pensar)
  const MIN_VOICED = 12;       // menos de 240 ms de voz = estalo/ruído, descarta
  const MAX_FRAMES = 1500;     // 30 s: fecha à força
  const BARGE_FRAMES = 10;     // por cima da voz do JARVIS exige 200 ms contínuos e volume maior

  const wavOf = (frames) => {
    const n = frames.reduce((a, f) => a + f.length, 0);
    const pcm = new Int16Array(n);
    let o = 0;
    for (const f of frames) { pcm.set(f, o); o += f.length; }
    // voz baixa (microfone distante/celular no bolso) rende muito menos no Whisper: normaliza o pico, com teto de ganho
    let peak = 1;
    for (let i = 0; i < n; i++) { const a = Math.abs(pcm[i]); if (a > peak) peak = a; }
    const gain = Math.min(8, (0.85 * 32767) / peak);
    if (gain > 1.15) for (let i = 0; i < n; i++) pcm[i] = Math.max(-32768, Math.min(32767, pcm[i] * gain));
    const buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
    const w = (off, s) => { for (let i = 0; i < s.length; i++) v.setUint8(off + i, s.charCodeAt(i)); };
    w(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); w(8, "WAVE"); w(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true);
    v.setUint16(22, 1, true); v.setUint32(24, SR, true); v.setUint32(28, SR * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    w(36, "data"); v.setUint32(40, n * 2, true);
    new Int16Array(buf, 44).set(pcm);
    return buf;
  };

  class Live {
    // hooks: onSpeechStart(), onUtterance(wavBuffer), onBarge(), onLevel(0..1), onPlayState(boolean), onError(msg)
    constructor(hooks) {
      this.h = hooks; this.on = false; this.ctx = null; this.stream = null; this.node = null;
      this.floor = 0.01; this.calib = 0; this.speaking = false; this.voiced = 0; this.silent = 0; this.loud = 0;
      this.pre = []; this.cur = []; this.sources = new Set(); this.next = 0; this.playing = false;
    }

    async start() {
      if (this.on) return;
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      this.ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: "interactive" });
      await this.ctx.resume();
      this.wakeOutput();
      await this.ctx.audioWorklet.addModule("/pwa/live-worklet.js?v=1");
      const src = this.ctx.createMediaStreamSource(this.stream);
      this.node = new AudioWorkletNode(this.ctx, "live-capture", { numberOfInputs: 1, numberOfOutputs: 0 });
      this.node.port.onmessage = (e) => this.frame(new Int16Array(e.data.pcm), e.data.rms);
      src.connect(this.node);
      this.on = true; this.calib = 0; this.floor = 0.01; this.reset();
    }

    stop() {
      this.on = false;
      this.stopPlayback();
      try { this.node && this.node.disconnect(); } catch (e) {}
      try { this.stream && this.stream.getTracks().forEach((t) => t.stop()); } catch (e) {}
      try { this.ctx && this.ctx.close(); } catch (e) {}
      this.node = this.stream = this.ctx = null;
      this.reset(); this.h.onLevel(0);
    }

    reset() { this.speaking = false; this.voiced = this.silent = this.loud = 0; this.pre = []; this.cur = []; }

    // Uma detecção simples e robusta: piso de ruído que se adapta devagar + histerese + pré-roll. Sem modelo, sem rede.
    frame(pcm, rms) {
      if (!this.on) return;
      this.h.onLevel(Math.min(1, rms * 9));
      if (this.calib < 25) { this.floor = Math.max(0.004, (this.floor * this.calib + rms) / (this.calib + 1)); this.calib++; return; }   // 0,5 s medindo o ambiente
      const talking = this.playing;   // o JARVIS está falando: o eco residual não pode disparar uma frase
      const on = Math.max(0.02, this.floor * 3.2) * (talking ? 2.4 : 1);
      const off = Math.max(0.012, this.floor * 1.8);
      if (!this.speaking) {
        if (rms < on * 0.5) this.floor = this.floor * 0.97 + rms * 0.03;   // ambiente muda devagar (ventilador, rua)
        this.pre.push(pcm); if (this.pre.length > PREROLL) this.pre.shift();
        this.loud = rms > on ? this.loud + 1 : 0;
        if (this.loud >= (talking ? BARGE_FRAMES : START_FRAMES)) {
          this.speaking = true; this.cur = [...this.pre]; this.pre = []; this.voiced = this.loud; this.silent = 0;
          if (talking) { this.stopPlayback(); this.h.onBarge(); }
          this.h.onSpeechStart();
        }
        return;
      }
      this.cur.push(pcm);
      if (rms > off) { this.voiced++; this.silent = 0; } else this.silent++;
      if (this.silent >= END_SILENCE || this.cur.length >= MAX_FRAMES) {
        const frames = this.cur, voiced = this.voiced;
        this.reset();
        if (voiced >= MIN_VOICED) this.h.onUtterance(wavOf(frames));
        else this.h.onDiscard && this.h.onDiscard();
      }
    }

    wakeOutput() {   // toca 1,5 s de silêncio: acorda a saída de áudio antes da primeira fala
      try { const b = this.ctx.createBuffer(1, this.ctx.sampleRate * 1.5, this.ctx.sampleRate), s = this.ctx.createBufferSource(); s.buffer = b; s.connect(this.ctx.destination); s.start(); } catch (e) {}
    }

    // ---- reprodução: cada frase chega como um WAV; agenda uma atrás da outra no relógio do áudio (sem estalos nem pausas) ----
    async enqueue(buf) {
      if (!this.ctx) return;
      let audio;
      try { audio = await this.ctx.decodeAudioData(buf.slice(0)); } catch (e) { return; }
      const src = this.ctx.createBufferSource();
      src.buffer = audio; src.connect(this.ctx.destination);
      // Saída parada há um tempo (Bluetooth, áudio da rede da Sexta Feira) engole o começo: dá uma folga antes da 1ª frase
      const idle = !this.sources.size && this.ctx.currentTime - (this.lastEnd || 0) > 4;
      const at = Math.max(this.ctx.currentTime + (idle ? 0.45 : 0.03), this.next);
      src.start(at); this.next = at + audio.duration;
      this.sources.add(src);
      if (!this.playing) { this.playing = true; this.h.onPlayState(true); }
      src.onended = () => {
        this.sources.delete(src); this.lastEnd = this.ctx ? this.ctx.currentTime : 0;
        if (!this.sources.size && this.ctx && this.ctx.currentTime >= this.next - 0.05) { this.playing = false; this.h.onPlayState(false); }
      };
    }

    stopPlayback() {
      for (const s of this.sources) { try { s.onended = null; s.stop(); } catch (e) {} }
      this.sources.clear(); this.next = 0;
      if (this.playing) { this.playing = false; this.h.onPlayState(false); }
    }
  }

  return { Live, supported: () => !!(window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.AudioWorklet) };
})();
