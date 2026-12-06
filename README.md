# CardioSynth Studio v7.0

[![License: MIT](https://img.shields.io/badge/License-MIT-46c3e1.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](pyproject.toml)
[![MCP Servers](https://img.shields.io/badge/FastMCP-4%20Scoped%20Servers%20%7C%2036%20Tools-8de6b3.svg)](mcp_config.json)
[![Audio QA](https://img.shields.io/badge/Psychoacoustic%20QA-10%2F10%20Gates-f59b5a.svg)](scripts/psychoacoustic_qa.py)

**An open-source, 9-track generative music synthesis studio driven by real cardiac physiology, cardiothoracic surgery, 20-tone protein genomics, open-source cardiac DICOM imaging, live wearables, and pro-studio neural/spatial audio—built to orchestrate and showcase pieces with Google Antigravity IDE (Orchestrator Neon High).**

> **Non-Diagnostic & Biometric Privacy Notice:** CardioSynth Studio is strictly for creative composition, algorithmic sound design, and educational auditory display—**not** clinical diagnosis, patient monitoring, or SaMD. All personal wearable ECG/RR streams and DICOMs process locally with HIPAA Safe Harbor `uuid4()` anonymization and fail-closed DICOM PS3.15 ultrasound pixel banner redaction.

---

## Featured Showcase Pieces (Included in This Repo!)

| Piece | Genome & Rhythm | Seed / Dur | SHA-256 Piece Fingerprint | 10-Gate Psychoacoustic QA | 4-Axis Aesthetics (PQ / PC / CE / CU) |
|---|---|---|---|---|---|
| **[Suite No. 2: MYH7 Hypertrophic Vortex & Shockwave Resolution](showcase/piece_02_myh7_vortex/SHOWCASE_PIECE.md)** | `MYH7_HCM` + `atrial_fibrillation` | `777` / `24.0s` | `147c56bf34e8d27c93344afc2c47c7a19039665ca3c5ec777eab671a5ff83f2c` | **10/10 PASS** (`mosqito` ISO 532-1: `2.129 sones`, `0.917 acum`, `0.046 asper`, crest `16.05 dB`, peak `0.891`, `Re=3650 / Q=3.25`) | `8.583 / 8.027 / 7.140 / 7.861` (`is_outlier: false`) |
| **[Suite No. 1: KCNQ1 Dissociation & Cath-Lab Resolution](showcase/piece_01_kcnq1_cathlab/SHOWCASE_PIECE.md)** | `KCNQ1_LQT1` + `complete_av_block` | `2026` / `12.0s` | `703375e600b15d06e65c48587b9824499aaf3925baa3f4e24cb66ac60fa51941` | **10/10 PASS** (`43.314 sones` Bark fallback, `1.105 acum`, `0.781 asper`, crest `17.35 dB`, peak `0.7901`) | `8.600 / 7.331 / 6.886 / 7.743` (`is_outlier: false`) |

![Suite No. 2 MYH7 Hypertrophic Vortex Showcase](showcase/piece_02_myh7_vortex/showcase_visual.png)

![Waveform and Spectrogram Showcase](showcase/piece_01_kcnq1_cathlab/showcase_visual.png)

- **Listen locally:** Run `python scripts/serve_web_studio.py` and open `http://127.0.0.1:8080/showcase.html` (Showcase Pieces), `http://127.0.0.1:8080/or_studio.html` (Operating Theatre & Cath-Lab 10-Suite Stereo Studio & Golden Deck), or `http://127.0.0.1:8080/index.html` (Live AudioWorklet Studio).
- **Artifacts included:** `master_mix.wav`, 6 segregated stems, a dedicated **25–160 Hz SUBPAC vibrotactile haptic stem** (`stem_haptic_subpac.wav`), a procedural **1 Hz Shockwave IVL** cue, full **OSC 1.0 / MPE RP-53 / MIDI 2.0 UMP / Art-Net DMX** control bundles, and a verified **10/10 Psychoacoustic QA** report.

---

## Operating Theatre & Cath-Lab Stereo Suites (10 Modern OR-Safe 44.1 kHz Masters)

Composed via `web/or_studio.html` (`scripts/or_theatre_composer.py` & `scripts/kitchen_sink_or_tracks.py`) at **44.1 kHz 16-bit Stereo**, leveled to **`-16.0 LUFS`**, and carved with a **`-5.5 dB @ 2.65 kHz` (`Q=1.4`) IEC 60601-1-8 monitor alarm headroom notch** so patient alarms and surgical speech remain clear. **All 10 suites** include feature tags and 25–160 Hz **SUBPAC haptic stems (`stem_haptic_subpac.wav`)**, Suites 7–10 add full **Kitchen-Sink** clinical/genomic/DICOM/MIDI 2.0/Link/RAVE-DDSP/DMX control bundles (`control_bundle_kitchen_sink.json`), and the browser **OR Acoustic & Patient Monitor Simulator** features **22 live Web Audio cues** across Patient Monitors, Cath-Lab/MCS Devices, Cardiac Imaging & Hemodynamics, and Pharmacology FX. Also includes the live **Golden Anthem Tribute (`123 BPM · E Minor`)** 4-layer synth and local `.mp3`/`.wav`/`.mid` player.

| Suite | Style & Surgical Phase | Key / BPM | SHA-256 Piece Fingerprint | 8-Gate OR Safety & Zwicker QA | 4-Axis Aesthetics (PQ / PC / CE / CU) |
|---|---|---|---|---|---|
| **[OR Suite 1: Sterile Horizon](showcase/or_01_sterile_horizon/README_PIECE.md)** | Neo-Classical Ambient · Pre-Op Prep & Quiet Focus | `D Maj / Lydian` · `66` | `414b0da99ffcc7dd0080ac1754a549484689e848b98111cf851a990945f50400` | **8/8 PASS** (`-16.0 LUFS`, Diff `0.0797`, Corr `0.7782`, 2–4 kHz `0.83%`, `3.2 sones`, `0.012 asper`) | `8.306 / 6.046 / 6.098 / 7.202` |
| **[OR Suite 2: Laminar Flow](showcase/or_02_laminar_flow/README_PIECE.md)** | Organic Melodic Deep House · Main Operative Flow | `A Min / Dorian` · `104` | `c0fb454984334d4561e22292c28bbca78e7af21875c159429e1f2a7409f02c06` | **8/8 PASS** (`-16.0 LUFS`, Diff `0.0739`, Corr `0.8254`, 2–4 kHz `0.06%`, `2.468 sones`, `0.006 asper`) | `8.062 / 5.925 / 6.303 / 7.182` |
| **[OR Suite 3: Micro-Vascular Silk](showcase/or_03_microvascular_silk/README_PIECE.md)** | Velvet Lo-Fi Downtempo & Rhodes · Microsurgery | `F Major` · `74` | `2d5824496687acd9632973b65494aa26eefd6b0d8db3c56075d5c223a0f4c479` | **8/8 PASS** (`-16.0 LUFS`, Diff `0.0806`, Corr `0.7947`, 2–4 kHz `0.02%`, `2.429 sones`, `0.016 asper`) | `8.159 / 5.892 / 6.097 / 7.128` |
| **[OR Suite 4: Nordic Pulse](showcase/or_04_nordic_pulse/README_PIECE.md)** | Cinematic Synthwave & Cello Pad · Endurance | `C Min / Eb Maj` · `88` | `e52b22835609e0db4ec138bcc69c40c57b72c1427f2304ca9359fb658da3043d` | **8/8 PASS** (`-16.0 LUFS`, Diff `0.0812`, Corr `0.7940`, 2–4 kHz `0.00%`, `2.246 sones`, `0.006 asper`) | `8.137 / 5.967 / 6.187 / 7.162` |
| **[OR Suite 5: Golden Meridian](showcase/or_05_golden_meridian/README_PIECE.md)** | K-Pop-Inspired Synth-Pop · Closure & Uplift | `E Min / G Maj` · `123` | `3886a7a547282f07962c54369c648671ac1af75c4788c35d37f06d9f26ed4c1a` | **8/8 PASS** (`-16.0 LUFS`, Diff `0.0794`, Corr `0.8021`, 2–4 kHz `0.01%`, `2.561 sones`, `0.013 asper`) | `8.015 / 5.829 / 6.393 / 7.204` |
| **[OR Suite 6: Watchers of the Abyss (DTB 90 — For the Human Heart)](showcase/or_06_watchers_of_the_abyss/README_PIECE.md)** | Cinematic Orchestral-Electronic & 90-BPM Chronometer · Code STEMI / DTB < 90 min | `D Min → D Maj` · `90` | `7ef94b50514cf4df57d9738ba71af6675835539cc4f6e2a8d73dd7fa0f93f130` | **8/8 PASS** (`-16.0 LUFS`, Diff `0.1463`, Corr `0.3263`, 2–4 kHz `0.01%`, `1.891 sones`, `0.009 asper`) | `8.057 / 6.122 / 6.122 / 7.090` |
| **[OR Suite 7: Bypass Cathedral (5-Act CPB & 4D Flow)](showcase/or_07_cpb_bypass_cathedral/README_PIECE.md)** | Cinematic Choral-Electronic & CPB Macro-Arc · Open-Heart Cardiopulmonary Bypass (Sternotomy -> Cross-Clamp -> Rewarm -> Sinus Wean) | `G Min -> G Maj` · `72` | `5c577e52dddddc97577f489a67910048417407822d9e95572bd9f6edec1714ce` | **8/8 PASS** (`-16.0 LUFS`, Diff `0.1169`, Corr `0.5847`, 2–4 kHz ratio `0.0017`, `2.452 sones`, `0.005 asper`) | `8.338 / 6.234 / 6.231 / 7.284` |
| **[OR Suite 8: Calcified Labyrinth (Rotablator, IVL & FFR Dawn)](showcase/or_08_calcified_labyrinth/README_PIECE.md)** | Precision Cath-Lab Electronica & DICOM Wavetable · Complex Calcified Left-Main PCI & Atherectomy (Cath Lab) | `F# Min -> A Maj` · `112` | `007d633fa6c4e899bce9902b16eeacde0cf35468917b482e729284981caa2f82` | **8/8 PASS** (`-16.0 LUFS`, Diff `0.1018`, Corr `0.7072`, 2–4 kHz ratio `0.0001`, `2.277 sones`, `0.022 asper`) | `8.169 / 6.268 / 6.307 / 7.238` |
| **[OR Suite 9: Twin Hearts Protocol (Transplant & Maternal-Fetal)](showcase/or_09_twin_hearts_protocol/README_PIECE.md)** | Polyrhythmic Ambient-Orchestral & 17-Segment Choir · Bi-Atrial Heart Transplant & High-Risk Obstetric-Cardiac OR | `Eb Maj / C Dorian` · `80` | `bd6d193bd7c714ad0e6bd8c6f47699dbfe6177f5cd1ed0dfcdc019368d256895` | **8/8 PASS** (`-16.0 LUFS`, Diff `0.1305`, Corr `0.5227`, 2–4 kHz ratio `0.0005`, `2.173 sones`, `0.014 asper`) | `8.293 / 6.235 / 6.581 / 7.437` |
| **[OR Suite 10: Adenosine Horizon (SVT Reset & Epinephrine Dawn)](showcase/or_10_adenosine_horizon/README_PIECE.md)** | Kinetic EP-Lab Synthwave & Pharmacology FX Arc · EP Lab Ablation, Adenosine AV Reset & Pharmacologic Dawn | `B Min -> D Maj` · `132` | `1c51f5f87aa1cf7627dc21869e79c0f0aeb01f99eaf4d3fd805d7910ab478a5a` | **8/8 PASS** (`-16.0 LUFS`, Diff `0.1417`, Corr `0.4103`, 2–4 kHz ratio `0.0006`, `2.577 sones`, `0.011 asper`) | `8.325 / 6.548 / 6.566 / 7.445` |

---

## Architecture Highlights (v7.0 — All P0, P1, P2 & P3 Complete)

| Layer | Capabilities | Key Files |
|---|---|---|
| **Electrophysiology & Hemodynamics** | 10 synthetic arrhythmias (incl. Complete AV Block dual clocks & Torsades), PhysioNet MIT-BIH (`.atr`) & 8 kHz EPHNOGRAM Hilbert `S1`/`S2`, Doppler Reynolds Filter `Q(Re)` + PW aliasing wavefolding | `scripts/cardio_6track_engine.py` |
| **Cardiothoracic, Genomics & Holter** | 20-tone amino-acid vibrational protein scale, 25 procedural cath-lab/OR/MCS devices, 5-act CPB "Stopped Heart", Track 9 Ventilator/Capnography (`ETCO2`/PPV), PV-Loop XY vector synth, FFR/iFR, CARTO 3D, 4D Flow MRI, 17-Seg GLS, Transplant/MFCC, Adenosine/Valsalva FX, binary **ISHNE 1.0 & EDF+** Holters | `scripts/cardio_v3_extensions.py`<br>`scripts/cardio_v4_cardiothoracic.py`<br>`scripts/holter_binary_parser.py` |
| **Open-Source Cardiac DICOM** | License-audited catalog (CC0 Sunnybrook SCD, CC BY 4.0 NCI IDC NLST + DeepCAC2, STACOM 2011, Zenodo 4D Flow, MIT `pydicom` Waveform ECG), Enhanced Functional Groups, `YBR_FULL_422`->RGB, HTJ2K, `TID 1500/5200` SR, fail-closed PS3.15 US banner masking, local Orthanc PACS | `scripts/dicom_cardiac_extractor.py`<br>`docker-compose.yml` |
| **Pro Studio, Neural & Biophysical** | 64-bit **MIDI 2.0 UMP**, **Ableton Link + Link Audio**, **IRCAM RAVE (`NN.ar`) & `ddsp-realtime`** latent bridge, **openCARP & SimVascular** digital twin importers, **IEC 60601-1-8** auditory icons, **Faust `.dsp`** models, Rust **`nih-plug` CLAP/VST3** plugin scaffold | `scripts/p2_pro_studio_bridges.py`<br>`faust/` • `plugin_clap_vst3/`<br>`supercollider/cardio_rave_neural_addon.scd` |
| **Stage Visuals, Haptics & Aesthetics** | **25–160 Hz SUBPAC** haptic stem, **Art-Net 4 DMX512** stage lighting, **Hydra** WebGL visual sketch, **WebXR** 6DoF scene, **JackTrip/SonoBus** multi-heart ensembles, **10-gate Zwicker QA** & **4-axis Aesthetic scoring** | `scripts/p3_stage_haptics_aesthetics.py`<br>`scripts/psychoacoustic_qa.py`<br>`visuals/hydra_cardio_sketch.js` |
| **Live Studios & Packaging** | Unified **9-Track SuperCollider Qt Studio + ATK 3D FOA Binaural + 10-Stem `DiskOut`**, Zero-Drift **Web Audio 1.1 `AudioWorklet` + COOP/COEP `SharedArrayBuffer`**, Polar H10 BLE->LSL bridge, **Tauri v2** desktop config | `supercollider/cardio_9track_studio.scd`<br>`supercollider/cardio_atk_3d_spatial.scd`<br>`web/` • `desktop_tauri/tauri.conf.json` |
| **Hardened MCP & GitHub CI** | **4 Scoped OWASP `realpath`-sandboxed FastMCP servers** (10+7+11+8 = 36 tools, max 11/server), localhost Streamable HTTP + opt-in **OAuth 2.1**, GitHub Actions (`ruff`, `bandit`, `pip-audit`, **CycloneDX SBOM**, `pytest`) + **GitHub Pages** | `mcp_servers/` • `mcp_config.json`<br>`.github/workflows/` |

---

## Quick Start & Publishing to GitHub

```bash
# 1. Install core + visualization/dev dependencies
pip install -e ".[osc,psychoacoustics,dev]"

# 2. Launch the Zero-Drift Web Studio + Showcase Player locally
python scripts/serve_web_studio.py --port 8080
# Open http://127.0.0.1:8080/showcase.html  (Showcase Piece)
# Open http://127.0.0.1:8080/index.html     (Live AudioWorklet Studio)

# 3. Compose & publish your own Antigravity piece into showcase/
python scripts/publish_github_showcase.py \
  --title "Suite No. 2: MYH7 Hypertrophic Vortex" \
  --genome MYH7_HCM \
  --rhythm atrial_fibrillation \
  --seed 777 \
  --out-dir showcase/piece_02_myh7_vortex

# 4. Run full automated verification suite (v2.1 through v7.0)
pytest -v tests/

# 5. Push directly to GitHub (CI + GitHub Pages auto-deploy!)
git init && git add . && git commit -m "Initial CardioSynth Studio v7.0 showcase release"
git branch -M main && git remote add origin https://github.com/<your-username>/cardio-rhythm-synth-orchestrator.git
git push -u origin main
```

### Orchestrating New Pieces in Google Antigravity IDE (Neon High)
1. Open this repository in **Google Antigravity IDE**—`mcp_config.json` automatically wires all **4 scoped FastMCP servers** (`cardio-synth-core`, `cardio-dicom-prep`, `cardio-holter-live`, `cardio-pro-stage`).
2. Paste `references/antigravity_neon_master_prompt.md` into **Orchestrator (Neon High)** and ask it to compose a new suite, run `build_github_showcase_piece`, verify 10/10 QA gates, and update `web/showcase.html`.
