# OSC 1.0, MPE RP-53 & 6-Stem DiskOut Recording Reference (v2.1)

## 1. OSC 1.0 UDP Transport (Default `127.0.0.1:57120`)

All messages use 4-byte-aligned OSC 1.0 framing (`int32`, `float32`, ASCII address strings) and map 1:1 from `scripts/cardio_6track_engine.py` into `supercollider/cardio_6track_receiver.scd` (updating audio synths and the Qt GUI telemetry panel via `.defer`).

| OSC Address | Type Tags | Ordered Arguments | SuperCollider `OSCdef` Key | Audio + Qt GUI Action |
|---|---|---|---|---|
| `/cardio/hrv/macro` | `,ffffff` | `[sdnn_ms, rmssd_ms, pnn50_pct, sd1_ms, sd2_ms, sampen_proxy]` | `\cardioHRVMacro` | Updates `~kSdnn`..`~kSampEn` buses -> Track 6 filter/drift + Qt HRV Monitor (emitted every 8 beats on PhysioNet records) |
| `/cardio/ecg/qrs` | `,fffif` | `[rr_ms, qrs_ms, axis_deg, is_pvc, fm_ratio]` | `\cardioQRS` | Fires Track 1 FM Pluck, triggers Track 2B `pNN50` sparkle if `|dRR| > 50 ms`, evolves Track 6 chord every 4 beats, updates BPM readout |
| `/cardio/ecg/p_wave` | `,ffi` | `[velocity, duration_ms, midi_note]` | `\cardioPWave` | Fires Track 2A Karplus-Strong Pluck (including non-conducted `x` blocked P-waves from MIT-BIH and dissociated clocks) |
| `/cardio/ecg/st_t` | `,ffi` | `[st_dev_mv, qtc_ms, t_polarity]` | `\cardioStT` | Updates `~kStDev` (upper-voice microtonal roughness) & `~kQtcMs` + Qt ST/QTc readout |
| `/cardio/doppler/aortic` | `,fffffi` | `[emd_ms, vel_ms, vti_cm, doppler_hz, filter_q, alias_flag]` | `\cardioDopplerAortic` | Fires Track 3 Systolic Doppler (`rq=1/filter_q`, `Fold.ar` wavefold if `alias_flag==1`), updates Qt Reynolds meter, EMD, and Aliasing badge |
| `/cardio/doppler/mitral` | `,fffff` | `[ivrt_ms, vel_ms, dt_ms, ea_ratio, filter_q]` | `\cardioDopplerMitral` | Fires Track 4 Diastolic Mitral E/A formant swell (decay scaled by `dt_ms`) |
| `/cardio/doppler/turbulence` | `,fff` | `[reynolds, filter_q, spectral_bw_hz]` | `\cardioTurbulence` | Pushes exact beat-level Reynolds number (e.g., EPHNOGRAM 200-600 Hz murmur turbulence) to Qt Reynolds meter & `~kFilterQ` |
| `/cardio/pcg/valve` | `,iff` | `[valve_id (1=S1, 2=S2), center_hz, gain]` | `\cardioPCGValve` | Fires Track 5 PCG Sub Resonator (real measured S1/S2 Hz & gains on EPHNOGRAM) + feeds sidechain bus `~busSC` |

## 2. Synchronized 6-Stem `DiskOut` Session Layout
Clicking **Record 6 Stems** in the Qt GUI creates `Platform.recordingsDir +/+ "CardioSynth_<YYMMDD_HHMMSS>/"` containing 7 sample-locked stereo WAV files (`int24`, `float`, or `int16`) launched and stopped in atomic `s.makeBundle` frames:
1. `01_track1_ventricular_fm.wav` (pre-fader `~busT1`)
2. `02_track2_atrial_ks.wav` (pre-fader `~busT2`)
3. `03_track3_systolic_doppler.wav` (pre-fader `~busT3`)
4. `04_track4_diastolic_doppler.wav` (pre-fader `~busT4`)
5. `05_track5_pcg_valvular.wav` (pre-fader `~busT5`)
6. `06_track6_autonomic_pad.wav` (pre-fader sidechained `~busT6`)
7. `07_master_mix.wav` (post-limiter bus `0` reference mix)

## 3. MPE RP-53 Voice Allocation
- **Lower Zone Master Channel**: Channel 1.
- **Member Channels**: Channels 2–15 round-robin per QRS event.
- **Per-Note Pitch Bend**: `+/-48` semitones (Torsades helical axis & ST detune).
- **Per-Note Slide (`CC #74`)**: `16..127` scaled to Reynolds turbulence brightness.
- **Per-Note Channel Pressure**: Maps ventricular beat energy.
