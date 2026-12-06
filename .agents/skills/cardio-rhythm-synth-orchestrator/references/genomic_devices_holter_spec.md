# CardioSynth v3.0 — Genomics, 15 Cardiac Devices, 24h Holter & Federated MCP Spec

## 1. Four-Timescale Biological-to-Musical Hierarchy

| Timescale | Biological Modality | Musical Role | Primary Parameters |
|---|---|---|---|
| **Timeless DNA** | Genomic Strains (Human genes & viral strains) | Tonal DNA, tuning, structural mutation | Dinucleotide pitch-class sets, GC% spectral brightness, codon rhythm masks, phenotype overrides (`QTc`, `DT`, AV block) |
| **Hours to Days** | 24-Hour Holter Monitor | Symphonic macro-form & circadian dynamics | 6 circadian movements, sleep/wake HR & RMSSD arcs, paroxysmal episode triggers |
| **Beat-to-Beat** | ECG + Doppler Echo + PCG (Tracks 1-6) | Polyrhythmic groove, HRV swing, stereo blood flow | `f_d = 2*f0*v*cos(theta)/c`, Reynolds Filter `Q(Re)`, mitral DT decay, IVRT pocket, `R-S1` EMD |
| **Milliseconds** | 15 Cath-Lab & Implantable Devices (Tracks 7-8) | Electronic percussion, risers, mechanical drones | Burr RPM droop, 1 Hz IVL bursts, capacitor charge sweep, MagLev artificial pulse, bileaflet clicks |

## 2. Procedural Device Synthesis Recipes (Tracks 7 & 8)

- **Track 7 (Interventional Cath-Lab & EP)**:
  - `rotablator`: 140k-180k RPM (2.33-3.0 kHz) diamond burr whine + >5,000 RPM pitch droop & calcified scrape on plaque contact.
  - `shockwave_ivl`: 1 Hz 10-pulse ~50 atm acoustic lithotripsy burst (sub-ms cavitation click + calcium ring + sub punch).
  - `balloon_indeflator`: PTCA ratchet ticks stepping 2-18 atm + hydraulic hiss + vacuum deflation sweep.
  - `stent_deploy`: Metallic stent lattice spring pings (2.1-5.1 kHz modal resonance).
  - `pacemaker_spike`: 0.6 ms razor-sharp pacing impulse ahead of P/QRS.
  - `icd_shock`: Exponential capacitor charge whine (420->3200 Hz) + pause + biphasic shock drop.
  - `rf_ablation` / `cryo_ablation` / `pfa_ablation`: Thermal impedance crackle / pressurized N2O freeze hiss / high-voltage microsecond pulse arpeggio.
  - `pulse_ox_spo2`: Clinical sine beacon pitched directly by SpO2 (100% ~662 Hz, dropping ~11.5 Hz per % desaturation).
- **Track 8 (Mechanical Circulatory Support & Prosthetic Valves)**:
  - `lvad_heartmate3`: 5,400 RPM (90 Hz) continuous-flow MagLev drone + speed modulation artificial pulse every 2.0 s.
  - `impella_pump`: 42,000 RPM (700 Hz) microaxial ventricular assist hum.
  - `iabp_shuttle`: Pneumatic helium diastolic counterpulsation (1:1 / 1:2 / 1:3) inflating right after `S2`.
  - `ecmo_circuit`: Centrifugal pump 62 Hz hum + membrane oxygenator stereo gas sweep.
  - `mechanical_valve`: Crisp 3.1-4.4 kHz metallic bileaflet closing double-click.

## 3. Federated MCP Architecture

- `cardio-rhythm-synth` (local FastMCP stdio): 13 tools covering genomics, 10 arrhythmias, MIT-BIH/EPHNOGRAM WFDB, 15 devices, 24h Holter, WAV/OSC/MPE/Strudel export, and 7-gate QA.
- `biomcp-genomics`: Optional upstream biomedical MCP for fetching live NCBI/ClinVar cardiac gene variants and viral FASTA strings.
- `faustbrowser-dsp`: Optional GRAME Faust MCP for compiling browser-side physical-modeling waveguides and metallic valves.
- `filesystem-studio`: Scoped workspace access to `./cardio_suite_out`, `./data`, and `./samples`.
