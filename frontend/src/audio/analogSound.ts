// Procedural Web Audio + Web Vibration synthesizer modeled after a mechanical watch crown / bezel dial.

class AnalogSoundEngine {
  private ctx: AudioContext | null = null;
  private noiseBuffer: AudioBuffer | null = null;
  private enabled = true;
  private toothParity = 0;

  isEnabled(): boolean {
    return this.enabled;
  }

  setEnabled(value: boolean): void {
    this.enabled = value;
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
      // Exponentially decaying noise impulse
      data[i] = (Math.random() * 2 - 1) * Math.exp(-i / (len * 0.25));
    }
    this.noiseBuffer = buf;
    return buf;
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
  }

  /** Crisp mechanical watch-bezel / crown detent click when crossing a 1 km dial tooth. */
  playDialTick(progressRatio = 0.5): void {
    if (!this.enabled) return;
    this.unlock();
    this.vibrate(6);
    if (!this.ctx || this.ctx.state !== "running") return;

    const now = this.ctx.currentTime;
    this.toothParity = 1 - this.toothParity;
    const pitchJitter = this.toothParity === 0 ? 0.96 : 1.05;
    const ratio = Math.min(1, Math.max(0, progressRatio));

    // 1. Crisp brass/steel pawl snap (bandpass noise burst, ~6ms)
    const noise = this.ctx.createBufferSource();
    noise.buffer = this.ensureNoiseBuffer(this.ctx);
    const nFilter = this.ctx.createBiquadFilter();
    nFilter.type = "bandpass";
    nFilter.frequency.setValueAtTime((3600 + ratio * 1400) * pitchJitter, now);
    nFilter.Q.setValueAtTime(2.6, now);

    const nGain = this.ctx.createGain();
    nGain.gain.setValueAtTime(0.28, now);
    nGain.gain.exponentialRampToValueAtTime(0.001, now + 0.009);

    noise.connect(nFilter);
    nFilter.connect(nGain);
    nGain.connect(this.ctx.destination);
    noise.start(now);
    noise.stop(now + 0.012);

    // 2. Damped watch-case metallic micro-ring (~12ms)
    const ringOsc = this.ctx.createOscillator();
    const ringGain = this.ctx.createGain();
    ringOsc.type = "triangle";
    ringOsc.frequency.setValueAtTime((1950 + ratio * 650) * pitchJitter, now);
    ringOsc.frequency.exponentialRampToValueAtTime(920, now + 0.012);

    ringGain.gain.setValueAtTime(0.09, now);
    ringGain.gain.exponentialRampToValueAtTime(0.0008, now + 0.014);

    ringOsc.connect(ringGain);
    ringGain.connect(this.ctx.destination);
    ringOsc.start(now);
    ringOsc.stop(now + 0.016);

    // 3. Tiny low mechanical body thump (~14ms)
    const bodyOsc = this.ctx.createOscillator();
    const bodyGain = this.ctx.createGain();
    bodyOsc.type = "sine";
    bodyOsc.frequency.setValueAtTime(250 * pitchJitter, now);
    bodyOsc.frequency.exponentialRampToValueAtTime(85, now + 0.014);

    bodyGain.gain.setValueAtTime(0.11, now);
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

  /** Mechanical buzzer pulse when the 25s timer expires. */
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
