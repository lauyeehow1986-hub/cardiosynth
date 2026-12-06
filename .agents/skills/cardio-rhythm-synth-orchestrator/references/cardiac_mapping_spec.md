# Cardiac-to-Musical Signal Mapping Specification (v2.1 — PhysioNet WFDB + 6-Track Qt Studio)

## 1. Acoustic, Hemodynamic & Clinical Extraction Equations

### Doppler Audible Frequency Shift
$$f_d = \frac{2 f_0 v \cos\theta}{c}$$
with transmit frequency $f_0 = 2.5\text{ MHz}$, insonation angle $\theta = 15^\circ$, and soft-tissue sound speed $c = 1540\text{ m/s}$. Forward blood flow (mitral inflow) pans left (`-0.60`); reverse blood flow (aortic outflow) pans right (`+0.60`).

### Reynolds-Number Turbulence to Filter Q Control
Blood flow is laminar for $Re < 2000$, transitional for $2000 \le Re \le 3000$, and turbulent with vortices and Doppler spectral broadening for $Re > 3000$. Map Reynolds inversely to bandpass quality factor $Q$:
$$Q(Re) = \operatorname{clamp}\!\left(12.0 - \frac{Re - 1200}{280},\; 0.8,\; 12.0\right)$$
In SuperCollider (`BPF.ar` / `Resonz.ar`), reciprocal bandwidth is `rq = 1.0 / Q(Re)`. When aortic velocity exceeds the PW Doppler Nyquist threshold ($v > 2.2\text{ m/s}$), enable wavefolding (`alias_flag = 1`: `np.sin(filtered * 2.6)` offline; `Fold.ar` live in SuperCollider).

### PhysioNet Real-Signal Feature Extraction
- **MIT-BIH Arrhythmia (`mitdb`, 360 Hz + `.atr`)**:
  - `V`, `E`, `F`, `!` (ventricular ectopic/escape) -> wide QRS (`148 ms`), `2:5` inharmonic FM, lowered pitch (`-5 st`), weakened systolic Doppler.
  - `L`, `R` (bundle branch block) -> wide QRS (`132 ms`), `2:5` inharmonic FM.
  - `x` (non-conducted blocked P-wave) -> Track 2 atrial pluck with **no QRS**.
  - `(AFIB` rhythm regime -> mutes mitral A-wave (`a_vel = 0`), raises Markov temperature (`1.05`) and Reynolds estimate (`2750`).
  - `(AFL` rhythm regime -> emits 300 bpm atrial flutter F-wave subdivisions on Track 2.
  - ST deviation estimated per beat as $\text{median}(V_{J+60..90\text{ms}}) - \text{median}(V_{R-90..-50\text{ms}})$, driving Track 6 microtonal pad detune.
- **EPHNOGRAM Simultaneous ECG+PCG (`ephnogram/WFDB`, 8 kHz)**:
  - Polyphase downsampling (`resample_poly`) to 500 Hz (ECG) and 2000 Hz (PCG).
  - R-peak detection cascade: `neurokit2.ecg_peaks` -> `wfdb.processing.XQRS` -> zero-phase 5-18 Hz Butterworth + MWI `find_peaks`.
  - PCG `S1` (in `[R+15 ms, R+135 ms]`) and `S2` (in `[R+190 ms, R+min(460 ms, 0.58*RR)]`) extracted from zero-phase 25-140 Hz `sosfiltfilt` + Hilbert analytic envelope `abs(hilbert(pcg_fhs))`.
  - Real `R-S1` time directly sets electromechanical delay (EMD); real `S1-S2` duration sets Track 3 aortic systolic ejection duration.
  - 200-600 Hz systolic murmur RMS divided by 25-140 Hz heart-sound RMS drives live beat-by-beat Reynolds turbulence ($Re \in [1200, 4200]$) and Qt GUI Filter `Q` meter.

## 2. Six-Track Anti-Masking Allocation & 4-Stage SuperCollider Order of Execution

SuperCollider runs 4 ordered groups: `~grpSources` (Tracks 1-5) -> `~grpPad` (Track 6 reading sidechain bus `~busSC`) -> `~grpFx` (`FreeVerb2` + Master `Limiter`) -> `~grpRec` (7 sample-locked `DiskOut` recorders capturing pre-fader `~busT1`..`~busT6` + post-limiter bus `0`).

| Track | WAV Stem / SC SynthDef | Physiological Driver | Synthesis Engine | Primary Band | Pan |
|---|---|---|---|---|---|
| **Track 1** | `track1_ventricular_fm.wav` / `\cardioT1_VentricularFM` | ECG `QRS`/`PVC` + Width + Axis | 2-Op FM Pluck (`1:2` narrow; `2:5` wide) | 80–450 Hz | -0.15 |
| **Track 2** | `track2_atrial_ks.wav` / `\cardioT2_AtrialKS` + `\cardioT2_pNN50Sparkle` | ECG `P`/`F`/`x` + `pNN50` (>50 ms) | Karplus-Strong (`Pluck.ar`) + `PMOsc` Bell | 1.2–5.5 kHz | +0.30 |
| **Track 3** | `track3_systolic_doppler.wav` / `\cardioT3_SystolicDoppler` | Aortic $V_{\max}$/VTI + Reynolds $Q$ + Aliasing | Cascaded `BPF` (`rq=1/Q`) + `Fold.ar` | 600 Hz–3.2 kHz | +0.60 |
| **Track 4** | `track4_diastolic_doppler.wav` / `\cardioT4_DiastolicMitral` | Mitral `E`/`A` + DT Decay + IVRT | Dual-Formant `BPF` + `Resonz` Swell | 350 Hz–2.0 kHz | -0.60 |
| **Track 5** | `track5_pcg_valvular.wav` / `\cardioT5_PCGValve` | PCG `S1`/`S2` (real or modeled) | `XLine` Pitch-Drop Sub Resonator | 30–140 Hz | 0.00 |
| **Track 6** | `track6_autonomic_pad.wav` / `\cardioT6_AutonomicPad` | HRV Macro + `ST` + `QTc` | `Splay` `VarSaw` Pad + `Compander` SC | 180 Hz–1.8 kHz | Wide +/-0.85 |
