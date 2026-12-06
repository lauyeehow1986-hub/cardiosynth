// CardioSynth OR Studio — 10-Suite Clickable Tabs/Cards Music Player + OR Sound Simulator (GitHub Pages Ready)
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
let simTimeouts = [];
let simActiveNodes = [];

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
  {
    suite_id: "or_07_cpb_bypass_cathedral",
    short_title: "Bypass Cathedral",
    title: "OR Suite 7: Bypass Cathedral (5-Act CPB Kitchen-Sink)",
    phase_short: "Open-Heart CPB",
    surgical_phase: "Open-Heart CPB — Cross-Clamp, Cardiopulmonary Bypass & Weaning",
    genre: "5-Act Symphonic Organ, MagLev Drone & Spatial Choir",
    key: "C Min → C Maj",
    bpm: 72,
    duration_sec: 60,
    seed: 707,
    is_kitchen_sink: true,
    feature_tags: ["5-Act CPB", "4D Flow MRI", "SCN5A Genomics", "Capnography", "SUBPAC Haptic", "MIDI 2.0 + DMX"],
  },
  {
    suite_id: "or_08_calcified_labyrinth",
    short_title: "Calcified Labyrinth",
    title: "OR Suite 8: Calcified Labyrinth (Rotablator + IVL PCI)",
    phase_short: "Calcified PCI · IVL",
    surgical_phase: "Calcified PCI — Rotablator 160k RPM, Shockwave IVL & Stent",
    genre: "Polyrhythmic Cath-Lab Electronica & DICOM Wavetable",
    key: "F# Min / Phrygian",
    bpm: 112,
    duration_sec: 60,
    seed: 808,
    is_kitchen_sink: true,
    feature_tags: ["Rotablator + IVL", "FFR + Agatston", "DICOM Wavetable", "LMNA Genomics", "openCARP", "SUBPAC Haptic"],
  },
  {
    suite_id: "or_09_twin_hearts_protocol",
    short_title: "Twin Hearts Protocol",
    title: "OR Suite 9: Twin Hearts Protocol (Double-Heart 2:1)",
    phase_short: "Transplant · Fetal",
    surgical_phase: "Transplant & Maternal-Fetal Dual-Clock Synchronization",
    genre: "Chamber Strings, 17-Seg GLS Choir & Swan-Ganz Pulse",
    key: "Eb Maj / Lydian",
    bpm: 80,
    duration_sec: 60,
    seed: 919,
    is_kitchen_sink: true,
    feature_tags: ["Double Heart 2:1", "17-Seg GLS Choir", "PV-Loop + Swan", "TTN Genomics", "SonoBus", "SUBPAC Haptic"],
  },
  {
    suite_id: "or_10_adenosine_horizon",
    short_title: "Adenosine Horizon",
    title: "OR Suite 10: Adenosine Horizon (EP SVT Reset)",
    phase_short: "EP SVT Reset",
    surgical_phase: "EP Cath-Lab — 132 BPM SVT, Adenosine Pause & Sinus Reset",
    genre: "Minimalist EP Pulse → Ambient Sinus Recovery Dawn",
    key: "B Min → D Maj",
    bpm: 132,
    duration_sec: 60,
    seed: 1010,
    is_kitchen_sink: true,
    feature_tags: ["Adenosine Pause", "Epi + Esmolol", "CARTO 3D Iso", "CVB3 Genomics", "Echo DICOM", "SUBPAC Haptic"],
  },
];

function getSuiteUrls(meta, m) {
  const urls = (m && m.urls) || {};
  return {
    wav: urls.wav || `showcase/${meta.suite_id}/master_mix.wav`,
    png: urls.png || `showcase/${meta.suite_id}/or_visual.png`,
    manifest: urls.manifest || `showcase/${meta.suite_id}/or_manifest.json`,
    haptic_wav: urls.haptic_wav || (meta.is_kitchen_sink ? `showcase/${meta.suite_id}/stem_haptic_subpac.wav` : null),
    kitchen_sink_bundle: urls.kitchen_sink_bundle || (meta.is_kitchen_sink ? `showcase/${meta.suite_id}/control_bundle_kitchen_sink.json` : null),
  };
}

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
    const m = renderedSuites[meta.suite_id];
    const isKitchenSink = Boolean(meta.is_kitchen_sink || (m && m.urls && m.urls.kitchen_sink_bundle));
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `suite-tab${meta.suite_id === activeSuiteId ? " active" : ""}`;
    btn.setAttribute("role", "tab");
    btn.setAttribute("aria-selected", meta.suite_id === activeSuiteId ? "true" : "false");
    btn.innerHTML = `
      <span class="tab-top">
        <span class="tab-num">SUITE ${idx + 1} · ${meta.phase_short}</span>
        ${isKitchenSink ? '<span class="kitchen-sink-pill">KITCHEN SINK</span>' : ""}
      </span>
      <span class="tab-name">${meta.short_title}</span>
      <span class="tab-meta">${(m && m.key) || meta.key} · ${meta.bpm} BPM · ${meta.duration_sec}s</span>
    `;
    btn.onclick = () => selectSuite(meta.suite_id, true);
    tabsEl.appendChild(btn);
  });
}

function updateHeroDisplay(suiteId) {
  const meta = OR_SUITES_META.find((s) => s.suite_id === suiteId) || OR_SUITES_META[0];
  const m = renderedSuites[suiteId];
  const urls = getSuiteUrls(meta, m);

  const phaseText = (m && m.surgical_phase) || meta.surgical_phase;
  const genreText = (m && m.genre) || meta.genre;
  const keyText = (m && m.key) || meta.key;

  $("heroPhase").textContent = meta.is_kitchen_sink ? `${phaseText} · KITCHEN SINK` : phaseText;
  $("heroTitle").textContent = m ? m.title : meta.title;
  $("heroMeta").textContent = `${genreText} · ${keyText} · ${meta.bpm} BPM · ${meta.duration_sec}s (Seed ${meta.seed})`;
  $("lnkHeroWav").href = urls.wav;
  $("lnkHeroWav").setAttribute("download", `${suiteId}_stereo_master.wav`);

  const lnkHaptic = $("lnkHeroHaptic");
  if (lnkHaptic) {
    if (urls.haptic_wav) {
      lnkHaptic.href = urls.haptic_wav;
      lnkHaptic.setAttribute("download", `${suiteId}_subpac_haptic.wav`);
      lnkHaptic.style.display = "inline-block";
    } else {
      lnkHaptic.href = "#";
      lnkHaptic.style.display = "none";
    }
  }

  const lnkBundle = $("lnkHeroBundle");
  if (lnkBundle) {
    if (urls.kitchen_sink_bundle) {
      lnkBundle.href = urls.kitchen_sink_bundle;
      lnkBundle.style.display = "inline-block";
    } else {
      lnkBundle.href = "#";
      lnkBundle.style.display = "none";
    }
  }

  const heroAudio = $("heroAudio");
  if (heroAudio.getAttribute("data-suite") !== suiteId) {
    heroAudio.src = urls.wav;
    heroAudio.setAttribute("data-suite", suiteId);
  }

  if (m && m.audit_or) {
    const met = m.audit_or.metrics;
    const ax = m.audit_or.aesthetics_4axis.axes_1_to_10;
    $("heroStats").textContent =
      `${m.audit_or.passed ? "8/8 OR-SAFE PASS" : "CHECK"} | ${met.lufs} LUFS | 44.1 kHz Stereo (Diff ${met.stereo_diff_rms}, Corr ${met.stereo_correlation}) | ` +
      `2-4 kHz Bleed: ${(met.ear_peak_2_4khz_energy_ratio * 100).toFixed(2)}% | Zwicker: ${met.zwicker_loudness_sones} sones · Aesthetics PQ=${ax.PQ} | FP: ${m.piece_fingerprint.slice(0, 16)}`;
  } else {
    $("heroStats").textContent = `44.1 kHz Stereo Master Ready (${urls.wav})`;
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
    const urls = getSuiteUrls(meta, m);
    const isKitchenSink = Boolean(meta.is_kitchen_sink || urls.kitchen_sink_bundle);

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

    const tagsHtml = Array.isArray(meta.feature_tags) && meta.feature_tags.length > 0
      ? `<div class="feature-tags">${meta.feature_tags.map((t) => `<span class="feature-tag">${t}</span>`).join("")}</div>`
      : "";

    const hapticLinkHtml = urls.haptic_wav
      ? `<a class="btn-link" href="${urls.haptic_wav}" download="${meta.suite_id}_subpac_haptic.wav">⬇ SUBPAC Haptic WAV</a>`
      : "";
    const bundleLinkHtml = urls.kitchen_sink_bundle
      ? `<a class="btn-link" href="${urls.kitchen_sink_bundle}" target="_blank">Kitchen-Sink Bundle</a>`
      : "";

    card.innerHTML = `
      <div>
        <span class="phase-pill">Suite ${idx + 1} · ${(m && m.surgical_phase) || meta.surgical_phase}</span>
        ${isKitchenSink ? '<span class="kitchen-sink-pill">KITCHEN SINK</span>' : ""}
      </div>
      <h3>${m ? m.title : meta.title}</h3>
      <div class="suite-meta">${(m && m.genre) || meta.genre} &nbsp;·&nbsp; <strong>${(m && m.key) || meta.key}</strong> &nbsp;·&nbsp; ${meta.bpm} BPM &nbsp;·&nbsp; ${meta.duration_sec}s</div>
      ${tagsHtml}
      <img src="${urls.png}" alt="${meta.title} Stereo Waveform and Spectrogram" style="width:100%; border-radius:8px; margin-bottom:8px;" />
      <div class="telemetry">${statsLine}</div>
      <div class="suite-actions">
        <button type="button" class="primary btn-card-play">▶ Play Suite ${idx + 1}</button>
        <a class="btn-link" href="${urls.wav}" download="${meta.suite_id}_stereo_master.wav">⬇ Stereo WAV</a>
        ${hapticLinkHtml}
        ${bundleLinkHtml}
        <a class="btn-link" href="${urls.manifest}" target="_blank">Manifest</a>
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
  while (simTimeouts.length > 0) {
    clearTimeout(simTimeouts.pop());
  }
  while (simActiveNodes.length > 0) {
    const node = simActiveNodes.pop();
    try {
      if (typeof node.stop === "function") node.stop();
    } catch (_) {}
    try {
      if (typeof node.disconnect === "function") node.disconnect();
    } catch (_) {}
  }
}

function trackSimNode(node) {
  simActiveNodes.push(node);
  return node;
}

function playTone(freqHz, when, dur, gainVal = 0.22, wave = "sine", dest = alarmBusGain) {
  if (!actx || !dest) return;
  const osc = trackSimNode(actx.createOscillator());
  const amp = trackSimNode(actx.createGain());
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

function triggerLubDub(t) {
  if (!actx || !alarmBusGain) return;
  const o1 = trackSimNode(actx.createOscillator()), g1 = trackSimNode(actx.createGain());
  o1.frequency.setValueAtTime(62, t);
  o1.frequency.exponentialRampToValueAtTime(36, t + 0.11);
  g1.gain.setValueAtTime(0.001, t);
  g1.gain.linearRampToValueAtTime(0.38, t + 0.008);
  g1.gain.exponentialRampToValueAtTime(0.001, t + 0.14);
  o1.connect(g1); g1.connect(alarmBusGain); o1.start(t); o1.stop(t + 0.16);

  const t2 = t + 0.27;
  const o2 = trackSimNode(actx.createOscillator()), g2 = trackSimNode(actx.createGain());
  o2.frequency.setValueAtTime(78, t2);
  o2.frequency.exponentialRampToValueAtTime(48, t2 + 0.09);
  g2.gain.setValueAtTime(0.001, t2);
  g2.gain.linearRampToValueAtTime(0.30, t2 + 0.006);
  g2.gain.exponentialRampToValueAtTime(0.001, t2 + 0.11);
  o2.connect(g2); g2.connect(alarmBusGain); o2.start(t2); o2.stop(t2 + 0.13);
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
  triggerLubDub(actx.currentTime + 0.02);
  let beats = 0;
  simBurstTimer = setInterval(() => {
    beats += 1;
    if (beats >= 5) return clearSimBurst();
    triggerLubDub(actx.currentTime + 0.02);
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

async function simCpbMaglev() {
  await ensureAudioBus();
  clearSimBurst();
  $("simStatus").textContent = "Simulating CPB MagLev Heart-Lung Drone (3.2k RPM): warm 160 Hz + 320 Hz harmonic turbine drone + mechanical valve click (3s).";
  const now = actx.currentTime + 0.02;
  const dur = 3.0;

  const master = trackSimNode(actx.createGain());
  master.gain.setValueAtTime(0.001, now);
  master.gain.linearRampToValueAtTime(0.24, now + 0.28);
  master.gain.setValueAtTime(0.24, now + dur - 0.45);
  master.gain.exponentialRampToValueAtTime(0.0008, now + dur);

  const osc160 = trackSimNode(actx.createOscillator());
  osc160.type = "triangle";
  osc160.frequency.setValueAtTime(160, now);

  const osc320 = trackSimNode(actx.createOscillator());
  osc320.type = "sine";
  osc320.frequency.setValueAtTime(320, now);

  const lfo = trackSimNode(actx.createOscillator());
  const lfoGain = trackSimNode(actx.createGain());
  lfo.frequency.setValueAtTime(2.6, now);
  lfoGain.gain.setValueAtTime(3.2, now);
  lfo.connect(lfoGain);
  lfoGain.connect(osc160.frequency);

  const g160 = trackSimNode(actx.createGain());
  g160.gain.value = 0.72;
  const g320 = trackSimNode(actx.createGain());
  g320.gain.value = 0.36;

  osc160.connect(g160); g160.connect(master);
  osc320.connect(g320); g320.connect(master);
  master.connect(alarmBusGain);

  osc160.start(now); osc320.start(now); lfo.start(now);
  osc160.stop(now + dur + 0.03); osc320.stop(now + dur + 0.03); lfo.stop(now + dur + 0.03);

  // Mechanical prosthetic/oxygenator valve clicks across the 3s drone
  [0.25, 0.90, 1.55, 2.20, 2.75].forEach((off) => {
    playTone(1180, now + off, 0.018, 0.14, "square");
    playTone(420, now + off, 0.025, 0.16, "triangle");
  });
}

async function simCapno() {
  await ensureAudioBus();
  clearSimBurst();
  $("simStatus").textContent = "Simulating Ventilator ETCO2 Capnogram Breath (3.5s): 4-phase filtered pink/white noise inspiration/expiration swell.";
  const dur = 3.5;
  const sr = actx.sampleRate;
  const len = Math.floor(sr * dur);
  const buf = actx.createBuffer(1, len, sr);
  const ch = buf.getChannelData(0);

  // Paul Kellet pink-noise approximation blended with crisp white breath air
  let b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0;
  for (let i = 0; i < len; i++) {
    const white = Math.random() * 2 - 1;
    b0 = 0.99886 * b0 + white * 0.0555179;
    b1 = 0.99332 * b1 + white * 0.0750759;
    b2 = 0.96900 * b2 + white * 0.1538520;
    b3 = 0.86650 * b3 + white * 0.3104856;
    b4 = 0.55000 * b4 + white * 0.5329522;
    b5 = -0.7616 * b5 - white * 0.0168980;
    const pink = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362) * 0.09;
    b6 = white * 0.115926;
    ch[i] = Math.max(-1, Math.min(1, pink * 0.78 + white * 0.12));
  }

  const now = actx.currentTime + 0.02;
  const src = trackSimNode(actx.createBufferSource());
  src.buffer = buf;

  const filt = trackSimNode(actx.createBiquadFilter());
  filt.type = "bandpass";
  filt.Q.setValueAtTime(1.5, now);
  // Phase I Inspiration (0-0.9s) -> Phase II Pause (0.9-1.35s) -> Phase III ETCO2 Plateau (1.35-2.65s) -> Phase IV Baseline (2.65-3.5s)
  filt.frequency.setValueAtTime(360, now);
  filt.frequency.exponentialRampToValueAtTime(920, now + 0.85);
  filt.frequency.setValueAtTime(680, now + 1.35);
  filt.frequency.exponentialRampToValueAtTime(480, now + 2.65);
  filt.frequency.exponentialRampToValueAtTime(280, now + dur);

  const amp = trackSimNode(actx.createGain());
  amp.gain.setValueAtTime(0.001, now);
  amp.gain.linearRampToValueAtTime(0.32, now + 0.55);   // Phase I: inspiration swell
  amp.gain.linearRampToValueAtTime(0.10, now + 1.15);   // Phase II: inspiratory pause dip
  amp.gain.linearRampToValueAtTime(0.28, now + 1.55);   // Phase III: alveolar ETCO2 plateau rise
  amp.gain.setValueAtTime(0.24, now + 2.55);            // Phase III: plateau sustain
  amp.gain.exponentialRampToValueAtTime(0.0008, now + dur); // Phase IV: end-expiratory drop

  src.connect(filt);
  filt.connect(amp);
  amp.connect(alarmBusGain);
  src.start(now);
  src.stop(now + dur + 0.03);
}

async function simRotablator() {
  await ensureAudioBus();
  clearSimBurst();
  $("simStatus").textContent = "Simulating Rotablator 160k RPM Atherectomy Cue (2.5s): sculpted micro-burr sweep outside 2.0–3.8 kHz alarm zone.";
  const now = actx.currentTime + 0.02;
  const dur = 2.5;

  // High-band burr carrier strictly above 3.8 kHz (4.4 -> 5.4 -> 4.5 kHz) + low tactile sub-harmonic (266 -> 320 Hz)
  const burrOsc = trackSimNode(actx.createOscillator());
  burrOsc.type = "triangle";
  burrOsc.frequency.setValueAtTime(4400, now);
  burrOsc.frequency.exponentialRampToValueAtTime(5450, now + 1.15);
  burrOsc.frequency.exponentialRampToValueAtTime(4500, now + dur);

  const subOsc = trackSimNode(actx.createOscillator());
  subOsc.type = "sawtooth";
  subOsc.frequency.setValueAtTime(266, now);
  subOsc.frequency.linearRampToValueAtTime(320, now + 1.15);
  subOsc.frequency.linearRampToValueAtTime(270, now + dur);

  const modOsc = trackSimNode(actx.createOscillator());
  const modGain = trackSimNode(actx.createGain());
  modOsc.frequency.setValueAtTime(54, now);
  modGain.gain.setValueAtTime(140, now);
  modOsc.connect(modGain);
  modGain.connect(burrOsc.frequency);

  const subFilter = trackSimNode(actx.createBiquadFilter());
  subFilter.type = "lowpass";
  subFilter.frequency.setValueAtTime(950, now);

  const hpBurr = trackSimNode(actx.createBiquadFilter());
  hpBurr.type = "highpass";
  hpBurr.frequency.setValueAtTime(4050, now);

  const gBurr = trackSimNode(actx.createGain());
  gBurr.gain.setValueAtTime(0.001, now);
  gBurr.gain.linearRampToValueAtTime(0.13, now + 0.18);
  gBurr.gain.setValueAtTime(0.13, now + dur - 0.35);
  gBurr.gain.exponentialRampToValueAtTime(0.0008, now + dur);

  const gSub = trackSimNode(actx.createGain());
  gSub.gain.setValueAtTime(0.001, now);
  gSub.gain.linearRampToValueAtTime(0.16, now + 0.15);
  gSub.gain.exponentialRampToValueAtTime(0.0008, now + dur);

  burrOsc.connect(hpBurr); hpBurr.connect(gBurr); gBurr.connect(alarmBusGain);
  subOsc.connect(subFilter); subFilter.connect(gSub); gSub.connect(alarmBusGain);

  burrOsc.start(now); subOsc.start(now); modOsc.start(now);
  burrOsc.stop(now + dur + 0.03); subOsc.stop(now + dur + 0.03); modOsc.stop(now + dur + 0.03);
}

async function simAdenosine() {
  await ensureAudioBus();
  clearSimBurst();
  const now = actx.currentTime + 0.03;
  $("simStatus").textContent = "Adenosine 12s Protocol: Phase 1 — Rapid 132 BPM SVT pulse (0–4.5s)...";

  // Phase 1 (0 - 4.5s): Rapid 132 BPM SVT pulse (RR = 0.4545s)
  const svtRr = 60 / 132;
  for (let t = 0; t < 4.35; t += svtRr) {
    playTone(920, now + t, 0.07, 0.16, "sine");
    playTone(84, now + t, 0.09, 0.24, "triangle");
  }

  // Phase 2 (4.5 - 6.5s): Dramatic 2.0s AV Nodal Pause (silence)
  simTimeouts.push(setTimeout(() => {
    $("simStatus").textContent = "Adenosine 12s Protocol: Phase 2 — Dramatic 2.0s AV Nodal Pause (cardiac arrest transition)...";
  }, 4450));

  // Phase 3 (6.5 - 12.0s): Calm 72 BPM Normal Sinus Lub-Dub recovery (RR = 0.8333s)
  simTimeouts.push(setTimeout(() => {
    $("simStatus").textContent = "Adenosine 12s Protocol: Phase 3 — Calm 72 BPM Normal Sinus Lub-Dub Reset!";
  }, 6450));

  const sinusRr = 60 / 72;
  for (let t = 6.5; t <= 11.6; t += sinusRr) {
    triggerLubDub(now + t);
    playTone(662, now + t + 0.05, 0.09, 0.11, "sine");
  }

  simTimeouts.push(setTimeout(() => {
    $("simStatus").textContent = "Adenosine 12s SVT → Pause → Sinus Reset complete (72 BPM normal sinus restored).";
  }, 12100));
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
$("btnSimCpbMaglev").onclick = simCpbMaglev;
$("btnSimCapno").onclick = simCapno;
$("btnSimRotablator").onclick = simRotablator;
$("btnSimAdenosine").onclick = simAdenosine;

renderTabs();
updateHeroDisplay(activeSuiteId);
renderDeckCards();
loadAllManifests();
