// CardioSynth v6.0 — Dedicated Web Worker Metronome Tick (25 ms cadence)
// Decouples scheduling ticks from main-thread UI stalls (Chris Wilson Two-Clock Pattern).
let timerId = null;
self.onmessage = (e) => {
  if (e.data === "start") {
    if (timerId !== null) clearInterval(timerId);
    timerId = setInterval(() => self.postMessage("tick"), 25);
  } else if (e.data === "stop") {
    if (timerId !== null) {
      clearInterval(timerId);
      timerId = null;
    }
  }
};
