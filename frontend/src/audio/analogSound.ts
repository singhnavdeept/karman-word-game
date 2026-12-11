// Procedural Web Audio + Web Vibration synthesizer modeled after a mechanical watch crown
// plus atmospheric wind pressure that fades to vacuum silence at 100 km (Kármán line).

class AnalogSoundEngine {
  private ctx: AudioContext | null = null;
  private noiseBuffer: AudioBuffer | null = null;
  private windNode: AudioBufferSourceNode | null = null;
  private windFilter: BiquadFilterNode | null = null;
  private windGain: GainNode | null = null;
  private enabled = true;
  private toothParity = 0;
  private lastTickPerfMs = 0;

  isEnabled(): boolean {
    return this.enabled;
  }

  setEnabled(value: boolean): void {
    this.enabled = value;
    if (!value && this.windGain && this.ctx) {
      this.windGain.gain.setTargetAtTime(0, this.ctx.currentTime, 0.08);
    }
  }

  private vibrate(pattern: number | number[]): void {
    if (!this.enabled || typeof navigator === "undefined" || typeof navigator.vibrate !== "function") {
      return;
    }
    try {
      navigator.vibrate(pattern);
    } catch {
      // Ignore environments blocking vibration
    }
  }

  private ensureNoiseBuffer(ctx: AudioContext): AudioBuffer {
    if (this.noiseBuffer && this.noiseBuffer.sampleRate === ctx.sampleRate) {
      return this.noiseBuffer;
    }
    const len = Math.floor(ctx.sampleRate * 0.03);
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < len; i++) {
      data[i] = (Math.random() * 2 - 1) * Math.exp(-i / (len * 0.25));
    }
    this.noiseBuffer = buf;
    return buf;
  }

  private startWindBed(ctx: AudioContext): void {
    if (this.windNode) return;
    const dur = 2.0;
    const len = Math.floor(ctx.sampleRate * dur);
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const data = buf.getChannelData(0);
    let b0 = 0;
    let b1 = 0;
    let b2 = 0;
    for (let i = 0; i < len; i++) {
      const white = Math.random() * 2 - 1;
      b0 = 0.99765 * b0 + white * 0.099046;
      b1 = 0.963 * b1 + white * 0.2965164;
      b2 = 0.57 * b2 + white * 1.0526913;
      data[i] = (b0 + b1 + b2 + white * 0.1848) * 0.04;
    }

    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.loop = true;

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.value = 340;

    const gain = ctx.createGain();
    gain.gain.value = 0.0;

    src.connect(filter);
    filter.connect(gain);
    gain.connect(ctx.destination);
    src.start();

    this.windNode = src;
    this.windFilter = filter;
    this.windGain = gain;
  }

  unlock(): void {
    if (!this.enabled || typeof window === "undefined") return;
    if (!this.ctx) {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        this.ctx = new AudioCtx();
      }
    }
    if (this.ctx && this.ctx.state === "suspended") {
      void this.ctx.resume().catch(() => {});
    }
    if (this.ctx && this.ctx.state === "running") {
      this.startWindBed(this.ctx);
    }
  }

  /** Thin out ambient air rush as altitude rises toward 100 km vacuum silence. */
  updateAltitudeAtmosphere(altitudeKm: number): void {
    if (!this.ctx || this.ctx.state !== "running" || !this.windGain || !this.windFilter) return;
    if (!this.enabled) {
      this.windGain.gain.setTargetAtTime(0, this.ctx.currentTime, 0.08);
      return;
    }
    const density = Math.max(0, 1 - altitudeKm / 100);
    const targetGain = 0.055 * density * density;
    const targetCutoff = 120 + 360 * density;
    this.windGain.gain.setTargetAtTime(targetGain, this.ctx.currentTime, 0.18);
    this.windFilter.frequency.setTargetAtTime(targetCutoff, this.ctx.currentTime, 0.18);
  }

  /** Crisp mechanical watch-bezel / crown detent click scaled by height gain intensity [0.25..1.0]. */
  playDialTick(progressRatio = 0.5, intensity = 0.65): void {
    if (!this.enabled) return;
    const perfNow = performance.now();
    if (perfNow - this.lastTickPerfMs < 38) return;
    this.lastTickPerfMs = perfNow;
    this.unlock();

    const lvl = Math.min(1, Math.max(0.2, intensity));
    this.vibrate(Math.max(3, Math.round(3 + lvl * 9)));
    if (!this.ctx || this.ctx.state !== "running") return;

    const now = this.ctx.currentTime;
    this.toothParity = 1 - this.toothParity;
    const pitchJitter = this.toothParity === 0 ? 0.96 : 1.05;
    const ratio = Math.min(1, Math.max(0, progressRatio));

    const noise = this.ctx.createBufferSource();
    noise.buffer = this.ensureNoiseBuffer(this.ctx);
    const nFilter = this.ctx.createBiquadFilter();
    nFilter.type = "bandpass";
    nFilter.frequency.setValueAtTime((3200 + ratio * 1500 + lvl * 500) * pitchJitter, now);
    nFilter.Q.setValueAtTime(2.6, now);

    const nGain = this.ctx.createGain();
    nGain.gain.setValueAtTime(0.09 + lvl * 0.28, now);
    nGain.gain.exponentialRampToValueAtTime(0.001, now + 0.008 + lvl * 0.004);

    noise.connect(nFilter);
    nFilter.connect(nGain);
    nGain.connect(this.ctx.destination);
    noise.start(now);
    noise.stop(now + 0.014);

    const ringOsc = this.ctx.createOscillator();
    const ringGain = this.ctx.createGain();
    ringOsc.type = "triangle";
    ringOsc.frequency.setValueAtTime((1750 + ratio * 650 + lvl * 350) * pitchJitter, now);
    ringOsc.frequency.exponentialRampToValueAtTime(880, now + 0.012);

    ringGain.gain.setValueAtTime(0.025 + lvl * 0.1, now);
    ringGain.gain.exponentialRampToValueAtTime(0.0008, now + 0.014);

    ringOsc.connect(ringGain);
    ringGain.connect(this.ctx.destination);
    ringOsc.start(now);
    ringOsc.stop(now + 0.016);

    const bodyOsc = this.ctx.createOscillator();
    const bodyGain = this.ctx.createGain();
    bodyOsc.type = "sine";
    bodyOsc.frequency.setValueAtTime((220 + lvl * 70) * pitchJitter, now);
    bodyOsc.frequency.exponentialRampToValueAtTime(80, now + 0.014);

    bodyGain.gain.setValueAtTime(0.03 + lvl * 0.12, now);
    bodyGain.gain.exponentialRampToValueAtTime(0.001, now + 0.015);

    bodyOsc.connect(bodyGain);
    bodyGain.connect(this.ctx.destination);
    bodyOsc.start(now);
    bodyOsc.stop(now + 0.017);
  }

  /** Subtle mechanical escapement micro-notch on keystroke. */
  playCrownNotch(): void {
    if (!this.enabled) return;
    this.unlock();
    this.vibrate(3);
    if (!this.ctx || this.ctx.state !== "running") return;

    const now = this.ctx.currentTime;
    const noise = this.ctx.createBufferSource();
    noise.buffer = this.ensureNoiseBuffer(this.ctx);
    const filter = this.ctx.createBiquadFilter();
    filter.type = "bandpass";
    filter.frequency.setValueAtTime(2900, now);
    filter.Q.setValueAtTime(3.0, now);

    const gain = this.ctx.createGain();
    gain.gain.setValueAtTime(0.075, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.006);

    noise.connect(filter);
    filter.connect(gain);
    gain.connect(this.ctx.destination);
    noise.start(now);
    noise.stop(now + 0.008);
  }

  /** Firm two-part tactile crown/switch click on submit or toggle. */
  playSwitchClack(): void {
    if (!this.enabled) return;
    this.unlock();
    this.vibrate(12);
    if (!this.ctx || this.ctx.state !== "running") return;

    const now = this.ctx.currentTime;
    const noise = this.ctx.createBufferSource();
    noise.buffer = this.ensureNoiseBuffer(this.ctx);
    const filter = this.ctx.createBiquadFilter();
    filter.type = "bandpass";
    filter.frequency.setValueAtTime(2200, now);
    filter.Q.setValueAtTime(2.0, now);

    const nGain = this.ctx.createGain();
    nGain.gain.setValueAtTime(0.24, now);
    nGain.gain.exponentialRampToValueAtTime(0.001, now + 0.015);

    noise.connect(filter);
    filter.connect(nGain);
    nGain.connect(this.ctx.destination);
    noise.start(now);
    noise.stop(now + 0.018);

    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(280, now);
    osc.frequency.exponentialRampToValueAtTime(72, now + 0.024);

    gain.gain.setValueAtTime(0.16, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.028);

    osc.connect(gain);
    gain.connect(this.ctx.destination);
    osc.start(now);
    osc.stop(now + 0.03);
  }

  /** Double detent + warm analog chime when crossing a sky layer boundary. */
  playLayerChime(): void {
    if (!this.enabled) return;
    this.unlock();
    this.vibrate([12, 24, 16]);
    if (!this.ctx || this.ctx.state !== "running") return;

    const now = this.ctx.currentTime;
    [523.25, 783.99].forEach((freq, idx) => {
      if (!this.ctx) return;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now + idx * 0.055);
      gain.gain.setValueAtTime(0.075, now + idx * 0.055);
      gain.gain.exponentialRampToValueAtTime(0.0008, now + idx * 0.055 + 0.28);
      osc.connect(gain);
      gain.connect(this.ctx.destination);
      osc.start(now + idx * 0.055);
      osc.stop(now + idx * 0.055 + 0.3);
    });
  }

  /** Mechanical buzzer pulse when the 25s timer expires or answer burns up. */
  playTimeoutBuzz(): void {
    if (!this.enabled) return;
    this.unlock();
    this.vibrate([45, 30, 45]);
    if (!this.ctx || this.ctx.state !== "running") return;

    const now = this.ctx.currentTime;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.type = "sawtooth";
    osc.frequency.setValueAtTime(145, now);
    osc.frequency.linearRampToValueAtTime(98, now + 0.24);

    const filter = this.ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.setValueAtTime(420, now);

    gain.gain.setValueAtTime(0.11, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.26);

    osc.connect(filter);
    filter.connect(gain);
    gain.connect(this.ctx.destination);
    osc.start(now);
    osc.stop(now + 0.28);
  }
}

export const analogSound = new AnalogSoundEngine();
