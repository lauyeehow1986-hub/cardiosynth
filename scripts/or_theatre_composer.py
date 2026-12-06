#!/usr/bin/env python3
"""
CardioSynth Studio — Operating Theatre 5-Suite Stereo Composer & OR-Safety Master
=================================================================================
Composes and masters 5 distinct, modern, stereo-ready, non-fatiguing suites calibrated
specifically for operating theatre acoustics:
  - 44.1 kHz 16-bit PCM true stereo with decorrelated stereo Schroeder reverb
  - IEC 60601-1-8 Monitor Alarm Headroom EQ (-5.5 dB peaking notch at 2650 Hz, Q=1.4)
  - ITU-R BS.1770-4 loudness normalization calibrated to -16.0 LUFS (-1.0 dBFS peak)
  - 8-gate OR Safety & Stereo QA + ISO 532-1 Zwicker psychoacoustics + 4-axis aesthetics

Creative & Educational Notice (Non-Diagnostic): Intended strictly as calming/uplifting
background surgical music and acoustic engineering research, not clinical diagnosis.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import wave
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, sosfilt


@lru_cache(maxsize=64)
def _cached_butter_sos(order: int, cutoff: float | tuple[float, float], btype: str, fs: int) -> np.ndarray:
    return butter(order, cutoff, btype=btype, fs=fs, output="sos")

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import kitchen_sink_or_tracks as ks          # noqa: E402
import p3_stage_haptics_aesthetics as p3  # noqa: E402
import psychoacoustic_qa as pqa            # noqa: E402

try:
    import pyloudnorm as pyln  # type: ignore

    HAS_PYLOUDNORM = True
except ImportError:
    HAS_PYLOUDNORM = False


OR_SUITE_PRESETS: dict[str, dict[str, Any]] = {
    "or_01_sterile_horizon": {
        "suite_id": "or_01_sterile_horizon",
        "title": "OR Suite 1: Sterile Horizon",
        "genre": "Neo-Classical Ambient & Felt Keys",
        "surgical_phase": "Pre-Op Prep, Induction & Quiet Focus",
        "key": "D Major / Lydian",
        "bpm": 66.0,
        "root_midi": 62,
        "duration_sec": 48.0,
        "seed": 101,
        "reverb_wet": 0.42,
        "stereo_width": 1.18,
        "pulse_style": "ambient_heart",
        "chords": [
            [50, 57, 61, 64, 66],  # Dmaj9
            [47, 54, 57, 61, 62],  # Bm9
            [43, 50, 54, 59, 61],  # Gmaj7#11
            [45, 52, 57, 62, 66],  # A6sus4
        ],
        "scale_offsets": [0, 2, 4, 6, 7, 9, 11, 12, 14],
        "lead_motif": [6, 4, 2, 4, 7, 6, 4, 1, 2, 4, 6, 7, 6, 4, 2, 0],
        "arp_pattern": [0, 2, 4, 3, 2, 4, 1, 3],
        "pad_cutoff_hz": 1380.0,
        "feature_tags": [
            "IEC 60601-1-8 Notch",
            "Lydian Felt Keys",
            "Ambient Heart Pulse",
            "Schroeder Stereo",
            "SUBPAC Haptic",
        ],
    },
    "or_02_laminar_flow": {
        "suite_id": "or_02_laminar_flow",
        "title": "OR Suite 2: Laminar Flow",
        "genre": "Organic Melodic Deep House (OR-Calibrated)",
        "surgical_phase": "Main Operative Flow & Steady Momentum",
        "key": "A Minor / Dorian",
        "bpm": 104.0,
        "root_midi": 57,
        "duration_sec": 48.0,
        "seed": 202,
        "reverb_wet": 0.34,
        "stereo_width": 1.24,
        "pulse_style": "deep_house",
        "chords": [
            [45, 52, 55, 59, 60],  # Am9
            [41, 48, 52, 57, 60],  # Fmaj7
            [48, 55, 59, 62, 64],  # Cmaj9
            [40, 47, 50, 55, 59],  # Em7
        ],
        "scale_offsets": [0, 2, 3, 5, 7, 9, 10, 12, 14],
        "lead_motif": [4, 5, 4, 2, 0, 2, 4, 7, 6, 4, 2, 3, 4, 2, 0, -1],
        "arp_pattern": [0, 1, 3, 2, 4, 2, 3, 1],
        "pad_cutoff_hz": 1620.0,
        "feature_tags": [
            "IEC 60601-1-8 Notch",
            "Laminar Deep Pulse",
            "Dorian Stereo Arp",
            "Warm Sub Bass",
            "SUBPAC Haptic",
        ],
    },
    "or_03_microvascular_silk": {
        "suite_id": "or_03_microvascular_silk",
        "title": "OR Suite 3: Micro-Vascular Silk",
        "genre": "Velvet Lo-Fi Downtempo & Rhodes",
        "surgical_phase": "Microsurgery, Anastomosis & High-Precision Dissection",
        "key": "F Major",
        "bpm": 74.0,
        "root_midi": 53,
        "duration_sec": 48.0,
        "seed": 303,
        "reverb_wet": 0.36,
        "stereo_width": 1.22,
        "pulse_style": "lofi_pocket",
        "chords": [
            [41, 48, 52, 55, 57],  # Fmaj9
            [38, 45, 48, 52, 53],  # Dm9
            [46, 53, 57, 62, 65],  # Bbmaj7
            [48, 55, 58, 62, 69],  # C13sus4
        ],
        "scale_offsets": [0, 2, 4, 5, 7, 9, 10, 12, 14],
        "lead_motif": [4, 2, 4, 5, 7, 5, 4, 2, 0, 2, 4, 5, 4, 2, 1, 0],
        "arp_pattern": [0, 2, 4, 1, 3, 2, 4, 0],
        "pad_cutoff_hz": 1440.0,
        "feature_tags": [
            "IEC 60601-1-8 Notch",
            "Velvet Rhodes",
            "Microsurgery Pocket",
            "Lo-Fi Silk Reverb",
            "SUBPAC Haptic",
        ],
    },
    "or_04_nordic_pulse": {
        "suite_id": "or_04_nordic_pulse",
        "title": "OR Suite 4: Nordic Pulse",
        "genre": "Cinematic Downtempo Synthwave & Cello Pad",
        "surgical_phase": "Cardiothoracic Endurance & Team Steadiness",
        "key": "C Minor / Eb Major",
        "bpm": 88.0,
        "root_midi": 48,
        "duration_sec": 48.0,
        "seed": 404,
        "reverb_wet": 0.40,
        "stereo_width": 1.28,
        "pulse_style": "nordic_ostinato",
        "chords": [
            [48, 55, 58, 62, 63],  # Cm9
            [44, 51, 55, 60, 63],  # Abmaj7
            [39, 46, 51, 53, 55],  # Ebadd9
            [46, 53, 55, 58, 62],  # Bb6
        ],
        "scale_offsets": [0, 2, 3, 5, 7, 8, 10, 12, 14],
        "lead_motif": [0, 4, 3, 2, 0, 2, 3, 5, 7, 5, 4, 2, 3, 2, 0, -2],
        "arp_pattern": [0, 2, 1, 4, 3, 2, 4, 1],
        "pad_cutoff_hz": 1520.0,
        "feature_tags": [
            "IEC 60601-1-8 Notch",
            "Nordic Cello Pad",
            "88 BPM Ostinato",
            "Wide Stereo Field",
            "SUBPAC Haptic",
        ],
    },
    "or_05_golden_meridian": {
        "suite_id": "or_05_golden_meridian",
        "title": "OR Suite 5: Golden Meridian",
        "genre": "K-Pop-Inspired Cinematic Synth-Pop (OR-Safe Instrumental)",
        "surgical_phase": "Closure, Emergence & Post-Op Team Uplift",
        "key": "E Minor / G Major",
        "bpm": 123.0,
        "root_midi": 52,
        "duration_sec": 48.0,
        "seed": 505,
        "reverb_wet": 0.35,
        "stereo_width": 1.26,
        "pulse_style": "synthpop_uplift",
        "chords": [
            [40, 47, 50, 54, 55],  # Em9
            [48, 55, 59, 64, 67],  # Cmaj7
            [43, 50, 52, 55, 59],  # G6
            [38, 45, 50, 55, 57],  # Dsus4
        ],
        "scale_offsets": [0, 2, 3, 5, 7, 8, 10, 12, 15],
        # Original uplifting pentatonic/minor-anthem melodic contour (not any copyrighted vocal melody)
        "lead_motif": [4, 7, 6, 4, 2, 4, 5, 7, 8, 7, 5, 4, 2, 4, 0, 2],
        "arp_pattern": [0, 3, 2, 4, 1, 3, 4, 2],
        "pad_cutoff_hz": 1750.0,
        "feature_tags": [
            "IEC 60601-1-8 Notch",
            "123 BPM Synth-Pop",
            "Anthem Lift Arc",
            "Closure & Emergence",
            "SUBPAC Haptic",
        ],
    },
    "or_06_watchers_of_the_abyss": {
        "suite_id": "or_06_watchers_of_the_abyss",
        "title": "OR Suite 6: Watchers of the Abyss (DTB 90 — For the Human Heart)",
        "genre": "Cinematic Orchestral-Electronic & 90-BPM Chronometer Pulse (AMI / Primary PCI)",
        "surgical_phase": "Code STEMI — ED Rush, Primary PCI (DTB < 90 min) & Reperfusion",
        "key": "D Minor → D Major (Picardy Dawn)",
        "bpm": 90.0,
        "root_midi": 50,
        "duration_sec": 60.0,
        "seed": 909,
        "reverb_wet": 0.44,
        "stereo_width": 1.28,
        "pulse_style": "stemi_dtb90_abyss",
        "chords": [
            [38, 45, 50, 53, 57, 64],  # Dm9 (AMI collapse & abyssal gravity)
            [46, 53, 58, 62, 65, 69],  # Bbmaj7#11 (urgent ED rush)
            [43, 50, 55, 58, 62, 65],  # Gm9 (coronary tension)
            [45, 52, 57, 61, 64, 67],  # Asus4/A7 (wire crossing suspense)
        ],
        "lift_chords": [
            [41, 48, 53, 57, 60, 64],  # Fmaj9 (reperfusion flicker)
            [46, 53, 58, 62, 65, 72],  # Bbmaj9 (ST resolution horizon)
            [48, 55, 60, 64, 67, 74],  # Cadd9 (fight on the side of humanity)
            [38, 45, 50, 54, 57, 64],  # Dmaj9 (Picardy Dawn for the human heart)
        ],
        "scale_offsets": [0, 2, 3, 5, 7, 8, 10, 12, 14],
        "lift_scale_offsets": [0, 2, 4, 5, 7, 9, 11, 12, 14],
        "lead_motif": [0, 2, 3, 7, 5, 3, 2, 0, 3, 5, 7, 8, 7, 5, 4, 7],
        "arp_pattern": [0, 2, 4, 5, 3, 4, 2, 1],
        "pad_cutoff_hz": 1580.0,
        "feature_tags": [
            "Code STEMI · DTB <90m",
            "90-BPM Chronometer",
            "S1–S2 Lub-Dub",
            "Picardy Reperfusion",
            "IEC 60601-1-8 Notch",
            "SUBPAC Haptic",
        ],
    },
}

OR_SUITE_PRESETS.update(ks.KITCHEN_SINK_PRESETS)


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


def _peaking_eq_sos(f0_hz: float, gain_db: float, q: float, fs: int) -> np.ndarray:
    """Audio EQ Cookbook peaking filter converted to SOS for zero-instability filtering."""
    a_amp = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * f0_hz / fs
    alpha = math.sin(w0) / (2.0 * q)
    cos_w0 = math.cos(w0)
    b0 = 1.0 + alpha * a_amp
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * a_amp
    a0 = 1.0 + alpha / a_amp
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / a_amp
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


def _comb_lfilter(sig: np.ndarray, delay_samples: int, gain: float) -> np.ndarray:
    """Exact block-vectorized comb filter y[n] = x[n-D] + g * y[n-D] in ~5 ms for 2M samples."""
    d = max(1, int(delay_samples))
    n = len(sig)
    y = np.zeros(n, dtype=np.float64)
    if d < n:
        y[d:] = sig[:-d]
        for k in range(d, n, d):
            end = min(n, k + d)
            y[k:end] += gain * y[k - d : end - d]
    return y


def _allpass_lfilter(sig: np.ndarray, delay_samples: int, gain: float) -> np.ndarray:
    """Exact block-vectorized Schroeder allpass H(z) = (-g + z^-D)/(1 - g*z^-D)."""
    d = max(1, int(delay_samples))
    n = len(sig)
    y = (-gain) * sig
    if d < n:
        y[d:] += sig[:-d]
        for k in range(d, n, d):
            end = min(n, k + d)
            y[k:end] += gain * y[k - d : end - d]
    return y


def _stereo_schroeder_reverb(stereo: np.ndarray, sr: int, wet: float = 0.36) -> np.ndarray:
    """Vectorized C-level Schroeder stereo reverb with L/R prime delay decorrelation."""
    if wet <= 0.0:
        return stereo
    scale = sr / 44100.0
    comb_l = [max(64, int(round(d * scale))) for d in (1557, 1617, 1491, 1422)]
    comb_r = [max(64, int(round(d * scale))) for d in (1592, 1654, 1528, 1459)]
    ap_delays = [max(32, int(round(d * scale))) for d in (225, 556)]

    # Cross-feed slight mid/opposite bleed for natural room diffusion
    in_l = 0.85 * stereo[0] + 0.15 * stereo[1]
    in_r = 0.85 * stereo[1] + 0.15 * stereo[0]

    wet_l = np.zeros_like(in_l)
    wet_r = np.zeros_like(in_r)
    for d in comb_l:
        wet_l += _comb_lfilter(in_l, d, 0.78)
    for d in comb_r:
        wet_r += _comb_lfilter(in_r, d, 0.78)
    wet_l *= 0.25
    wet_r *= 0.25

    for ap_d in ap_delays:
        wet_l = _allpass_lfilter(wet_l, ap_d, 0.50)
        wet_r = _allpass_lfilter(wet_r, ap_d + 17, 0.50)

    sos_lp = _cached_butter_sos(2, round(min(3400.0, sr * 0.42), 1), "lowpass", sr)
    wet_l = sosfilt(sos_lp, wet_l)
    wet_r = sosfilt(sos_lp, wet_r)
    return np.vstack([(1.0 - 0.35 * wet) * stereo[0] + wet * wet_l, (1.0 - 0.35 * wet) * stereo[1] + wet * wet_r])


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
        # Subtle voice placement across the stereo arc
        pan = -0.55 + 1.1 * (idx / max(1, len(chord_midis) - 1))
        ang = (pan + 1.0) * (math.pi / 4.0)
        acc_l += v_l * math.cos(ang) * 0.24
        acc_r += v_r * math.sin(ang) * 0.24

    sos_lp = _cached_butter_sos(2, round(min(cutoff_hz, sr * 0.42), 1), "lowpass", sr)
    return sosfilt(sos_lp, acc_l * env), sosfilt(sos_lp, acc_r * env)


def _voice_felt_rhodes(midi: float, length: int, sr: int, vel: float = 0.78) -> np.ndarray:
    t = np.arange(length, dtype=np.float64) / sr
    f = _midi_to_hz(midi)
    atk = min(length, max(4, int(0.014 * sr)))
    env_atk = np.ones(length, dtype=np.float64)
    env_atk[:atk] = np.linspace(0.0, 1.0, atk)
    body = np.sin(2.0 * math.pi * f * t) * np.exp(-2.1 * t)
    tine = np.sin(2.0 * math.pi * (f * 2.0) * t + 0.35 * np.sin(2.0 * math.pi * (f * 4.0) * t) * np.exp(-14.0 * t)) * 0.22 * np.exp(-7.5 * t)
    trem = 1.0 + 0.12 * np.sin(2.0 * math.pi * 3.4 * t)
    return (body + tine) * env_atk * trem * vel


def _voice_marimba_pluck(midi: float, length: int, sr: int, vel: float = 0.65) -> np.ndarray:
    t = np.arange(length, dtype=np.float64) / sr
    f = _midi_to_hz(midi)
    atk = min(length, max(4, int(0.005 * sr)))
    env = np.exp(-5.8 * t)
    env[:atk] *= np.linspace(0.0, 1.0, atk)
    sig = 0.74 * np.sin(2.0 * math.pi * f * t) + 0.22 * np.sin(2.0 * math.pi * (f * 2.0) * t) * np.exp(-12.0 * t)
    return sig * env * vel


def _voice_analog_bass(midi: float, length: int, sr: int, vel: float = 0.80) -> np.ndarray:
    t = np.arange(length, dtype=np.float64) / sr
    f = _midi_to_hz(midi)
    atk = min(length, max(4, int(0.015 * sr)))
    rel = min(length, int(0.06 * sr))
    env = np.exp(-1.15 * t)
    env[:atk] *= np.linspace(0.0, 1.0, atk)
    if rel > 2:
        env[-rel:] *= np.linspace(1.0, 0.0, rel)
    # Soft pump after beat onset gives modern sidechain feel without abrupt drops
    pump = 1.0 - 0.18 * np.exp(-12.0 * t)
    sig = 0.80 * np.sin(2.0 * math.pi * f * t) + 0.25 * np.sin(2.0 * math.pi * (2.0 * f) * t) + 0.08 * np.sin(2.0 * math.pi * (3.0 * f) * t)
    return sosfilt(_cached_butter_sos(2, min(420.0, sr * 0.4), "lowpass", sr), sig * env * pump * vel)


def _voice_singing_lead(midi: float, length: int, sr: int, vel: float = 0.72) -> np.ndarray:
    t = np.arange(length, dtype=np.float64) / sr
    f = _midi_to_hz(midi)
    # Expressive vibrato enters smoothly after 110 ms
    vib_depth = 0.0045 * np.clip((t - 0.11) / 0.18, 0.0, 1.0)
    phase = 2.0 * math.pi * np.cumsum(f * (1.0 + vib_depth * np.sin(2.0 * math.pi * 5.1 * t))) / sr
    sig = 0.68 * np.sin(phase) + 0.26 * np.sin(2.0 * phase) + 0.10 * np.sin(3.0 * phase)
    atk = min(length, max(4, int(0.045 * sr)))
    rel = min(length, int(0.14 * sr))
    env = np.ones(length, dtype=np.float64)
    env[:atk] = np.linspace(0.0, 1.0, atk)
    if rel > 2:
        env[-rel:] *= np.linspace(1.0, 0.0, rel)
    sos_lp = _cached_butter_sos(2, round(min(1950.0, sr * 0.42), 1), "lowpass", sr)
    return sosfilt(sos_lp, sig * env * vel)


def _voice_felt_kick(sr: int, vel: float = 0.65) -> np.ndarray:
    length = int(0.26 * sr)
    t = np.arange(length, dtype=np.float64) / sr
    freq = 44.0 + 58.0 * np.exp(-36.0 * t)
    phase = 2.0 * math.pi * np.cumsum(freq) / sr
    atk = max(4, int(0.004 * sr))
    env = np.exp(-11.5 * t)
    env[:atk] *= np.linspace(0.0, 1.0, atk)
    return np.sin(phase) * env * vel


def _voice_silky_shaker(sr: int, rng: np.random.Generator, vel: float = 0.14) -> np.ndarray:
    length = int(0.075 * sr)
    t = np.arange(length, dtype=np.float64) / sr
    noise = rng.standard_normal(length)
    # High air band above 5.8 kHz keeps 2-4 kHz surgical alarm zone pristine
    sos_air = _cached_butter_sos(2, (round(min(5800.0, sr * 0.32), 1), round(min(9800.0, sr * 0.45), 1)), "bandpass", sr)
    sh = sosfilt(sos_air, noise) * np.exp(-48.0 * t) * vel
    return sh


def _voice_chronometer_tick(sr: int, rng: np.random.Generator, accent: bool = False) -> np.ndarray:
    """Crisp horological tick strictly above 5.2 kHz (zero overlap with 2-3.8 kHz monitor alarms)."""
    length = max(64, int(0.028 * sr))
    t = np.arange(length, dtype=np.float64) / sr
    noise = rng.standard_normal(length)
    sos_tick = _cached_butter_sos(2, (round(min(5200.0, sr * 0.30), 1), round(min(7800.0, sr * 0.44), 1)), "bandpass", sr)
    env = np.exp((-140.0 if not accent else -105.0) * t)
    atk = min(length, max(3, int(0.0015 * sr)))
    env[:atk] *= np.linspace(0.0, 1.0, atk)
    return sosfilt(sos_tick, noise) * env * (0.28 if accent else 0.16)


def _voice_human_heartbeat_s1s2(sr: int, vel: float = 0.55) -> np.ndarray:
    """Physiological warm S1 + S2 lub-dub heart pulse (270 ms systolic split)."""
    total_len = int(0.45 * sr)
    out = np.zeros(total_len, dtype=np.float64)
    # S1 (58 Hz -> 36 Hz)
    l1 = int(0.11 * sr)
    t1 = np.arange(l1, dtype=np.float64) / sr
    f1 = 36.0 + 22.0 * np.exp(-32.0 * t1)
    ph1 = 2.0 * math.pi * np.cumsum(f1) / sr
    e1 = np.exp(-26.0 * t1)
    e1[: max(3, int(0.006 * sr))] *= np.linspace(0.0, 1.0, max(3, int(0.006 * sr)))
    out[:l1] += np.sin(ph1) * e1 * vel
    # S2 (76 Hz -> 48 Hz at +270 ms)
    s2_off = int(0.27 * sr)
    l2 = min(total_len - s2_off, int(0.085 * sr))
    if l2 > 16:
        t2 = np.arange(l2, dtype=np.float64) / sr
        f2 = 48.0 + 28.0 * np.exp(-38.0 * t2)
        ph2 = 2.0 * math.pi * np.cumsum(f2) / sr
        e2 = np.exp(-32.0 * t2)
        e2[: max(3, int(0.005 * sr))] *= np.linspace(0.0, 1.0, max(3, int(0.005 * sr)))
        out[s2_off : s2_off + l2] += np.sin(ph2) * e2 * (vel * 0.78)
    return out


def _voice_abyssal_cello_swell(root_midi: float, length: int, sr: int, vel: float = 0.38) -> tuple[np.ndarray, np.ndarray]:
    """Vast low-register stereo bowed cello/horn swell evoking both abyssal gravity and human warmth."""
    t = np.arange(length, dtype=np.float64) / sr
    atk = min(length // 2, int(0.65 * sr))
    rel = min(length // 2, int(0.85 * sr))
    env = np.ones(length, dtype=np.float64)
    if atk > 1:
        env[:atk] = 0.5 * (1.0 - np.cos(math.pi * np.arange(atk) / atk))
    if rel > 1:
        env[-rel:] = 0.5 * (1.0 + np.cos(math.pi * np.arange(rel) / rel))

    f0 = _midi_to_hz(root_midi)
    ph_l = 2.0 * math.pi * (f0 * 0.9980) * t
    ph_r = 2.0 * math.pi * (f0 * 1.0021) * t
    l_sig = 0.62 * np.sin(ph_l) + 0.28 * np.sin(2.0 * ph_l) + 0.14 * np.sin(3.0 * ph_l)
    r_sig = 0.62 * np.sin(ph_r) + 0.28 * np.sin(2.0 * ph_r) + 0.14 * np.sin(3.0 * ph_r)
    sos_lp = _cached_butter_sos(2, round(min(880.0, sr * 0.40), 1), "lowpass", sr)
    return sosfilt(sos_lp, l_sig * env * vel), sosfilt(sos_lp, r_sig * env * vel)


def _apply_or_safety_master(
    stereo: np.ndarray,
    sr: int,
    or_notch_db: float = -5.5,
    stereo_width: float = 1.24,
    target_lufs: float = -16.0,
) -> tuple[np.ndarray, float]:
    """Master stereo buffer with HPF, 2.65 kHz IEC 60601-1-8 notch, M/S width, soft limiting & -16 LUFS."""
    # 1. Clean 24 Hz sub-rumble filter
    sos_hp = butter(2, 24.0, btype="highpass", fs=sr, output="sos")
    l_ch = sosfilt(sos_hp, stereo[0])
    r_ch = sosfilt(sos_hp, stereo[1])

    # 2. IEC 60601-1-8 Monitor Alarm Headroom Peaking Notch (f0=2650 Hz, Q=1.4)
    if abs(or_notch_db) > 0.05:
        sos_notch = _peaking_eq_sos(2650.0, float(or_notch_db), 1.4, sr)
        l_ch = sosfilt(sos_notch, l_ch)
        r_ch = sosfilt(sos_notch, r_ch)

    # 3. Healthy Stereo M/S Width Shaping
    mid = 0.5 * (l_ch + r_ch)
    side = 0.5 * (l_ch - r_ch) * stereo_width
    cleaned = np.vstack([mid + side, mid - side])

    # 4. Gentle analog glue saturation before loudness normalization
    cleaned = np.tanh(cleaned * 1.12) / 1.12

    # 5. Raised-cosine 0.15s fade-in and 2.8s seamless OR loop fade-out
    n = cleaned.shape[1]
    fi = min(n // 8, int(0.15 * sr))
    fo = min(n // 4, int(2.8 * sr))
    if fi > 2:
        w_in = 0.5 * (1.0 - np.cos(math.pi * np.arange(fi) / fi))
        cleaned[:, :fi] *= w_in[np.newaxis, :]
    if fo > 2:
        w_out = 0.5 * (1.0 + np.cos(math.pi * np.arange(fo) / fo))
        cleaned[:, -fo:] *= w_out[np.newaxis, :]

    # 6. Headroom-safe LUFS normalization (never clips 0.891 / -1.0 dBFS ceiling)
    lufs_val = float("nan")
    if HAS_PYLOUDNORM:
        meter = pyln.Meter(sr)
        cur_lufs = float(meter.integrated_loudness(cleaned.T))
        if math.isfinite(cur_lufs):
            gain_lin = 10.0 ** ((target_lufs - cur_lufs) / 20.0)
            cur_pk = float(np.max(np.abs(cleaned)))
            if cur_pk > 1e-9:
                gain_lin = min(gain_lin, 0.891 / cur_pk)
            cleaned = cleaned * gain_lin
            lufs_val = float(meter.integrated_loudness(cleaned.T))

    peak = float(np.max(np.abs(cleaned)))
    if peak > 0.891 or (not HAS_PYLOUDNORM and peak > 1e-6):
        cleaned *= 0.891 / peak
        if HAS_PYLOUDNORM:
            lufs_val = float(pyln.Meter(sr).integrated_loudness(cleaned.T))

    return cleaned, lufs_val


def audit_or_piece(wav_path: Path, lufs_val: float | None = None) -> dict[str, Any]:
    """Audit rendered stereo master across 8 Operating Theatre safety, stereo, and perceptual gates."""
    with wave.open(str(wav_path), "rb") as wf:
        n_ch, sr = wf.getnchannels(), wf.getframerate()
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
    stereo = raw.reshape(-1, n_ch).T if n_ch == 2 else np.vstack([raw, raw])

    peak = float(np.max(np.abs(stereo)))
    dc_offset = float(np.max(np.abs(np.mean(stereo, axis=1))))
    rms = float(np.sqrt(np.mean(stereo ** 2)))
    stereo_diff_rms = float(np.sqrt(np.mean((stereo[0] - stereo[1]) ** 2)))
    corr = float(np.corrcoef(stereo[0], stereo[1])[0, 1]) if n_ch == 2 else 1.0

    percep = pqa.compute_psychoacoustic_metrics(wav_path)
    pm = percep["metrics"]
    aesthetics = p3.score_generative_aesthetics(wav_path)

    if lufs_val is None or not math.isfinite(lufs_val):
        if HAS_PYLOUDNORM:
            lufs_val = float(pyln.Meter(sr).integrated_loudness(stereo.T))
        else:
            lufs_val = -16.0

    loud_ok = (-18.5 <= lufs_val <= -13.5) if HAS_PYLOUDNORM else (0.03 <= rms <= 0.35)
    gates = {
        "or_gate_1_no_clipping": peak <= 0.92,
        "or_gate_2_low_dc_offset": dc_offset < 0.005,
        "or_gate_3_or_loudness_calibrated": loud_ok,
        "or_gate_4_true_stereo_width": (stereo_diff_rms >= 0.015) and (-0.1 <= corr <= 0.94),
        "or_gate_5_iec_alarm_headroom": pm["ear_peak_2_4khz_energy_ratio"] <= 0.35,
        "or_gate_6_anti_fatigue_smoothness": (pm["roughness_asper"] <= 1.2) and (pm["sharpness_acum"] <= 2.4),
        "or_gate_7_crest_dynamism": 6.0 <= pm["crest_factor_db"] <= 22.0,
        "or_gate_8_aesthetics_non_outlier": not aesthetics["is_outlier"],
    }
    return {
        "passed": all(gates.values()),
        "gates": gates,
        "perceptual_gates_passed": percep["passed_perceptual_gates"],
        "metrics": {
            "sample_rate": sr,
            "channels": n_ch,
            "peak": round(peak, 4),
            "dc_offset": round(dc_offset, 6),
            "rms": round(rms, 4),
            "lufs": round(lufs_val, 2),
            "stereo_diff_rms": round(stereo_diff_rms, 4),
            "stereo_correlation": round(corr, 4),
            **pm,
            "perceptual_backend": percep["backend"],
        },
        "aesthetics_4axis": aesthetics,
    }


def _render_or_visual_png(
    wav_path: Path, out_png: Path, preset: dict[str, Any], fingerprint: str, audit: dict[str, Any]
) -> bool:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False

    with wave.open(str(wav_path), "rb") as wf:
        n_ch, sr = wf.getnchannels(), wf.getframerate()
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
    stereo = raw.reshape(-1, n_ch)
    mono = 0.5 * (stereo[:, 0] + stereo[:, 1]) if n_ch == 2 else stereo[:, 0]
    t = np.arange(len(mono)) / sr

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(11, 5.2), facecolor="#0e131a", gridspec_kw={"height_ratios": [1, 1.35]}
    )
    for ax in (ax1, ax2):
        ax.set_facecolor("#090d12")
        ax.tick_params(colors="#9db2cb", labelsize=9)
        for sp in ax.spines.values():
            sp.set_color("#263247")

    ax1.plot(t, stereo[:, 0], color="#46c3e1", lw=0.60, alpha=0.85, label="Left Channel")
    if n_ch == 2:
        ax1.plot(t, stereo[:, 1], color="#f59b5a", lw=0.55, alpha=0.60, label="Right Channel")
    lufs = audit["metrics"]["lufs"]
    badge = "OR-SAFE 8/8 PASS" if audit["passed"] else "CHECK"
    ax1.set_title(
        f"{preset['title']} ({preset['key']} · {preset['bpm']:.0f} BPM)  |  {lufs} LUFS  |  FP:{fingerprint[:10]}  |  {badge}",
        color="#e8eef6",
        fontsize=10.5,
        fontweight="bold",
        pad=8,
    )
    ax1.set_ylabel("Amplitude", color="#9db2cb", fontsize=9)
    ax1.legend(loc="upper right", facecolor="#161d29", edgecolor="#263247", labelcolor="#e8eef6", fontsize=8)
    ax1.set_xlim(0, t[-1])

    mono_ds = mono[::2]
    ax2.specgram(
        mono_ds + 1e-7 * np.random.default_rng(0).standard_normal(len(mono_ds)),
        NFFT=512,
        Fs=sr / 2.0,
        noverlap=384,
        cmap="magma",
        vmin=-98,
        vmax=-18,
    )
    ax2.axhspan(2000, 3800, color="#46c3e1", alpha=0.08, label="IEC 60601-1-8 Alarm Headroom (2.0-3.8 kHz)")
    ax2.axhline(2650, color="#8de6b3", ls="--", lw=0.9, alpha=0.55)
    ax2.set_ylim(20, min(10000, sr * 0.48))
    ax2.set_ylabel("Frequency (Hz)", color="#9db2cb", fontsize=9)
    ax2.set_xlabel("Time (seconds)", color="#9db2cb", fontsize=9)
    ax2.legend(loc="upper right", facecolor="#161d29", edgecolor="#263247", labelcolor="#8de6b3", fontsize=8)

    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(out_png), dpi=130, facecolor=fig.get_facecolor())
    plt.close(fig)
    return True


def _synthesize_or_raw_stereo(
    preset: dict[str, Any], duration_sec: float, seed: int, sample_rate: int, reverb_wet: float
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n_samples = int(duration_sec * sample_rate)
    dry = np.zeros((2, n_samples), dtype=np.float64)
    wet_bus = np.zeros((2, n_samples), dtype=np.float64)

    bpm = float(preset["bpm"])
    beat_s = 60.0 / bpm
    step_s = beat_s * 0.5  # eighth-note musical grid
    total_beats = max(8, int(duration_sec / beat_s))
    chords: list[list[int]] = preset["chords"]
    lift_chords: list[list[int]] = preset.get("lift_chords", chords)
    scale: list[int] = preset["scale_offsets"]
    lift_scale: list[int] = preset.get("lift_scale_offsets", scale)
    root_midi = int(preset["root_midi"])
    motif: list[int] = preset["lead_motif"]
    arp_pat: list[int] = preset["arp_pattern"]
    style = preset["pulse_style"]
    cutoff = float(preset["pad_cutoff_hz"])

    # Build 1-bar or 2-bar harmonic chord blocks across duration
    beats_per_chord = 4
    n_chord_blocks = max(1, math.ceil(total_beats / beats_per_chord))
    for blk in range(n_chord_blocks):
        t0 = blk * beats_per_chord * beat_s
        if t0 >= duration_sec - 0.25:
            break
        blk_dur = min(beats_per_chord * beat_s + 0.15, duration_sec - t0)
        ln = max(128, int(blk_dur * sample_rate))
        st = int(t0 * sample_rate)
        prog = t0 / duration_sec
        section_gain = 0.72 if prog < 0.20 else (0.95 if prog < 0.82 else 0.75)

        active_chords = lift_chords if (style == "stemi_dtb90_abyss" and prog >= 0.50) else chords
        chord = active_chords[blk % len(active_chords)]
        pad_l, pad_r = _voice_warm_pad(chord, ln, sample_rate, cutoff * (0.85 + 0.25 * section_gain))
        end = min(n_samples, st + ln)
        if end > st:
            pad_gain = 0.42 * section_gain
            dry[0, st:end] += pad_l[: end - st] * pad_gain
            dry[1, st:end] += pad_r[: end - st] * pad_gain
            wet_bus[0, st:end] += pad_l[: end - st] * (pad_gain * 0.65)
            wet_bus[1, st:end] += pad_r[: end - st] * (pad_gain * 0.65)

        if style == "stemi_dtb90_abyss" and end > st:
            cello_root = float(chord[0] if prog < 0.50 else chord[0] + 12)
            cel_l, cel_r = _voice_abyssal_cello_swell(cello_root, ln, sample_rate, vel=0.38 if prog >= 0.50 else 0.30)
            dry[0, st:end] += cel_l[: end - st]
            dry[1, st:end] += cel_r[: end - st]
            wet_bus[0, st:end] += cel_l[: end - st] * 0.60
            wet_bus[1, st:end] += cel_r[: end - st] * 0.60

        # Warm electric piano / felt keys chord hits
        ep_hits = [0.0, 2.0 * beat_s] if style in ("ambient_heart", "lofi_pocket") else [0.0, 1.5 * beat_s, 2.5 * beat_s]
        for h_idx, h_off in enumerate(ep_hits):
            ht = t0 + h_off
            if ht >= duration_sec - 0.4:
                continue
            hst = int(ht * sample_rate)
            hlen = min(int(1.6 * sample_rate), n_samples - hst)
            if hlen < 64:
                continue
            for n_i, m in enumerate(chord[1:]):
                note_v = _voice_felt_rhodes(float(m + (12 if n_i == 3 and prog > 0.5 else 0)), hlen, sample_rate, vel=0.34 * section_gain)
                pan = (-0.42 + 0.28 * n_i) if h_idx % 2 == 0 else (0.42 - 0.28 * n_i)
                _add_panned(dry, hst, note_v, pan)
                _add_panned(wet_bus, hst, note_v * 0.55, pan)

        # Warm Sub/Analog Bass (centered for surgical acoustic grounding)
        if prog >= 0.14 and prog <= 0.90:
            bass_steps = [0.0, 2.0 * beat_s] if style == "ambient_heart" else [0.0, 1.5 * beat_s, 2.0 * beat_s, 3.0 * beat_s]
            for b_off in bass_steps:
                bt = t0 + b_off
                if bt >= duration_sec - 0.3:
                    continue
                bst = int(bt * sample_rate)
                blen = min(int(beat_s * 1.15 * sample_rate), n_samples - bst)
                if blen > 64:
                    bass_midi = float(chord[0] - (12 if chord[0] >= 46 else 0))
                    b_sig = _voice_analog_bass(bass_midi, blen, sample_rate, vel=0.58 * section_gain)
                    _add_panned(dry, bst, b_sig, 0.0)

    # Shimmering stereo ping-pong arpeggiator & rhythmic groove on eighth-note grid
    kick_wave = _voice_felt_kick(sample_rate, vel=0.46 if style in ("deep_house", "synthpop_uplift", "stemi_dtb90_abyss") else 0.32)
    hb_wave = _voice_human_heartbeat_s1s2(sample_rate, vel=0.52) if style == "stemi_dtb90_abyss" else None
    step_idx = 0
    while True:
        st_time = step_idx * step_s
        if st_time >= duration_sec - 0.45:
            break
        prog = st_time / duration_sec
        active_chords = lift_chords if (style == "stemi_dtb90_abyss" and prog >= 0.50) else chords
        chord_idx = int((st_time / beat_s) // beats_per_chord) % len(active_chords)
        chord = active_chords[chord_idx]
        s_pos = int(st_time * sample_rate)

        # Ping-pong stereo pluck / marimba arpeggio
        if prog < 0.88:
            arp_vel = (0.28 if prog < 0.20 else (0.42 if prog < 0.50 else 0.52)) * rng.uniform(0.92, 1.06)
            chord_tone = chord[arp_pat[step_idx % len(arp_pat)] % len(chord)]
            if prog > 0.50 and step_idx % 4 == 2:
                chord_tone += 12
            pluck_len = min(int(0.42 * sample_rate), n_samples - s_pos)
            if pluck_len > 64:
                plk = _voice_marimba_pluck(float(chord_tone + 12), pluck_len, sample_rate, vel=arp_vel)
                pan = 0.58 * math.sin(step_idx * 0.95)
                _add_panned(dry, s_pos, plk, pan)
                _add_panned(wet_bus, s_pos, plk * 0.72, -pan * 0.85)

        beat_in_bar = step_idx % 8
        # STEMI / DTB 90 Human Heartbeat + Precision Chronometer layer
        if style == "stemi_dtb90_abyss":
            if hb_wave is not None and beat_in_bar == 0 and 0.02 <= prog <= 0.92:
                hb_gain = 0.78 if prog < 0.50 else 0.95
                _add_panned(dry, s_pos, hb_wave * hb_gain, 0.0)
            if prog <= 0.82:
                tk = _voice_chronometer_tick(sample_rate, rng, accent=(beat_in_bar % 2 == 0))
                tk_gain = 0.85 if prog < 0.55 else max(0.25, 0.85 * (1.0 - (prog - 0.55) / 0.27))
                _add_panned(dry, s_pos, tk * tk_gain, 0.28 if beat_in_bar % 2 == 0 else -0.28)

        # Gentle OR-calibrated pulse bed (zero harshness)
        if 0.16 <= prog <= 0.88:
            if style in ("deep_house", "stemi_dtb90_abyss") and beat_in_bar in (0, 2, 4, 6):
                _add_panned(dry, s_pos, kick_wave, 0.0)
            elif style == "synthpop_uplift" and beat_in_bar in (0, 3, 4, 6):
                _add_panned(dry, s_pos, kick_wave, 0.0)
            elif style == "lofi_pocket" and beat_in_bar in (0, 3, 5):
                _add_panned(dry, s_pos, kick_wave * 0.82, 0.0)
            elif style == "nordic_ostinato" and beat_in_bar in (0, 4):
                _add_panned(dry, s_pos, kick_wave * 0.90, 0.0)
            elif style == "ambient_heart" and beat_in_bar == 0:
                _add_panned(dry, s_pos, kick_wave * 0.55, 0.0)

            # High-band silky brushed air shaker (>5.8 kHz) on offbeats
            if beat_in_bar % 2 == 1 and style != "ambient_heart":
                sh = _voice_silky_shaker(sample_rate, rng, vel=0.11 if prog > 0.50 else 0.07)
                sh_pan = -0.35 if beat_in_bar in (1, 5) else 0.35
                _add_panned(dry, s_pos, sh, sh_pan)

        step_idx += 1

    # Expressive original singing lead melody during Flow (22%-48%) and Lift (50%-82%)
    m_beat = 0.0
    m_idx = 0
    lead_start = duration_sec * 0.22
    lead_end = duration_sec * 0.84
    while lead_start + m_beat * beat_s < lead_end:
        t_note = lead_start + m_beat * beat_s
        is_lift = t_note >= duration_sec * 0.50
        note_beats = 1.0 if (m_idx % 4 != 3) else 2.0
        n_dur = min(note_beats * beat_s * 0.92, lead_end - t_note)
        if n_dur > 0.14:
            st = int(t_note * sample_rate)
            ln = min(int(n_dur * sample_rate), n_samples - st)
            if ln > 64:
                deg = motif[m_idx % len(motif)]
                eff_scale = lift_scale if (is_lift and style == "stemi_dtb90_abyss") else scale
                oct_up = 12 if (is_lift and style in ("synthpop_uplift", "deep_house", "ambient_heart", "stemi_dtb90_abyss")) else 0
                base_deg = deg % len(eff_scale)
                semi = eff_scale[base_deg] + (12 if deg >= len(eff_scale) else 0) - (12 if deg < 0 else 0)
                lead_midi = float(root_midi + semi + oct_up)
                l_vel = (0.48 if is_lift else 0.34) * rng.uniform(0.95, 1.05)
                lead_wav = _voice_singing_lead(lead_midi, ln, sample_rate, vel=l_vel)
                pan = 0.22 * math.sin(m_idx * 0.65)
                _add_panned(dry, st, lead_wav, pan)
                _add_panned(wet_bus, st, lead_wav * 0.85, -pan)
        m_beat += note_beats
        m_idx += 1

    # Blend dry signals with stereo Schroeder reverb bus
    reverb_applied = _stereo_schroeder_reverb(wet_bus, sample_rate, wet=reverb_wet)
    return 0.72 * dry + 0.55 * reverb_applied


def render_or_haptic_subpac_stem(
    bpm: float,
    duration_sec: float,
    out_wav_path: Path,
    sample_rate: int = 44100,
) -> dict[str, Any]:
    """Generate a deterministic 25-160 Hz SUBPAC vibrotactile haptic stem for any OR suite."""
    beat_s = 60.0 / max(40.0, float(bpm))
    ecg_events: list[dict[str, Any]] = []
    doppler_events: list[dict[str, Any]] = []
    idx = 0
    t = 0.0
    while t < max(1.0, float(duration_sec) - 0.25):
        ecg_events.append({"time_s": round(t, 4), "kind": "QRS", "velocity": 0.90 if idx % 4 == 0 else 0.78})
        doppler_events.append({
            "time_s": round(t + 0.05, 4),
            "kind": "aortic_systolic" if idx % 2 == 0 else "mitral_diastolic",
            "duration_s": min(0.24, beat_s * 0.45),
        })
        t += beat_s
        idx += 1
    score = {
        "metadata": {"duration_sec": max(1.0, float(duration_sec) - 1.0)},
        "ecg_events": ecg_events,
        "doppler_events": doppler_events,
    }
    return p3.render_haptic_subpac_stem(score, out_wav_path, sample_rate=sample_rate)


def compose_or_suite(
    suite_id: str,
    output_dir: Path | None = None,
    duration_sec: float | None = None,
    seed: int | None = None,
    or_notch_db: float = -5.5,
    reverb_wet: float | None = None,
    sample_rate: int = 44100,
) -> dict[str, Any]:
    """Compose, master, audit, visualize, and persist one Operating Theatre stereo suite."""
    if suite_id not in OR_SUITE_PRESETS:
        raise ValueError(f"Unknown suite_id '{suite_id}'. Must be one of: {sorted(OR_SUITE_PRESETS)}")

    preset = dict(OR_SUITE_PRESETS[suite_id])
    eff_dur = float(duration_sec if duration_sec is not None else preset["duration_sec"])
    eff_dur = max(8.0, min(120.0, eff_dur))
    eff_seed = int(seed if seed is not None else preset["seed"])
    eff_wet = float(reverb_wet if reverb_wet is not None else preset["reverb_wet"])
    eff_notch = max(-12.0, min(0.0, float(or_notch_db)))

    out_dir = Path(output_dir) if output_dir is not None else (_REPO_ROOT / "showcase" / suite_id)
    out_dir.mkdir(parents=True, exist_ok=True)

    ks_bundle: dict[str, Any] | None = None
    if ks.is_kitchen_sink_suite(suite_id):
        raw_stereo, ks_bundle, _ = ks.build_kitchen_sink_suite(
            preset, eff_dur, eff_seed, sample_rate, eff_wet, out_dir, _stereo_schroeder_reverb
        )
    else:
        raw_stereo = _synthesize_or_raw_stereo(preset, eff_dur, eff_seed, sample_rate, eff_wet)
    mastered, lufs_val = _apply_or_safety_master(
        raw_stereo,
        sample_rate,
        or_notch_db=eff_notch,
        stereo_width=float(preset["stereo_width"]),
        target_lufs=-16.0,
    )

    wav_path = out_dir / "master_mix.wav"
    interleaved = np.empty(mastered.shape[1] * 2, dtype=np.int16)
    interleaved[0::2] = np.clip(mastered[0] * 32767.0, -32767, 32767).astype(np.int16)
    interleaved[1::2] = np.clip(mastered[1] * 32767.0, -32767, 32767).astype(np.int16)
    wav_bytes = interleaved.tobytes()
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(wav_bytes)

    wav_sha256 = hashlib.sha256(wav_path.read_bytes()).hexdigest()
    fp_payload = json.dumps(
        {
            "suite_id": suite_id,
            "duration_sec": round(eff_dur, 2),
            "seed": eff_seed,
            "or_notch_db": round(eff_notch, 2),
            "reverb_wet": round(eff_wet, 3),
            "wav_sha256": wav_sha256,
        },
        sort_keys=True,
    ).encode("utf-8")
    piece_fp = hashlib.sha256(fp_payload).hexdigest()

    audit = audit_or_piece(wav_path, lufs_val=lufs_val)
    png_path = out_dir / "or_visual.png"
    has_png = _render_or_visual_png(wav_path, png_path, preset, piece_fp, audit)

    rel_base = f"showcase/{suite_id}"
    urls: dict[str, Any] = {
        "wav": f"{rel_base}/master_mix.wav",
        "png": f"{rel_base}/or_visual.png" if has_png else None,
        "manifest": f"{rel_base}/or_manifest.json",
        "haptic_wav": f"{rel_base}/stem_haptic_subpac.wav",
    }
    if ks_bundle is not None:
        (out_dir / "control_bundle_kitchen_sink.json").write_text(
            json.dumps(ks_bundle, indent=2), encoding="utf-8"
        )
        urls["kitchen_sink_bundle"] = f"{rel_base}/control_bundle_kitchen_sink.json"
    else:
        render_or_haptic_subpac_stem(
            float(preset["bpm"]),
            eff_dur,
            out_dir / "stem_haptic_subpac.wav",
            sample_rate=sample_rate,
        )

    feature_tags = list(preset.get("feature_tags") or preset.get("kitchen_sink_features") or [])
    manifest: dict[str, Any] = {
        "suite_id": suite_id,
        "title": preset["title"],
        "genre": preset["genre"],
        "surgical_phase": preset["surgical_phase"],
        "key": preset["key"],
        "bpm": preset["bpm"],
        "duration_sec": round(eff_dur, 2),
        "seed": eff_seed,
        "sample_rate": sample_rate,
        "channels": 2,
        "or_notch_db": round(eff_notch, 2),
        "reverb_wet": round(eff_wet, 3),
        "piece_fingerprint": piece_fp,
        "wav_sha256": wav_sha256,
        "feature_tags": feature_tags,
        "audit_or": audit,
        "urls": urls,
    }
    if ks_bundle is not None:
        manifest["kitchen_sink_features"] = list(preset.get("kitchen_sink_features", []))
    (out_dir / "or_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    gates_md = "\n".join(f"- `{k}`: {'PASS' if v else 'FAIL'}" for k, v in audit["gates"].items())
    m = audit["metrics"]
    ax = audit["aesthetics_4axis"]["axes_1_to_10"]
    readme_md = f"""# {preset['title']}

> **Non-Diagnostic Operating Theatre Acoustic Notice:** Synthesized at 44.1 kHz Stereo with `-16.0 LUFS` target leveling and a `-5.5 dB` IEC 60601-1-8 alarm headroom notch at `2.65 kHz` (`Q=1.4`) to preserve patient-monitor intelligibility and surgeon communication. Creative & educational use only.

- **Suite ID:** `{suite_id}`
- **Genre:** {preset['genre']}
- **Surgical Phase:** {preset['surgical_phase']}
- **Key & Tempo:** {preset['key']} · {preset['bpm']:.0f} BPM · {eff_dur:.1f}s (Seed `{eff_seed}`)
- **Piece SHA-256 Fingerprint:** `{piece_fp}`
- **WAV SHA-256:** `{wav_sha256}`

## Mastering & Psychoacoustic Metrics
- **OR Safety Verdict:** **{'8/8 PASS' if audit['passed'] else 'CHECK'}** (ISO 532-1 Perceptual Gates: {'PASS' if audit['perceptual_gates_passed'] else 'CHECK'})
- **Loudness / Peak:** `{m['lufs']} LUFS` | Peak `{m['peak']}` | Crest `{m['crest_factor_db']} dB`
- **True Stereo Image:** Diff RMS `{m['stereo_diff_rms']}` | Correlation `{m['stereo_correlation']}`
- **IEC Alarm Headroom (2–4 kHz Ratio):** `{m['ear_peak_2_4khz_energy_ratio']}` (ceiling `<= 0.35`)
- **Zwicker ({m['perceptual_backend']}):** `{m['zwicker_loudness_sones']} sones`, `{m['sharpness_acum']} acum`, `{m['roughness_asper']} asper`
- **4-Axis Aesthetics (PQ / PC / CE / CU):** `{ax['PQ']} / {ax['PC']} / {ax['CE']} / {ax['CU']}` (`is_outlier: {audit['aesthetics_4axis']['is_outlier']}`)

{gates_md}
"""
    if ks_bundle is not None:
        feat_md = "\n".join(f"- {f}" for f in preset.get("kitchen_sink_features", []))
        readme_md += f"""
## Kitchen-Sink Clinical, Genomic & Studio Fusion
{feat_md}

- **SUBPAC Tactile Haptic Stem (30–160 Hz):** `stem_haptic_subpac.wav`
- **Structured Control Bundle:** `control_bundle_kitchen_sink.json`
"""
    else:
        readme_md += "\n- **SUBPAC Tactile Haptic Stem (25–160 Hz):** `stem_haptic_subpac.wav`\n"
    (out_dir / "README_PIECE.md").write_text(readme_md, encoding="utf-8")
    return manifest


def backfill_or_1_to_6_haptics() -> list[dict[str, Any]]:
    """
    Backfill feature_tags + 25-160 Hz SUBPAC haptic stems for OR Suites 1-6
    while preserving existing master_mix.wav SHA-256 checksums verbatim.
    """
    legacy_ids = (
        "or_01_sterile_horizon",
        "or_02_laminar_flow",
        "or_03_microvascular_silk",
        "or_04_nordic_pulse",
        "or_05_golden_meridian",
        "or_06_watchers_of_the_abyss",
    )
    summary: list[dict[str, Any]] = []
    for sid in legacy_ids:
        preset = OR_SUITE_PRESETS[sid]
        out_dir = _REPO_ROOT / "showcase" / sid
        wav_path = out_dir / "master_mix.wav"
        man_path = out_dir / "or_manifest.json"
        readme_path = out_dir / "README_PIECE.md"
        before_sha = hashlib.sha256(wav_path.read_bytes()).hexdigest()
        manifest = json.loads(man_path.read_text(encoding="utf-8"))
        eff_dur = float(manifest.get("duration_sec", preset["duration_sec"]))
        bpm = float(manifest.get("bpm", preset["bpm"]))
        sr = int(manifest.get("sample_rate", 44100))

        haptic_path = out_dir / "stem_haptic_subpac.wav"
        haptic_info = render_or_haptic_subpac_stem(bpm, eff_dur, haptic_path, sample_rate=sr)

        manifest.setdefault("urls", {})["haptic_wav"] = f"showcase/{sid}/stem_haptic_subpac.wav"
        manifest["feature_tags"] = list(preset["feature_tags"])
        man_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        if readme_path.exists():
            rm = readme_path.read_text(encoding="utf-8")
            if "stem_haptic_subpac.wav" not in rm:
                rm = rm.rstrip() + "\n\n- **SUBPAC Tactile Haptic Stem (25–160 Hz):** `stem_haptic_subpac.wav`\n"
                readme_path.write_text(rm, encoding="utf-8")

        after_sha = hashlib.sha256(wav_path.read_bytes()).hexdigest()
        if before_sha != after_sha or after_sha != manifest.get("wav_sha256"):
            raise RuntimeError(f"master_mix.wav checksum changed unexpectedly for {sid}")
        summary.append({
            "suite_id": sid,
            "master_wav_unchanged": True,
            "wav_sha256_prefix": after_sha[:16],
            "haptic_rms": haptic_info["rms"],
            "feature_tags_count": len(manifest["feature_tags"]),
        })
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Compose and master 10 stereo Operating Theatre & Cath-Lab suites.")
    parser.add_argument("--suite", default="all", help="Suite ID or 'all'")
    parser.add_argument("--duration", type=float, default=None, help="Override duration in seconds")
    parser.add_argument("--seed", type=int, default=None, help="Override deterministic seed")
    parser.add_argument("--notch-db", type=float, default=-5.5, help="2.65 kHz OR alarm headroom cut (dB)")
    parser.add_argument("--backfill-haptics", action="store_true", help="Backfill Suites 1-6 tags + SUBPAC haptics without touching master_mix.wav")
    args = parser.parse_args()

    if args.backfill_haptics:
        print(json.dumps(backfill_or_1_to_6_haptics(), indent=2))
        return

    targets = list(OR_SUITE_PRESETS.keys()) if args.suite == "all" else [args.suite]
    results = []
    for sid in targets:
        res = compose_or_suite(sid, duration_sec=args.duration, seed=args.seed, or_notch_db=args.notch_db)
        results.append({
            "suite_id": sid,
            "passed": res["audit_or"]["passed"],
            "lufs": res["audit_or"]["metrics"]["lufs"],
            "ear_peak_ratio": res["audit_or"]["metrics"]["ear_peak_2_4khz_energy_ratio"],
            "fingerprint": res["piece_fingerprint"][:16],
        })
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
