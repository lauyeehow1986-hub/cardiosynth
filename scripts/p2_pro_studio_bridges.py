#!/usr/bin/env python3
"""
CardioSynth v7.0 — P2 Pro Studio, Neural Synthesis & Biophysical Digital Twin Bridges
=====================================================================================
Implements:
  1. MIDI 2.0 Universal MIDI Packet (UMP) 64-bit Channel Voice encoder (32-bit per-note
     controllers, pitch bend, velocity) + Network MIDI 2.0 UDP packet formatter
  2. Ableton Link + Link Audio session descriptor & quantized beat-phase mapper
  3. IRCAM RAVE (`NN.ar`) & `ddsp-realtime` latent-space cardiac parameter mapper
  4. Biophysical Digital Twin importers: `openCARP` (CellML Vm/ECG CSV) & `SimVascular`
     (0D/1D/3D hemodynamic pressure/flow CSV -> Doppler Reynolds-Q + PV Loop)
  5. IEC 60601-1-8:2006/Amd 2:2020 Auditory Icon synthesizer (150-1000 Hz fundamentals,
     >=5 harmonics across 300-4000 Hz) for clinical simulation & ICAD pedagogy
  6. Florence-2 OCR semantic burned-in PHI redaction plan (vendor-guided ultrasound overlays)

Notice: Creative composition, algorithmic sound design, and educational auditory display
only—not clinical diagnosis or patient monitoring.
"""

from __future__ import annotations

import csv
import math
import struct
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, sosfilt


# ---------------------------------------------------------------------------
# 1. MIDI 2.0 Universal MIDI Packet (UMP — Message Type 0x4, 64-bit words)
# ---------------------------------------------------------------------------

def encode_ump_midi2_note_on(
    group: int, channel: int, note: int, velocity_norm: float, attr_type: int = 0, attr_data: int = 0
) -> bytes:
    """
    Encode a 64-bit MIDI 2.0 Channel Voice Note-On Universal MIDI Packet (MT=0x4, Status=0x9).
    Uses 16-bit velocity resolution (0..65535) per M2-104-UM specification.
    """
    mt = 0x4
    status = 0x90 | (channel & 0x0F)
    vel16 = max(1, min(65535, int(round(velocity_norm * 65535.0))))
    word0 = ((mt & 0x0F) << 28) | ((group & 0x0F) << 24) | (status << 16) | ((note & 0x7F) << 8) | (attr_type & 0xFF)
    word1 = (vel16 << 16) | (attr_data & 0xFFFF)
    return struct.pack(">II", word0, word1)


def encode_ump_per_note_controller(
    group: int, channel: int, note: int, controller_index: int, value_norm: float
) -> bytes:
    """
    Encode a 64-bit MIDI 2.0 Registered Per-Note Controller UMP (MT=0x4, Status=0x0)
    with full 32-bit unsigned modulation resolution (e.g., per-beat Reynolds brightness).
    """
    mt = 0x4
    status = 0x00 | (channel & 0x0F)
    val32 = max(0, min(0xFFFFFFFF, int(round(value_norm * 0xFFFFFFFF))))
    word0 = ((mt & 0x0F) << 28) | ((group & 0x0F) << 24) | (status << 16) | ((note & 0x7F) << 8) | (controller_index & 0xFF)
    return struct.pack(">II", word0, val32)


def score_to_midi2_ump_stream(score: dict[str, Any], group: int = 0) -> dict[str, Any]:
    """Convert a CardioSynth score JSON into a time-ordered MIDI 2.0 UMP packet list."""
    packets: list[dict[str, Any]] = []
    for ev in score.get("ecg_events", []):
        if ev.get("kind") in ("QRS", "PVC_QRS"):
            note = max(0, min(127, int(ev.get("midi", 48))))
            vel = float(ev.get("velocity", 0.8))
            timbre = float(ev.get("mpe_cc74_timbre", 64)) / 127.0
            p_note = encode_ump_midi2_note_on(group, 0, note, vel)
            p_ctrl = encode_ump_per_note_controller(group, 0, note, 74, timbre)
            packets.append({
                "time_s": ev["time_s"], "note": note, "group": group,
                "ump_note_on_hex": p_note.hex(), "ump_cc74_32bit_hex": p_ctrl.hex(),
            })
    return {
        "protocol": "MIDI 2.0 UMP (M2-104-UM / Network MIDI 2.0 UDP)",
        "mdns_service": "_midi2._udp.local.",
        "packet_count": len(packets),
        "packets": packets,
    }


# ---------------------------------------------------------------------------
# 2. Ableton Link & IRCAM RAVE / DDSP-Realtime Neural Timbre Mapping
# ---------------------------------------------------------------------------

def build_ableton_link_session_plan(bpm: float = 84.0, quantum: float = 4.0, enable_link_audio: bool = True) -> dict[str, Any]:
    """Build an Ableton Link tempo/phase & Link Audio synchronization plan (<3 ms target tolerance)."""
    return {
        "protocol": "Ableton Link + Link Audio",
        "bpm": bpm, "quantum_beats": quantum, "link_audio_enabled": enable_link_audio,
        "sync_tolerance_ms": 3.0,
        "channels": ["CardioSynth_Master_L", "CardioSynth_Master_R", "CardioSynth_Doppler_L", "CardioSynth_Doppler_R"],
        "usage_note": "Synchronize live SuperCollider / DAW peers via Ableton Link beat & phase clock.",
    }


def map_cardiac_to_rave_ddsp_latents(
    rmssd_ms: float = 45.0, reynolds_number: float = 1600.0, st_dev_mv: float = 0.0, etco2_mmhg: float = 38.0
) -> dict[str, Any]:
    """
    Map physiological state into normalized latent vectors for IRCAM RAVE (`NN.ar`, causal ~5 ms)
    and `ddsp-realtime` (<2 ms C++/TFLite harmonic + filtered noise synthesis).
    """
    z0 = round(max(-3.0, min(3.0, (rmssd_ms - 45.0) / 25.0)), 3)           # Autonomic warmth/flow
    z1 = round(max(-3.0, min(3.0, (reynolds_number - 2200.0) / 800.0)), 3)  # Turbulence grit
    z2 = round(max(-3.0, min(3.0, st_dev_mv * 8.0)), 3)                     # Harmonic tension
    z3 = round(max(-3.0, min(3.0, (etco2_mmhg - 38.0) / 10.0)), 3)          # Breath fullness
    return {
        "rave_causal_latency_ms_est": 5.0,
        "ddsp_realtime_latency_ms_est": 1.8,
        "rave_latents_z": [z0, z1, z2, z3],
        "ddsp_controls": {
            "harmonic_tilt": round(max(0.0, min(1.0, 0.35 + (reynolds_number - 1200.0) / 4000.0)), 3),
            "noise_mix": round(max(0.05, min(0.95, (reynolds_number - 1000.0) / 3800.0)), 3),
            "vibrato_depth": round(max(0.0, min(1.0, rmssd_ms / 110.0)), 3),
        },
        "osc_address": "/cardio/neural/rave_z",
    }


# ---------------------------------------------------------------------------
# 3. Biophysical Digital Twin Importers (`openCARP` & `SimVascular`)
# ---------------------------------------------------------------------------

def import_opencarp_trace(csv_path: Path) -> dict[str, Any]:
    """
    Import an openCARP / CellML transmembrane potential (Vm in mV) or body-surface ECG CSV
    (columns: time_ms, vm_mv[, ecg_mv]) and extract action-potential duration (APD90) & upstroke triggers.
    """
    times_ms, vms = [], []
    with csv_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            times_ms.append(float(row.get("time_ms") or row.get("t_ms") or next(iter(row.values()))))
            vms.append(float(row.get("vm_mv") or row.get("Vm") or list(row.values())[1]))
    if len(times_ms) < 5:
        raise ValueError("openCARP CSV needs at least 5 time samples.")
    t_arr, v_arr = np.array(times_ms, dtype=float), np.array(vms, dtype=float)
    v_rest, v_peak = float(np.min(v_arr)), float(np.max(v_arr))
    thresh_90 = v_rest + 0.10 * (v_peak - v_rest)
    t_up = float(t_arr[int(np.argmax(v_arr))])
    peak_i = int(np.argmax(v_arr))
    t_rep = float(t_arr[-1])
    for k in range(peak_i, len(v_arr) - 1):
        if v_arr[k] >= thresh_90 and v_arr[k + 1] <= thresh_90:
            frac = (v_arr[k] - thresh_90) / max(1e-9, v_arr[k] - v_arr[k + 1])
            t_rep = float(t_arr[k] + frac * (t_arr[k + 1] - t_arr[k]))
            break
    apd90_ms = round(max(10.0, t_rep - t_up), 2)
    dv_dt_max = round(float(np.max(np.diff(v_arr) / np.maximum(1e-6, np.diff(t_arr)))), 2)
    return {
        "simulator": "openCARP_CellML",
        "samples": len(t_arr), "v_rest_mv": round(v_rest, 2), "v_peak_mv": round(v_peak, 2),
        "dv_dt_max_mv_per_ms": dv_dt_max, "apd90_ms": apd90_ms,
        "synth_mapping": {
            "qtc_release_s": round(apd90_ms / 500.0, 3),
            "fm_attack_sharpness": round(min(1.0, max(0.1, dv_dt_max / 250.0)), 3),
        },
    }


def import_simvascular_flow(csv_path: Path) -> dict[str, Any]:
    """
    Import a SimVascular 0D/1D/3D hemodynamic flow & pressure CSV (columns: time_s, flow_ml_s, pressure_mmhg)
    and derive peak aortic velocity, Reynolds turbulence estimate, and stroke volume.
    """
    ts, flows, press = [], [], []
    with csv_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            ts.append(float(row["time_s"]))
            flows.append(float(row["flow_ml_s"]))
            press.append(float(row.get("pressure_mmhg", 100.0)))
    if len(ts) < 4:
        raise ValueError("SimVascular CSV needs at least 4 samples.")
    t_a, q_a, p_a = np.array(ts, dtype=float), np.array(flows, dtype=float), np.array(press, dtype=float)
    sv_ml = round(float(np.trapezoid(np.maximum(0.0, q_a), t_a)), 2) if hasattr(np, "trapezoid") else round(float(np.trapz(np.maximum(0.0, q_a), t_a)), 2)
    peak_flow = float(np.max(q_a))
    # Assume 4.5 cm^2 aortic root CSA -> velocity m/s = (ml/s / 4.5 cm^2) / 100
    vmax_m_s = round((peak_flow / 4.5) / 100.0, 3)
    # Blood density 1060 kg/m^3, diameter 0.024 m, viscosity 0.0035 Pa*s
    re_est = round((1060.0 * vmax_m_s * 0.024) / 0.0035, 1)
    return {
        "simulator": "SimVascular_CFD",
        "stroke_volume_ml": sv_ml,
        "peak_flow_ml_s": round(peak_flow, 2),
        "peak_velocity_m_s": vmax_m_s,
        "mean_pressure_mmhg": round(float(np.mean(p_a)), 1),
        "reynolds_number": re_est,
        "doppler_filter_q": round(max(0.8, min(12.0, 12.0 - (re_est - 1200.0) / 280.0)), 3),
    }


# ---------------------------------------------------------------------------
# 4. IEC 60601-1-8:2006/Amd 2:2020 Auditory Icon Synthesizer (Clinical Sim Mode)
# ---------------------------------------------------------------------------

def synthesize_iec_auditory_icon(
    category: str = "cardiovascular",
    priority: str = "medium",
    out_wav_path: Path | None = None,
    sample_rate: int = 44100,
) -> dict[str, Any]:
    """
    Synthesize an IEC 60601-1-8:2006/Amd 2:2020-aligned Auditory Icon + Pointer for
    educational clinical simulation: fundamental in 150-1000 Hz with >=5 harmonic peaks
    across 300-4000 Hz for localization and noise-masking resilience.
    """
    cat = category.strip().lower()
    f0_map = {"cardiovascular": 261.63, "ventilation": 329.63, "oxygenation": 392.00, "perfusion": 220.00}
    if cat not in f0_map:
        raise ValueError(f"Unknown IEC category '{category}'. Valid: {list(f0_map)}")

    f0 = f0_map[cat]
    dur = 2.4
    n = int(dur * sample_rate)
    sig = np.zeros(n, dtype=np.float64)
    # 5+ rich harmonics in 300-4000 Hz per IEC 60601-1-8 localization requirement
    harmonics = [(1, 1.0), (2, 0.72), (3, 0.58), (4, 0.45), (5, 0.36), (6, 0.28)]

    def _add_tone(t_start: float, t_dur: float, freq: float, gain: float = 0.85) -> None:
        i0 = int(t_start * sample_rate)
        ln = min(n - i0, int(t_dur * sample_rate))
        if ln <= 16:
            return
        lt = np.arange(ln) / sample_rate
        env = np.minimum(1.0, lt / 0.012) * np.minimum(1.0, (t_dur - lt) / 0.025)
        tone = sum(amp * np.sin(2.0 * math.pi * (freq * h) * lt) for h, amp in harmonics)
        sig[i0 : i0 + ln] += (tone / 2.8) * np.clip(env, 0.0, 1.0) * gain

    # Auditory Pointer (priority cadence) + Metaphoric Icon (e.g., cardiovascular lub-dub)
    if priority == "high":
        for k in range(3):
            _add_tone(0.08 + k * 0.16, 0.10, f0 * 1.5, 0.75)
    else:
        _add_tone(0.08, 0.14, f0 * 1.25, 0.68)

    if cat == "cardiovascular":
        # Distinctive lub-dub double-pulse cardiac icon
        _add_tone(0.75, 0.14, f0, 0.95)
        _add_tone(0.98, 0.11, f0 * 1.33, 0.85)
        _add_tone(1.45, 0.14, f0, 0.95)
        _add_tone(1.68, 0.11, f0 * 1.33, 0.85)
    elif cat == "ventilation":
        _add_tone(0.70, 0.55, f0, 0.75)
        _add_tone(1.45, 0.55, f0 * 0.84, 0.70)
    elif cat == "oxygenation":
        for k, mult in enumerate([1.0, 1.12, 1.26, 1.5]):
            _add_tone(0.70 + k * 0.24, 0.16, f0 * mult, 0.78)
    else:  # perfusion
        for k in range(4):
            _add_tone(0.70 + k * 0.28, 0.18, f0 * (1.0 + 0.08 * k), 0.78)

    cleaned = sosfilt(butter(2, 20.0, btype="highpass", fs=sample_rate, output="sos"), sig)
    pk = float(np.max(np.abs(cleaned)))
    if pk > 1e-6:
        cleaned *= 0.891 / pk

    wav_str = None
    if out_wav_path is not None:
        out_wav_path.parent.mkdir(parents=True, exist_ok=True)
        pcm = np.clip(cleaned * 32767.0, -32767, 32767).astype(np.int16)
        inter = np.empty(n * 2, dtype=np.int16)
        inter[0::2] = pcm; inter[1::2] = pcm
        with wave.open(str(out_wav_path), "wb") as wf:
            wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sample_rate); wf.writeframes(inter.tobytes())
        wav_str = str(out_wav_path)

    return {
        "standard": "IEC 60601-1-8:2006/Amd 2:2020 (Educational Simulation Mode)",
        "category": cat, "priority": priority,
        "fundamental_hz": f0, "harmonic_count": len(harmonics),
        "wav_path": wav_str, "rms": round(float(np.sqrt(np.mean(cleaned ** 2))), 4),
    }


def build_florence2_ocr_redaction_plan(vendor: str = "Philips") -> dict[str, Any]:
    """Return an on-premise Florence-2 OCR burned-in PHI redaction configuration for clinical US/Echo."""
    return {
        "pipeline": "DICOM I/O -> Middle-Slice Florence-2 OCR -> Multi-Layer PHI Classifier -> Selective Pixel Mask",
        "vendor_overlay_profile": vendor,
        "middle_slice_compute_savings_pct": 95,
        "vram_requirement_gb": 2.0,
        "preserves_doppler_velocity_axes": True,
        "sets_burned_in_annotation_no_only_after_all_frames_verified": True,
    }
