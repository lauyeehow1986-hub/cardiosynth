# CardioSynth v4.0 — Cardiothoracic, Hemodynamic, Spatial, Live-Hardware & Biometric Privacy Spec

## 1. Unified 9-Track Architecture (SuperCollider `cardio_9track_studio.scd` + Web AudioWorklet)

| Track | Stem WAV (DiskOut) | Biological / Device Driver | Synthesis Architecture |
|---|---|---|---|
| **T1** | `01_t1_ventricular_fm.wav` | ECG `QRS`/`PVC` + Width + Axis | 2-Op FM Pluck (`1:2` narrow / `2:5` wide) |
| **T2** | `02_t2_atrial_ks.wav` | ECG `P`/`F`/`x` + `pNN50` (>50 ms) | Karplus-Strong `Pluck.ar` + `PMOsc` Bell |
| **T3** | `03_t3_systolic_doppler.wav` | Aortic $V_{\max}$/VTI + Reynolds $Q$ + Aliasing | Cascaded `BPF` (`rq=1/Q`) + `Fold.ar` Wavefolder |
| **T4** | `04_t4_diastolic_mitral.wav` | Mitral `E`/`A` + DT Decay + IVRT Pocket | Dual-Formant `BPF` + `Resonz` Swell |
| **T5** | `05_t5_pcg_valvular.wav` | Phonocardiogram `S1`/`S2` (real Hilbert on EPHNOGRAM) | `XLine` Pitch-Drop Sub Resonator |
| **T6** | `06_t6_autonomic_pad.wav` | HRV Macro + `ST` + `QTc` | Wide `Splay` Pad + `Compander` Sidechain |
| **T7** | `07_t7_cathlab_or.wav` | 19 Cath-Lab, EP & Cardiothoracic OR Tools | Rotablator, Shockwave IVL, Balloon, Stent, Pacemaker, ICD, RF/Cryo/PFA, SpO2, Sternal/Oscillating Saw, Bovie, Suction, da Vinci, TAVR, MitraClip, WATCHMAN, Pericardial Rub |
| **T8** | `08_t8_mcs_cpb_valves.wav` | 6 MCS Pumps, CPB & Prosthetic Valves | LVAD HeartMate 3 (2s artificial pulse), Impella, IABP (`1:1`-`1:3`), VA-ECMO, CPB Heart-Lung Pump, Bileaflet Mechanical Valve |
| **T9** | `09_t9_vent_capnography.wav` | Mechanical Ventilation, PEEP, PPV (>13% LFO) & 4-Phase $\text{ETCO}_2$ | Normal, Shark-Fin Bronchospasm, Curare Cleft, Cardiogenic Oscillations, ROSC Surge |
| **Master** | `10_master_mix.wav` | Salience Director + DC 20 Hz + ISO 226 Dip + -1 dBFS Limiter | Sample-locked via atomic `s.makeBundle` |

## 2. New v4.0 Clinical & Engineering Capabilities

1. **Cardiopulmonary Bypass (CPB) 5-Act Arc**: Sternotomy/Cooling -> Aortic Cross-Clamp & Cardioplegic Asystole (Tracks 1-5 mute; Track 8 CPB drone dominates) -> Rewarming/De-airing -> Reperfusion VF + Shock -> Weaning Series/Parallel.
2. **Invasive Hemodynamics**: 4-phase **PV-Loop XY Vector Synthesis** ($E_{es}$ contractility, $E_a$ afterload, Frank-Starling stroke work), **Swan-Ganz PA Catheter Pullback** (RA `a-c-v` -> RV -> PA dicrotic notch -> PCWP), and **Coronary FFR/iFR Pullback** ($\text{FFR} \le 0.80$ / $\text{iFR} \le 0.89$ detune + CT Agatston calcium score).
3. **3D/4D Spatial & Strain Mapping**: **CARTO 3D LAT/Scar** Ambisonic azimuth trajectories, **4D Flow MRI** vorticity/helicity/WSS/TKE modulation, and **17-Segment LV GLS Bull's-Eye Choir** (normal $\le -18\%$, hypokinetic lag, akinetic silent, dyskinetic inverted).
4. **Unique Physiologies**: **Heart Transplant "Double Heart"** bi-atrial dissociation, **Maternal–Fetal Cardiac Coupling (MFCC)** 2:1 / 3:2 phase-locking, **PDA machinery murmur**, **Fontan passive respiratory flow**, **Pericardial triphasic friction rub**, and **Tamponade pulsus paradoxus**.
5. **Live Cardiac Pharmacology FX Rack**: **Adenosine** (12 s AV block breakdown -> sinus recovery), **Epinephrine**, **Esmolol**, and **4-Phase Valsalva** (AS quiets while HOCM LVOT intensifies).
6. **20-Tone Amino-Acid Vibrational Protein Scale**: Translates DNA codons to wild-type vs. mutated cardiac ion channel acoustic shifts.
7. **Binary Clinical Holters (`scripts/holter_binary_parser.py`)**: Real **ISHNE 1.0** (CRC-CCITT 512-byte header + 16-bit leads) and **EDF+** (annotation TALs) parsers + LTSTDB ST-episode scanner ($\ge 75\,\mu\text{V}$ for $\ge 30\text{ s}$).
8. **Live Wearable Hardware (`scripts/polar_lsl_bridge.py`)**: Polar H10 BLE (`bleak`) -> **Lab Streaming Layer (`pylsl`)** -> **64-bit NTP-timetagged OSC 1.0 `#bundle`** (50 ms lookahead) + SCG/BCG accelerometer hook.
9. **Biometric Privacy (`--privacy-anonymize`) & Perceptual QA (`scripts/psychoacoustic_ab_eval.py`)**: Morphological phase-jitter & UUID metadata stripping (PDPA/HIPAA/GDPR safeguard against ECG biometric re-identification) + automated Salience Director & blind A/B listening harness.
