// CardioSynth v7.1 — Web Audio API 1.1 AudioWorkletProcessor (Dedicated Audio Thread)
// Synthesizes off-main-thread Doppler Reynolds-Q filtered blood-flow noise + wavefolding,
// CPB/LVAD continuous MagLev drone, 4-phase capnography breath texture, and SAB telemetry.

class CardioDSPWorklet extends AudioWorkletProcessor {
  static get parameterDescriptors() {
    return [
      { name: "dopplerHz", defaultValue: 1800, minValue: 220, maxValue: 6400, automationRate: "k-rate" },
      { name: "filterQ", defaultValue: 8.5, minValue: 0.8, maxValue: 12.0, automationRate: "k-rate" },
      { name: "dopplerEnv", defaultValue: 0.0, minValue: 0.0, maxValue: 1.0, automationRate: "k-rate" },
      { name: "aliasFold", defaultValue: 0.0, minValue: 0.0, maxValue: 1.0, automationRate: "k-rate" },
      { name: "cpbDroneGain", defaultValue: 0.0, minValue: 0.0, maxValue: 1.0, automationRate: "k-rate" },
      { name: "ventEnv", defaultValue: 0.2, minValue: 0.0, maxValue: 1.0, automationRate: "k-rate" },
      { name: "salienceDuck", defaultValue: 1.0, minValue: 0.15, maxValue: 1.0, automationRate: "k-rate" }
    ];
  }

  constructor(options) {
    super();
    this.phase = 0;
    this.bpState1 = 0;
    this.bpState2 = 0;
    const sab = options && options.processorOptions && options.processorOptions.telemetrySab;
    this.telemetry = sab ? new Int32Array(sab) : null;
  }

  process(inputs, outputs, parameters) {
    const out = outputs[0];
    if (!out || out.length === 0) return true;
    const chL = out[0];
    const chR = out[1] || out[0];

    const fc = parameters.dopplerHz[0];
    const q = Math.max(0.8, parameters.filterQ[0]);
    const dEnv = parameters.dopplerEnv[0];
    const foldAmt = parameters.aliasFold[0];
    const cpbGain = parameters.cpbDroneGain[0];
    const vEnv = parameters.ventEnv[0];
    const duck = parameters.salienceDuck[0];

    // State-variable bandpass coefficients
    const f = Math.min(0.85, 2 * Math.sin((Math.PI * fc) / sampleRate));
    const damp = 1.0 / q;
    let blkPeak = 0.0;

    for (let i = 0; i < chL.length; i++) {
      const white = Math.random() * 2 - 1;
      const hp = white - this.bpState2 - damp * this.bpState1;
      this.bpState1 += f * hp;
      this.bpState2 += f * this.bpState1;
      let dop = this.bpState1 * Math.sqrt(q) * 0.55;
      if (foldAmt > 0.5) {
        dop = Math.sin(dop * 2.8) * 0.65;
      }
      dop *= dEnv;

      // Continuous CPB / LVAD 90 Hz MagLev harmonic drone
      this.phase += (2 * Math.PI * 90.0) / sampleRate;
      if (this.phase > 2 * Math.PI) this.phase -= 2 * Math.PI;
      const drone = (Math.sin(this.phase) * 0.6 + Math.sin(2 * this.phase) * 0.25) * cpbGain * 0.35 * duck;

      // Soft ventilator breath texture
      const breath = this.bpState2 * vEnv * 0.14 * duck;

      const sL = Math.max(-0.95, Math.min(0.95, dop * 0.45 + drone + breath));
      const sR = Math.max(-0.95, Math.min(0.95, dop * 0.85 + drone + breath * 0.8));
      chL[i] = sL;
      chR[i] = sR;
      const absMax = Math.max(Math.abs(sL), Math.abs(sR));
      if (absMax > blkPeak) blkPeak = absMax;
    }

    if (this.telemetry && typeof Atomics !== "undefined") {
      Atomics.store(this.telemetry, 1, Math.round(blkPeak * 1000));
    }
    return true;
  }
}

registerProcessor("cardio-dsp-worklet", CardioDSPWorklet);
