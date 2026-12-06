#!/usr/bin/env python3
"""
CardioSynth Studio — Operating Theatre & Cath-Lab Kitchen-Sink Suites (7-10)
=============================================================================
Fuses CardioSynth's full clinical, genomic, DICOM, biophysical, MIDI 2.0,
Ableton Link, RAVE/DDSP, SUBPAC haptic, and Art-Net DMX/WebXR engines into
4 true-stereo 44.1 kHz 16-bit Operating Theatre & Cath-Lab suites:

  - or_07_cpb_bypass_cathedral : 5-Act CPB Macro-Arc & 4D Flow MRI (72 BPM, G Min -> G Maj)
  - or_08_calcified_labyrinth   : Rotablator, IVL, FFR Pullback & DICOM CT/MR (112 BPM, F# Min -> A Maj)
  - or_09_twin_hearts_protocol  : Bi-Atrial Transplant + 2:1 Maternal-Fetal + 17-Seg GLS Choir (80 BPM, Eb Maj / C Dorian)
  - or_10_adenosine_horizon     : EP SVT Adenosine Reset & Epinephrine Dawn + Echo DICOM (132 BPM, B Min -> D Maj)

Notice: Creative & educational auditory display only — not for clinical diagnosis.
"""

from __future__ import annotations

import csv
import math
import sys
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, sosfilt

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import cardio_6track_engine as eng           # noqa: E402
import cardio_v3_extensions as c3           # noqa: E402
import cardio_v4_cardiothoracic as c4       # noqa: E402
import dicom_cardiac_extractor as dce       # noqa: E402
import p2_pro_studio_bridges as p2          # noqa: E402
import p3_stage_haptics_aesthetics as p3    # noqa: E402


@lru_cache(maxsize=64)
def _cached_sos(order: int, cutoff: float | tuple[float, float], btype: str, fs: int) -> np.ndarray:
    return butter(order, cutoff, btype=btype, fs=fs, output="sos")


def _midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _add_panned(buf: np.ndarray, start: int, mono: np.ndarray, pan: float) -> None:
    if start >= buf.shape[1] or len(mono) == 0:
        return
    if start < 0:
        mono = mono[-start:]
        start = 0
    end = min(buf.shape[1], start + len(mono))
    if end <= start:
        return
    seg = mono[: end - start]
    angle = (max(-1.0, min(1.0, pan)) + 1.0) * (math.pi / 4.0)
    buf[0, start:end] += seg * math.cos(angle)
    buf[1, start:end] += seg * math.sin(angle)


def _sculpt_device_or_safe(
    sig: np.ndarray,
    sr: int,
    low_pass_hz: float = 1650.0,
    high_air_gain: float = 0.0,
    fade_sec: float = 0.04,
) -> np.ndarray:
    """
    Sculpt procedural device audio strictly outside the 2.0-3.8 kHz IEC 60601-1-8
    alarm band while smoothing harsh transients for OR anti-fatigue compliance.
    """
    if len(sig) < 32:
        return sig
    # Deep bandstop across 1.85-4.15 kHz so alarm band stays pristine
    lo_stop = round(min(1850.0, sr * 0.35), 1)
    hi_stop = round(min(4150.0, sr * 0.44), 1)
    notched = sosfilt(_cached_sos(3, (lo_stop, hi_stop), "bandstop", sr), sig.astype(np.float64))
    warm = sosfilt(_cached_sos(3, round(min(low_pass_hz, sr * 0.40), 1), "lowpass", sr), notched)
    out = warm
    if high_air_gain > 0.0 and sr >= 14000:
        air = sosfilt(_cached_sos(2, (4900.0, round(min(7400.0, sr * 0.44), 1)), "bandpass", sr), notched)
        out = out + air * float(high_air_gain)
    # Smooth edges to prevent transient clicks
    f_len = min(len(out) // 3, max(4, int(fade_sec * sr)))
    if f_len > 2:
        w = 0.5 * (1.0 - np.cos(math.pi * np.arange(f_len) / f_len))
        out[:f_len] *= w
        out[-f_len:] *= w[::-1]
    pk = float(np.max(np.abs(out)))
    if pk > 1e-9:
        out = out / pk
    return out


def _synth_wavetable_pad_stereo(
    wavetables: list[list[float]],
    length: int,
    sr: int,
    fundamental_hz: float,
    cutoff_hz: float = 1520.0,
    detune_ratio: float = 0.0022,
) -> tuple[np.ndarray, np.ndarray]:
    """Vectorized morphing stereo pad driven by extracted DICOM MRI/Echo wavetables."""
    tables = np.asarray(wavetables, dtype=np.float64)
    if tables.ndim == 1:
        tables = tables[np.newaxis, :]
    n_tabs, tab_len = tables.shape
    t = np.arange(length, dtype=np.float64) / sr

    morph_pos = (t / max(0.25, length / sr)) * max(1, n_tabs - 1)
    m0 = np.clip(np.floor(morph_pos).astype(int), 0, n_tabs - 1)
    m1 = np.clip(m0 + 1, 0, n_tabs - 1)
    mfrac = morph_pos - m0

    def _render_ch(freq: float) -> np.ndarray:
        ph = ((t * freq) % 1.0) * (tab_len - 1)
        i0 = np.floor(ph).astype(int)
        i1 = (i0 + 1) % tab_len
        frac = ph - i0
        sa = tables[m0, i0] * (1.0 - frac) + tables[m0, i1] * frac
        sb = tables[m1, i0] * (1.0 - frac) + tables[m1, i1] * frac
        # Blend fundamental + octave for warm body
        ph2 = ((t * (freq * 0.5)) % 1.0) * (tab_len - 1)
        j0 = np.floor(ph2).astype(int)
        j1 = (j0 + 1) % tab_len
        jfrac = ph2 - j0
        sub = tables[m0, j0] * (1.0 - jfrac) + tables[m0, j1] * jfrac
        return 0.62 * (sa * (1.0 - mfrac) + sb * mfrac) + 0.38 * sub

    l_raw = _render_ch(fundamental_hz * (1.0 - detune_ratio))
    r_raw = _render_ch(fundamental_hz * (1.0 + detune_ratio))

    atk = min(length // 3, int(0.60 * sr))
    rel = min(length // 3, int(0.80 * sr))
    env = np.ones(length, dtype=np.float64)
    if atk > 2:
        env[:atk] = 0.5 * (1.0 - np.cos(math.pi * np.arange(atk) / atk))
    if rel > 2:
        env[-rel:] = 0.5 * (1.0 + np.cos(math.pi * np.arange(rel) / rel))

    sos_lp = _cached_sos(2, round(min(cutoff_hz, sr * 0.40), 1), "lowpass", sr)
    l_f = sosfilt(sos_lp, l_raw * env)
    r_f = sosfilt(sos_lp, r_raw * env)
    pk = max(float(np.max(np.abs(l_f))), float(np.max(np.abs(r_f))), 1e-9)
    return (l_f / pk) * 0.55, (r_f / pk) * 0.55


def _voice_warm_pad(chord_midis: list[int], length: int, sr: int, cutoff_hz: float) -> tuple[np.ndarray, np.ndarray]:
    t = np.arange(length, dtype=np.float64) / sr
    atk = min(length // 3, int(0.45 * sr))
    rel = min(length // 3, int(0.65 * sr))
    env = np.ones(length, dtype=np.float64)
    if atk > 1:
        env[:atk] = 0.5 * (1.0 - np.cos(math.pi * np.arange(atk) / atk))
    if rel > 1:
        env[-rel:] = 0.5 * (1.0 + np.cos(math.pi * np.arange(rel) / rel))

    acc_l = np.zeros(length, dtype=np.float64)
    acc_r = np.zeros(length, dtype=np.float64)
    for idx, m in enumerate(chord_midis):
        f = _midi_to_hz(float(m))
        det_l = 1.0 - 0.0018 * ((idx % 2) + 1)
        det_r = 1.0 + 0.0019 * ((idx % 2) + 1)
        ph_l = 2.0 * math.pi * f * det_l * t
        ph_r = 2.0 * math.pi * f * det_r * t
        v_l = 0.65 * np.sin(ph_l) + 0.24 * np.sin(2.0 * ph_l) + 0.11 * np.sin(3.0 * ph_l)
        v_r = 0.65 * np.sin(ph_r) + 0.24 * np.sin(2.0 * ph_r) + 0.11 * np.sin(3.0 * ph_r)
        pan = -0.55 + 1.1 * (idx / max(1, len(chord_midis) - 1))
        ang = (pan + 1.0) * (math.pi / 4.0)
        acc_l += v_l * math.cos(ang) * 0.24
        acc_r += v_r * math.sin(ang) * 0.24

    sos_lp = _cached_sos(2, round(min(cutoff_hz, sr * 0.42), 1), "lowpass", sr)
    return sosfilt(sos_lp, acc_l * env), sosfilt(sos_lp, acc_r * env)


def _voice_choral_vowel(midi: float, length: int, sr: int, vel: float = 0.35) -> np.ndarray:
    """Warm choral synth voice filtered strictly below the 2-3.8 kHz alarm band."""
    t = np.arange(length, dtype=np.float64) / sr
    f = _midi_to_hz(midi)
    vib = 0.0038 * np.clip((t - 0.14) / 0.24, 0.0, 1.0) * np.sin(2.0 * math.pi * 4.9 * t)
    ph = 2.0 * math.pi * np.cumsum(f * (1.0 + vib)) / sr
    sig = 0.62 * np.sin(ph) + 0.28 * np.sin(2.0 * ph) + 0.14 * np.sin(3.0 * ph) + 0.06 * np.sin(4.0 * ph)
    atk = min(length // 3, max(8, int(0.18 * sr)))
    rel = min(length // 3, max(8, int(0.24 * sr)))
    env = np.ones(length, dtype=np.float64)
    if atk > 1:
        env[:atk] = 0.5 * (1.0 - np.cos(math.pi * np.arange(atk) / atk))
    if rel > 1:
        env[-rel:] = 0.5 * (1.0 + np.cos(math.pi * np.arange(rel) / rel))
    sos_lp = _cached_sos(3, round(min(1550.0, sr * 0.40), 1), "lowpass", sr)
    return sosfilt(sos_lp, sig * env * vel)


def _voice_marimba_pluck(midi: float, length: int, sr: int, vel: float = 0.65) -> np.ndarray:
    t = np.arange(length, dtype=np.float64) / sr
    f = _midi_to_hz(midi)
    atk = min(length, max(4, int(0.006 * sr)))
    env = np.exp(-5.6 * t)
    env[:atk] *= np.linspace(0.0, 1.0, atk)
    sig = 0.74 * np.sin(2.0 * math.pi * f * t) + 0.22 * np.sin(2.0 * math.pi * (f * 2.0) * t) * np.exp(-12.0 * t)
    return sosfilt(_cached_sos(2, round(min(1800.0, sr * 0.40), 1), "lowpass", sr), sig * env * vel)


def _voice_felt_rhodes(midi: float, length: int, sr: int, vel: float = 0.72) -> np.ndarray:
    t = np.arange(length, dtype=np.float64) / sr
    f = _midi_to_hz(midi)
    atk = min(length, max(4, int(0.015 * sr)))
    env_atk = np.ones(length, dtype=np.float64)
    env_atk[:atk] = np.linspace(0.0, 1.0, atk)
    body = np.sin(2.0 * math.pi * f * t) * np.exp(-2.1 * t)
    tine = np.sin(2.0 * math.pi * (f * 2.0) * t) * 0.18 * np.exp(-8.5 * t)
    trem = 1.0 + 0.10 * np.sin(2.0 * math.pi * 3.4 * t)
    return sosfilt(_cached_sos(2, round(min(1750.0, sr * 0.40), 1), "lowpass", sr), (body + tine) * env_atk * trem * vel)


def _voice_analog_bass(midi: float, length: int, sr: int, vel: float = 0.78) -> np.ndarray:
    t = np.arange(length, dtype=np.float64) / sr
    f = _midi_to_hz(midi)
    atk = min(length, max(4, int(0.016 * sr)))
    rel = min(length, int(0.06 * sr))
    env = np.exp(-1.15 * t)
    env[:atk] *= np.linspace(0.0, 1.0, atk)
    if rel > 2:
        env[-rel:] *= np.linspace(1.0, 0.0, rel)
    pump = 1.0 - 0.16 * np.exp(-12.0 * t)
    sig = 0.80 * np.sin(2.0 * math.pi * f * t) + 0.25 * np.sin(2.0 * math.pi * (2.0 * f) * t)
    return sosfilt(_cached_sos(2, min(420.0, sr * 0.40), "lowpass", sr), sig * env * pump * vel)


def _voice_singing_lead(midi: float, length: int, sr: int, vel: float = 0.68) -> np.ndarray:
    t = np.arange(length, dtype=np.float64) / sr
    f = _midi_to_hz(midi)
    vib_depth = 0.0042 * np.clip((t - 0.11) / 0.18, 0.0, 1.0)
    phase = 2.0 * math.pi * np.cumsum(f * (1.0 + vib_depth * np.sin(2.0 * math.pi * 5.1 * t))) / sr
    sig = 0.68 * np.sin(phase) + 0.24 * np.sin(2.0 * phase) + 0.08 * np.sin(3.0 * phase)
    atk = min(length, max(4, int(0.045 * sr)))
    rel = min(length, int(0.14 * sr))
    env = np.ones(length, dtype=np.float64)
    env[:atk] = np.linspace(0.0, 1.0, atk)
    if rel > 2:
        env[-rel:] *= np.linspace(1.0, 0.0, rel)
    return sosfilt(_cached_sos(2, round(min(1750.0, sr * 0.40), 1), "lowpass", sr), sig * env * vel)


def _voice_felt_kick(sr: int, vel: float = 0.58) -> np.ndarray:
    length = int(0.26 * sr)
    t = np.arange(length, dtype=np.float64) / sr
    freq = 44.0 + 56.0 * np.exp(-34.0 * t)
    phase = 2.0 * math.pi * np.cumsum(freq) / sr
    atk = max(4, int(0.005 * sr))
    env = np.exp(-11.5 * t)
    env[:atk] *= np.linspace(0.0, 1.0, atk)
    return np.sin(phase) * env * vel


def _voice_heartbeat_s1s2(sr: int, vel: float = 0.52) -> np.ndarray:
    total_len = int(0.42 * sr)
    out = np.zeros(total_len, dtype=np.float64)
    l1 = int(0.10 * sr)
    t1 = np.arange(l1, dtype=np.float64) / sr
    ph1 = 2.0 * math.pi * np.cumsum(38.0 + 22.0 * np.exp(-32.0 * t1)) / sr
    e1 = np.exp(-26.0 * t1)
    e1[: max(3, int(0.006 * sr))] *= np.linspace(0.0, 1.0, max(3, int(0.006 * sr)))
    out[:l1] += np.sin(ph1) * e1 * vel

    s2_off = int(0.25 * sr)
    l2 = min(total_len - s2_off, int(0.08 * sr))
    if l2 > 16:
        t2 = np.arange(l2, dtype=np.float64) / sr
        ph2 = 2.0 * math.pi * np.cumsum(50.0 + 28.0 * np.exp(-38.0 * t2)) / sr
        e2 = np.exp(-32.0 * t2)
        e2[: max(3, int(0.005 * sr))] *= np.linspace(0.0, 1.0, max(3, int(0.005 * sr)))
        out[s2_off : s2_off + l2] += np.sin(ph2) * e2 * (vel * 0.76)
    return out


def _voice_silky_shaker(sr: int, rng: np.random.Generator, vel: float = 0.08) -> np.ndarray:
    length = int(0.075 * sr)
    t = np.arange(length, dtype=np.float64) / sr
    noise = rng.standard_normal(length)
    sos_air = _cached_sos(2, (round(min(5800.0, sr * 0.32), 1), round(min(9200.0, sr * 0.44), 1)), "bandpass", sr)
    return sosfilt(sos_air, noise) * np.exp(-48.0 * t) * vel


def _sanitized_score_for_suite(
    rhythm: str, bpm: float, duration_sec: float, root_midi: int, seed: int, reynolds: float, st_dev: float = 0.0
) -> dict[str, Any]:
    return eng.generate_cardiac_score(
        rhythm=rhythm,
        bpm=bpm,
        duration_sec=duration_sec,
        reynolds_number=reynolds,
        st_deviation_mv=st_dev,
        root_midi=root_midi,
        seed=seed,
    )


def _sanitize_dict_paths(obj: Any, suite_id: str) -> Any:
    """Recursively strip any local filesystem paths from JSON-serializable metadata."""
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            if k in ("output_path", "path", "wav_path", "xy_wav_path") and isinstance(v, str):
                if "stem_haptic_subpac.wav" in v:
                    cleaned[k] = f"showcase/{suite_id}/stem_haptic_subpac.wav"
                else:
                    cleaned[k] = Path(v).name
            else:
                cleaned[k] = _sanitize_dict_paths(v, suite_id)
        return cleaned
    if isinstance(obj, list):
        return [_sanitize_dict_paths(x, suite_id) for x in obj]
    return obj


# ---------------------------------------------------------------------------
# Kitchen-Sink Suite Presets (Suites 7-10)
# ---------------------------------------------------------------------------

KITCHEN_SINK_PRESETS: dict[str, dict[str, Any]] = {
    "or_07_cpb_bypass_cathedral": {
        "suite_id": "or_07_cpb_bypass_cathedral",
        "title": "OR Suite 7: Bypass Cathedral (5-Act CPB & 4D Flow)",
        "genre": "Cinematic Choral-Electronic & CPB Macro-Arc",
        "surgical_phase": "Open-Heart Cardiopulmonary Bypass (Sternotomy -> Cross-Clamp -> Rewarm -> Sinus Wean)",
        "key": "G Min -> G Maj",
        "bpm": 72.0,
        "root_midi": 55,
        "duration_sec": 60.0,
        "seed": 707,
        "reverb_wet": 0.44,
        "stereo_width": 1.26,
        "pulse_style": "kitchen_sink_cpb",
        "kitchen_sink_features": [
            "5-Act CPB Macro-Arc",
            "4D Flow MRI Vorticity",
            "SCN5A_BRUGADA Genomics",
            "SimVascular CFD Flow",
            "Ventilator ETCO2 Capnography",
            "CPB / Valve / Sternal / ICD Sculpted",
            "MIDI 2.0 UMP + Ableton Link + RAVE/DDSP",
            "SUBPAC Haptic + Art-Net DMX/WebXR",
        ],
    },
    "or_08_calcified_labyrinth": {
        "suite_id": "or_08_calcified_labyrinth",
        "title": "OR Suite 8: Calcified Labyrinth (Rotablator, IVL & FFR Dawn)",
        "genre": "Precision Cath-Lab Electronica & DICOM Wavetable",
        "surgical_phase": "Complex Calcified Left-Main PCI & Atherectomy (Cath Lab)",
        "key": "F# Min -> A Maj",
        "bpm": 112.0,
        "root_midi": 54,
        "duration_sec": 60.0,
        "seed": 808,
        "reverb_wet": 0.36,
        "stereo_width": 1.25,
        "pulse_style": "kitchen_sink_cath",
        "kitchen_sink_features": [
            "Rotablator + Shockwave IVL + Impella Sculpted",
            "FFR/iFR Pullback & Agatston 640",
            "PS3.15 DICOM CT HU + MRI Cine Wavetable",
            "DeepCAC2 Severe Calcification Profile",
            "LMNA_CONDUCTION Genomics",
            "CARTO 3D Isochrones + Salience Mix",
            "openCARP CellML + MIDI 2.0 + RAVE/DDSP",
            "SUBPAC Haptic + Art-Net DMX/WebXR",
        ],
    },
    "or_09_twin_hearts_protocol": {
        "suite_id": "or_09_twin_hearts_protocol",
        "title": "OR Suite 9: Twin Hearts Protocol (Transplant & Maternal-Fetal)",
        "genre": "Polyrhythmic Ambient-Orchestral & 17-Segment Choir",
        "surgical_phase": "Bi-Atrial Heart Transplant & High-Risk Obstetric-Cardiac OR",
        "key": "Eb Maj / C Dorian",
        "bpm": 80.0,
        "root_midi": 51,
        "duration_sec": 60.0,
        "seed": 919,
        "reverb_wet": 0.42,
        "stereo_width": 1.28,
        "pulse_style": "kitchen_sink_twin_hearts",
        "kitchen_sink_features": [
            "Double Heart 96:72 Bi-Atrial Polyrhythm",
            "Maternal-Fetal 2:1 Phase Coupling",
            "17-Segment LV GLS Polyphonic Choir",
            "PV-Loop XY Vector + Swan-Ganz Pullback",
            "TTN_DCM Genomics + Capnography",
            "HeartMate3 LVAD + Mechanical Valve Sculpted",
            "SonoBus Multi-Heart Ensemble + MIDI 2.0",
            "SUBPAC Haptic + Art-Net DMX/WebXR",
        ],
    },
    "or_10_adenosine_horizon": {
        "suite_id": "or_10_adenosine_horizon",
        "title": "OR Suite 10: Adenosine Horizon (SVT Reset & Epinephrine Dawn)",
        "genre": "Kinetic EP-Lab Synthwave & Pharmacology FX Arc",
        "surgical_phase": "EP Lab Ablation, Adenosine AV Reset & Pharmacologic Dawn",
        "key": "B Min -> D Maj",
        "bpm": 132.0,
        "root_midi": 59,
        "duration_sec": 60.0,
        "seed": 1010,
        "reverb_wet": 0.38,
        "stereo_width": 1.26,
        "pulse_style": "kitchen_sink_adenosine",
        "kitchen_sink_features": [
            "Adenosine AV Reset Pause + Esmolol + Epinephrine Dawn",
            "Echo Spectral Doppler DICOM Wavetable",
            "CVB3_MYOCARDITIS Genomics",
            "CARTO 3D Isochrones + Pericardial Profile",
            "Ventilator Capnography + Pacemaker/SpO2/ICD Sculpted",
            "MIDI 2.0 UMP + Ableton Link + RAVE/DDSP",
            "SUBPAC Haptic + Art-Net DMX/WebXR",
        ],
    },
}


def is_kitchen_sink_suite(suite_id: str) -> bool:
    return suite_id in KITCHEN_SINK_PRESETS


# ---------------------------------------------------------------------------
# Per-Suite Builders (DSP + Control Bundle + Haptic Score)
# ---------------------------------------------------------------------------

def _build_or_07(
    preset: dict[str, Any], eff_dur: float, eff_seed: int, sr: int
) -> tuple[np.ndarray, np.ndarray, dict[str, Any], dict[str, Any]]:
    n = int(eff_dur * sr)
    dry = np.zeros((2, n), dtype=np.float64)
    wet_bus = np.zeros((2, n), dtype=np.float64)
    t = np.arange(n, dtype=np.float64) / sr

    genome = c3.encode_genomic_strain_blueprint("SCN5A_BRUGADA")
    cpb_arc = c4.generate_cpb_surgical_symphony(total_duration_sec=eff_dur, cooling_target_c=28.0)
    flow_4d = c4.generate_4d_flow_mri_field(vorticity_s_inv=-42.0, helicity_m_s2=18.5, wss_pa=2.4, tke_j_m3=145.0)
    salience = c4.compute_salience_mix_gains("cpb_stopped_heart")

    with tempfile.TemporaryDirectory() as tmp_d:
        simv_csv = Path(tmp_d) / "simvascular_aorta.csv"
        with simv_csv.open("w", encoding="utf-8", newline="") as fh:
            wr = csv.writer(fh)
            wr.writerow(["time_s", "flow_ml_s", "pressure_mmhg"])
            for k in range(20):
                tk = k * 0.04
                q = max(0.0, 410.0 * math.sin(math.pi * min(1.0, tk / 0.34))) if tk < 0.34 else 12.0
                p = 118.0 if tk < 0.34 else 76.0
                wr.writerow([f"{tk:.3f}", f"{q:.2f}", f"{p:.1f}"])
        simv = p2.import_simvascular_flow(simv_csv)

    # Harmonic Arc: G Min (Acts 1-3) -> Picardy G Maj (Acts 4-5)
    chords_gmin = [
        [43, 50, 55, 58, 62, 65],  # Gm9
        [48, 55, 58, 62, 63, 67],  # Cm9
        [39, 46, 51, 55, 58, 62],  # Ebmaj9
        [45, 50, 55, 57, 60, 62],  # D7sus4
    ]
    chords_gmaj = [
        [43, 50, 54, 59, 62, 66],  # Gmaj9
        [48, 55, 59, 62, 64, 67],  # Cmaj9
        [45, 52, 57, 61, 64, 67],  # A7sus4 -> D
        [43, 50, 55, 59, 62, 66],  # Gmaj9 cathedral resolution
    ]

    bpm = float(preset["bpm"])
    beat_s = 60.0 / bpm
    beats_per_chord = 4
    total_beats = max(8, int(eff_dur / beat_s))
    n_blocks = max(1, math.ceil(total_beats / beats_per_chord))

    # Rotary L/R modulation from 4D Flow MRI vorticity
    rot_hz = min(2.2, flow_4d["leslie_rotary_hz"] * 0.32)
    rot_l = 0.85 + 0.15 * np.sin(2.0 * math.pi * rot_hz * t)
    rot_r = 0.85 - 0.15 * np.sin(2.0 * math.pi * rot_hz * t)

    for blk in range(n_blocks):
        t0 = blk * beats_per_chord * beat_s
        if t0 >= eff_dur - 0.25:
            break
        ln = min(int((beats_per_chord * beat_s + 0.20) * sr), n - int(t0 * sr))
        st = int(t0 * sr)
        prog = t0 / eff_dur
        is_dawn = prog >= 0.60
        chord = (chords_gmaj if is_dawn else chords_gmin)[blk % 4]
        cutoff = 980.0 if 0.20 <= prog < 0.45 else (1380.0 if prog < 0.60 else 1620.0)
        pad_l, pad_r = _voice_warm_pad(chord, ln, sr, cutoff)
        g_pad = 0.44 if 0.20 <= prog < 0.60 else 0.38
        dry[0, st : st + ln] += pad_l * g_pad * rot_l[st : st + ln]
        dry[1, st : st + ln] += pad_r * g_pad * rot_r[st : st + ln]
        wet_bus[0, st : st + ln] += pad_l * g_pad * 0.68
        wet_bus[1, st : st + ln] += pad_r * g_pad * 0.68

        # Cathedral choral voices on upper chord tones
        for vi, m in enumerate(chord[2:5]):
            cv = _voice_choral_vowel(float(m + 12), ln, sr, vel=0.14 if not is_dawn else 0.18)
            pan = -0.5 + 0.5 * vi
            _add_panned(dry, st, cv, pan)
            _add_panned(wet_bus, st, cv * 0.85, -pan)

        # Warm bass absent during cardioplegic asystole (Act 2: 20%-40%), gently returning in Rewarm & Dawn
        if prog < 0.19 or prog >= 0.50:
            for b_off in (0.0, 2.0 * beat_s):
                bt = t0 + b_off
                if bt >= eff_dur - 0.3:
                    continue
                bst = int(bt * sr)
                blen = min(int(beat_s * 1.4 * sr), n - bst)
                if blen > 64:
                    bs = _voice_analog_bass(float(chord[0] - 12), blen, sr, vel=0.52)
                    _add_panned(dry, bst, bs, 0.0)

    # Genomic 20-tone SCN5A protein arpeggio & native vs CPB heartbeat arc
    aa_freqs = genome["protein_20tone_model"]["vibrational_hz_sequence"] or [261.63, 329.63, 392.0]
    hb = _voice_heartbeat_s1s2(sr, vel=0.54)
    step_s = beat_s * 0.5
    step_idx = 0
    while True:
        st_time = step_idx * step_s
        if st_time >= eff_dur - 0.35:
            break
        prog = st_time / eff_dur
        s_pos = int(st_time * sr)
        # Native heartbeat in Act 1 (0..0.2) and Act 5 (0.76..0.95)
        if step_idx % 2 == 0 and (prog < 0.19 or prog >= 0.76) and prog < 0.95:
            _add_panned(dry, s_pos, hb, 0.0)
        # Genomic marimba chime mapped to SCN5A protein sequence
        if 0.04 <= prog <= 0.90:
            f_aa = aa_freqs[step_idx % len(aa_freqs)]
            midi_aa = 69.0 + 12.0 * math.log2(max(130.0, f_aa) / 440.0)
            # Snap gently toward G min / G maj tones for musical cohesion
            scale_pc = [7, 9, 11 if prog >= 0.60 else 10, 0, 2, 4 if prog >= 0.60 else 3, 6 if prog >= 0.60 else 5]
            pc = min(scale_pc, key=lambda x: abs((round(midi_aa) % 12) - x))
            snapped_midi = 60.0 + pc + (12.0 if step_idx % 4 == 2 else 0.0)
            plk_len = min(int(0.45 * sr), n - s_pos)
            if plk_len > 64:
                plk = _voice_marimba_pluck(snapped_midi, plk_len, sr, vel=0.22 if prog < 0.4 else 0.28)
                pan = 0.52 * math.sin(step_idx * 0.85)
                _add_panned(dry, s_pos, plk, pan)
                _add_panned(wet_bus, s_pos, plk * 0.75, -pan)
        step_idx += 1

    # Layer Track 9 Ventilator Capnography (ROSC surge in Act 5 + gentle baseline)
    cap_sig, cap_hz = c4.synthesize_ventilator_capnogram_signal(
        mode="rosc_surge", resp_rate_bpm=14.0, etco2_mmhg=38.0, peep_cmh2o=5.0, duration_sec=eff_dur, sample_rate=sr
    )
    cap_sculpt = _sculpt_device_or_safe(cap_sig[:n], sr, low_pass_hz=1250.0, fade_sec=0.25)
    cap_env = np.where((t / eff_dur) < 0.20, 0.08, np.where((t / eff_dur) < 0.74, 0.02, 0.14))
    dry[0] += cap_sculpt * cap_env * 0.92
    dry[1] += cap_sculpt * cap_env * 1.08

    # Sculpted CPB / OR Devices (strictly outside 2.0-3.8 kHz)
    cpb_raw = c3.synthesize_device_mono("cpb_heart_lung", duration_sec=eff_dur, sample_rate=sr, seed=eff_seed + 1)
    cpb_sculpt = _sculpt_device_or_safe(cpb_raw[:n], sr, low_pass_hz=1150.0, fade_sec=0.35)
    cpb_env = np.clip(np.sin(math.pi * np.clip((t / eff_dur - 0.15) / 0.65, 0.0, 1.0)), 0.0, 1.0) * 0.16
    dry[0] += cpb_sculpt * cpb_env
    dry[1] += cpb_sculpt * cpb_env * 0.92

    # Act 1 Sternotomy saw cue (low-passed warm rumble)
    saw_dur = max(1.5, eff_dur * 0.08)
    saw_raw = c3.synthesize_device_mono("sternal_saw", duration_sec=saw_dur, sample_rate=sr, seed=eff_seed + 2)
    saw_sculpt = _sculpt_device_or_safe(saw_raw, sr, low_pass_hz=920.0, fade_sec=0.12) * 0.11
    _add_panned(dry, int(0.06 * eff_dur * sr), saw_sculpt, -0.30)

    # Act 4 Internal Defibrillation / Reperfusion sweep (sculpted outside 2-3.8 kHz)
    icd_dur = max(1.8, eff_dur * 0.09)
    icd_raw = c3.synthesize_device_mono("icd_shock", duration_sec=icd_dur, sample_rate=sr, seed=eff_seed + 3)
    icd_sculpt = _sculpt_device_or_safe(icd_raw, sr, low_pass_hz=1450.0, fade_sec=0.10) * 0.12
    _add_panned(dry, int(0.58 * eff_dur * sr), icd_sculpt, 0.25)
    _add_panned(wet_bus, int(0.58 * eff_dur * sr), icd_sculpt * 0.70, -0.25)

    # Act 5 Prosthetic mechanical valve click cue (sculpted)
    val_dur = max(2.0, eff_dur * 0.16)
    val_raw = c3.synthesize_device_mono("mechanical_valve", duration_sec=val_dur, sample_rate=sr, param_a=72.0, seed=eff_seed + 4)
    val_sculpt = _sculpt_device_or_safe(val_raw, sr, low_pass_hz=1500.0, high_air_gain=0.18, fade_sec=0.08) * 0.10
    _add_panned(dry, int(0.78 * eff_dur * sr), val_sculpt, 0.35)

    score = _sanitized_score_for_suite("normal_rsa", bpm, eff_dur, 55, eff_seed, simv["reynolds_number"], st_dev=0.05)
    p2_ump = p2.score_to_midi2_ump_stream(score)
    p2_link = p2.build_ableton_link_session_plan(bpm=bpm, quantum=4.0, enable_link_audio=True)
    p2_rave = p2.map_cardiac_to_rave_ddsp_latents(rmssd_ms=48.0, reynolds_number=simv["reynolds_number"], st_dev_mv=0.05, etco2_mmhg=38.0)
    p2_iec = p2.synthesize_iec_auditory_icon("perfusion", priority="medium", out_wav_path=None)
    p3_dmx = p3.generate_stage_visuals_and_dmx(score)

    bundle = {
        "suite_id": preset["suite_id"],
        "genomics": genome,
        "clinical_engine": {
            "cpb_5act_arc": cpb_arc,
            "flow_4d_mri": flow_4d,
            "simvascular_flow": simv,
            "ventilator_capnography": {"mode": "rosc_surge", "resp_rate_bpm": 14.0, "etco2_mmhg": 38.0, "base_hz": round(cap_hz, 2)},
            "salience_mix": salience,
            "iec_auditory_icon": p2_iec,
            "devices_sculpted": ["cpb_heart_lung", "sternal_saw", "icd_shock", "mechanical_valve"],
        },
        "midi2_ump": {"protocol": p2_ump["protocol"], "mdns_service": p2_ump["mdns_service"], "packet_count": p2_ump["packet_count"], "packets_sample": p2_ump["packets"][:16]},
        "ableton_link": p2_link,
        "rave_ddsp": p2_rave,
        "stage_dmx": p3_dmx,
    }
    return dry, wet_bus, score, bundle


def _build_or_08(
    preset: dict[str, Any], eff_dur: float, eff_seed: int, sr: int
) -> tuple[np.ndarray, np.ndarray, dict[str, Any], dict[str, Any]]:
    rng = np.random.default_rng(eff_seed)
    n = int(eff_dur * sr)
    dry = np.zeros((2, n), dtype=np.float64)
    wet_bus = np.zeros((2, n), dtype=np.float64)
    t = np.arange(n, dtype=np.float64) / sr

    genome = c3.encode_genomic_strain_blueprint("LMNA_CONDUCTION")
    ffr = c4.generate_ffr_ifr_pullback(lesion_ffr=0.72, lesion_ifr=0.81, agatston_calcium_score=640, virtual_pci_post_ffr=0.94)
    carto = c4.generate_carto_3d_isochrones(scar_segments=[1, 7, 13])
    salience = c4.compute_salience_mix_gains("cath_intervention")
    deepcac2 = dce.import_deepcac2_cac_report(cacs_score=640.0, heart_volume_ml=710.0, lesion_count=4)

    with tempfile.TemporaryDirectory() as tmp_d:
        tmp_p = Path(tmp_d)
        dicoms = dce.generate_test_cardiac_dicoms(tmp_p / "raw")
        ct_deid_p = tmp_p / "deid" / "ct_deid.dcm"
        mr_deid_p = tmp_p / "deid" / "mr_deid.dcm"
        ct_deid_meta = dce.deidentify_dicom_ps315(dicoms["ct"], ct_deid_p)
        mr_deid_meta = dce.deidentify_dicom_ps315(dicoms["mr"], mr_deid_p)
        ct_prof = dce.extract_ct_hu_material_profile(ct_deid_p)
        mr_wt = dce.extract_mri_cine_waveterrain(mr_deid_p)

        oc_csv = tmp_p / "opencarp_vm.csv"
        with oc_csv.open("w", encoding="utf-8", newline="") as fh:
            wr = csv.writer(fh)
            wr.writerow(["time_ms", "vm_mv"])
            for k in range(40):
                tk = k * 10.0
                vm = -85.0 + 115.0 * math.exp(-max(0.0, tk - 20.0) / 140.0) if tk >= 20.0 else -85.0
                wr.writerow([f"{tk:.1f}", f"{vm:.2f}"])
        opencarp = p2.import_opencarp_trace(oc_csv)

    # F# Minor -> A Major FFR Dawn chords
    chords_fsharp = [
        [42, 49, 54, 57, 61, 64],  # F#m9
        [38, 45, 50, 54, 57, 61],  # Dmaj9
        [40, 47, 52, 56, 59, 64],  # Emaj9
        [49, 56, 61, 64, 68, 71],  # C#m9
    ]
    chords_amaj = [
        [45, 52, 57, 61, 64, 68],  # Amaj9
        [40, 47, 52, 56, 59, 64],  # Emaj9
        [42, 49, 54, 57, 61, 64],  # F#m9
        [38, 45, 50, 54, 57, 64],  # Dmaj9
    ]

    # Morph MRI Cine + CT HU wavetables into a stereo wavetable bed
    wt_l, wt_r = _synth_wavetable_pad_stereo(
        mr_wt["wavetables"], n, sr, fundamental_hz=_midi_to_hz(42.0), cutoff_hz=1420.0
    )
    wt_dawn_l, wt_dawn_r = _synth_wavetable_pad_stereo(
        mr_wt["wavetables"], n, sr, fundamental_hz=_midi_to_hz(45.0), cutoff_hz=1600.0
    )
    dawn_blend = np.clip((t / eff_dur - 0.52) / 0.12, 0.0, 1.0)
    dry[0] += (wt_l * (1.0 - dawn_blend) + wt_dawn_l * dawn_blend) * 0.28
    dry[1] += (wt_r * (1.0 - dawn_blend) + wt_dawn_r * dawn_blend) * 0.28
    wet_bus[0] += (wt_l * (1.0 - dawn_blend) + wt_dawn_l * dawn_blend) * 0.18
    wet_bus[1] += (wt_r * (1.0 - dawn_blend) + wt_dawn_r * dawn_blend) * 0.18

    bpm = float(preset["bpm"])
    beat_s = 60.0 / bpm
    beats_per_chord = 4
    total_beats = max(8, int(eff_dur / beat_s))
    n_blocks = max(1, math.ceil(total_beats / beats_per_chord))

    for blk in range(n_blocks):
        t0 = blk * beats_per_chord * beat_s
        if t0 >= eff_dur - 0.25:
            break
        ln = min(int((beats_per_chord * beat_s + 0.16) * sr), n - int(t0 * sr))
        st = int(t0 * sr)
        prog = t0 / eff_dur
        chord = (chords_amaj if prog >= 0.55 else chords_fsharp)[blk % 4]
        pad_l, pad_r = _voice_warm_pad(chord, ln, sr, 1480.0 if prog < 0.55 else 1680.0)
        dry[0, st : st + ln] += pad_l * 0.36
        dry[1, st : st + ln] += pad_r * 0.36
        wet_bus[0, st : st + ln] += pad_l * 0.24
        wet_bus[1, st : st + ln] += pad_r * 0.24

        # Felt Rhodes rhythmic chords + FFR detune voice resolving at PCI dawn
        for h_off in (0.0, 1.5 * beat_s, 2.5 * beat_s):
            ht = t0 + h_off
            if ht >= eff_dur - 0.35:
                continue
            hst = int(ht * sr)
            hlen = min(int(1.2 * sr), n - hst)
            if hlen > 64:
                for ni, m in enumerate(chord[1:5]):
                    rh = _voice_felt_rhodes(float(m), hlen, sr, vel=0.22)
                    pan = -0.45 + 0.30 * ni
                    _add_panned(dry, hst, rh, pan)
                    _add_panned(wet_bus, hst, rh * 0.55, -pan)

        # Precision Cath-Lab Bass
        for b_off in (0.0, 1.5 * beat_s, 2.0 * beat_s, 3.0 * beat_s):
            bt = t0 + b_off
            if bt >= eff_dur - 0.25:
                continue
            bst = int(bt * sr)
            blen = min(int(beat_s * 1.1 * sr), n - bst)
            if blen > 64:
                bs = _voice_analog_bass(float(chord[0] - 12), blen, sr, vel=0.50)
                _add_panned(dry, bst, bs, 0.0)

    # CARTO 3D Isochrone spatialized arpeggio + pulse + FFR singing lead
    kick = _voice_felt_kick(sr, vel=0.45)
    carto_nodes = carto["spatial_nodes"]
    step_s = beat_s * 0.5
    step_idx = 0
    while True:
        st_time = step_idx * step_s
        if st_time >= eff_dur - 0.35:
            break
        prog = st_time / eff_dur
        s_pos = int(st_time * sr)
        chord_idx = int((st_time / beat_s) // beats_per_chord) % 4
        chord = (chords_amaj if prog >= 0.55 else chords_fsharp)[chord_idx]
        node = carto_nodes[step_idx % len(carto_nodes)]
        if not node["is_scar"] and prog < 0.90:
            pan = math.sin(math.radians(node["azimuth_deg"])) * 0.65
            m_note = float(chord[step_idx % len(chord)] + 12)
            plk_len = min(int(0.36 * sr), n - s_pos)
            if plk_len > 64:
                plk = _voice_marimba_pluck(m_note, plk_len, sr, vel=0.30 if prog >= 0.55 else 0.24)
                _add_panned(dry, s_pos, plk, pan)
                _add_panned(wet_bus, s_pos, plk * 0.65, -pan)
        if 0.12 <= prog <= 0.88:
            if step_idx % 4 == 0:
                _add_panned(dry, s_pos, kick, 0.0)
            if step_idx % 2 == 1:
                _add_panned(dry, s_pos, _voice_silky_shaker(sr, rng, vel=0.07), -0.32 if step_idx % 4 == 1 else 0.32)
        step_idx += 1

    # FFR Pullback -> Virtual PCI Dawn Singing Lead
    lead_scale_f = [0, 2, 3, 5, 7, 8, 10, 12]
    lead_scale_a = [0, 2, 4, 5, 7, 9, 11, 12]
    motif = [0, 2, 4, 5, 4, 2, 1, 3, 5, 7, 5, 4, 2, 0, 2, 4]
    m_idx = 0
    t_l = eff_dur * 0.24
    while t_l < eff_dur * 0.86:
        prog = t_l / eff_dur
        is_dawn = prog >= 0.55
        n_dur = min(beat_s * (1.0 if m_idx % 4 != 3 else 2.0), eff_dur * 0.88 - t_l)
        if n_dur > 0.14:
            st = int(t_l * sr)
            ln = min(int(n_dur * sr), n - st)
            if ln > 64:
                sc = lead_scale_a if is_dawn else lead_scale_f
                root = 69.0 if is_dawn else 66.0
                det_st = 0.0 if is_dawn else -0.25  # Subtle pre-PCI tension resolving cleanly after PCI
                midi_n = root + sc[motif[m_idx % len(motif)] % len(sc)] + det_st
                lv = _voice_singing_lead(midi_n, ln, sr, vel=0.34 if is_dawn else 0.26)
                pan = 0.25 * math.sin(m_idx * 0.7)
                _add_panned(dry, st, lv, pan)
                _add_panned(wet_bus, st, lv * 0.80, -pan)
        t_l += beat_s * (1.0 if m_idx % 4 != 3 else 2.0)
        m_idx += 1

    # Sculpted Cath-Lab Devices: Rotablator, Shockwave IVL, Impella Pump (impella_pump)
    rota_dur = max(1.8, eff_dur * 0.18)
    rota_raw = c3.synthesize_device_mono("rotablator", duration_sec=rota_dur, sample_rate=sr, param_a=165000.0, param_b=0.65, seed=eff_seed + 1)
    rota_sculpt = _sculpt_device_or_safe(rota_raw, sr, low_pass_hz=1450.0, high_air_gain=0.14, fade_sec=0.15) * 0.10
    _add_panned(dry, int(0.18 * eff_dur * sr), rota_sculpt, -0.32)

    ivl_dur = max(2.0, eff_dur * 0.16)
    ivl_raw = c3.synthesize_device_mono("shockwave_ivl", duration_sec=ivl_dur, sample_rate=sr, param_a=1.0, param_b=0.4, seed=eff_seed + 2)
    ivl_sculpt = _sculpt_device_or_safe(ivl_raw, sr, low_pass_hz=1200.0, fade_sec=0.06) * 0.12
    _add_panned(dry, int(0.38 * eff_dur * sr), ivl_sculpt, 0.30)

    imp_raw = c3.synthesize_device_mono("impella_pump", duration_sec=eff_dur, sample_rate=sr, param_a=42000.0, seed=eff_seed + 3)
    imp_sculpt = _sculpt_device_or_safe(imp_raw[:n], sr, low_pass_hz=1100.0, fade_sec=0.30) * 0.08
    dry[0] += imp_sculpt * 0.85
    dry[1] += imp_sculpt * 1.05

    score = _sanitized_score_for_suite("normal_rsa", bpm, eff_dur, 54, eff_seed, deepcac2["reynolds_suggested"], st_dev=0.12)
    p2_ump = p2.score_to_midi2_ump_stream(score)
    p2_link = p2.build_ableton_link_session_plan(bpm=bpm, quantum=4.0, enable_link_audio=True)
    p2_rave = p2.map_cardiac_to_rave_ddsp_latents(rmssd_ms=34.0, reynolds_number=deepcac2["reynolds_suggested"], st_dev_mv=0.12, etco2_mmhg=36.0)
    p2_iec = p2.synthesize_iec_auditory_icon("cardiovascular", priority="medium", out_wav_path=None)
    p3_dmx = p3.generate_stage_visuals_and_dmx(score)

    bundle = {
        "suite_id": preset["suite_id"],
        "genomics": genome,
        "clinical_engine": {
            "ffr_ifr_pullback": ffr,
            "carto_3d_isochrones": carto,
            "salience_mix": salience,
            "deepcac2_cac": deepcac2,
            "dicom_ps315_deid": {"ct": ct_deid_meta, "mr": mr_deid_meta},
            "dicom_ct_hu_profile": ct_prof,
            "dicom_mr_waveterrain": {k: v for k, v in mr_wt.items() if k != "wavetables"} | {"wavetable_count": len(mr_wt["wavetables"])},
            "opencarp_cellml": opencarp,
            "iec_auditory_icon": p2_iec,
            "devices_sculpted": ["rotablator", "shockwave_ivl", "impella_pump"],
        },
        "midi2_ump": {"protocol": p2_ump["protocol"], "mdns_service": p2_ump["mdns_service"], "packet_count": p2_ump["packet_count"], "packets_sample": p2_ump["packets"][:16]},
        "ableton_link": p2_link,
        "rave_ddsp": p2_rave,
        "stage_dmx": p3_dmx,
    }
    return dry, wet_bus, score, bundle


def _build_or_09(
    preset: dict[str, Any], eff_dur: float, eff_seed: int, sr: int
) -> tuple[np.ndarray, np.ndarray, dict[str, Any], dict[str, Any]]:
    rng = np.random.default_rng(eff_seed)
    n = int(eff_dur * sr)
    dry = np.zeros((2, n), dtype=np.float64)
    wet_bus = np.zeros((2, n), dtype=np.float64)

    genome = c3.encode_genomic_strain_blueprint("TTN_DCM")
    double_heart = c4.generate_transplant_double_heart(donor_bpm=96.0, recipient_atrial_bpm=72.0, duration_sec=eff_dur)
    mfcc = c4.generate_maternal_fetal_coupling(maternal_bpm=72.0, coupling_ratio=(2, 1), duration_sec=eff_dur)
    gls_choir = c4.generate_gls_17segment_choir()
    pv_loop = c4.generate_pv_loop_vector_synth(edv_ml=135.0, esv_ml=58.0, esp_mmhg=115.0, edp_mmhg=12.0, bpm=80.0, duration_sec=4.0, out_xy_wav=None)
    swan_ganz = c4.generate_swan_ganz_pullback()
    ensemble = p3.create_multi_heart_ensemble_plan(["Donor-Atria", "Native-Atria", "Fetal-2x"], transport="sonobus")

    # Eb Maj / C Dorian chords
    chords = [
        [39, 46, 51, 55, 58, 62],  # Ebmaj9
        [48, 55, 58, 62, 63, 67],  # Cm9
        [44, 51, 55, 58, 60, 63],  # Abmaj9
        [46, 53, 55, 58, 62, 65],  # Bb6/9
    ]

    bpm = float(preset["bpm"])
    beat_s = 60.0 / bpm
    beats_per_chord = 4
    total_beats = max(8, int(eff_dur / beat_s))
    n_blocks = max(1, math.ceil(total_beats / beats_per_chord))
    choir_voices = gls_choir["voices"]

    for blk in range(n_blocks):
        t0 = blk * beats_per_chord * beat_s
        if t0 >= eff_dur - 0.25:
            break
        ln = min(int((beats_per_chord * beat_s + 0.18) * sr), n - int(t0 * sr))
        st = int(t0 * sr)
        prog = t0 / eff_dur
        # Swan-Ganz 4-stage timbral evolution across the piece quarters
        swan_cutoff = [1320.0, 1520.0, 1660.0, 1280.0][min(3, int(prog * 4))]
        chord = chords[blk % 4]
        pad_l, pad_r = _voice_warm_pad(chord, ln, sr, swan_cutoff)
        dry[0, st : st + ln] += pad_l * 0.34
        dry[1, st : st + ln] += pad_r * 0.34
        wet_bus[0, st : st + ln] += pad_l * 0.24
        wet_bus[1, st : st + ln] += pad_r * 0.24

        # 17-Segment GLS Polyphonic Choir: each segment maps gain, onset lag, and phase inversion
        seg_start = (blk * 4) % 17
        for j in range(5):
            v = choir_voices[(seg_start + j) % 17]
            if v["gain"] <= 0.0:
                continue  # Akinetic segment silent
            lag_samples = int((v["onset_lag_ms"] / 1000.0) * sr)
            if st + lag_samples >= n - 64:
                continue
            v_ln = min(ln - lag_samples, n - (st + lag_samples))
            if v_ln > 128:
                midi_v = float(chord[j % len(chord)] + (12 if j >= 2 else 0))
                sig_v = _voice_choral_vowel(midi_v, v_ln, sr, vel=0.11 * v["gain"])
                if v["phase_inverted"]:
                    sig_v = -sig_v
                pan = -0.65 + 1.3 * (j / 4.0)
                _add_panned(dry, st + lag_samples, sig_v, pan)
                _add_panned(wet_bus, st + lag_samples, sig_v * 0.80, -pan)

    # Polyrhythm 1: Donor Heartbeat & Bass at 96 BPM (pan +0.18)
    hb_donor = _voice_heartbeat_s1s2(sr, vel=0.50)
    for idx_d, td in enumerate(double_heart["donor_qrs_times_s"]):
        st = int(td * sr)
        if st < n - 128:
            _add_panned(dry, st, hb_donor, 0.16)
            if idx_d % 2 == 0 and td < eff_dur - 0.4:
                chord = chords[int(td / (beats_per_chord * beat_s)) % 4]
                blen = min(int(0.55 * sr), n - st)
                bs = _voice_analog_bass(float(chord[0] - 12), blen, sr, vel=0.44)
                _add_panned(dry, st, bs, 0.0)

    # Polyrhythm 2: Native Recipient Atrial P-waves at 72 BPM (pan -0.40)
    for idx_p, tp in enumerate(double_heart["recipient_unconducted_p_times_s"]):
        st = int(tp * sr)
        if st < n - 128:
            chord = chords[int(tp / (beats_per_chord * beat_s)) % 4]
            plen = min(int(0.40 * sr), n - st)
            plk = _voice_marimba_pluck(float(chord[2 + (idx_p % 3)] + 12), plen, sr, vel=0.22)
            _add_panned(dry, st, plk, -0.42)
            _add_panned(wet_bus, st, plk * 0.70, 0.42)

    # Polyrhythm 3: Maternal-Fetal 2:1 Fetal Doppler Shimmer at 144 BPM (pan +0.46)
    for idx_f, tf in enumerate(mfcc["fetal_times_s"]):
        if tf < 0.08 * eff_dur or tf > 0.90 * eff_dur:
            continue
        st = int(tf * sr)
        if st < n - 128:
            chord = chords[int(tf / (beats_per_chord * beat_s)) % 4]
            flen = min(int(0.28 * sr), n - st)
            f_note = _voice_felt_rhodes(float(chord[idx_f % len(chord)] + 12), flen, sr, vel=0.14)
            _add_panned(dry, st, f_note, 0.48)
            _add_panned(wet_bus, st, f_note * 0.65, -0.48)

    # Ventilator Capnography (cardiogenic oscillations)
    cap_sig, cap_hz = c4.synthesize_ventilator_capnogram_signal(
        mode="cardiogenic_oscillations", resp_rate_bpm=14.0, etco2_mmhg=36.0, peep_cmh2o=6.0, duration_sec=eff_dur, sample_rate=sr
    )
    cap_sculpt = _sculpt_device_or_safe(cap_sig[:n], sr, low_pass_hz=1180.0, fade_sec=0.25) * 0.07
    dry[0] += cap_sculpt * 0.90
    dry[1] += cap_sculpt * 1.10

    # Sculpted LVAD HeartMate3 + Mechanical Valve
    lvad_raw = c3.synthesize_device_mono("lvad_heartmate3", duration_sec=eff_dur, sample_rate=sr, param_a=5400.0, seed=eff_seed + 1)
    lvad_sculpt = _sculpt_device_or_safe(lvad_raw[:n], sr, low_pass_hz=950.0, fade_sec=0.30) * 0.09
    dry[0] += lvad_sculpt * 1.05
    dry[1] += lvad_sculpt * 0.85

    val_dur = max(2.0, eff_dur * 0.20)
    val_raw = c3.synthesize_device_mono("mechanical_valve", duration_sec=val_dur, sample_rate=sr, param_a=80.0, seed=eff_seed + 2)
    val_sculpt = _sculpt_device_or_safe(val_raw, sr, low_pass_hz=1450.0, high_air_gain=0.16, fade_sec=0.08) * 0.08
    _add_panned(dry, int(0.62 * eff_dur * sr), val_sculpt, -0.30)

    # Subtle 80 BPM shaker pocket
    step_s = beat_s * 0.5
    s_idx = 0
    while s_idx * step_s < eff_dur - 0.3:
        if s_idx % 2 == 1 and 0.15 <= (s_idx * step_s / eff_dur) <= 0.86:
            _add_panned(dry, int(s_idx * step_s * sr), _voice_silky_shaker(sr, rng, vel=0.06), -0.35 if s_idx % 4 == 1 else 0.35)
        s_idx += 1

    score = _sanitized_score_for_suite("normal_rsa", bpm, eff_dur, 51, eff_seed, 2150.0, st_dev=0.04)
    p2_ump = p2.score_to_midi2_ump_stream(score)
    p2_link = p2.build_ableton_link_session_plan(bpm=bpm, quantum=4.0, enable_link_audio=True)
    p2_rave = p2.map_cardiac_to_rave_ddsp_latents(rmssd_ms=4.2, reynolds_number=2150.0, st_dev_mv=0.04, etco2_mmhg=36.0)
    p2_iec = p2.synthesize_iec_auditory_icon("oxygenation", priority="medium", out_wav_path=None)
    p3_dmx = p3.generate_stage_visuals_and_dmx(score)

    bundle = {
        "suite_id": preset["suite_id"],
        "genomics": genome,
        "clinical_engine": {
            "transplant_double_heart": {k: v for k, v in double_heart.items() if not k.endswith("_s")} | {"donor_beats": len(double_heart["donor_qrs_times_s"]), "recipient_p_waves": len(double_heart["recipient_unconducted_p_times_s"])},
            "maternal_fetal_coupling": {k: v for k, v in mfcc.items() if not k.endswith("_s")},
            "gls_17segment_choir": gls_choir,
            "pv_loop_vector_synth": pv_loop,
            "swan_ganz_pullback": swan_ganz,
            "multi_heart_ensemble": ensemble,
            "ventilator_capnography": {"mode": "cardiogenic_oscillations", "resp_rate_bpm": 14.0, "etco2_mmhg": 36.0, "base_hz": round(cap_hz, 2)},
            "iec_auditory_icon": p2_iec,
            "devices_sculpted": ["lvad_heartmate3", "mechanical_valve"],
        },
        "midi2_ump": {"protocol": p2_ump["protocol"], "mdns_service": p2_ump["mdns_service"], "packet_count": p2_ump["packet_count"], "packets_sample": p2_ump["packets"][:16]},
        "ableton_link": p2_link,
        "rave_ddsp": p2_rave,
        "stage_dmx": p3_dmx,
    }
    return dry, wet_bus, score, bundle


def _build_or_10(
    preset: dict[str, Any], eff_dur: float, eff_seed: int, sr: int
) -> tuple[np.ndarray, np.ndarray, dict[str, Any], dict[str, Any]]:
    rng = np.random.default_rng(eff_seed)
    n = int(eff_dur * sr)
    dry = np.zeros((2, n), dtype=np.float64)
    wet_bus = np.zeros((2, n), dtype=np.float64)
    t = np.arange(n, dtype=np.float64) / sr

    genome = c3.encode_genomic_strain_blueprint("CVB3_MYOCARDITIS")
    drug_adeno = c4.apply_pharmacology_bolus("adenosine", base_bpm=132.0)
    drug_esmo = c4.apply_pharmacology_bolus("esmolol", base_bpm=132.0)
    drug_epi = c4.apply_pharmacology_bolus("epinephrine", base_bpm=76.0)
    pericardial = c4.generate_congenital_or_pericardial_profile("tamponade_pulsus_paradoxus")
    carto = c4.generate_carto_3d_isochrones(scar_segments=[4, 9])
    salience_pause = c4.compute_salience_mix_gains("adenosine_pause")

    with tempfile.TemporaryDirectory() as tmp_d:
        tmp_p = Path(tmp_d)
        dicoms = dce.generate_test_cardiac_dicoms(tmp_p / "raw")
        us_deid_p = tmp_p / "deid" / "us_deid.dcm"
        us_deid_meta = dce.deidentify_dicom_ps315(dicoms["us"], us_deid_p, mask_ultrasound_banners=True)
        echo_feat = dce.extract_echo_dicom_features(us_deid_p)

    # Echo Spectral Doppler 256-sample wavetable pad (floats especially during Adenosine pause!)
    echo_l, echo_r = _synth_wavetable_pad_stereo(
        [echo_feat["wavetable_256"]], n, sr, fundamental_hz=_midi_to_hz(47.0), cutoff_hz=1380.0
    )
    echo_dawn_l, echo_dawn_r = _synth_wavetable_pad_stereo(
        [echo_feat["wavetable_256"]], n, sr, fundamental_hz=_midi_to_hz(50.0), cutoff_hz=1580.0
    )
    prog_arr = t / eff_dur
    # Pause region: 0.35..0.55 (12s pause on 60s track)
    in_pause = (prog_arr >= 0.35) & (prog_arr < 0.55)
    is_dawn_arr = prog_arr >= 0.55
    echo_env = np.where(in_pause, 0.42, 0.24)
    dry[0] += np.where(is_dawn_arr, echo_dawn_l, echo_l) * echo_env
    dry[1] += np.where(is_dawn_arr, echo_dawn_r, echo_r) * echo_env
    wet_bus[0] += np.where(is_dawn_arr, echo_dawn_l, echo_l) * echo_env * 0.70
    wet_bus[1] += np.where(is_dawn_arr, echo_dawn_r, echo_r) * echo_env * 0.70

    # B Min (SVT) -> D Maj (Epinephrine Dawn)
    chords_bmin = [
        [47, 54, 59, 62, 66, 69],  # Bm9
        [43, 50, 55, 59, 62, 66],  # Gmaj9
        [40, 47, 52, 55, 59, 62],  # Em9
        [42, 49, 54, 58, 61, 64],  # F#7sus4
    ]
    chords_dmaj = [
        [38, 45, 50, 54, 57, 61],  # Dmaj9
        [45, 52, 57, 61, 64, 69],  # Aadd9
        [43, 50, 55, 59, 62, 66],  # Gmaj9
        [47, 54, 59, 61, 62, 66],  # Bm11
    ]

    # Harmonic pad blocks across whole duration (including serene floating pad during Adenosine pause)
    blk_dur = 2.0
    n_blks = max(1, int(math.ceil(eff_dur / blk_dur)))
    for b_i in range(n_blks):
        t0 = b_i * blk_dur
        if t0 >= eff_dur - 0.2:
            break
        st = int(t0 * sr)
        ln = min(int((blk_dur + 0.25) * sr), n - st)
        prog = t0 / eff_dur
        chord = (chords_dmaj if prog >= 0.52 else chords_bmin)[b_i % 4]
        cutoff = 1120.0 if (0.35 <= prog < 0.55) else (1520.0 if prog < 0.35 else 1700.0)
        pad_l, pad_r = _voice_warm_pad(chord, ln, sr, cutoff)
        g_pad = 0.44 if (0.35 <= prog < 0.55) else 0.34
        dry[0, st : st + ln] += pad_l * g_pad
        dry[1, st : st + ln] += pad_r * g_pad
        wet_bus[0, st : st + ln] += pad_l * g_pad * 0.72
        wet_bus[1, st : st + ln] += pad_r * g_pad * 0.72

    # Kinetic Phase 1: 132 BPM SVT (0.0 -> 0.35)
    kick = _voice_felt_kick(sr, vel=0.46)
    hb = _voice_heartbeat_s1s2(sr, vel=0.50)
    carto_nodes = carto["spatial_nodes"]
    svt_step = (60.0 / 132.0) * 0.5
    t_cur = 0.0
    s_idx = 0
    while t_cur < eff_dur * 0.35:
        s_pos = int(t_cur * sr)
        chord = chords_bmin[(s_idx // 8) % 4]
        node = carto_nodes[s_idx % len(carto_nodes)]
        if not node["is_scar"]:
            plk_len = min(int(0.28 * sr), n - s_pos)
            if plk_len > 64:
                plk = _voice_marimba_pluck(float(chord[s_idx % len(chord)] + 12), plk_len, sr, vel=0.25)
                pan = math.sin(math.radians(node["azimuth_deg"])) * 0.62
                _add_panned(dry, s_pos, plk, pan)
                _add_panned(wet_bus, s_pos, plk * 0.65, -pan)
        if s_idx % 2 == 0:
            _add_panned(dry, s_pos, kick, 0.0)
            if s_idx % 4 == 0 and s_pos < n - 128:
                bs = _voice_analog_bass(float(chord[0] - 12), min(int(0.32 * sr), n - s_pos), sr, vel=0.48)
                _add_panned(dry, s_pos, bs, 0.0)
        else:
            _add_panned(dry, s_pos, _voice_silky_shaker(sr, rng, vel=0.07), 0.30 if s_idx % 4 == 1 else -0.30)
        t_cur += svt_step
        s_idx += 1

    # Phase 2: Adenosine AV-Nodal Reset Pause (0.35 -> 0.55)
    # Floating choral shimmer + Echo Doppler wavetable + subtle Ventilator Capnography (beats stop!)
    pause_st = int(eff_dur * 0.35 * sr)
    pause_ln = min(n - pause_st, int(eff_dur * 0.20 * sr))
    if pause_ln > 128:
        for vi, m in enumerate([54, 59, 62, 66]):
            cv = _voice_choral_vowel(float(m), pause_ln, sr, vel=0.14)
            _add_panned(dry, pause_st, cv, -0.55 + 0.36 * vi)
            _add_panned(wet_bus, pause_st, cv * 0.85, 0.55 - 0.36 * vi)

    # Phase 3: Epinephrine Dawn & Sinus Restoration (0.55 -> 0.96, accelerating 76 -> 110 BPM)
    t_cur = eff_dur * 0.55
    d_idx = 0
    while t_cur < eff_dur * 0.92:
        prog_d = (t_cur - eff_dur * 0.55) / (0.37 * eff_dur)
        cur_bpm = 76.0 + 34.0 * min(1.0, prog_d)
        step_d = (60.0 / cur_bpm) * 0.5
        s_pos = int(t_cur * sr)
        chord = chords_dmaj[(d_idx // 8) % 4]
        if d_idx % 2 == 0:
            _add_panned(dry, s_pos, hb, 0.0)
            _add_panned(dry, s_pos, kick * 0.85, 0.0)
            blen = min(int(0.45 * sr), n - s_pos)
            if blen > 64:
                _add_panned(dry, s_pos, _voice_analog_bass(float(chord[0] - 12), blen, sr, vel=0.52), 0.0)
        plk_len = min(int(0.36 * sr), n - s_pos)
        if plk_len > 64:
            plk = _voice_marimba_pluck(float(chord[d_idx % len(chord)] + 12), plk_len, sr, vel=0.28)
            pan = 0.52 * math.sin(d_idx * 0.9)
            _add_panned(dry, s_pos, plk, pan)
            _add_panned(wet_bus, s_pos, plk * 0.72, -pan)
        if d_idx % 4 == 0 and t_cur < eff_dur * 0.86:
            lv_len = min(int(0.85 * sr), n - s_pos)
            if lv_len > 64:
                lv = _voice_singing_lead(float(62 + [0, 4, 7, 9, 11, 7, 4, 2][(d_idx // 4) % 8]), lv_len, sr, vel=0.32)
                _add_panned(dry, s_pos, lv, 0.22 * math.sin(d_idx * 0.4))
                _add_panned(wet_bus, s_pos, lv * 0.78, -0.22 * math.sin(d_idx * 0.4))
        t_cur += step_d
        d_idx += 1

    # Ventilator Capnography bed
    cap_sig, cap_hz = c4.synthesize_ventilator_capnogram_signal(
        mode="normal", resp_rate_bpm=15.0, etco2_mmhg=37.0, peep_cmh2o=5.0, duration_sec=eff_dur, sample_rate=sr
    )
    cap_sculpt = _sculpt_device_or_safe(cap_sig[:n], sr, low_pass_hz=1200.0, fade_sec=0.25) * 0.08
    dry[0] += cap_sculpt * 0.90
    dry[1] += cap_sculpt * 1.10

    # Sculpted Devices: Pacemaker spike (during transition), Pulse Ox SpO2 (low-passed warm telemetry), ICD shock (reset edge)
    pace_dur = max(1.6, eff_dur * 0.14)
    pace_raw = c3.synthesize_device_mono("pacemaker_spike", duration_sec=pace_dur, sample_rate=sr, param_a=76.0, seed=eff_seed + 1)
    pace_sculpt = _sculpt_device_or_safe(pace_raw, sr, low_pass_hz=1450.0, high_air_gain=0.14, fade_sec=0.06) * 0.10
    _add_panned(dry, int(0.51 * eff_dur * sr), pace_sculpt, -0.25)

    spo2_dur = max(2.0, eff_dur * 0.22)
    spo2_raw = c3.synthesize_device_mono("pulse_ox_spo2", duration_sec=spo2_dur, sample_rate=sr, param_a=99.0, param_b=76.0, seed=eff_seed + 2)
    spo2_sculpt = _sculpt_device_or_safe(spo2_raw, sr, low_pass_hz=1100.0, fade_sec=0.10) * 0.09
    _add_panned(dry, int(0.60 * eff_dur * sr), spo2_sculpt, 0.35)

    icd_dur = max(1.5, eff_dur * 0.08)
    icd_raw = c3.synthesize_device_mono("icd_shock", duration_sec=icd_dur, sample_rate=sr, seed=eff_seed + 3)
    icd_sculpt = _sculpt_device_or_safe(icd_raw, sr, low_pass_hz=1380.0, fade_sec=0.08) * 0.10
    _add_panned(dry, int(0.32 * eff_dur * sr), icd_sculpt, 0.20)

    score = _sanitized_score_for_suite("normal_rsa", 132.0, eff_dur, 59, eff_seed, 3100.0, st_dev=0.06)
    p2_ump = p2.score_to_midi2_ump_stream(score)
    p2_link = p2.build_ableton_link_session_plan(bpm=132.0, quantum=4.0, enable_link_audio=True)
    p2_rave = p2.map_cardiac_to_rave_ddsp_latents(rmssd_ms=30.0, reynolds_number=3100.0, st_dev_mv=0.06, etco2_mmhg=37.0)
    p2_iec = p2.synthesize_iec_auditory_icon("cardiovascular", priority="high", out_wav_path=None)
    p3_dmx = p3.generate_stage_visuals_and_dmx(score)

    bundle = {
        "suite_id": preset["suite_id"],
        "genomics": genome,
        "clinical_engine": {
            "pharmacology_boluses": {"adenosine": drug_adeno, "esmolol": drug_esmo, "epinephrine": drug_epi},
            "pericardial_profile": pericardial,
            "carto_3d_isochrones": carto,
            "salience_mix_pause": salience_pause,
            "dicom_ps315_deid": {"us": us_deid_meta},
            "dicom_echo_doppler": {k: v for k, v in echo_feat.items() if k not in ("wavetable_256", "velocity_curve_m_s")} | {"wavetable_size": len(echo_feat["wavetable_256"])},
            "ventilator_capnography": {"mode": "normal", "resp_rate_bpm": 15.0, "etco2_mmhg": 37.0, "base_hz": round(cap_hz, 2)},
            "iec_auditory_icon": p2_iec,
            "devices_sculpted": ["pacemaker_spike", "pulse_ox_spo2", "icd_shock"],
        },
        "midi2_ump": {"protocol": p2_ump["protocol"], "mdns_service": p2_ump["mdns_service"], "packet_count": p2_ump["packet_count"], "packets_sample": p2_ump["packets"][:16]},
        "ableton_link": p2_link,
        "rave_ddsp": p2_rave,
        "stage_dmx": p3_dmx,
    }
    return dry, wet_bus, score, bundle


def build_kitchen_sink_suite(
    preset: dict[str, Any],
    eff_dur: float,
    eff_seed: int,
    sample_rate: int,
    eff_wet: float,
    out_dir: Path,
    reverb_fn: Any,
) -> tuple[np.ndarray, dict[str, Any], dict[str, Any]]:
    """Build raw stereo mix, SUBPAC haptic stem WAV, and sanitized Kitchen-Sink bundle."""
    sid = preset["suite_id"]
    if sid == "or_07_cpb_bypass_cathedral":
        dry, wet_bus, score, bundle = _build_or_07(preset, eff_dur, eff_seed, sample_rate)
    elif sid == "or_08_calcified_labyrinth":
        dry, wet_bus, score, bundle = _build_or_08(preset, eff_dur, eff_seed, sample_rate)
    elif sid == "or_09_twin_hearts_protocol":
        dry, wet_bus, score, bundle = _build_or_09(preset, eff_dur, eff_seed, sample_rate)
    elif sid == "or_10_adenosine_horizon":
        dry, wet_bus, score, bundle = _build_or_10(preset, eff_dur, eff_seed, sample_rate)
    else:
        raise ValueError(f"Unknown Kitchen-Sink suite_id '{sid}'")

    reverb_applied = reverb_fn(wet_bus, sample_rate, wet=eff_wet)
    raw_stereo = 0.72 * dry + 0.55 * reverb_applied

    haptic_path = out_dir / "stem_haptic_subpac.wav"
    haptic_meta = p3.render_haptic_subpac_stem(score, haptic_path, sample_rate=sample_rate)
    bundle["haptic_subpac"] = _sanitize_dict_paths(haptic_meta, sid)
    bundle = _sanitize_dict_paths(bundle, sid)
    return raw_stereo, bundle, haptic_meta
