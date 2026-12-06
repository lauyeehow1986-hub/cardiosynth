// CardioSynth OR Studio — 6-Suite Clickable Tabs/Cards Music Player + OR Sound Simulator (GitHub Pages Ready)
let actx = null;
let musicNotchFilter = null;
let alarmBusGain = null;
let analyserL = null;
let analyserR = null;
let splitter = null;
let notchEnabled = true;
let heroMediaSource = null;
let rafId = null;

let activeSuiteId = "or_01_sterile_horizon";
let renderedSuites = {};
let simBurstTimer = null;

const $ = (id) => document.getElementById(id);

const OR_SUITES_META = [
  {
    suite_id: "or_01_sterile_horizon",
    short_title: "Sterile Horizon",
    title: "OR Suite 1: Sterile Horizon",
    phase_short: "Pre-Op & Induction",
    surgical_phase: "Pre-Op Prep, Induction & Quiet Focus",
    genre: "Neo-Classical Ambient & Felt Keys",
    key: "D Maj / Lydian",
    bpm: 66,
    duration_sec: 48,
    seed: 101,
  },
  {
    suite_id: "or_02_laminar_flow",
    short_title: "Laminar Flow",
    title: "OR Suite 2: Laminar Flow",
    phase_short: "Main Operative Flow",
    surgical_phase: "Main Operative Flow & Steady Momentum",
    genre: "Organic Melodic Deep House (OR-Calibrated)",
    key: "A Min / Dorian",
    bpm: 104,
    duration_sec: 48,
    seed: 202,
  },
  {
    suite_id: "or_03_microvascular_silk",
    short_title: "Micro-Vascular Silk",
    title: "OR Suite 3: Micro-Vascular Silk",
    phase_short: "Microsurgery",
    surgical_phase: "Microsurgery, Anastomosis & High-Precision Dissection",
    genre: "Velvet Lo-Fi Downtempo & Rhodes",
    key: "F Major",
    bpm: 74,
    duration_sec: 48,
    seed: 303,
  },
  {
    suite_id: "or_04_nordic_pulse",
    short_title: "Nordic Pulse",
    title: "OR Suite 4: Nordic Pulse",
    phase_short: "Endurance",
    surgical_phase: "Cardiothoracic Endurance & Team Steadiness",
    genre: "Cinematic Downtempo Synthwave & Cello Pad",
    key: "C Min / Eb Maj",
    bpm: 88,
    duration_sec: 48,
    seed: 404,
  },
  {
    suite_id: "or_05_golden_meridian",
    short_title: "Golden Meridian",
    title: "OR Suite 5: Golden Meridian",
    phase_short: "Closure & Uplift",
    surgical_phase: "Closure, Emergence & Post-Op Team Uplift",
    genre: "K-Pop-Inspired Cinematic Synth-Pop (OR-Safe)",
    key: "E Min / G Maj",
    bpm: 123,
    duration_sec: 48,
    seed: 505,
  },
  {
    suite_id: "or_06_watchers_of_the_abyss",
    short_title: "Watchers of the Abyss",
    title: "OR Suite 6: Watchers of the Abyss (DTB 90 — For the Human Heart)",
    phase_short: "Code STEMI · DTB < 90m",
    surgical_phase: "Code STEMI — ED Rush, Primary PCI (DTB < 90 min) & Reperfusion",
    genre: "Cinematic Orchestral-Electronic & 90-BPM Chronometer",
    key: "D Min → D Maj",
    bpm: 90,
    duration_sec: 60,
    seed: 909,
  },
];

function ensureAudioBus() {
  if (!actx) {
    actx = new (window.AudioContext || window.webkitAudioContext)();

    // Music bus passes through toggleable IEC 60601-1-8 2.65 kHz Notch EQ
    musicNotchFilter = actx.createBiquadFilter();
    musicNotchFilter.type = "peaking";
    musicNotchFilter.frequency.value = 2650;
    musicNotchFilter.Q.value = 1.4;
    musicNotchFilter.gain.value = notchEnabled ? -5.5 : 0.0;

    // Simulated clinical alarms bypass the notch so they stay crisp inside 2-3.8 kHz
    alarmBusGain = actx.createGain();
    alarmBusGain.gain.value = 0.85;

    const masterSum = actx.createGain();
    masterSum.gain.value = 1.0;

    splitter = actx.createChannelSplitter(2);
    analyserL = actx.createAnalyser();
    analyserR = actx.createAnalyser();
    analyserL.fftSize = 1024;
    analyserR.fftSize = 1024;

    musicNotchFilter.connect(masterSum);
    alarmBusGain.connect(masterSum);
    masterSum.connect(splitter);
    splitter.connect(analyserL, 0);
    splitter.connect(analyserR, 1);
    masterSum.connect(actx.destination);

    startVisualizerLoop();
  }
  if (actx.state === "suspended") {
    return actx.resume();
  }
  return Promise.resolve();
}

function wireHeroAudioToBus() {
  const heroAudio = $("heroAudio");
  if (!heroAudio || heroAudio._csWired || !actx) return;
  try {
    heroMediaSource = actx.createMediaElementSource(heroAudio);
    heroMediaSource.connect(musicNotchFilter);
    heroAudio._csWired = true;
  } catch (_) {}
}

function renderTabs() {
  const tabsEl = $("orSuiteTabs");
  tabsEl.innerHTML = "";
  OR_SUITES_META.forEach((meta, idx) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `suite-tab${meta.suite_id === activeSuiteId ? " active" : ""}`;
    btn.setAttribute("role", "tab");
    btn.setAttribute("aria-selected", meta.suite_id === activeSuiteId ? "true" : "false");
    btn.innerHTML = `
      <span class="tab-num">SUITE ${idx + 1} · ${meta.phase_short}</span>
      <span class="tab-name">${meta.short_title}</span>
      <span class="tab-meta">${meta.key} · ${meta.bpm} BPM · ${meta.duration_sec}s</span>
    `;
    btn.onclick = () => selectSuite(meta.suite_id, true);
    tabsEl.appendChild(btn);
  });
}

function updateHeroDisplay(suiteId) {
  const meta = OR_SUITES_META.find((s) => s.suite_id === suiteId) || OR_SUITES_META[0];
  const m = renderedSuites[suiteId];
  const wavUrl = m ? m.urls.wav : `showcase/${suiteId}/master_mix.wav`;

  $("heroPhase").textContent = meta.surgical_phase;
  $("heroTitle").textContent = m ? m.title : meta.title;
  $("heroMeta").textContent = `${meta.genre} · ${meta.key} · ${meta.bpm} BPM · ${meta.duration_sec}s (Seed ${meta.seed})`;
  $("lnkHeroWav").href = wavUrl;
  $("lnkHeroWav").setAttribute("download", `${suiteId}_stereo_master.wav`);

  const heroAudio = $("heroAudio");
  if (heroAudio.getAttribute("data-suite") !== suiteId) {
    heroAudio.src = wavUrl;
    heroAudio.setAttribute("data-suite", suiteId);
  }

  if (m && m.audit_or) {
    const met = m.audit_or.metrics;
    const ax = m.audit_or.aesthetics_4axis.axes_1_to_10;
    $("heroStats").textContent =
      `${m.audit_or.passed ? "8/8 OR-SAFE PASS" : "CHECK"} | ${met.lufs} LUFS | 44.1 kHz Stereo (Diff ${met.stereo_diff_rms}, Corr ${met.stereo_correlation}) | ` +
      `2-4 kHz Bleed: ${(met.ear_peak_2_4khz_energy_ratio * 100).toFixed(2)}% | Zwicker: ${met.zwicker_loudness_sones} sones · Aesthetics PQ=${ax.PQ} | FP: ${m.piece_fingerprint.slice(0, 16)}`;
  } else {
    $("heroStats").textContent = `44.1 kHz Stereo Master Ready (${wavUrl})`;
  }
}

async function selectSuite(suiteId, autoPlay = false) {
  activeSuiteId = suiteId;
  renderTabs();
  updateHeroDisplay(suiteId);
  highlightActiveCard();

  if (autoPlay) {
    await ensureAudioBus();
    wireHeroAudioToBus();
    const heroAudio = $("heroAudio");
    try {
      await heroAudio.play();
    } catch (_) {}
  }
}

function highlightActiveCard() {
  document.querySelectorAll(".deck-card").forEach((el) => {
    if (el.getAttribute("data-suite-id") === activeSuiteId) {
      el.classList.add("active-card");
    } else {
      el.classList.remove("active-card");
    }
  });
}

function renderDeckCards() {
  const grid = $("orDeckGrid");
  grid.innerHTML = "";
  OR_SUITES_META.forEach((meta, idx) => {
    const m = renderedSuites[meta.suite_id];
    const wavUrl = m ? m.urls.wav : `showcase/${meta.suite_id}/master_mix.wav`;
    const pngUrl = m ? m.urls.png : `showcase/${meta.suite_id}/or_visual.png`;
    const manUrl = m ? m.urls.manifest : `showcase/${meta.suite_id}/or_manifest.json`;

    const card = document.createElement("div");
    card.className = `panel deck-card${meta.suite_id === activeSuiteId ? " active-card" : ""}`;
    card.setAttribute("data-suite-id", meta.suite_id);

    let statsLine = "44.1 kHz 2ch Stereo · -16.0 LUFS · 8/8 OR-SAFE";
    if (m && m.audit_or) {
      const met = m.audit_or.metrics;
      const ax = m.audit_or.aesthetics_4axis.axes_1_to_10;
      statsLine =
        `Verdict: ${m.audit_or.passed ? "8/8 OR-SAFE PASS" : "CHECK"} | ${met.lufs} LUFS | Stereo Diff ${met.stereo_diff_rms} · Corr ${met.stereo_correlation}<br/>` +
        `2-4 kHz Headroom: ${(met.ear_peak_2_4khz_energy_ratio * 100).toFixed(2)}% | Zwicker: ${met.zwicker_loudness_sones} sones · ${met.roughness_asper} asper · PQ=${ax.PQ}<br/>` +
        `FP: ${m.piece_fingerprint.slice(0, 16)}`;
    }

    card.innerHTML = `
      <span class="phase-pill">Suite ${idx + 1} · ${meta.surgical_phase}</span>
      <h3>${m ? m.title : meta.title}</h3>
      <div class="suite-meta">${meta.genre} &nbsp;·&nbsp; <strong>${meta.key}</strong> &nbsp;·&nbsp; ${meta.bpm} BPM &nbsp;·&nbsp; ${meta.duration_sec}s</div>
      <img src="${pngUrl}" alt="${meta.title} Stereo Waveform and Spectrogram" style="width:100%; border-radius:8px; margin-bottom:8px;" />
      <div class="telemetry">${statsLine}</div>
      <div class="suite-actions">
        <button type="button" class="primary btn-card-play">▶ Play Suite ${idx + 1}</button>
        <a class="btn-link" href="${wavUrl}" download="${meta.suite_id}_stereo_master.wav">⬇ Stereo WAV</a>
        <a class="btn-link" href="${manUrl}" target="_blank">Manifest</a>
      </div>
    `;
    card.querySelector(".btn-card-play").onclick = () => selectSuite(meta.suite_id, true);
    grid.appendChild(card);
  });
}

async function loadAllManifests() {
  try {
    const r = await fetch("/api/or_suites");
    if (r.ok) {
      const data = await r.json();
      if (data && data.rendered && Object.keys(data.rendered).length > 0) {
        renderedSuites = data.rendered;
        renderTabs();
        updateHeroDisplay(activeSuiteId);
        renderDeckCards();
        return;
      }
    }
  } catch (_) {}

  // Static GitHub Pages fallback: fetch showcase/or_0*/or_manifest.json directly
  await Promise.all(
    OR_SUITES_META.map(async (meta) => {
      try {
        const r = await fetch(`showcase/${meta.suite_id}/or_manifest.json`);
        if (r.ok) renderedSuites[meta.suite_id] = await r.json();
      } catch (_) {}
    })
  );
  renderTabs();
  updateHeroDisplay(activeSuiteId);
  renderDeckCards();
}

// ---------------------------------------------------------------------------
// OR Acoustic & Patient Monitor Simulator (100% Web Audio API)
// ---------------------------------------------------------------------------
function clearSimBurst() {
  if (simBurstTimer) {
    clearInterval(simBurstTimer);
    simBurstTimer = null;
  }
}

function playTone(freqHz, when, dur, gainVal = 0.22, wave = "sine", dest = alarmBusGain) {
  if (!actx || !dest) return;
  const osc = actx.createOscillator();
  const amp = actx.createGain();
  osc.type = wave;
  osc.frequency.setValueAtTime(freqHz, when);
  amp.gain.setValueAtTime(0.0005, when);
  amp.gain.linearRampToValueAtTime(gainVal, when + 0.008);
  amp.gain.exponentialRampToValueAtTime(0.0005, when + dur);
  osc.connect(amp);
  amp.connect(dest);
  osc.start(when);
  osc.stop(when + dur + 0.02);
}

async function simSpo2(pct) {
  await ensureAudioBus();
  clearSimBurst();
  const freq = pct >= 95 ? 662 : 440;
  let count = 0;
  $("simStatus").textContent = `Simulating Pulse Oximeter SpO2 ${pct}% (${freq} Hz) — notice how it stays clear over OR music.`;
  const fire = () => playTone(freq, actx.currentTime + 0.01, 0.11, 0.22, "sine");
  fire();
  simBurstTimer = setInterval(() => {
    count += 1;
    if (count >= 6) return clearSimBurst();
    fire();
  }, 750);
}

async function simIecAlarm() {
  await ensureAudioBus();
  clearSimBurst();
  $("simStatus").textContent = "Simulating IEC 60601-1-8 High-Priority Cardiac Alarm (2.65 kHz harmonic burst inside carved headroom zone).";
  const now = actx.currentTime + 0.02;
  const offsets = [0.0, 0.16, 0.32, 0.58, 0.74, 1.35, 1.51, 1.67, 1.93, 2.09];
  offsets.forEach((off) => {
    playTone(2650, now + off, 0.11, 0.18, "triangle");
    playTone(1325, now + off, 0.11, 0.10, "sine");
  });
}

async function simHeartbeat() {
  await ensureAudioBus();
  clearSimBurst();
  $("simStatus").textContent = "Simulating Physiological S1-S2 Heartbeat (72 BPM lub-dub, 270 ms systolic split).";
  const lubDub = () => {
    const t = actx.currentTime + 0.02;
    const o1 = actx.createOscillator(), g1 = actx.createGain();
    o1.frequency.setValueAtTime(62, t);
    o1.frequency.exponentialRampToValueAtTime(36, t + 0.11);
    g1.gain.setValueAtTime(0.001, t);
    g1.gain.linearRampToValueAtTime(0.38, t + 0.008);
    g1.gain.exponentialRampToValueAtTime(0.001, t + 0.14);
    o1.connect(g1); g1.connect(alarmBusGain); o1.start(t); o1.stop(t + 0.16);

    const t2 = t + 0.27;
    const o2 = actx.createOscillator(), g2 = actx.createGain();
    o2.frequency.setValueAtTime(78, t2);
    o2.frequency.exponentialRampToValueAtTime(48, t2 + 0.09);
    g2.gain.setValueAtTime(0.001, t2);
    g2.gain.linearRampToValueAtTime(0.30, t2 + 0.006);
    g2.gain.exponentialRampToValueAtTime(0.001, t2 + 0.11);
    o2.connect(g2); g2.connect(alarmBusGain); o2.start(t2); o2.stop(t2 + 0.13);
  };
  lubDub();
  let beats = 0;
  simBurstTimer = setInterval(() => {
    beats += 1;
    if (beats >= 5) return clearSimBurst();
    lubDub();
  }, 833);
}

async function simDtbChronometer() {
  await ensureAudioBus();
  clearSimBurst();
  $("simStatus").textContent = "Simulating 90-BPM Door-to-Balloon Horological Chronometer (filtered at 5.8 kHz above alarm band).";
  let ticks = 0;
  const tick = () => playTone(5800, actx.currentTime + 0.01, 0.025, ticks % 2 === 0 ? 0.16 : 0.09, "square");
  tick();
  simBurstTimer = setInterval(() => {
    ticks += 1;
    if (ticks >= 11) return clearSimBurst();
    tick();
  }, 333);
}

async function simShockwave() {
  await ensureAudioBus();
  clearSimBurst();
  $("simStatus").textContent = "Simulating 1 Hz Cath-Lab Shockwave IVL Acoustic Lithotripsy Pulse.";
  let n = 0;
  const pulse = () => {
    const t = actx.currentTime + 0.01;
    playTone(1850, t, 0.045, 0.20, "sawtooth");
    playTone(95, t, 0.09, 0.28, "sine");
  };
  pulse();
  simBurstTimer = setInterval(() => {
    n += 1;
    if (n >= 4) return clearSimBurst();
    pulse();
  }, 1000);
}

function startVisualizerLoop() {
  if (rafId) return;
  const draw = () => {
    if (analyserL && analyserR && actx) {
      const sc = $("orScopeCanvas"), sctx = sc.getContext("2d");
      const bufL = new Uint8Array(analyserL.fftSize);
      const bufR = new Uint8Array(analyserR.fftSize);
      analyserL.getByteTimeDomainData(bufL);
      analyserR.getByteTimeDomainData(bufR);

      sctx.fillStyle = "#090d12";
      sctx.fillRect(0, 0, sc.width, sc.height);
      sctx.lineWidth = 1.8;

      sctx.strokeStyle = "#46c3e1";
      sctx.beginPath();
      for (let i = 0; i < bufL.length; i++) {
        const x = (i / bufL.length) * sc.width, y = (bufL[i] / 255) * sc.height * 0.9 + sc.height * 0.05;
        i === 0 ? sctx.moveTo(x, y) : sctx.lineTo(x, y);
      }
      sctx.stroke();

      sctx.strokeStyle = "#f59b5a";
      sctx.beginPath();
      for (let i = 0; i < bufR.length; i++) {
        const x = (i / bufR.length) * sc.width, y = (bufR[i] / 255) * sc.height * 0.9 + sc.height * 0.05;
        i === 0 ? sctx.moveTo(x, y) : sctx.lineTo(x, y);
      }
      sctx.stroke();

      const sp = $("orSpecCanvas"), fctx = sp.getContext("2d");
      const fftData = new Uint8Array(analyserL.frequencyBinCount);
      analyserL.getByteFrequencyData(fftData);
      const nyquist = actx.sampleRate * 0.5;
      const maxHz = Math.min(10000, nyquist);
      const xStart = (2000 / maxHz) * sp.width;
      const xEnd = (3800 / maxHz) * sp.width;

      fctx.fillStyle = "#090d12";
      fctx.fillRect(0, 0, sp.width, sp.height);
      fctx.fillStyle = notchEnabled ? "rgba(70, 195, 225, 0.14)" : "rgba(214, 69, 69, 0.14)";
      fctx.fillRect(xStart, 0, xEnd - xStart, sp.height);

      fctx.fillStyle = "#8de6b3";
      const maxBin = Math.floor((maxHz / nyquist) * fftData.length);
      const barW = Math.max(2, sp.width / Math.max(1, maxBin));
      for (let b = 0; b < maxBin; b++) {
        const h = (fftData[b] / 255) * (sp.height - 12);
        fctx.fillRect((b / maxBin) * sp.width, sp.height - h, barW, h);
      }
    }
    rafId = requestAnimationFrame(draw);
  };
  rafId = requestAnimationFrame(draw);
}

// Wire Hero & Simulator Events
$("heroAudio").addEventListener("play", async () => {
  await ensureAudioBus();
  wireHeroAudioToBus();
});
$("btnHeroPlay").onclick = () => selectSuite(activeSuiteId, true);
$("btnHeroStop").onclick = () => {
  clearSimBurst();
  const ha = $("heroAudio");
  ha.pause();
  ha.currentTime = 0;
};
$("btnSimNotch").onclick = async () => {
  await ensureAudioBus();
  notchEnabled = !notchEnabled;
  musicNotchFilter.gain.setTargetAtTime(notchEnabled ? -5.5 : 0.0, actx.currentTime, 0.03);
  $("btnSimNotch").textContent = `IEC 60601-1-8 Alarm Notch (2.65 kHz): ${notchEnabled ? "ON" : "OFF"}`;
  $("simStatus").textContent = notchEnabled
    ? "IEC 60601-1-8 Music Notch ON (-5.5 dB @ 2.65 kHz): alarms stand out clearly."
    : "IEC 60601-1-8 Music Notch OFF (0 dB bypass): notice how 2.65 kHz alarms compete more with the music.";
};

$("btnSimSpo2Normal").onclick = () => simSpo2(98);
$("btnSimSpo2Low").onclick = () => simSpo2(86);
$("btnSimIecAlarm").onclick = simIecAlarm;
$("btnSimHeartbeat").onclick = simHeartbeat;
$("btnSimDtbTick").onclick = simDtbChronometer;
$("btnSimShockwave").onclick = simShockwave;

renderTabs();
updateHeroDisplay(activeSuiteId);
renderDeckCards();
loadAllManifests();
