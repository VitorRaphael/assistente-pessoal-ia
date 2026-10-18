// Captura do microfone para a conversa ao vivo: roda na thread de áudio (AudioWorklet), reamostra para 16 kHz mono e entrega quadros de 20 ms
// com o volume (RMS) já calculado. Nada de MediaRecorder/Opus: o Whisper recebe PCM sem perdas.
class LiveCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;   // 48000/16000 = 3; 44100/16000 = 2,75 (interpolação linear)
    this.pos = 0;                      // posição fracionária na entrada
    this.prev = 0;
    this.out = new Int16Array(320);    // 20 ms a 16 kHz
    this.n = 0; this.sum = 0;
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      // gera amostras de saída enquanto a posição fracionária cai dentro desta amostra
      while (this.pos < 1) {
        const s = this.prev + (ch[i] - this.prev) * this.pos;
        const v = Math.max(-1, Math.min(1, s));
        this.out[this.n++] = v < 0 ? v * 32768 : v * 32767;
        this.sum += v * v;
        if (this.n === 320) {
          const rms = Math.sqrt(this.sum / 320);
          const buf = this.out.buffer;
          this.port.postMessage({ pcm: buf, rms }, [buf]);
          this.out = new Int16Array(320); this.n = 0; this.sum = 0;
        }
        this.pos += this.ratio;
      }
      this.pos -= 1;
      this.prev = ch[i];
    }
    return true;
  }
}
registerProcessor("live-capture", LiveCapture);
