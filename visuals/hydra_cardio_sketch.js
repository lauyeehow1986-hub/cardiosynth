// CardioSynth v7.0 — Hydra WebGL Audio-Reactive Live Visual Sketch
// Paste into https://hydra.ojack.xyz/ while playing CardioSynth Web Studio or SuperCollider!
a.show();
a.setBins(4);
a.setSmooth(0.75);

// Band 0 (30-140 Hz PCG S1/S2 sub) drives cardiac pulse scale;
// Band 2 (600-3200 Hz Doppler turbulence) drives spiral kaleidoscopic vortex!
osc(14, 0.08, () => 0.9 + a.fft[2] * 1.4)
  .kaleid(5)
  .color(0.25, () => 0.78 - a.fft[2] * 0.5, () => 0.92 - a.fft[2] * 0.6)
  .modulateRotate(noise(3, 0.2), () => 0.4 + a.fft[1] * 1.8)
  .scale(() => 0.85 + a.fft[0] * 0.38)
  .out(o0);
