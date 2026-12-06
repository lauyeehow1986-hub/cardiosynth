// CardioSynth v7.1 — Zero-Drift Web Audio 1.1 Studio (AudioContext.currentTime Lookahead + Web Worker + SAB)
let ctx = null, workletNode = null, analyser = null, worker = null, running = false;
let cpbActive = false, salienceOn = true, adenosineUntilCtx = 0;
let nextVentTime = 0, nextAtrialTime = 0, sharedTelemetry = null;

const LOOKAHEAD_SEC = 0.120; // 120 ms hardware audio-clock lookahead (0.01 ms jitter)
const SCALE = [0, 2, 3, 5, 7, 9, 10];
let deg = 0;

const $ = (id) => document.getElementById(id);
const reToQ = (re) => Math.max(0.8, Math.min(12.0, 12.0 - (re - 1200) / 280));
const midiHz = (m) => 440 * Math.pow(2, (m - 69) / 12);

async function startEngine() {
  if (running) {
    running = false;
    if (worker) { worker.postMessage("stop"); worker.terminate(); worker = null; }
    if (ctx) { await ctx.close(); ctx = null; }
    $("btnStart").textContent = "▶ Start AudioWorklet Engine";
    return;
  }
  ctx = new (window.AudioContext || window.webkitAudioContext)();
  await ctx.resume();
  await ctx.audioWorklet.addModule("cardio-worklet.js");

  // Lock-free SharedArrayBuffer when served with COOP/COEP cross-origin isolation
  if (window.crossOriginIsolated && typeof SharedArrayBuffer !== "undefined") {
    sharedTelemetry = new Int32Array(new SharedArrayBuffer(64));
  } else {
    sharedTelemetry = null;
  }

  workletNode = new AudioWorkletNode(ctx, "cardio-dsp-worklet", {
    outputChannelCount: [2],
    processorOptions: { telemetrySab: sharedTelemetry ? sharedTelemetry.buffer : null }
  });
  analyser = ctx.createAnalyser();
  analyser.fftSize = 1024;
  workletNode.connect(analyser);
  analyser.connect(ctx.destination);

  nextVentTime = ctx.currentTime + 0.05;
  nextAtrialTime = ctx.currentTime + 0.05;
  running = true;
  $("btnStart").textContent = "■ Stop Engine";

  worker = new Worker("scheduler-worker.js");
  worker.onmessage = () => lookaheadTick();
  worker.postMessage("start");
  drawLoop();
}

function triggerSalienceDuck(whenSec) {
  if (!ctx || !workletNode) return;
  const p = workletNode.parameters.get("salienceDuck");
  if (!p) return;
  if (!salienceOn) {
    p.setValueAtTime(1.0, whenSec);
    return;
  }
  p.cancelScheduledValues(whenSec);
  p.setValueAtTime(0.35, whenSec);
  p.linearRampToValueAtTime(1.0, whenSec + 0.8);
}

function playQrsFM(midi, when, dur, isWide, panVal) {
  if (!ctx || !running) return;
  const osc = ctx.createOscillator(), mod = ctx.createOscillator();
  const modG = ctx.createGain(), g = ctx.createGain(), pan = ctx.createStereoPanner();
  const f = midiHz(midi);
  osc.frequency.setValueAtTime(f, when);
  mod.frequency.setValueAtTime(f * (isWide ? 2.5 : 2.0), when);
  modG.gain.setValueAtTime(f * (isWide ? 3.8 : 2.1), when);
  modG.gain.exponentialRampToValueAtTime(0.01, when + dur * 0.45);
  g.gain.setValueAtTime(0.0008, when);
  g.gain.linearRampToValueAtTime(0.32, when + 0.005);
  g.gain.exponentialRampToValueAtTime(0.0008, when + dur);
  pan.pan.setValueAtTime(panVal, when);
  mod.connect(modG); modG.connect(osc.frequency);
  osc.connect(g); g.connect(pan); pan.connect(analyser);
  osc.onended = () => {
    try { osc.disconnect(); mod.disconnect(); modG.disconnect(); g.disconnect(); pan.disconnect(); } catch (_) {}
  };
  osc.start(when); mod.start(when);
  osc.stop(when + dur + 0.02); mod.stop(when + dur + 0.02);
}

function scheduleDopplerAt(whenSec, emdMs, reVal) {
  if (!ctx || !workletNode) return;
  const t = whenSec + emdMs / 1000.0;
  const q = reToQ(reVal);
  workletNode.parameters.get("dopplerHz").setValueAtTime(reVal > 3000 ? 2900 : 1850, t);
  workletNode.parameters.get("filterQ").setValueAtTime(q, t);
  workletNode.parameters.get("aliasFold").setValueAtTime(reVal > 3000 ? 1 : 0, t);
  workletNode.parameters.get("dopplerEnv").setValueAtTime(0.0, t);
  workletNode.parameters.get("dopplerEnv").linearRampToValueAtTime(0.95, t + 0.05);
  workletNode.parameters.get("dopplerEnv").exponentialRampToValueAtTime(0.01, t + 0.28);
}

function lookaheadTick() {
  if (!running || !ctx) return;
  const horizon = ctx.currentTime + LOOKAHEAD_SEC;
  const scen = $("selScenario").value;
  let bpm = Number($("slBpm").value);
  if (scen === "complete_av_block") bpm = 38;
  const re = Number($("slRe").value), emd = Number($("slEmd").value);

  // Schedule ventricular clock strictly against hardware AudioContext.currentTime
  while (nextVentTime < horizon) {
    let rrSec = 60.0 / bpm;
    if (scen === "atrial_fibrillation") rrSec *= (0.65 + Math.random() * 0.72);
    const paused = cpbActive || (nextVentTime < adenosineUntilCtx);
    if (!paused) {
      deg = (deg + [-1, 0, 1, 2][Math.floor(Math.random() * 4)] + SCALE.length) % SCALE.length;
      playQrsFM(48 + SCALE[deg], nextVentTime, Math.min(0.5, rrSec * 0.5), scen === "complete_av_block", -0.15);
      scheduleDopplerAt(nextVentTime, emd, re);
      if (scen === "atrial_fibrillation" || re > 3000) {
        triggerSalienceDuck(nextVentTime);
      }
      if (scen === "maternal_fetal") {
        playQrsFM(72 + SCALE[(deg + 2) % SCALE.length], nextVentTime + rrSec * 0.5, 0.14, false, 0.45);
      }
    }
    if (sharedTelemetry) {
      Atomics.store(sharedTelemetry, 0, Math.round(bpm));
    }
    nextVentTime += Math.max(0.28, rrSec);
  }

  // Schedule independent atrial clock (Complete AV Block / Heart Transplant Double-Heart)
  while (nextAtrialTime < horizon) {
    if (!cpbActive && (scen === "complete_av_block" || scen === "transplant_double_heart")) {
      playQrsFM(72 + SCALE[(deg + 3) % SCALE.length], nextAtrialTime, 0.12, false, 0.35);
    }
    nextAtrialTime += 60.0 / 84.0;
  }

  const sabMode = sharedTelemetry ? "SAB:ON" : "SAB:fallback";
  const workletPeak = sharedTelemetry ? (Atomics.load(sharedTelemetry, 1) / 1000).toFixed(2) : "n/a";
  $("telemetry").textContent = `Two-Clock Lookahead (120ms) | ${sabMode} (wkPeak=${workletPeak}) | ${scen} | BPM=${bpm} | Re=${re} (Q=${reToQ(re).toFixed(2)}) | EMD=${emd}ms`;
}

function drawLoop() {
  if (!running || !analyser) return;
  const sc = $("scopeCanvas"), sctx = sc.getContext("2d");
  const data = new Uint8Array(analyser.fftSize);
  analyser.getByteTimeDomainData(data);
  sctx.fillStyle = "#090d12"; sctx.fillRect(0, 0, sc.width, sc.height);
  sctx.strokeStyle = "#46c3e1"; sctx.lineWidth = 2; sctx.beginPath();
  for (let i = 0; i < data.length; i++) {
    const x = (i / data.length) * sc.width, y = (data[i] / 255) * sc.height;
    i === 0 ? sctx.moveTo(x, y) : sctx.lineTo(x, y);
  }
  sctx.stroke();

  const pv = $("pvCanvas"), pctx = pv.getContext("2d");
  pctx.fillStyle = "#090d12"; pctx.fillRect(0, 0, pv.width, pv.height);
  pctx.strokeStyle = "#8de6b3"; pctx.lineWidth = 2.2; pctx.beginPath();
  const scaleMod = cpbActive ? 0.15 : 1.0;
  for (let k = 0; k <= 100; k++) {
    const u = k / 100;
    let v = 50, p = 10;
    if (u < 0.35) { const a = u / 0.35; v = 50 + 70 * a; p = 8 + 6 * a * a; }
    else if (u < 0.5) { const a = (u - 0.35) / 0.15; v = 120; p = 14 + 86 * a; }
    else if (u < 0.85) { const a = (u - 0.5) / 0.35; v = 120 - 70 * a; p = 100 + 24 * Math.sin(Math.PI * a); }
    else { const a = (u - 0.85) / 0.15; v = 50; p = 100 * (1 - a) + 8 * a; }
    const x = 60 + ((v - 30) * 2.5 * scaleMod), y = 230 - (p * 1.45 * scaleMod);
    k === 0 ? pctx.moveTo(x, y) : pctx.lineTo(x, y);
  }
  pctx.stroke();
  requestAnimationFrame(drawLoop);
}

$("btnStart").onclick = startEngine;
$("slBpm").oninput = (e) => $("lblBpm").textContent = `${e.target.value} BPM`;
$("slRe").oninput = (e) => $("lblRe").textContent = `${e.target.value} (Q=${reToQ(Number(e.target.value)).toFixed(1)})`;
$("slEmd").oninput = (e) => $("lblEmd").textContent = `${e.target.value} ms`;
$("slEtco2").oninput = (e) => {
  $("lblEtco2").textContent = `${e.target.value} mmHg`;
  if (workletNode) workletNode.parameters.get("ventEnv").value = Number(e.target.value) / 60;
};
$("btnAdenosine").onclick = () => { if (ctx) adenosineUntilCtx = ctx.currentTime + 12.0; };
$("btnCpb").onclick = (e) => {
  cpbActive = !cpbActive;
  e.target.textContent = `CPB Stopped Heart: ${cpbActive ? "ON" : "OFF"}`;
  if (workletNode) workletNode.parameters.get("cpbDroneGain").value = cpbActive ? 0.9 : 0.0;
};
$("btnSalience").onclick = (e) => {
  salienceOn = !salienceOn;
  e.target.textContent = `Salience Director: ${salienceOn ? "ON" : "OFF"}`;
  if (ctx && workletNode) {
    const p = workletNode.parameters.get("salienceDuck");
    if (p) p.setValueAtTime(1.0, ctx.currentTime);
  }
};
$("btnRotablator").onclick = () => {
  if (ctx) {
    playQrsFM(98, ctx.currentTime + 0.02, 0.65, true, 0.4);
    triggerSalienceDuck(ctx.currentTime + 0.02);
  }
};
$("btnShockwave").onclick = () => {
  if (ctx) {
    playQrsFM(86, ctx.currentTime + 0.02, 0.08, true, -0.3);
    triggerSalienceDuck(ctx.currentTime + 0.02);
  }
};
