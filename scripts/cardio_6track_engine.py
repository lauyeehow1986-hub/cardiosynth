#!/usr/bin/env python3
"""
CardioSynth 6-Track Engine v2.1 (Synthetic + PhysioNet MIT-BIH & EPHNOGRAM + Live OSC)
======================================================================================
Reads real PhysioNet WFDB recordings or synthetic arrhythmia grammars and streams
time-aligned OSC 1.0 UDP packets into supercollider/cardio_6track_receiver.scd
(Qt Studio GUI on UDP 57120), or renders 6 anti-masked stereo WAV stems + master mix.

Supported Sources:
  1. --mitdb <ID>       PhysioNet MIT-BIH Arrhythmia Database (360 Hz + .atr beat/rhythm labels)
  2. --ephnogram <ID>   PhysioNet EPHNOGRAM Simultaneous ECG+PCG (8 kHz; real R-S1 EMD & S1/S2)
  3. --rr-csv <PATH>    Local CSV containing beat-to-beat 'rr_ms' intervals
  4. --rhythm <PRESET>  10 synthetic cardiac arrhythmia grammars

Notice: Generated waveforms and audio are for algorithmic music composition and
educational auditory display, not clinical diagnosis or patient monitoring.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import socket
import struct
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, find_peaks, hilbert, resample_poly, sosfilt, sosfiltfilt

try:
    import wfdb  # type: ignore

    HAS_WFDB = True
except ImportError:
    HAS_WFDB = False

try:
    import neurokit2 as nk  # type: ignore

    HAS_NEUROKIT = True
except ImportError:
    HAS_NEUROKIT = False

try:
    from pythonosc.udp_client import SimpleUDPClient  # type: ignore

    HAS_PYTHON_OSC = True
except ImportError:
    HAS_PYTHON_OSC = False

try:
    import pyloudnorm as pyln  # type: ignore

    HAS_PYLOUDNORM = True
except ImportError:
    HAS_PYLOUDNORM = False


SCALES: dict[str, list[int]] = {
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "lydian": [0, 2, 4, 6, 7, 9, 11],
    "minor_pentatonic": [0, 3, 5, 7, 10],
    "hirajoshi": [0, 2, 3, 7, 8],
    "whole_tone": [0, 2, 4, 6, 8, 10],
    "phrygian_dominant": [0, 1, 4, 5, 7, 8, 10],
}

MITDB_NORMAL_BEATS = {"N", "·", "e", "j"}
MITDB_BBB_BEATS = {"L", "R"}
MITDB_SVE_BEATS = {"A", "a", "J", "S"}
MITDB_VENTRICULAR_BEATS = {"V", "E", "F", "!"}
MITDB_PACED_BEATS = {"/", "f"}
MITDB_ALL_BEAT_SYMBOLS = (
    MITDB_NORMAL_BEATS | MITDB_BBB_BEATS | MITDB_SVE_BEATS | MITDB_VENTRICULAR_BEATS | MITDB_PACED_BEATS
)

RHYTHM_PRESETS: dict[str, dict[str, Any]] = {
    "normal_rsa": {
        "name": "Normal Sinus + Respiratory Sinus Arrhythmia",
        "default_bpm": 72.0, "default_atrial_bpm": 72.0, "pr_ms": 160.0, "qrs_ms": 88.0,
        "qtc_ms": 410.0, "e_vel_ms": 0.85, "a_vel_ms": 0.55, "dt_ms": 190.0, "ivrt_ms": 75.0,
        "systolic_vel_ms": 1.30, "vti_cm": 21.0, "default_reynolds": 1400.0,
        "has_a_wave": True, "dissociated": False,
    },
    "atrial_flutter_3_1": {
        "name": "Atrial Flutter (3:1 AV Block)",
        "default_bpm": 100.0, "default_atrial_bpm": 300.0, "pr_ms": 140.0, "qrs_ms": 90.0,
        "qtc_ms": 420.0, "e_vel_ms": 0.80, "a_vel_ms": 0.28, "dt_ms": 165.0, "ivrt_ms": 70.0,
        "systolic_vel_ms": 1.15, "vti_cm": 18.0, "default_reynolds": 1650.0,
        "has_a_wave": True, "dissociated": False,
    },
    "atrial_flutter_var": {
        "name": "Atrial Flutter (Variable 2:1 / 3:1 / 4:1 Block)",
        "default_bpm": 95.0, "default_atrial_bpm": 300.0, "pr_ms": 145.0, "qrs_ms": 92.0,
        "qtc_ms": 425.0, "e_vel_ms": 0.78, "a_vel_ms": 0.25, "dt_ms": 170.0, "ivrt_ms": 72.0,
        "systolic_vel_ms": 1.10, "vti_cm": 17.5, "default_reynolds": 1700.0,
        "has_a_wave": True, "dissociated": False,
    },
    "ventricular_bigeminy": {
        "name": "Ventricular Bigeminy (PVC + Full Compensatory Pause)",
        "default_bpm": 76.0, "default_atrial_bpm": 76.0, "pr_ms": 155.0, "qrs_ms": 90.0,
        "qtc_ms": 430.0, "e_vel_ms": 0.82, "a_vel_ms": 0.50, "dt_ms": 185.0, "ivrt_ms": 80.0,
        "systolic_vel_ms": 1.25, "vti_cm": 19.5, "default_reynolds": 1550.0,
        "has_a_wave": True, "dissociated": False,
    },
    "wenckebach_4_3": {
        "name": "Mobitz Type I AV Block (Wenckebach 4:3)",
        "default_bpm": 82.0, "default_atrial_bpm": 82.0, "pr_ms": 160.0, "qrs_ms": 94.0,
        "qtc_ms": 418.0, "e_vel_ms": 0.85, "a_vel_ms": 0.52, "dt_ms": 195.0, "ivrt_ms": 78.0,
        "systolic_vel_ms": 1.25, "vti_cm": 20.0, "default_reynolds": 1500.0,
        "has_a_wave": True, "dissociated": False,
    },
    "mobitz_ii_3_1": {
        "name": "Mobitz Type II High-Grade Block (3:1)",
        "default_bpm": 88.0, "default_atrial_bpm": 88.0, "pr_ms": 170.0, "qrs_ms": 132.0,
        "qtc_ms": 435.0, "e_vel_ms": 0.80, "a_vel_ms": 0.50, "dt_ms": 200.0, "ivrt_ms": 82.0,
        "systolic_vel_ms": 1.20, "vti_cm": 19.0, "default_reynolds": 1480.0,
        "has_a_wave": True, "dissociated": False,
    },
    "complete_av_block": {
        "name": "Complete (3rd-Degree) AV Block (Dual-Clock Dissociation)",
        "default_bpm": 38.0, "default_atrial_bpm": 85.0, "pr_ms": 0.0, "qrs_ms": 146.0,
        "qtc_ms": 455.0, "e_vel_ms": 0.78, "a_vel_ms": 0.44, "dt_ms": 235.0, "ivrt_ms": 95.0,
        "systolic_vel_ms": 1.05, "vti_cm": 17.0, "default_reynolds": 1380.0,
        "has_a_wave": True, "dissociated": True,
    },
    "atrial_fibrillation": {
        "name": "Atrial Fibrillation (Irregularly Irregular)",
        "default_bpm": 98.0, "default_atrial_bpm": 0.0, "pr_ms": 0.0, "qrs_ms": 92.0,
        "qtc_ms": 428.0, "e_vel_ms": 0.90, "a_vel_ms": 0.0, "dt_ms": 145.0, "ivrt_ms": 62.0,
        "systolic_vel_ms": 1.35, "vti_cm": 16.5, "default_reynolds": 2850.0,
        "has_a_wave": False, "dissociated": False,
    },
    "ventricular_tachycardia": {
        "name": "Monomorphic Ventricular Tachycardia",
        "default_bpm": 156.0, "default_atrial_bpm": 82.0, "pr_ms": 0.0, "qrs_ms": 154.0,
        "qtc_ms": 460.0, "e_vel_ms": 0.62, "a_vel_ms": 0.0, "dt_ms": 115.0, "ivrt_ms": 50.0,
        "systolic_vel_ms": 0.90, "vti_cm": 12.0, "default_reynolds": 2400.0,
        "has_a_wave": False, "dissociated": False,
    },
    "torsades_de_pointes": {
        "name": "Torsades de Pointes (Polymorphic Twisting-Axis VT)",
        "default_bpm": 172.0, "default_atrial_bpm": 0.0, "pr_ms": 0.0, "qrs_ms": 160.0,
        "qtc_ms": 540.0, "e_vel_ms": 0.55, "a_vel_ms": 0.0, "dt_ms": 105.0, "ivrt_ms": 48.0,
        "systolic_vel_ms": 0.85, "vti_cm": 11.0, "default_reynolds": 3250.0,
        "has_a_wave": False, "dissociated": False,
    },
}


def doppler_shift_hz(velocity_m_s: float, f0_mhz: float = 2.5, angle_deg: float = 15.0) -> float:
    return abs((2.0 * (f0_mhz * 1e6) * velocity_m_s * math.cos(math.radians(angle_deg))) / 1540.0)


def reynolds_to_filter_q(reynolds_number: float) -> float:
    return round(max(0.8, min(12.0, 12.0 - (reynolds_number - 1200.0) / 280.0)), 3)


def bjorklund(pulses: int, steps: int, rotate: int = 0) -> list[int]:
    if pulses <= 0:
        return [0] * steps
    if pulses >= steps:
        return [1] * steps
    pattern = [[1] for _ in range(pulses)]
    remainder = [[0] for _ in range(steps - pulses)]
    while len(remainder) > 1:
        count = min(len(pattern), len(remainder))
        for i in range(count):
            pattern[i].extend(remainder.pop(0))
        if len(remainder) == 0 and len(pattern) > count:
            remainder = pattern[count:]
            pattern = pattern[:count]
    flat = [bit for grp in (pattern + remainder) for bit in grp]
    r = rotate % steps
    return flat[-r:] + flat[:-r] if r else flat


def midi_to_hz(midi_note: float) -> float:
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


def markov_next_degree(curr_idx: int, scale_len: int, rng: random.Random, temperature: float) -> int:
    steps = [-3, -2, -1, 0, 1, 2, 3]
    costs = [2.4, 1.3, 0.35, 0.75, 0.35, 1.3, 2.4]
    temp = max(0.2, min(1.6, temperature))
    weights = [math.exp(-c / temp) for c in costs]
    return (curr_idx + rng.choices(steps, weights=weights, k=1)[0]) % scale_len


def compute_hrv_metrics(rr_ms_list: list[float]) -> dict[str, float]:
    arr = np.array(rr_ms_list, dtype=float) if rr_ms_list else np.array([800.0])
    diffs = np.diff(arr) if len(arr) > 1 else np.array([0.0])
    sdnn = float(np.std(arr))
    rmssd = float(np.sqrt(np.mean(diffs ** 2)))
    pnn50 = float(np.mean(np.abs(diffs) > 50.0) * 100.0) if len(diffs) else 0.0
    sd1 = rmssd / math.sqrt(2.0)
    sd2 = math.sqrt(max(0.0, 2.0 * (sdnn ** 2) - 0.5 * (rmssd ** 2)))
    sampen_proxy = round(min(2.5, (rmssd / max(1.0, float(np.mean(arr)))) * 6.5), 3)
    return {
        "beat_count": int(len(rr_ms_list)),
        "mean_rr_ms": round(float(np.mean(arr)), 2),
        "sdnn_ms": round(sdnn, 2),
        "rmssd_ms": round(rmssd, 2),
        "pnn50_pct": round(pnn50, 2),
        "sd1_ms": round(sd1, 2),
        "sd2_ms": round(sd2, 2),
        "sampen_proxy": sampen_proxy,
        "markov_temperature": round(max(0.2, min(1.4, 0.2 + rmssd / 110.0)), 3),
    }


def _estimate_st_deviation_mv(ecg: np.ndarray, r_idx: int, fs: float) -> float:
    n = len(ecg)
    pr_a, pr_b = max(0, r_idx - int(0.090 * fs)), max(1, r_idx - int(0.050 * fs))
    st_a, st_b = min(n - 1, r_idx + int(0.060 * fs)), min(n, r_idx + int(0.090 * fs))
    if pr_b <= pr_a or st_b <= st_a:
        return 0.0
    return round(float(np.clip(float(np.median(ecg[st_a:st_b])) - float(np.median(ecg[pr_a:pr_b])), -0.5, 0.5)), 3)


def _detect_r_peaks_ecg(ecg: np.ndarray, fs: float) -> np.ndarray:
    ecg_clean = np.nan_to_num(np.asarray(ecg, dtype=np.float64), nan=0.0)
    if HAS_NEUROKIT:
        try:
            _, info = nk.ecg_peaks(ecg_clean, sampling_rate=int(round(fs)), correct_artifacts=True)
            peaks = np.asarray(info["ECG_R_Peaks"], dtype=int)
            if len(peaks) >= 3:
                return peaks
        except Exception:
            pass
    if HAS_WFDB:
        try:
            from wfdb import processing as wproc  # type: ignore

            xqrs = wproc.XQRS(sig=ecg_clean, fs=fs)
            xqrs.detect(verbose=False)
            if len(xqrs.qrs_inds) >= 3:
                return np.asarray(xqrs.qrs_inds, dtype=int)
        except Exception:
            pass
    sos = butter(3, [5.0, min(18.0, fs * 0.45)], btype="bandpass", fs=fs, output="sos")
    bp = sosfiltfilt(sos, ecg_clean)
    diff_sq = np.diff(bp, prepend=bp[0]) ** 2
    win = max(3, int(round(0.11 * fs)))
    mwi = np.convolve(diff_sq, np.ones(win) / win, mode="same")
    min_dist = max(1, int(round(0.28 * fs)))
    prom = max(float(np.percentile(mwi, 85)) * 0.35, float(np.std(mwi)) * 0.5, 1e-9)
    peaks, _ = find_peaks(mwi, distance=min_dist, prominence=prom)
    half_ref = max(1, int(round(0.04 * fs)))
    refined = [
        max(0, p - half_ref) + int(np.argmax(np.abs(bp[max(0, p - half_ref) : min(len(bp), p + half_ref + 1)])))
        for p in peaks
    ]
    return np.array(sorted(set(refined)), dtype=int)


def _extract_pcg_s1_s2_features(pcg: np.ndarray, fs: float, r_peaks_s: np.ndarray) -> list[dict[str, float]]:
    pcg_sig = np.nan_to_num(np.asarray(pcg, dtype=np.float64), nan=0.0)
    work_fs = float(fs)
    if work_fs > 2500.0:
        down = int(round(work_fs / 2000.0))
        pcg_sig = resample_poly(pcg_sig, 1, down)
        work_fs = work_fs / down

    sos_fhs = butter(3, [25.0, 140.0], btype="bandpass", fs=work_fs, output="sos")
    pcg_fhs = sosfiltfilt(sos_fhs, pcg_sig)
    env = np.abs(hilbert(pcg_fhs))
    sm_win = max(3, int(round(0.020 * work_fs)))
    env_sm = np.convolve(env, np.ones(sm_win) / sm_win, mode="same")
    env_norm = env_sm / (float(np.percentile(env_sm, 99.5)) + 1e-9)

    sos_mur = butter(3, [200.0, min(600.0, work_fs * 0.45)], btype="bandpass", fs=work_fs, output="sos")
    pcg_mur = sosfiltfilt(sos_mur, pcg_sig)

    def _centroid(seg: np.ndarray, lo_hz: float, hi_hz: float, default_hz: float) -> float:
        if len(seg) < 16:
            return default_hz
        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
        freqs = np.fft.rfftfreq(len(seg), d=1.0 / work_fs)
        mask = (freqs >= lo_hz) & (freqs <= hi_hz)
        denom = float(np.sum(spec[mask]))
        if not np.any(mask) or denom < 1e-9:
            return default_hz
        return float(np.sum(freqs[mask] * spec[mask]) / denom)

    n_tot = len(pcg_sig)
    med_rr = float(np.median(np.diff(r_peaks_s))) if len(r_peaks_s) > 1 else 0.8
    out: list[dict[str, float]] = []

    for i, t_r in enumerate(r_peaks_s):
        rr_s = max(0.30, min(1.85, float(r_peaks_s[i + 1] - t_r) if i + 1 < len(r_peaks_s) else med_rr))
        s1_a, s1_b = max(0, int((t_r + 0.015) * work_fs)), min(n_tot, int((t_r + min(0.135, rr_s * 0.24)) * work_fs))
        if s1_b > s1_a + 4:
            s1_idx = s1_a + int(np.argmax(env_norm[s1_a:s1_b]))
            s1_t, s1_gain = s1_idx / work_fs, float(np.clip(env_norm[s1_idx], 0.35, 1.0))
            s1_hz = _centroid(pcg_fhs[max(0, s1_idx - int(0.04 * work_fs)) : min(n_tot, s1_idx + int(0.05 * work_fs))], 32.0, 120.0, 56.0)
        else:
            s1_t, s1_gain, s1_hz = t_r + 0.038, 0.85, 56.0

        s2_a, s2_b = max(0, int((t_r + max(0.19, (s1_t - t_r) + 0.14)) * work_fs)), min(n_tot, int((t_r + min(0.46, rr_s * 0.58)) * work_fs))
        if s2_b > s2_a + 4:
            s2_idx = s2_a + int(np.argmax(env_norm[s2_a:s2_b]))
            s2_t, s2_gain = s2_idx / work_fs, float(np.clip(env_norm[s2_idx], 0.25, 0.95))
            s2_hz = _centroid(pcg_fhs[max(0, s2_idx - int(0.035 * work_fs)) : min(n_tot, s2_idx + int(0.045 * work_fs))], 45.0, 140.0, 88.0)
        else:
            s2_t, s2_gain, s2_hz = s1_t + min(0.30, rr_s * 0.34), 0.72, 88.0

        sys_a, sys_b = max(0, int(s1_t * work_fs)), min(n_tot, int(s2_t * work_fs))
        if sys_b > sys_a + 16:
            e_fhs = float(np.sqrt(np.mean(pcg_fhs[sys_a:sys_b] ** 2))) + 1e-9
            e_mur = float(np.sqrt(np.mean(pcg_mur[sys_a:sys_b] ** 2)))
            re_est = float(np.clip(1250.0 + (e_mur / e_fhs) * 3200.0, 1200.0, 4200.0))
        else:
            re_est = 1450.0

        out.append({
            "t_r": float(t_r), "rr_s": rr_s,
            "emd_ms": round(max(12.0, (s1_t - t_r) * 1000.0), 2),
            "s1_t": round(s1_t, 4), "s1_hz": round(s1_hz, 1), "s1_gain": round(s1_gain, 3),
            "s2_t": round(s2_t, 4), "s2_hz": round(s2_hz, 1), "s2_gain": round(s2_gain, 3),
            "systole_s": round(max(0.14, s2_t - s1_t), 4),
            "reynolds": round(re_est, 1),
        })
    return out


def _require_wfdb() -> None:
    if not HAS_WFDB:
        raise ImportError("Install 'wfdb' to stream PhysioNet MIT-BIH & EPHNOGRAM records: pip install wfdb")


def _read_wfdb_slice(record_name: str, pn_dir: str, start_sec: float, duration_sec: float, local_dir: Path | None) -> tuple[Any, float, int, int]:
    _require_wfdb()
    target = str(local_dir / record_name) if local_dir else record_name
    use_pn = None if local_dir else pn_dir
    hdr = wfdb.rdheader(target, pn_dir=use_pn)
    fs = float(hdr.fs)
    sampfrom = max(0, int(round(start_sec * fs)))
    sampto = min(int(hdr.sig_len), sampfrom + int(round(duration_sec * fs))) if hdr.sig_len else sampfrom + int(round(duration_sec * fs))
    rec = wfdb.rdrecord(target, sampfrom=sampfrom, sampto=sampto, pn_dir=use_pn)
    return rec, fs, sampfrom, sampto


def score_from_mitdb_record(
    record_name: str, start_sec: float = 0.0, duration_sec: float = 30.0, emd_ms: float = 35.0,
    reynolds_override: float | None = None, scale: str = "dorian", root_midi: int = 48,
    seed: int = 42, local_dir: Path | None = None, preloaded_record: Any = None, preloaded_ann: Any = None,
) -> dict[str, Any]:
    if preloaded_record is not None and preloaded_ann is not None:
        rec, ann = preloaded_record, preloaded_ann
        fs, sampfrom = float(rec.fs), int(round(start_sec * float(rec.fs)))
    else:
        rec, fs, sampfrom, sampto = _read_wfdb_slice(record_name, "mitdb", start_sec, duration_sec, local_dir)
        target = str(local_dir / record_name) if local_dir else record_name
        ann = wfdb.rdann(target, "atr", sampfrom=sampfrom, sampto=sampto, pn_dir=None if local_dir else "mitdb")

    sig = np.asarray(rec.p_signal, dtype=np.float64)
    ecg_ch0 = sig[:, 0] if sig.ndim == 2 else sig
    ecg_ch1 = sig[:, 1] if (sig.ndim == 2 and sig.shape[1] > 1) else None
    rng, scale_intervals = random.Random(seed), SCALES[scale]
    degree = rng.randrange(len(scale_intervals))

    ecg_events, doppler_events, pcg_events, pad_chords = [], [], [], []
    hrv_updates, st_events, turb_events, rr_list_ms = [], [], [], []
    current_rhythm, beats, blocked_p_times = "(N", [], []

    for smp, sym, aux in zip(ann.sample, ann.symbol, ann.aux_note):
        rel_smp = int(smp) - sampfrom
        t_s = max(0.0, rel_smp / fs)
        note_clean = (aux or "").replace("\x00", "").strip()
        if sym == "+" and note_clean:
            current_rhythm = note_clean
        elif sym == "x":
            blocked_p_times.append(t_s)
        elif sym in MITDB_ALL_BEAT_SYMBOLS and 0 <= rel_smp < len(ecg_ch0):
            beats.append((rel_smp, t_s, sym, current_rhythm))

    for bp_t in blocked_p_times:
        ecg_events.append({"time_s": round(bp_t, 4), "kind": "P_wave", "track": 2, "midi": root_midi + 24 + scale_intervals[degree], "velocity": 0.50, "duration_s": 0.13, "blocked_av": True})

    if len(beats) < 2:
        raise ValueError(f"MIT-BIH record '{record_name}' yielded fewer than 2 beat annotations in slice.")

    med_rr, prev_rr_ms, re_history = float(np.median(np.diff([b[1] for b in beats]))), None, []

    for idx, (rel_smp, t_s, sym, rhy_tag) in enumerate(beats):
        rr_s = max(0.26, min(2.2, (beats[idx + 1][1] - t_s) if idx + 1 < len(beats) else med_rr))
        rr_ms = round(rr_s * 1000.0, 2)
        rr_list_ms.append(rr_ms)

        is_pvc, is_bbb, is_sve = sym in MITDB_VENTRICULAR_BEATS, sym in MITDB_BBB_BEATS, sym in MITDB_SVE_BEATS
        in_afib, in_afl, in_vt = ("AFIB" in rhy_tag), ("AFL" in rhy_tag), (("VT" in rhy_tag) or ("VFL" in rhy_tag))
        qrs_ms = 148.0 if is_pvc else (132.0 if is_bbb else 90.0)
        fm_ratio = 2.5 if qrs_ms >= 120.0 else 2.0
        st_mv = _estimate_st_deviation_mv(ecg_ch0, rel_smp, fs)
        if idx % 2 == 0:
            st_events.append({"time_s": round(t_s, 4), "st_dev_mv": st_mv, "qtc_ms": 445.0 if is_pvc else 415.0, "t_polarity": 1})

        axis_deg = round(math.degrees(math.atan2(float(ecg_ch0[rel_smp]), float(ecg_ch1[rel_smp]) + 1e-6)), 1) if ecg_ch1 is not None else (-45.0 if is_pvc else 45.0)
        re_num = float(reynolds_override) if reynolds_override is not None else (3100.0 if in_vt else (2750.0 if in_afib else (2250.0 if is_pvc else 1480.0)))
        re_history.append(re_num)
        filter_q = reynolds_to_filter_q(re_num)
        if idx == 0 or abs(re_num - re_history[-2]) > 250.0:
            turb_events.append({"time_s": round(t_s, 4), "reynolds": re_num, "filter_q": filter_q, "spectral_bw_hz": round(1600.0 / filter_q, 1)})
        if idx >= 4 and (idx % 8 == 0 or idx == len(beats) - 1):
            hrv_updates.append({"time_s": round(t_s, 4), **compute_hrv_metrics(rr_list_ms[-16:])})

        if in_afl:
            sub_n = max(2, min(4, int(round(rr_s / 0.20))))
            sub_dt = rr_s / sub_n
            for s_i in range(sub_n):
                ecg_events.append({"time_s": round(t_s + s_i * sub_dt, 4), "kind": "F_wave", "track": 2, "midi": root_midi + 24 + scale_intervals[(degree + s_i * 2) % len(scale_intervals)], "velocity": 0.48 if s_i > 0 else 0.62, "duration_s": round(sub_dt * 0.7, 4)})
        elif (not in_afib) and (not in_vt) and (not is_pvc):
            ecg_events.append({"time_s": round(max(0.0, t_s - (0.125 if is_sve else 0.160)), 4), "kind": "P_wave", "track": 2, "midi": root_midi + (19 if is_sve else 12) + scale_intervals[(degree + 2) % len(scale_intervals)], "velocity": 0.54 if is_sve else 0.38, "duration_s": 0.12})

        if prev_rr_ms is not None and abs(rr_ms - prev_rr_ms) > 50.0:
            ecg_events.append({"time_s": round(t_s + 0.025, 4), "kind": "pNN50_sparkle", "track": 2, "midi": root_midi + 36 + scale_intervals[(degree + 4) % len(scale_intervals)], "velocity": 0.36, "duration_s": 0.18})
        prev_rr_ms = rr_ms

        degree = markov_next_degree(degree, len(scale_intervals), rng, 1.05 if in_afib else (0.42 + 0.45 * min(1.0, max(0.1, (1.1 - rr_s)))))
        ecg_events.append({"time_s": round(t_s, 4), "kind": "PVC_QRS" if is_pvc else "QRS", "track": 1, "midi": root_midi + scale_intervals[degree] - (5 if is_pvc else 0), "velocity": 0.72 if is_pvc else round(min(0.96, 0.72 + 0.18 * (1.0 - min(rr_s, 1.0))), 3), "duration_s": round(min(0.55, rr_s * 0.52), 4), "rr_ms": rr_ms, "qrs_ms": qrs_ms, "axis_deg": axis_deg, "pan": 0.25 if is_pvc else -0.15, "fm_ratio": fm_ratio, "beat_symbol": sym, "rhythm_tag": rhy_tag, "mpe_pitch_bend_semitones": round(st_mv * 0.6, 3), "mpe_cc74_timbre": int(min(127, max(16, (re_num / 4500.0) * 127.0)))})

        mech = t_s + (emd_ms / 1000.0)
        sys_vel = (0.78 if is_pvc else (0.95 if in_vt else 1.28)) * (1.45 if re_num > 3000.0 else 1.0)
        sys_dur = min(0.32, rr_s * 0.34)
        doppler_events.append({"time_s": round(mech, 4), "kind": "aortic_systolic", "track": 3, "direction": "reverse", "pan": 0.60, "velocity_m_s": round(sys_vel, 3), "vti_cm": 14.0 if is_pvc else 20.5, "doppler_hz": round(doppler_shift_hz(sys_vel), 1), "reynolds": re_num, "filter_q": filter_q, "alias_flag": sys_vel > 2.2, "duration_s": round(sys_dur, 4)})
        pcg_events.append({"time_s": round(mech, 4), "kind": "S1", "track": 5, "center_hz": 48.0 if is_pvc else 56.0, "gain": 0.72 if is_pvc else 0.90, "duration_s": 0.095})
        s2_t = mech + sys_dur
        pcg_events.append({"time_s": round(s2_t, 4), "kind": "S2", "track": 5, "center_hz": 88.0, "gain": 0.75, "duration_s": 0.068})

        e_t = s2_t + 0.072
        diastole_avail = max(0.05, (t_s + rr_s) - e_t)
        if diastole_avail > 0.11:
            e_vel, dt_ms = (0.60 if in_vt else 0.88), (145.0 if in_afib else 190.0)
            e_dur = min((dt_ms * 1.4) / 1000.0, diastole_avail * 0.55)
            doppler_events.append({"time_s": round(e_t, 4), "kind": "mitral_E", "track": 4, "direction": "forward", "pan": -0.60, "velocity_m_s": e_vel, "dt_ms": dt_ms, "ivrt_ms": 72.0, "doppler_hz": round(doppler_shift_hz(e_vel), 1), "reynolds": re_num, "filter_q": filter_q, "alias_flag": False, "duration_s": round(e_dur, 4)})
            if (not in_afib) and (not in_vt) and (not is_pvc) and diastole_avail > 0.22:
                a_t = (t_s + rr_s) - 0.11
                if a_t > e_t + e_dur * 0.60:
                    a_vel = 0.30 if in_afl else 0.54
                    doppler_events.append({"time_s": round(a_t, 4), "kind": "mitral_A", "track": 4, "direction": "forward", "pan": -0.45, "velocity_m_s": a_vel, "ea_ratio": round(e_vel / a_vel, 2), "doppler_hz": round(doppler_shift_hz(a_vel), 1), "reynolds": re_num, "filter_q": filter_q, "alias_flag": False, "duration_s": 0.10})
        if idx % 4 == 0:
            pad_chords.append({"time_s": round(t_s, 4), "track": 6, "midi_notes": [root_midi + scale_intervals[degree], root_midi + scale_intervals[(degree + 2) % len(scale_intervals)], root_midi + 12 + scale_intervals[(degree + 4) % len(scale_intervals)]], "duration_s": round(min(4.2, rr_s * 3.8), 4), "st_detune_cents": round(st_mv * 35.0, 2), "qtc_release_s": 0.65})

    hrv = compute_hrv_metrics(rr_list_ms)
    mean_re = round(float(np.mean(re_history)), 1)
    score: dict[str, Any] = {
        "metadata": {
            "schema_version": "2.1-physionet-wfdb-6track", "source_database": "physionet:mitdb", "record_name": record_name,
            "rhythm": f"mitdb_{record_name}", "rhythm_name": f"PhysioNet MIT-BIH Record {record_name} (fs={int(fs)} Hz, {start_sec:.0f}s+{duration_sec:.0f}s)",
            "bpm": round(60000.0 / hrv["mean_rr_ms"], 2), "atrial_bpm": round(60000.0 / hrv["mean_rr_ms"], 2),
            "dissociated": len(blocked_p_times) > 0, "duration_sec": round(max(duration_sec, beats[-1][1] + 0.8), 2),
            "emd_ms": emd_ms, "reynolds_number": mean_re, "doppler_filter_q": reynolds_to_filter_q(mean_re),
            "scale": scale, "root_midi": root_midi, "seed": seed, "hrv_summary": hrv,
            "annotation_summary": {
                "total_beats": len(beats), "pvc_beats": sum(1 for b in beats if b[2] in MITDB_VENTRICULAR_BEATS),
                "bbb_beats": sum(1 for b in beats if b[2] in MITDB_BBB_BEATS), "blocked_p_waves": len(blocked_p_times),
                "rhythms_seen": sorted({b[3] for b in beats}),
            },
        },
        "ecg_events": sorted(ecg_events, key=lambda x: x["time_s"]),
        "doppler_events": sorted(doppler_events, key=lambda x: x["time_s"]),
        "pcg_events": sorted(pcg_events, key=lambda x: x["time_s"]),
        "pad_chords": pad_chords, "hrv_updates": hrv_updates, "st_events": st_events, "turb_events": turb_events,
    }
    score["piece_fingerprint"] = hashlib.sha256(json.dumps(score, sort_keys=True).encode()).hexdigest()
    return score


def score_from_ephnogram_record(
    record_name: str, start_sec: float = 0.0, duration_sec: float = 30.0,
    reynolds_override: float | None = None, scale: str = "dorian", root_midi: int = 48,
    seed: int = 42, local_dir: Path | None = None, preloaded_record: Any = None,
) -> dict[str, Any]:
    if preloaded_record is not None:
        rec, fs = preloaded_record, float(preloaded_record.fs)
    else:
        rec, fs, _, _ = _read_wfdb_slice(record_name, "ephnogram/WFDB", start_sec, duration_sec, local_dir)

    sig = np.asarray(rec.p_signal, dtype=np.float64)
    names = [str(s).upper() for s in getattr(rec, "sig_name", [])]
    ecg_idx = next((i for i, n in enumerate(names) if "ECG" in n), 0)
    pcg_idx = next((i for i, n in enumerate(names) if "PCG" in n), 1 if sig.shape[1] > 1 else 0)
    ecg_raw, pcg_raw = sig[:, ecg_idx], sig[:, pcg_idx]

    ecg_fs, ecg_work = fs, np.nan_to_num(ecg_raw, nan=0.0)
    if fs > 1000.0:
        down_ecg = int(round(fs / 500.0))
        ecg_work = resample_poly(ecg_work, 1, down_ecg)
        ecg_fs = fs / down_ecg

    r_peaks_idx = _detect_r_peaks_ecg(ecg_work, ecg_fs)
    if len(r_peaks_idx) < 3:
        raise ValueError(f"EPHNOGRAM record '{record_name}' yielded fewer than 3 ECG R-peaks in slice.")
    r_peaks_s = r_peaks_idx / ecg_fs
    pcg_beats = _extract_pcg_s1_s2_features(pcg_raw, fs, r_peaks_s)

    rng, scale_intervals = random.Random(seed), SCALES[scale]
    degree = rng.randrange(len(scale_intervals))
    ecg_events, doppler_events, pcg_events, pad_chords = [], [], [], []
    hrv_updates, st_events, turb_events, rr_list_ms, emd_list_ms, re_list = [], [], [], [], [], []
    prev_rr_ms: float | None = None

    for idx, pb in enumerate(pcg_beats):
        t_r, rr_s = pb["t_r"], pb["rr_s"]
        rr_ms = round(rr_s * 1000.0, 2)
        rr_list_ms.append(rr_ms)
        emd_list_ms.append(pb["emd_ms"])

        re_num = float(reynolds_override) if reynolds_override is not None else float(pb["reynolds"])
        re_list.append(re_num)
        filter_q = reynolds_to_filter_q(re_num)
        turb_events.append({"time_s": round(pb["s1_t"], 4), "reynolds": re_num, "filter_q": filter_q, "spectral_bw_hz": round(1600.0 / filter_q, 1)})

        st_mv = _estimate_st_deviation_mv(ecg_work, int(min(len(ecg_work) - 1, round(t_r * ecg_fs))), ecg_fs)
        if idx % 2 == 0:
            st_events.append({"time_s": round(t_r, 4), "st_dev_mv": st_mv, "qtc_ms": 410.0, "t_polarity": 1})
        if idx >= 4 and (idx % 8 == 0 or idx == len(pcg_beats) - 1):
            hrv_updates.append({"time_s": round(t_r, 4), **compute_hrv_metrics(rr_list_ms[-16:])})

        ecg_events.append({"time_s": round(max(0.0, t_r - 0.155), 4), "kind": "P_wave", "track": 2, "midi": root_midi + 12 + scale_intervals[(degree + 2) % len(scale_intervals)], "velocity": 0.40, "duration_s": 0.12})
        if prev_rr_ms is not None and abs(rr_ms - prev_rr_ms) > 50.0:
            ecg_events.append({"time_s": round(t_r + 0.025, 4), "kind": "pNN50_sparkle", "track": 2, "midi": root_midi + 36 + scale_intervals[(degree + 4) % len(scale_intervals)], "velocity": 0.36, "duration_s": 0.18})
        prev_rr_ms = rr_ms

        degree = markov_next_degree(degree, len(scale_intervals), rng, 0.38 + 0.50 * min(1.0, max(0.1, (1.1 - rr_s))))
        ecg_events.append({"time_s": round(t_r, 4), "kind": "QRS", "track": 1, "midi": root_midi + scale_intervals[degree], "velocity": round(min(0.95, 0.72 + 0.20 * pb["s1_gain"]), 3), "duration_s": round(min(0.55, rr_s * 0.50), 4), "rr_ms": rr_ms, "qrs_ms": 90.0, "axis_deg": 45.0, "pan": -0.15, "fm_ratio": 2.0, "measured_emd_ms": pb["emd_ms"], "mpe_pitch_bend_semitones": round(st_mv * 0.45, 3), "mpe_cc74_timbre": int(min(127, max(16, (re_num / 4500.0) * 127.0)))})

        pcg_events.append({"time_s": pb["s1_t"], "kind": "S1", "track": 5, "center_hz": pb["s1_hz"], "gain": pb["s1_gain"], "duration_s": 0.095})
        pcg_events.append({"time_s": pb["s2_t"], "kind": "S2", "track": 5, "center_hz": pb["s2_hz"], "gain": pb["s2_gain"], "duration_s": 0.068})

        sys_vel = round(1.25 * (0.85 + 0.35 * pb["s1_gain"]) * (1.45 if re_num > 3000.0 else 1.0), 3)
        doppler_events.append({"time_s": pb["s1_t"], "kind": "aortic_systolic", "track": 3, "direction": "reverse", "pan": 0.60, "velocity_m_s": sys_vel, "vti_cm": round(18.0 + pb["systole_s"] * 15.0, 1), "doppler_hz": round(doppler_shift_hz(sys_vel), 1), "reynolds": re_num, "filter_q": filter_q, "alias_flag": sys_vel > 2.2, "emd_ms": pb["emd_ms"], "duration_s": pb["systole_s"]})

        e_t = pb["s2_t"] + 0.072
        diastole_avail = max(0.05, (t_r + rr_s) - e_t)
        if diastole_avail > 0.11:
            e_vel = round(0.85 * (0.85 + 0.25 * pb["s2_gain"]), 3)
            e_dur = min(0.24, diastole_avail * 0.52)
            doppler_events.append({"time_s": round(e_t, 4), "kind": "mitral_E", "track": 4, "direction": "forward", "pan": -0.60, "velocity_m_s": e_vel, "dt_ms": 185.0, "ivrt_ms": 72.0, "doppler_hz": round(doppler_shift_hz(e_vel), 1), "reynolds": re_num, "filter_q": filter_q, "alias_flag": False, "duration_s": round(e_dur, 4)})
            if diastole_avail > 0.22:
                a_t = (t_r + rr_s) - 0.11
                if a_t > e_t + e_dur * 0.60:
                    doppler_events.append({"time_s": round(a_t, 4), "kind": "mitral_A", "track": 4, "direction": "forward", "pan": -0.45, "velocity_m_s": 0.54, "ea_ratio": round(e_vel / 0.54, 2), "doppler_hz": round(doppler_shift_hz(0.54), 1), "reynolds": re_num, "filter_q": filter_q, "alias_flag": False, "duration_s": 0.10})
        if idx % 4 == 0:
            pad_chords.append({"time_s": round(t_r, 4), "track": 6, "midi_notes": [root_midi + scale_intervals[degree], root_midi + scale_intervals[(degree + 2) % len(scale_intervals)], root_midi + 12 + scale_intervals[(degree + 4) % len(scale_intervals)]], "duration_s": round(min(4.2, rr_s * 3.8), 4), "st_detune_cents": round(st_mv * 35.0, 2), "qtc_release_s": 0.63})

    hrv = compute_hrv_metrics(rr_list_ms)
    mean_emd, mean_re = round(float(np.mean(emd_list_ms)), 2), round(float(np.mean(re_list)), 1)
    score: dict[str, Any] = {
        "metadata": {
            "schema_version": "2.1-physionet-wfdb-6track", "source_database": "physionet:ephnogram", "record_name": record_name,
            "rhythm": f"ephnogram_{record_name}", "rhythm_name": f"PhysioNet EPHNOGRAM {record_name} (fs={int(fs)} Hz ECG+PCG, real R-S1 EMD={mean_emd} ms)",
            "bpm": round(60000.0 / hrv["mean_rr_ms"], 2), "atrial_bpm": round(60000.0 / hrv["mean_rr_ms"], 2),
            "dissociated": False, "duration_sec": round(max(duration_sec, float(r_peaks_s[-1]) + 0.8), 2),
            "emd_ms": round(pcg_beats[0]["emd_ms"], 2), "mean_emd_ms": mean_emd,
            "reynolds_number": mean_re, "doppler_filter_q": reynolds_to_filter_q(mean_re),
            "scale": scale, "root_midi": root_midi, "seed": seed, "hrv_summary": hrv,
            "pcg_summary": {
                "beats_extracted": len(pcg_beats), "mean_r_s1_emd_ms": mean_emd,
                "mean_s1_s2_systole_ms": round(float(np.mean([b["systole_s"] * 1000.0 for b in pcg_beats])), 1),
                "mean_s1_hz": round(float(np.mean([b["s1_hz"] for b in pcg_beats])), 1),
                "mean_s2_hz": round(float(np.mean([b["s2_hz"] for b in pcg_beats])), 1),
            },
        },
        "ecg_events": sorted(ecg_events, key=lambda x: x["time_s"]),
        "doppler_events": sorted(doppler_events, key=lambda x: x["time_s"]),
        "pcg_events": sorted(pcg_events, key=lambda x: x["time_s"]),
        "pad_chords": pad_chords, "hrv_updates": hrv_updates, "st_events": st_events, "turb_events": turb_events,
    }
    score["piece_fingerprint"] = hashlib.sha256(json.dumps(score, sort_keys=True).encode()).hexdigest()
    return score


def load_rr_csv(csv_path: Path, max_beats: int = 240) -> list[float]:
    rr_values: list[float] = []
    with csv_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rr_values.append(float(row.get("rr_ms") or row.get("RR") or next(iter(row.values()))))
            if len(rr_values) >= max_beats:
                break
    if not rr_values:
        raise ValueError(f"No RR intervals found in {csv_path}")
    return rr_values


def generate_cardiac_score(
    rhythm: str = "normal_rsa", bpm: float | None = None, atrial_bpm: float | None = None,
    duration_sec: float = 24.0, emd_ms: float = 35.0, dyssynchrony_ms: float = 0.0,
    reynolds_number: float | None = None, st_deviation_mv: float = 0.0,
    scale: str = "dorian", root_midi: int = 48, seed: int = 42, rr_csv_path: Path | None = None,
    scale_intervals: list[int] | None = None, dt_ms: float | None = None, qtc_ms: float | None = None,
) -> dict[str, Any]:
    ingested_rr = load_rr_csv(rr_csv_path) if rr_csv_path else None
    preset = RHYTHM_PRESETS["normal_rsa" if ingested_rr else rhythm]
    v_bpm = float(bpm if bpm is not None else (60000.0 / float(np.mean(ingested_rr)) if ingested_rr else preset["default_bpm"]))
    a_bpm = float(atrial_bpm if atrial_bpm is not None else preset["default_atrial_bpm"])
    re_num = float(reynolds_number if reynolds_number is not None else preset["default_reynolds"])
    filter_q = reynolds_to_filter_q(re_num)
    dissociated = bool(preset["dissociated"]) and ingested_rr is None
    eff_dt_ms = float(dt_ms) if dt_ms is not None else float(preset["dt_ms"])
    eff_qtc_ms = float(qtc_ms) if qtc_ms is not None else float(preset["qtc_ms"])

    rng = random.Random(seed)
    scale_intervals = [int(x) % 12 for x in scale_intervals] if scale_intervals else list(SCALES[scale])
    base_rr, emd_s, dyssync_s = 60.0 / max(20.0, min(220.0, v_bpm)), max(0.01, emd_ms / 1000.0), max(0.0, dyssynchrony_ms / 1000.0)
    ivrt_s, dt_decay_s = preset["ivrt_ms"] / 1000.0, round((eff_dt_ms * 1.4) / 1000.0, 4)
    euclid_accent = bjorklund(5, 16, rotate=seed % 16)
    ecg_events, doppler_events, pcg_events, pad_chords, rr_list_ms = [], [], [], [], []

    if dissociated and a_bpm > 0:
        atrial_rr, t_a, a_deg = 60.0 / max(40.0, min(180.0, a_bpm)), 0.20, rng.randrange(len(scale_intervals))
        while t_a < duration_sec - 0.25:
            a_deg = markov_next_degree(a_deg, len(scale_intervals), rng, 0.45)
            ecg_events.append({"time_s": round(t_a, 4), "kind": "P_wave", "track": 2, "midi": root_midi + 24 + scale_intervals[a_deg], "velocity": 0.48, "duration_s": 0.14, "dissociated_clock": True})
            doppler_events.append({"time_s": round(t_a + 0.08, 4), "kind": "mitral_A", "track": 4, "direction": "forward", "pan": -0.45, "velocity_m_s": round(preset["a_vel_ms"] * rng.uniform(0.85, 1.05), 3), "doppler_hz": round(doppler_shift_hz(preset["a_vel_ms"]), 1), "filter_q": filter_q, "reynolds": re_num, "alias_flag": False, "duration_s": 0.10, "dissociated_clock": True})
            t_a += atrial_rr + rng.gauss(0.0, 0.008)

    t, beat_idx, degree, octave_shift, prev_rr_ms = 0.25, 0, rng.randrange(len(scale_intervals)), rng.choice([0, 12]), None
    max_duration = (sum(ingested_rr) / 1000.0 + 0.5) if ingested_rr else duration_sec

    while (ingested_rr is not None and beat_idx < len(ingested_rr)) or (ingested_rr is None and t < max_duration - 0.35):
        is_pvc, dropped_qrs, pr_s, qrs_ms, flutter_sub = False, False, preset["pr_ms"] / 1000.0, preset["qrs_ms"], 0
        if ingested_rr is not None:
            rr = max(0.28, ingested_rr[beat_idx] / 1000.0)
        elif rhythm == "normal_rsa":
            rr = base_rr * (1.0 - 0.09 * math.sin(2.0 * math.pi * t / 5.2 + rng.uniform(-0.08, 0.08))) + rng.gauss(0.0, 0.012)
        elif rhythm == "atrial_flutter_3_1":
            flutter_sub, rr = 3, base_rr + rng.gauss(0.0, 0.005)
        elif rhythm == "atrial_flutter_var":
            flutter_sub = rng.choices([2, 3, 4], weights=[0.25, 0.50, 0.25], k=1)[0]
            rr = (60.0 / 300.0) * flutter_sub + rng.gauss(0.0, 0.004)
        elif rhythm == "ventricular_bigeminy":
            is_pvc, qrs_ms, rr = (True, 148.0, base_rr * 1.38) if (beat_idx % 2 == 1) else (False, qrs_ms, base_rr * 0.62)
        elif rhythm == "wenckebach_4_3":
            pos = beat_idx % 4
            if pos == 3:
                dropped_qrs, rr = True, base_rr
            else:
                pr_s, rr = (160.0 + pos * 65.0) / 1000.0, base_rr + (0.045 if pos < 2 else -0.02)
        elif rhythm == "mobitz_ii_3_1":
            dropped_qrs, rr = (beat_idx % 3) != 0, base_rr
        elif rhythm == "complete_av_block":
            rr = base_rr + rng.gauss(0.0, 0.015)
        elif rhythm == "atrial_fibrillation":
            rr = max(0.36, min(1.25, rng.lognormvariate(math.log(base_rr), 0.26)))
        elif rhythm == "torsades_de_pointes":
            rr = base_rr * rng.uniform(0.92, 1.08)
        else:
            rr = base_rr * rng.uniform(0.96, 1.04)

        rr = max(0.28, rr)
        rr_ms = round(rr * 1000.0, 2)
        energy = min(1.0, max(0.15, (1.15 - rr) * 1.15))
        accent_boost = 0.08 if euclid_accent[beat_idx % len(euclid_accent)] else 0.0

        if not dissociated:
            if flutter_sub > 0:
                sub_dt = rr / flutter_sub
                for sub in range(flutter_sub):
                    if t + sub * sub_dt < max_duration:
                        ecg_events.append({"time_s": round(t + sub * sub_dt, 4), "kind": "F_wave", "track": 2, "midi": root_midi + 24 + scale_intervals[(degree + sub * 2) % len(scale_intervals)], "velocity": 0.45 if sub > 0 else 0.62, "duration_s": round(sub_dt * 0.72, 4)})
            elif preset["has_a_wave"] and not is_pvc:
                ecg_events.append({"time_s": round(max(0.0, t - pr_s), 4), "kind": "P_wave", "track": 2, "midi": root_midi + 12 + scale_intervals[(degree + 2) % len(scale_intervals)], "velocity": 0.38, "duration_s": 0.12})

        if not dropped_qrs:
            rr_list_ms.append(rr_ms)
            if prev_rr_ms is not None and abs(rr_ms - prev_rr_ms) > 50.0:
                ecg_events.append({"time_s": round(t + 0.025, 4), "kind": "pNN50_sparkle", "track": 2, "midi": root_midi + 36 + scale_intervals[(degree + 4) % len(scale_intervals)], "velocity": 0.36, "duration_s": 0.18})
            prev_rr_ms = rr_ms

            degree = markov_next_degree(degree, len(scale_intervals), rng, 0.95 if rhythm == "atrial_fibrillation" else (0.35 + 0.55 * energy))
            axis_deg = round(90.0 * math.sin(2.0 * math.pi * beat_idx / 9.0), 1) if rhythm == "torsades_de_pointes" else round(45.0 + rng.gauss(0.0, 8.0), 1)
            qrs_pan = round(0.75 * math.sin(2.0 * math.pi * beat_idx / 9.0), 3) if rhythm == "torsades_de_pointes" else (-0.15 if not is_pvc else 0.25)
            ecg_events.append({"time_s": round(t, 4), "kind": "PVC_QRS" if is_pvc else "QRS", "track": 1, "midi": root_midi + (0 if is_pvc else octave_shift) + scale_intervals[degree] - (5 if is_pvc else 0), "velocity": round(min(1.0, (0.70 if is_pvc else 0.74 + 0.18 * energy) + accent_boost), 3), "duration_s": round(min(0.55, rr * 0.52), 4), "rr_ms": rr_ms, "qrs_ms": qrs_ms, "axis_deg": axis_deg, "pan": qrs_pan, "fm_ratio": 2.5 if qrs_ms >= 120.0 else 2.0, "mpe_pitch_bend_semitones": round(3.0 * math.sin(2.0 * math.pi * beat_idx / 9.0), 3) if rhythm == "torsades_de_pointes" else round(st_deviation_mv * 0.45, 3), "mpe_cc74_timbre": int(min(127, max(16, (re_num / 4500.0) * 127.0)))})

            mech_onset = t + emd_s + (dyssync_s if beat_idx % 2 == 1 else 0.0)
            sys_vel = preset["systolic_vel_ms"] * (0.62 if is_pvc else rng.uniform(0.92, 1.08)) * ((0.65 + 0.35 * abs(math.cos(math.pi * beat_idx / 9.0))) if rhythm == "torsades_de_pointes" else 1.0) * (1.55 if re_num > 3000.0 else 1.0)
            sys_dur = min(0.32, rr * 0.34)
            doppler_events.append({"time_s": round(mech_onset, 4), "kind": "aortic_systolic", "track": 3, "direction": "reverse", "pan": 0.60, "velocity_m_s": round(sys_vel, 3), "vti_cm": preset["vti_cm"], "doppler_hz": round(doppler_shift_hz(sys_vel), 1), "reynolds": re_num, "filter_q": filter_q, "alias_flag": sys_vel > 2.2, "duration_s": round(sys_dur, 4)})
            pcg_events.append({"time_s": round(mech_onset, 4), "kind": "S1", "track": 5, "center_hz": 56.0 if not is_pvc else 46.0, "gain": 0.72 if is_pvc else 0.92, "duration_s": 0.095})
            s2_t = mech_onset + sys_dur
            pcg_events.append({"time_s": round(s2_t, 4), "kind": "S2", "track": 5, "center_hz": 88.0, "gain": 0.76, "duration_s": 0.068})

            e_t = s2_t + ivrt_s
            diastole_avail = max(0.06, (t + rr) - e_t)
            if diastole_avail > 0.11:
                e_vel, e_dur = preset["e_vel_ms"] * rng.uniform(0.88, 1.12), min(dt_decay_s, diastole_avail * 0.55)
                doppler_events.append({"time_s": round(e_t, 4), "kind": "mitral_E", "track": 4, "direction": "forward", "pan": -0.60, "velocity_m_s": round(e_vel, 3), "dt_ms": eff_dt_ms, "ivrt_ms": preset["ivrt_ms"], "doppler_hz": round(doppler_shift_hz(e_vel), 1), "reynolds": re_num, "filter_q": filter_q, "alias_flag": False, "duration_s": round(e_dur, 4)})
                if preset["has_a_wave"] and not dissociated and diastole_avail > 0.22 and not is_pvc:
                    a_t = (t + rr) - 0.11
                    if a_t > e_t + e_dur * 0.60:
                        a_vel = preset["a_vel_ms"] * rng.uniform(0.90, 1.10)
                        doppler_events.append({"time_s": round(a_t, 4), "kind": "mitral_A", "track": 4, "direction": "forward", "pan": -0.45, "velocity_m_s": round(a_vel, 3), "ea_ratio": round(e_vel / max(0.05, a_vel), 2), "doppler_hz": round(doppler_shift_hz(a_vel), 1), "reynolds": re_num, "filter_q": filter_q, "alias_flag": False, "duration_s": 0.10})
            if beat_idx % 4 == 0:
                pad_chords.append({"time_s": round(t, 4), "track": 6, "midi_notes": [root_midi + scale_intervals[degree], root_midi + scale_intervals[(degree + 2) % len(scale_intervals)], root_midi + 12 + scale_intervals[(degree + 4) % len(scale_intervals)]], "duration_s": round(min(4.2, rr * 3.8), 4), "st_detune_cents": round(st_deviation_mv * 35.0, 2), "qtc_release_s": round(eff_qtc_ms / 650.0, 3)})
        t += rr
        beat_idx += 1

    hrv = compute_hrv_metrics(rr_list_ms)
    score = {
        "metadata": {
            "schema_version": "2.1-physionet-wfdb-6track", "source_database": "csv" if ingested_rr else "synthetic",
            "rhythm": "ingested_rr_csv" if ingested_rr else rhythm,
            "rhythm_name": f"Clinical RR ({rr_csv_path.name})" if rr_csv_path else preset["name"],
            "bpm": round(v_bpm, 2), "atrial_bpm": round(a_bpm, 2), "dissociated": dissociated,
            "duration_sec": round(max_duration, 2), "emd_ms": emd_ms, "dyssynchrony_ms": dyssynchrony_ms,
            "reynolds_number": re_num, "doppler_filter_q": filter_q, "st_deviation_mv": st_deviation_mv,
            "dt_ms": eff_dt_ms, "qtc_ms": eff_qtc_ms, "scale": scale, "scale_intervals": scale_intervals,
            "root_midi": root_midi, "seed": seed, "hrv_summary": hrv,
        },
        "ecg_events": sorted(ecg_events, key=lambda x: x["time_s"]),
        "doppler_events": sorted(doppler_events, key=lambda x: x["time_s"]),
        "pcg_events": sorted(pcg_events, key=lambda x: x["time_s"]),
        "pad_chords": pad_chords, "hrv_updates": [],
        "st_events": [{"time_s": 0.0, "st_dev_mv": st_deviation_mv, "qtc_ms": eff_qtc_ms, "t_polarity": 1}],
        "turb_events": [{"time_s": 0.0, "reynolds": re_num, "filter_q": filter_q, "spectral_bw_hz": round(1600.0 / filter_q, 1)}],
    }
    score["piece_fingerprint"] = hashlib.sha256(json.dumps(score, sort_keys=True).encode()).hexdigest()
    return score


def build_osc_and_mpe_events(score: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    meta, hrv = score["metadata"], score["metadata"]["hrv_summary"]
    osc_msgs: list[dict[str, Any]] = [
        {"time_s": 0.0, "address": "/cardio/hrv/macro", "args": [hrv["sdnn_ms"], hrv["rmssd_ms"], hrv["pnn50_pct"], hrv["sd1_ms"], hrv["sd2_ms"], hrv["sampen_proxy"]]}
    ]
    for upd in score.get("hrv_updates", []):
        osc_msgs.append({"time_s": upd["time_s"], "address": "/cardio/hrv/macro", "args": [upd["sdnn_ms"], upd["rmssd_ms"], upd["pnn50_pct"], upd["sd1_ms"], upd["sd2_ms"], upd["sampen_proxy"]]})
    for st in score.get("st_events", []):
        osc_msgs.append({"time_s": st["time_s"], "address": "/cardio/ecg/st_t", "args": [float(st["st_dev_mv"]), float(st["qtc_ms"]), int(st.get("t_polarity", 1))]})
    for tb in score.get("turb_events", []):
        osc_msgs.append({"time_s": tb["time_s"], "address": "/cardio/doppler/turbulence", "args": [float(tb["reynolds"]), float(tb["filter_q"]), float(tb["spectral_bw_hz"])]})

    mpe_events, member_ch = [], 2
    for ev in score["ecg_events"]:
        if ev["kind"] in ("QRS", "PVC_QRS"):
            osc_msgs.append({"time_s": ev["time_s"], "address": "/cardio/ecg/qrs", "args": [float(ev["rr_ms"]), float(ev["qrs_ms"]), float(ev["axis_deg"]), 1 if ev["kind"] == "PVC_QRS" else 0, float(ev["fm_ratio"])]})
            mpe_events.append({"time_s": ev["time_s"], "channel": member_ch, "note": int(ev["midi"]), "velocity": int(min(127, max(1, ev["velocity"] * 127))), "pitch_bend_semitones": float(ev.get("mpe_pitch_bend_semitones", 0.0)), "pitch_bend_range": 48, "cc74_timbre": int(ev.get("mpe_cc74_timbre", 64)), "channel_pressure": int(min(127, max(1, ev["velocity"] * 115))), "duration_s": float(ev["duration_s"])})
            member_ch = 2 if member_ch >= 15 else member_ch + 1
        elif ev["kind"] in ("P_wave", "F_wave"):
            osc_msgs.append({"time_s": ev["time_s"], "address": "/cardio/ecg/p_wave", "args": [float(ev["velocity"]), float(ev["duration_s"] * 1000.0), int(ev["midi"])]})

    for ev in score["doppler_events"]:
        if ev["kind"] == "aortic_systolic":
            osc_msgs.append({"time_s": ev["time_s"], "address": "/cardio/doppler/aortic", "args": [float(ev.get("emd_ms", meta["emd_ms"])), float(ev["velocity_m_s"]), float(ev.get("vti_cm", 20.0)), float(ev["doppler_hz"]), float(ev["filter_q"]), 1 if ev.get("alias_flag") else 0]})
        else:
            osc_msgs.append({"time_s": ev["time_s"], "address": "/cardio/doppler/mitral", "args": [float(ev.get("ivrt_ms", 75.0)), float(ev["velocity_m_s"]), float(ev.get("dt_ms", 190.0)), float(ev.get("ea_ratio", 1.5)), float(ev["filter_q"])]})

    for ev in score["pcg_events"]:
        osc_msgs.append({"time_s": ev["time_s"], "address": "/cardio/pcg/valve", "args": [1 if ev["kind"] == "S1" else 2, float(ev["center_hz"]), float(ev["gain"])]})

    return sorted(osc_msgs, key=lambda m: m["time_s"]), mpe_events


def _osc_pad(raw: bytes) -> bytes:
    raw += b"\x00"
    return raw + (b"\x00" * ((4 - (len(raw) % 4)) % 4))


def _encode_osc_message_raw(address: str, args: list[Any]) -> bytes:
    type_tags, payload = [","], bytearray()
    for arg in args:
        if isinstance(arg, (bool, int)):
            type_tags.append("i")
            payload.extend(struct.pack(">i", int(arg)))
        elif isinstance(arg, float):
            type_tags.append("f")
            payload.extend(struct.pack(">f", float(arg)))
        else:
            type_tags.append("s")
            payload.extend(_osc_pad(str(arg).encode("ascii", errors="ignore")))
    return _osc_pad(address.encode("ascii")) + _osc_pad("".join(type_tags).encode("ascii")) + bytes(payload)


def stream_osc_realtime(osc_msgs: list[dict[str, Any]], host: str = "127.0.0.1", port: int = 57120, speed: float = 1.0, loop: bool = False) -> None:
    client = SimpleUDPClient(host, port) if HAS_PYTHON_OSC else None
    sock = None if HAS_PYTHON_OSC else socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print(f"[OSC] Streaming {len(osc_msgs)} messages -> udp://{host}:{port} via {'python-osc' if HAS_PYTHON_OSC else 'built-in UDP OSC 1.0'} (speed={speed}x, loop={loop})")
    pass_num = 1
    try:
        while True:
            t0 = time.perf_counter()
            for msg in osc_msgs:
                wait = (t0 + msg["time_s"] / max(0.1, speed)) - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)
                if client is not None:
                    client.send_message(msg["address"], msg["args"])
                elif sock is not None:
                    sock.sendto(_encode_osc_message_raw(msg["address"], msg["args"]), (host, port))
                if msg["address"] in ("/cardio/hrv/macro", "/cardio/ecg/qrs", "/cardio/doppler/aortic", "/cardio/doppler/turbulence"):
                    print(f"  [pass {pass_num}] t={msg['time_s']:6.3f}s  {msg['address']:26s}  {msg['args']}")
            if not loop:
                break
            pass_num += 1
    except KeyboardInterrupt:
        print("\n[OSC] Stream stopped by user.")
    finally:
        if sock is not None:
            sock.close()


def add_equal_power_panned(buf: np.ndarray, start: int, mono: np.ndarray, pan: float) -> None:
    end = min(buf.shape[1], start + len(mono))
    if end <= start or start < 0:
        return
    seg, angle = mono[: end - start], (max(-1.0, min(1.0, pan)) + 1.0) * (math.pi / 4.0)
    buf[0, start:end] += seg * math.cos(angle)
    buf[1, start:end] += seg * math.sin(angle)


def karplus_strong_pluck(freq_hz: float, length: int, sr: int, rng: np.random.Generator, decay: float = 0.988) -> np.ndarray:
    period = max(4, int(round(sr / max(80.0, freq_hz))))
    ring, out, idx = rng.uniform(-1.0, 1.0, period), np.zeros(length, dtype=np.float64), 0
    for i in range(length):
        out[i] = ring[idx]
        nxt = (idx + 1) % period
        ring[idx] = decay * 0.5 * (ring[idx] + ring[nxt])
        idx = nxt
    return out


def write_stereo_wav(path: Path, stereo: np.ndarray, sample_rate: int, target_lufs: float | None = None) -> dict[str, Any]:
    sos_hp = butter(2, 20.0, btype="highpass", fs=sample_rate, output="sos")
    cleaned = np.vstack([sosfilt(sos_hp, stereo[0]), sosfilt(sos_hp, stereo[1])])
    lufs_val = float("nan")
    if HAS_PYLOUDNORM and target_lufs is not None:
        meter = pyln.Meter(sample_rate)
        cur_lufs = float(meter.integrated_loudness(cleaned.T))
        if math.isfinite(cur_lufs):
            gain_lin = 10.0 ** ((target_lufs - cur_lufs) / 20.0)
            cur_peak = float(np.max(np.abs(cleaned)))
            if cur_peak > 1e-9:
                gain_lin = min(gain_lin, 0.891 / cur_peak)
            cleaned = cleaned * gain_lin
            lufs_val = float(meter.integrated_loudness(cleaned.T))
    peak = float(np.max(np.abs(cleaned)))
    if peak > 0.891 or (target_lufs is None and peak > 1e-6):
        cleaned *= 0.891 / peak
    interleaved = np.empty(cleaned.shape[1] * 2, dtype=np.int16)
    interleaved[0::2] = np.clip(cleaned[0] * 32767.0, -32767, 32767).astype(np.int16)
    interleaved[1::2] = np.clip(cleaned[1] * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sample_rate); wf.writeframes(interleaved.tobytes())
    return {"peak": round(float(np.max(np.abs(cleaned))), 4), "rms": round(float(np.sqrt(np.mean(cleaned ** 2))), 4), "lufs": round(lufs_val, 2) if math.isfinite(lufs_val) else None}


def _synthesize_six_track_buffers(score: dict[str, Any], sample_rate: int = 44100) -> tuple[dict[str, np.ndarray], int]:
    """Synthesize stereo buffers for Tracks 1-6 (shared by 6-track and 9-track offline renderers)."""
    n_samples = int((float(score["metadata"]["duration_sec"]) + 1.0) * sample_rate)
    rng = np.random.default_rng(int(score["metadata"]["seed"]))
    t1, t2, t3, t4, t5, t6 = [np.zeros((2, n_samples), dtype=np.float64) for _ in range(6)]
    duck_env = np.ones(n_samples, dtype=np.float64)

    for ev in score["ecg_events"]:
        start, length = int(ev["time_s"] * sample_rate), max(64, int(ev["duration_s"] * sample_rate))
        t_arr, vel = np.arange(length) / sample_rate, float(ev["velocity"])
        if ev["kind"] in ("QRS", "PVC_QRS"):
            freq, ratio = midi_to_hz(float(ev["midi"]) + float(ev.get("mpe_pitch_bend_semitones", 0.0))), float(ev.get("fm_ratio", 2.0))
            mod = np.sin(2.0 * math.pi * (freq * ratio) * t_arr) * (4.2 if ratio > 2.2 else 2.2) * np.exp(-13.0 * t_arr)
            sig = np.sin(2.0 * math.pi * freq * t_arr + mod) * np.exp(-5.0 * t_arr) * vel
            atk = min(length, int(0.004 * sample_rate))
            if atk > 1:
                sig[:atk] *= np.linspace(0.0, 1.0, atk)
            add_equal_power_panned(t1, start, sig, float(ev.get("pan", -0.15)))
            d_end = min(n_samples, start + int(0.18 * sample_rate))
            if d_end > start:
                duck_env[start:d_end] = np.minimum(duck_env[start:d_end], 1.0 - 0.30 * np.exp(-18.0 * (np.arange(d_end - start) / sample_rate)))
        elif ev["kind"] == "pNN50_sparkle":
            freq = midi_to_hz(float(ev["midi"]))
            pm = np.sin(2.0 * math.pi * freq * 3.0 * t_arr) * 1.6 * np.exp(-16.0 * t_arr)
            add_equal_power_panned(t2, start, np.sin(2.0 * math.pi * freq * t_arr + pm) * np.exp(-9.0 * t_arr) * vel * 0.65, 0.42)
        else:
            add_equal_power_panned(t2, start, karplus_strong_pluck(midi_to_hz(float(ev["midi"])), length, sample_rate, rng) * vel * 0.60, 0.30)

    for ev in score["doppler_events"]:
        start, length = int(ev["time_s"] * sample_rate), max(128, int(ev["duration_s"] * sample_rate))
        fc = max(220.0, min(sample_rate * 0.38, float(ev["doppler_hz"]) * 0.48))
        bw = fc / max(0.8, min(12.0, float(ev.get("filter_q", 3.5))))
        lo, hi = max(100.0, fc - bw * 0.5), min(sample_rate * 0.45, fc + bw * 0.5)
        if hi <= lo + 25.0:
            hi = min(sample_rate * 0.45, lo + 40.0)
        filtered = sosfilt(butter(3, [lo, hi], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(length))
        if ev.get("alias_flag", False):
            filtered = np.sin(filtered * 2.6)
        x = np.linspace(0.0, 1.0, length)
        env = (x ** 0.60) * ((1.0 - x) ** 1.45)
        whoosh = filtered * (env / (np.max(env) + 1e-9)) * min(1.0, float(ev["velocity_m_s"]) / 1.5) * 1.9
        add_equal_power_panned(t3 if ev["kind"] == "aortic_systolic" else t4, start, whoosh, float(ev.get("pan", 0.60)))

    for ev in score["pcg_events"]:
        start, length = int(ev["time_s"] * sample_rate), max(128, int(ev["duration_s"] * sample_rate))
        t_arr, f0 = np.arange(length) / sample_rate, float(ev["center_hz"])
        thump = np.sin(2.0 * math.pi * np.cumsum(f0 * (1.0 + 0.35 * np.exp(-45.0 * t_arr))) / sample_rate) * np.exp(-28.0 * t_arr) * float(ev["gain"])
        add_equal_power_panned(t5, start, thump, 0.0)

    for ch in score["pad_chords"]:
        start, length = int(ch["time_s"] * sample_rate), max(256, int(ch["duration_s"] * sample_rate))
        t_arr, detune = np.arange(length) / sample_rate, 2.0 ** (float(ch.get("st_detune_cents", 0.0)) / 1200.0)
        pl, pr = np.zeros(length), np.zeros(length)
        for i, note in enumerate(ch["midi_notes"]):
            f = midi_to_hz(float(note))
            pl += np.sin(2.0 * math.pi * f * t_arr) * 0.22
            pr += np.sin(2.0 * math.pi * f * (detune if i == 2 else 1.003) * t_arr) * 0.22
        env = np.sin(math.pi * np.linspace(0.0, 1.0, length)) ** 0.7
        end = min(n_samples, start + length)
        if end > start:
            t6[0, start:end] += (pl * env)[: end - start]
            t6[1, start:end] += (pr * env)[: end - start]

    t6_d = t6 * duck_env[np.newaxis, :]
    return {
        "track1_ventricular_fm": t1,
        "track2_atrial_ks": t2,
        "track3_systolic_doppler": t3,
        "track4_diastolic_doppler": t4,
        "track5_pcg_valvular": t5,
        "track6_autonomic_pad": t6_d,
    }, n_samples


def render_six_track_wavs(score: dict[str, Any], out_dir: Path, sample_rate: int = 44100) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    bufs, _ = _synthesize_six_track_buffers(score, sample_rate=sample_rate)
    master = (
        0.78 * bufs["track1_ventricular_fm"]
        + 0.48 * bufs["track2_atrial_ks"]
        + 0.56 * bufs["track3_systolic_doppler"]
        + 0.54 * bufs["track4_diastolic_doppler"]
        + 0.52 * bufs["track5_pcg_valvular"]
        + 0.36 * bufs["track6_autonomic_pad"]
    )
    stems = {**bufs, "master_mix": master}
    return {name: {"path": str(out_dir / f"{name}.wav"), **write_stereo_wav(out_dir / f"{name}.wav", buf, sample_rate, -14.0 if name == "master_mix" else None)} for name, buf in stems.items()}


def render_nine_track_wavs(
    score: dict[str, Any],
    out_dir: Path,
    sample_rate: int = 44100,
    acute_event: str = "none",
    device_cues: list[str] | None = None,
    mcs_device: str = "lvad_heartmate3",
    vent_mode: str = "normal",
) -> dict[str, Any]:
    """Render all 9 CardioSynth tracks (Tracks 1-6 + Track 7 Devices + Track 8 MCS + Track 9 Vent/ETCO2) via Salience Director."""
    import cardio_v3_extensions as v3
    import cardio_v4_cardiothoracic as v4

    out_dir.mkdir(parents=True, exist_ok=True)
    bufs, n_samples = _synthesize_six_track_buffers(score, sample_rate=sample_rate)
    dur = n_samples / sample_rate

    t7 = np.zeros((2, n_samples), dtype=np.float64)
    cues = device_cues or ["shockwave_ivl"]
    cue_dur = min(3.0, max(0.8, dur * 0.35))
    for idx, dev in enumerate(cues):
        mono = v3.synthesize_device_mono(dev, duration_sec=cue_dur, sample_rate=sample_rate, seed=100 + idx)
        start = int(((idx + 0.5) / max(1, len(cues))) * max(0.5, dur - cue_dur) * sample_rate)
        add_equal_power_panned(t7, start, mono * 0.45, 0.25)

    t8 = np.zeros((2, n_samples), dtype=np.float64)
    mcs_mono = v3.synthesize_device_mono(mcs_device, duration_sec=dur, sample_rate=sample_rate, seed=202)
    t8[0, : len(mcs_mono)] = mcs_mono[:n_samples] * 0.42
    t8[1, : len(mcs_mono)] = np.roll(mcs_mono[:n_samples], int(0.004 * sample_rate)) * 0.42

    t9 = np.zeros((2, n_samples), dtype=np.float64)
    vent_mono, _ = v4.synthesize_ventilator_capnogram_signal(mode=vent_mode, duration_sec=dur, sample_rate=sample_rate)
    add_equal_power_panned(t9, 0, vent_mono[:n_samples] * 0.38, -0.35)
    add_equal_power_panned(t9, 0, np.roll(vent_mono[:n_samples], int(0.012 * sample_rate)) * 0.38, 0.35)

    gains = v4.compute_salience_mix_gains(acute_event)["gains"]
    master = (
        gains["g1_ventricular"] * bufs["track1_ventricular_fm"]
        + gains["g2_atrial"] * bufs["track2_atrial_ks"]
        + gains["g3_systolic"] * bufs["track3_systolic_doppler"]
        + gains["g4_diastolic"] * bufs["track4_diastolic_doppler"]
        + gains["g5_pcg"] * bufs["track5_pcg_valvular"]
        + gains["g6_pad"] * bufs["track6_autonomic_pad"]
        + gains["g7_devices"] * t7 * 0.35
        + gains["g8_mcs"] * t8 * 0.28
        + gains["g9_ventilator"] * t9 * 0.28
    )
    stems = {
        **bufs,
        "track7_cathlab_or": t7,
        "track8_mcs_cpb_valves": t8,
        "track9_ventilator_capnography": t9,
        "master_mix": master,
    }
    return {
        name: {
            "path": str(out_dir / f"{name}.wav"),
            **write_stereo_wav(out_dir / f"{name}.wav", buf, sample_rate, -14.0 if name == "master_mix" else None),
        }
        for name, buf in stems.items()
    }


def audit_master_wav(wav_path: Path, score: dict[str, Any]) -> dict[str, Any]:
    meta = score["metadata"]
    with wave.open(str(wav_path), "rb") as wf:
        n_ch, sr = wf.getnchannels(), wf.getframerate()
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
    stereo = raw.reshape(-1, n_ch).T
    peak, dc, rms = float(np.max(np.abs(stereo))), float(np.max(np.abs(np.mean(stereo, axis=1)))), float(np.sqrt(np.mean(stereo ** 2)))
    stereo_diff = float(np.sqrt(np.mean((stereo[0] - stereo[1]) ** 2))) if n_ch == 2 else 0.0
    qrs = [e["time_s"] for e in score["ecg_events"] if e["kind"] in ("QRS", "PVC_QRS")]
    sys_ev = [e["time_s"] for e in score["doppler_events"] if e["kind"] == "aortic_systolic"]
    expected_emd = float(meta["emd_ms"])
    measured_emd = round((sys_ev[0] - qrs[0]) * 1000.0, 2) if (qrs and sys_ev) else -1.0
    expected_q = reynolds_to_filter_q(float(meta["reynolds_number"]))
    gates = {
        "gate_1_no_clipping": peak <= 0.99,
        "gate_2_low_dc_offset": dc < 0.005,
        "gate_3_audible_rms": 0.01 <= rms <= 0.50,
        "gate_4_stereo_separation": stereo_diff > 0.005,
        "gate_5_emd_alignment": abs(measured_emd - expected_emd) <= 3.0,
        "gate_6_multimodal_events": bool(score["ecg_events"] and score["doppler_events"] and score["pad_chords"]),
        "gate_7_reynolds_q_consistency": abs(float(meta["doppler_filter_q"]) - expected_q) <= 0.05,
    }
    return {"passed": all(gates.values()), "gates": gates, "metrics": {"sample_rate": sr, "peak": round(peak, 4), "dc_offset": round(dc, 6), "rms": round(rms, 4), "stereo_diff_rms": round(stereo_diff, 4), "expected_emd_ms": expected_emd, "measured_emd_ms": measured_emd, "reynolds_number": meta["reynolds_number"], "doppler_filter_q": meta["doppler_filter_q"]}}


def main() -> None:
    parser = argparse.ArgumentParser(description="CardioSynth v2.1 — PhysioNet MIT-BIH / EPHNOGRAM + Synthetic 6-Track OSC/WAV Engine")
    src = parser.add_mutually_exclusive_group()
    src.add_argument("--mitdb", type=str, default=None, help="PhysioNet MIT-BIH Arrhythmia record ID (e.g., 100, 106, 201, 207, 231)")
    src.add_argument("--ephnogram", type=str, default=None, help="PhysioNet EPHNOGRAM ECG+PCG record ID (e.g., ECGPCG0001..ECGPCG0069)")
    src.add_argument("--rr-csv", type=Path, default=None, help="Local clinical CSV containing 'rr_ms' column")
    src.add_argument("--rhythm", choices=list(RHYTHM_PRESETS), default="normal_rsa", help="Synthetic arrhythmia preset")

    parser.add_argument("--wfdb-dir", type=Path, default=None, help="Optional local folder with downloaded WFDB files (offline mode)")
    parser.add_argument("--start-sec", type=float, default=0.0, help="Start offset in seconds for PhysioNet slice")
    parser.add_argument("--duration", type=float, default=30.0, help="Slice or piece duration in seconds")
    parser.add_argument("--bpm", type=float, default=None, help="Ventricular BPM override (synthetic mode)")
    parser.add_argument("--atrial-bpm", type=float, default=None, help="Independent atrial BPM (complete_av_block)")
    parser.add_argument("--emd-ms", type=float, default=35.0, help="Electromechanical delay in ms (synthetic / MIT-BIH)")
    parser.add_argument("--dyssynchrony-ms", type=float, default=0.0, help="Alternating mechanical phase lag in ms")
    parser.add_argument("--reynolds", type=float, default=None, help="Override Reynolds number (1000-4500)")
    parser.add_argument("--st-dev-mv", type=float, default=0.0, help="ST deviation in mV (synthetic mode)")
    parser.add_argument("--scale", choices=list(SCALES), default="dorian")
    parser.add_argument("--root-midi", type=int, default=48)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--mode", choices=["wav", "osc", "both"], default="osc", help="Default: live OSC into SuperCollider Qt GUI")
    parser.add_argument("--out-dir", type=Path, default=Path("cardio_out"))
    parser.add_argument("--sample-rate", type=int, default=44100)
    parser.add_argument("--osc-host", default="127.0.0.1")
    parser.add_argument("--osc-port", type=int, default=57120)
    parser.add_argument("--osc-speed", type=float, default=1.0, help="OSC playback speed multiplier")
    parser.add_argument("--loop", action="store_true", help="Continuously loop OSC stream until Ctrl+C")
    parser.add_argument("--osc-bundles", action="store_true", help="Emit 64-bit NTP-timetagged OSC #bundle packets (50 ms lookahead)")
    parser.add_argument("--privacy-anonymize", action="store_true", help="Apply PDPA/HIPAA morphological phase-jitter & strip record identifiers")
    args = parser.parse_args()

    if args.mitdb:
        score = score_from_mitdb_record(
            record_name=args.mitdb, start_sec=args.start_sec, duration_sec=args.duration,
            emd_ms=args.emd_ms, reynolds_override=args.reynolds, scale=args.scale,
            root_midi=args.root_midi, seed=args.seed, local_dir=args.wfdb_dir,
        )
    elif args.ephnogram:
        score = score_from_ephnogram_record(
            record_name=args.ephnogram, start_sec=args.start_sec, duration_sec=args.duration,
            reynolds_override=args.reynolds, scale=args.scale, root_midi=args.root_midi,
            seed=args.seed, local_dir=args.wfdb_dir,
        )
    else:
        score = generate_cardiac_score(
            rhythm=args.rhythm, bpm=args.bpm, atrial_bpm=args.atrial_bpm,
            duration_sec=args.duration, emd_ms=args.emd_ms, dyssynchrony_ms=args.dyssynchrony_ms,
            reynolds_number=args.reynolds, st_deviation_mv=args.st_dev_mv,
            scale=args.scale, root_midi=args.root_midi, seed=args.seed, rr_csv_path=args.rr_csv,
        )

    if args.privacy_anonymize:
        score = anonymize_score_biometrics(score, seed=args.seed)
    osc_msgs, mpe_events = build_osc_and_mpe_events(score)
    meta = score["metadata"]
    print(f"Loaded: {meta['rhythm_name']} | fingerprint={score['piece_fingerprint'][:16]}")
    print(f"HRV: {meta['hrv_summary']} | Mean Re={meta['reynolds_number']} -> Filter Q={meta['doppler_filter_q']}")
    if "annotation_summary" in meta:
        print(f"MIT-BIH Annotations: {meta['annotation_summary']}")
    if "pcg_summary" in meta:
        print(f"EPHNOGRAM Real PCG: {meta['pcg_summary']}")

    if args.mode in ("wav", "both"):
        stems = render_six_track_wavs(score, args.out_dir, sample_rate=args.sample_rate)
        (args.out_dir / "score_and_mpe.json").write_text(json.dumps({"score": score, "osc_messages": osc_msgs, "mpe_events": mpe_events}, indent=2), encoding="utf-8")
        audit = audit_master_wav(Path(stems["master_mix"]["path"]), score)
        print(f"Wrote 6 stems + master + JSON -> {args.out_dir.resolve()}")
        print("7-Gate Acoustic Audit:", json.dumps(audit, indent=2))

    if args.mode in ("osc", "both"):
        if args.osc_bundles:
            stream_osc_ntp_bundles(osc_msgs, host=args.osc_host, port=args.osc_port, speed=args.osc_speed, loop=args.loop)
        else:
            stream_osc_realtime(osc_msgs, host=args.osc_host, port=args.osc_port, speed=args.osc_speed, loop=args.loop)




# ---------------------------------------------------------------------------
# v4.0 Upgrades: 64-bit NTP-Timetagged OSC 1.0 #bundle & Biometric Anonymizer
# ---------------------------------------------------------------------------

NTP_UNIX_EPOCH_DELTA = 2208988800  # Seconds between 1900-01-01 and 1970-01-01


def unix_to_ntp_timetag(unix_ts: float) -> bytes:
    """Convert Unix timestamp (seconds) to 64-bit fixed-point NTP timetag (OSC 1.0)."""
    ntp_sec = int(unix_ts) + NTP_UNIX_EPOCH_DELTA
    frac = int((unix_ts - math.floor(unix_ts)) * (2 ** 32)) & 0xFFFFFFFF
    return struct.pack(">II", ntp_sec & 0xFFFFFFFF, frac)


def encode_osc_bundle(messages: list[tuple[str, list[Any]]], unix_exec_time: float) -> bytes:
    """Encode a 64-bit NTP-timetagged OSC 1.0 #bundle packet (eliminates OS sleep jitter)."""
    buf = bytearray(b"#bundle\x00")
    buf.extend(unix_to_ntp_timetag(unix_exec_time))
    for addr, args in messages:
        raw_msg = _encode_osc_message_raw(addr, args)
        buf.extend(struct.pack(">i", len(raw_msg)))
        buf.extend(raw_msg)
    return bytes(buf)


def anonymize_score_biometrics(score: dict[str, Any], jitter_ms: float = 4.5, seed: int = 9001) -> dict[str, Any]:
    """
    PDPA / HIPAA / GDPR biometric de-identification safeguard:
    Applies bounded micro-phase timing jitter to break ECG/RR morphological
    re-identification fingerprints and strips patient/record identifiers into a UUID.
    """
    import copy
    import uuid

    anon = copy.deepcopy(score)
    rng = random.Random(seed)
    meta = anon.get("metadata", {})
    # HIPAA Safe Harbor: use cryptographically random uuid4() (never an unkeyed deterministic hash of identifiers)
    anon_id = str(uuid.uuid4())
    meta["anonymized"] = True
    meta["anonymized_session_uuid"] = anon_id
    meta["privacy_jitter_ms"] = jitter_ms
    for sensitive_key in ("record_name", "patient_id", "patient_name", "source_file", "study_date", "accession_number"):
        if sensitive_key in meta:
            meta[sensitive_key] = f"ANON-{anon_id[:8]}"
    if "rhythm_name" in meta:
        meta["rhythm_name"] = f"Anonymized Cardiac Stream ({anon_id[:8]})"

    for key in ("ecg_events", "doppler_events", "pcg_events"):
        for ev in anon.get(key, []):
            dt = rng.uniform(-jitter_ms, jitter_ms) / 1000.0
            ev["time_s"] = round(max(0.0, float(ev["time_s"]) + dt), 4)
            if "rr_ms" in ev:
                ev["rr_ms"] = round(max(260.0, float(ev["rr_ms"]) + rng.uniform(-jitter_ms, jitter_ms)), 2)

    anon["piece_fingerprint"] = hashlib.sha256(json.dumps(anon, sort_keys=True).encode()).hexdigest()
    return anon


def stream_osc_ntp_bundles(
    osc_msgs: list[dict[str, Any]],
    host: str = "127.0.0.1",
    port: int = 57120,
    speed: float = 1.0,
    lookahead_s: float = 0.050,
    loop: bool = False,
) -> None:
    """Stream ahead-of-time 64-bit NTP-timetagged OSC 1.0 #bundle packets over UDP."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print(f"[OSC #bundle] Streaming {len(osc_msgs)} NTP-timetagged messages -> udp://{host}:{port} (lookahead={int(lookahead_s*1000)} ms)")
    try:
        while True:
            wall_start = time.time() + lookahead_s
            perf_start = time.perf_counter()
            for msg in osc_msgs:
                rel_t = msg["time_s"] / max(0.1, speed)
                send_at = perf_start + max(0.0, rel_t - lookahead_s)
                wait = send_at - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)
                pkt = encode_osc_bundle([(msg["address"], msg["args"])], wall_start + rel_t)
                sock.sendto(pkt, (host, port))
            if not loop:
                break
    except KeyboardInterrupt:
        print("\n[OSC #bundle] Stream stopped.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
