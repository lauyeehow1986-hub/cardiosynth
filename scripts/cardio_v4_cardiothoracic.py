#!/usr/bin/env python3
"""
CardioSynth v4.0 Cardiothoracic, Invasive Hemodynamics, Pulmonary, Spatial & Pharmacology Engine
================================================================================================
Implements all Tier 1-3 cardiothoracic & clinical physiology modules:
  1. Cardiopulmonary Bypass (CPB) 5-Act Surgical Macro-Arc ("The Stopped Heart")
  2. Track 9: Mechanical Ventilation, PEEP, PPV (>13% LFO) & 4-Phase Capnography (ETCO2)
  3. Invasive Hemodynamics: Ventricular PV-Loop Vector Synth, Swan-Ganz PA Pullback,
     Coronary FFR/iFR Pullback + CT Agatston Calcium Score coupling
  4. 3D/4D Spatial Mapping: CARTO LAT/Scar Ambisonic trajectories, 4D Flow MRI
     vorticity/helicity/WSS/TKE, 17-Segment GLS Bull's-Eye Polyphonic Choir
  5. Unique Physiologies: Heart Transplant "Double Heart" (bi-atrial dissociation),
     Maternal-Fetal Cardiac Coupling (MFCC), Congenital (PDA machinery, Fontan passive),
     Pericardial (triphasic rub, tamponade pulsus paradoxus)
  6. Live Cardiac Pharmacology FX Rack: Adenosine (10-15s AV block breakdown),
     Epinephrine, Esmolol, 4-Phase Valsalva (HOCM vs. AS divergence)
  7. Automated Psychoacoustic Salience Director (anti-alarm-fatigue dynamic mix)

Notice: For creative composition and educational auditory display, not clinical diagnosis.
"""

from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, sosfilt


# ---------------------------------------------------------------------------
# 1. Cardiopulmonary Bypass (CPB) 5-Act Surgical Macro-Arc ("The Stopped Heart")
# ---------------------------------------------------------------------------

def generate_cpb_surgical_symphony(total_duration_sec: float = 150.0, cooling_target_c: float = 28.0) -> dict[str, Any]:
    """Generate the 5-act open-heart Cardiopulmonary Bypass surgical arc."""
    d = round(total_duration_sec / 5.0, 2)
    acts = [
        {
            "act": 1, "name": "Sternotomy, Cannulation & Hypothermic Cooling",
            "duration_s": d, "circulation": "native_series", "temp_c": [36.8, cooling_target_c],
            "cooling_rate_c_per_min": 1.0, "rhythm": "normal_rsa", "bpm_sweep": [74.0, 44.0],
            "tracks_active": [1, 2, 3, 4, 5, 6, 7, 9],
            "devices": ["sternal_saw", "bovie_cautery", "surgical_suction"],
            "musical_note": "Downward LPF sweep and slowing heart rate as core temp drops 0.5-1.5 C/min.",
        },
        {
            "act": 2, "name": "Aortic Cross-Clamp & Cardioplegic Asystole (The Stopped Heart)",
            "duration_s": d, "circulation": "total_cpb_series", "temp_c": [cooling_target_c, cooling_target_c],
            "rhythm": "asystole_cpb", "bpm_sweep": [0.0, 0.0],
            "tracks_active": [6, 8],
            "devices": ["cpb_heart_lung"],
            "musical_note": "Native Tracks 1-5 drop to complete silence; Track 8 CPB pump & oxygenator carry the piece.",
        },
        {
            "act": 3, "name": "Rewarming (0.3-0.5 C/min) & De-Airing",
            "duration_s": d, "circulation": "total_cpb_series", "temp_c": [cooling_target_c, 36.5],
            "rewarm_rate_c_per_min": 0.4, "rhythm": "asystole_cpb", "bpm_sweep": [0.0, 20.0],
            "tracks_active": [6, 7, 8],
            "devices": ["cpb_heart_lung", "surgical_suction"],
            "musical_note": "Slow brightening filter arc with micro-bubble granular crackles during de-airing.",
        },
        {
            "act": 4, "name": "Cross-Clamp Off, Reperfusion VF & Internal Defibrillation",
            "duration_s": d, "circulation": "partial_cpb_parallel", "temp_c": [36.5, 36.8],
            "rhythm": "torsades_de_pointes", "bpm_sweep": [185.0, 76.0],
            "tracks_active": [1, 3, 6, 7, 8],
            "devices": ["icd_shock", "pacemaker_spike", "cpb_heart_lung"],
            "musical_note": "Chaotic reperfusion electrical storm resolved by internal shock & epicardial pacing.",
        },
        {
            "act": 5, "name": "Lung Reinflation, Weaning Off Bypass & Native Sinus Restoration",
            "duration_s": d, "circulation": "native_series_restored", "temp_c": [36.8, 36.8],
            "rhythm": "normal_rsa", "bpm_sweep": [76.0, 72.0],
            "tracks_active": [1, 2, 3, 4, 5, 6, 9],
            "devices": ["mechanical_valve", "pulse_ox_spo2"],
            "musical_note": "Ventilator sighs (30 cmH2O) re-enter on Track 9 as Track 8 CPB fades to native Doppler flow.",
        },
    ]
    return {"schema": "cpb_5act_v4", "total_duration_sec": total_duration_sec, "cooling_target_c": cooling_target_c, "acts": acts}


# ---------------------------------------------------------------------------
# 2. Track 9: Mechanical Ventilation, PEEP, PPV (>13% LFO) & 4-Phase Capnography
# ---------------------------------------------------------------------------

def synthesize_ventilator_capnogram_signal(
    mode: str = "normal",
    resp_rate_bpm: float = 14.0,
    etco2_mmhg: float = 38.0,
    peep_cmh2o: float = 5.0,
    duration_sec: float = 12.0,
    sample_rate: int = 44100,
) -> tuple[np.ndarray, float]:
    """Synthesize mono Track 9 ventilator/capnography waveform and return (signal, base_hz)."""
    n = max(1024, int(duration_sec * sample_rate))
    t = np.arange(n, dtype=np.float64) / sample_rate
    cycle_s = 60.0 / max(6.0, min(35.0, resp_rate_bpm))
    phase = (t % cycle_s) / cycle_s  # 0..1 per breath cycle

    capno = np.zeros(n, dtype=np.float64)
    if mode == "shark_fin_bronchospasm":
        m = (phase >= 0.32) & (phase < 0.88)
        capno[m] = ((phase[m] - 0.32) / 0.56) ** 0.75
        m_dn = phase >= 0.88
        capno[m_dn] = np.maximum(0.0, 1.0 - (phase[m_dn] - 0.88) / 0.12)
    else:
        m_up = (phase >= 0.35) & (phase < 0.43)
        capno[m_up] = (phase[m_up] - 0.35) / 0.08
        m_pl = (phase >= 0.43) & (phase < 0.86)
        capno[m_pl] = 0.92 + 0.08 * ((phase[m_pl] - 0.43) / 0.43)
        m_dn = phase >= 0.86
        capno[m_dn] = np.maximum(0.0, 1.0 - (phase[m_dn] - 0.86) / 0.14)

    if mode == "curare_cleft":
        cleft = np.exp(-((phase - 0.68) / 0.025) ** 2) * 0.48
        capno = np.maximum(0.0, capno - cleft)
    elif mode == "cardiogenic_oscillations":
        capno *= 1.0 + 0.12 * np.sin(2.0 * math.pi * 1.25 * t)
    elif mode == "rosc_surge":
        surge = 0.35 + 0.65 / (1.0 + np.exp(-2.5 * (t - duration_sec * 0.5)))
        capno *= surge

    base_hz = 110.0 + (etco2_mmhg - 25.0) * 3.2 + peep_cmh2o * 2.5
    rng = np.random.default_rng(707)
    breath_noise = sosfilt(butter(2, [220.0, 1400.0], btype="bandpass", fs=sample_rate, output="sos"), rng.standard_normal(n))
    pad = (0.45 * np.sin(2.0 * math.pi * base_hz * t) + 0.25 * np.sin(2.0 * math.pi * base_hz * 1.5 * t) + 0.35 * breath_noise) * (0.12 + 0.88 * capno)
    pad = sosfilt(butter(2, 20.0, btype="highpass", fs=sample_rate, output="sos"), pad)
    pk = float(np.max(np.abs(pad)))
    if pk > 1e-6:
        pad *= 0.891 / pk
    return pad, base_hz


def synthesize_ventilator_capnogram_track(
    mode: str = "normal",
    resp_rate_bpm: float = 14.0,
    etco2_mmhg: float = 38.0,
    peep_cmh2o: float = 5.0,
    ppv_pct: float = 16.0,
    duration_sec: float = 12.0,
    sample_rate: int = 44100,
    out_wav_path: Path | None = None,
) -> dict[str, Any]:
    """
    Synthesize Track 9 (Pulmonary Ventilator & 4-Phase Capnography ETCO2 pad/breath)
    plus return the PPV (>13% volume-responsive) amplitude modulation LFO for Tracks 1/3/5.
    Modes: 'normal', 'shark_fin_bronchospasm', 'curare_cleft', 'cardiogenic_oscillations', 'rosc_surge'.
    """
    pad, base_hz = synthesize_ventilator_capnogram_signal(
        mode=mode, resp_rate_bpm=resp_rate_bpm, etco2_mmhg=etco2_mmhg,
        peep_cmh2o=peep_cmh2o, duration_sec=duration_sec, sample_rate=sample_rate,
    )
    n = len(pad)

    # Heart-lung PPV LFO: active when PPV > 13% (volume responsiveness)
    ppv_depth = round(min(0.45, max(0.0, (ppv_pct - 10.0) / 50.0)), 3) if ppv_pct > 13.0 else 0.0

    written_path = None
    if out_wav_path is not None:
        out_wav_path.parent.mkdir(parents=True, exist_ok=True)
        pcm = np.clip(pad * 32767.0, -32767, 32767).astype(np.int16)
        inter = np.empty(n * 2, dtype=np.int16)
        inter[0::2] = pcm; inter[1::2] = pcm
        with wave.open(str(out_wav_path), "wb") as wf:
            wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sample_rate); wf.writeframes(inter.tobytes())
        written_path = str(out_wav_path)

    return {
        "track": 9, "mode": mode, "resp_rate_bpm": resp_rate_bpm,
        "etco2_mmhg": etco2_mmhg, "peep_cmh2o": peep_cmh2o,
        "ppv_pct": ppv_pct, "volume_responsive": ppv_pct > 13.0,
        "ppv_heart_lfo_depth": ppv_depth, "base_hz": round(base_hz, 2),
        "wav_path": written_path, "rms": round(float(np.sqrt(np.mean(pad ** 2))), 4),
    }


# ---------------------------------------------------------------------------
# 3. Invasive Hemodynamics: PV-Loop Vector Synth, Swan-Ganz & FFR/iFR Pullback
# ---------------------------------------------------------------------------

def generate_pv_loop_vector_synth(
    edv_ml: float = 120.0, esv_ml: float = 50.0, esp_mmhg: float = 120.0,
    edp_mmhg: float = 10.0, bpm: float = 72.0, duration_sec: float = 4.0,
    sample_rate: int = 44100, out_xy_wav: Path | None = None,
) -> dict[str, Any]:
    """
    Generate a 4-phase closed ventricular Pressure-Volume (PV) loop and synthesize
    it directly as a 2-channel XY vector/Lissajous waveform (L=Volume, R=Pressure).
    """
    sv_ml = max(10.0, edv_ml - esv_ml)
    ef_pct = round((sv_ml / max(1.0, edv_ml)) * 100.0, 1)
    ees = round(esp_mmhg / max(10.0, esv_ml - 10.0), 3)       # Contractility slope (ESPVR)
    ea = round(esp_mmhg / sv_ml, 3)                          # Effective arterial elastance (afterload)
    stroke_work_mmhg_ml = round(sv_ml * (esp_mmhg - edp_mmhg) * 0.85, 1)

    # Render XY vector audio oscillating at harmonic frequency scaled by ESPVR/Ea
    n = max(1024, int(duration_sec * sample_rate))
    t = np.arange(n, dtype=np.float64) / sample_rate
    f_vec = 65.0 + ees * 28.0
    ph = (t * f_vec) % 1.0

    # 4-phase closed loop: Filling (0..0.35), IsoVol Contraction (0.35..0.50), Ejection (0.50..0.85), IsoVol Relax (0.85..1.0)
    vol = np.zeros(n); pres = np.zeros(n)
    m1 = ph < 0.35
    u1 = ph[m1] / 0.35
    vol[m1] = esv_ml + sv_ml * u1
    pres[m1] = edp_mmhg * (0.4 + 0.6 * (u1 ** 2))

    m2 = (ph >= 0.35) & (ph < 0.50)
    u2 = (ph[m2] - 0.35) / 0.15
    vol[m2] = edv_ml
    pres[m2] = edp_mmhg + (esp_mmhg * 0.72 - edp_mmhg) * u2

    m3 = (ph >= 0.50) & (ph < 0.85)
    u3 = (ph[m3] - 0.50) / 0.35
    vol[m3] = edv_ml - sv_ml * u3
    pres[m3] = esp_mmhg * (0.72 + 0.28 * np.sin(math.pi * u3))

    m4 = ph >= 0.85
    u4 = (ph[m4] - 0.85) / 0.15
    vol[m4] = esv_ml
    pres[m4] = esp_mmhg * 0.72 * (1.0 - u4) + edp_mmhg * 0.4 * u4

    # Normalize centered XY channels to [-0.85, 0.85] for clean oscilloscope Lissajous display
    x_sig = (vol - np.mean(vol)) / (np.max(np.abs(vol - np.mean(vol))) + 1e-9) * 0.85
    y_sig = (pres - np.mean(pres)) / (np.max(np.abs(pres - np.mean(pres))) + 1e-9) * 0.85
    # Pulse-gate by heart rate so individual cardiac cycles breathe
    beat_env = 0.35 + 0.65 * (0.5 + 0.5 * np.sin(2.0 * math.pi * (bpm / 60.0) * t))
    x_sig *= beat_env; y_sig *= beat_env

    wav_str = None
    if out_xy_wav is not None:
        out_xy_wav.parent.mkdir(parents=True, exist_ok=True)
        inter = np.empty(n * 2, dtype=np.int16)
        inter[0::2] = np.clip(x_sig * 32767.0, -32767, 32767).astype(np.int16)
        inter[1::2] = np.clip(y_sig * 32767.0, -32767, 32767).astype(np.int16)
        with wave.open(str(out_xy_wav), "wb") as wf:
            wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sample_rate); wf.writeframes(inter.tobytes())
        wav_str = str(out_xy_wav)

    return {
        "edv_ml": edv_ml, "esv_ml": esv_ml, "sv_ml": sv_ml, "ef_pct": ef_pct,
        "ees_contractility": ees, "ea_afterload": ea,
        "ventriculo_arterial_coupling": round(ea / max(0.01, ees), 3),
        "stroke_work_mmhg_ml": stroke_work_mmhg_ml, "vector_hz": round(f_vec, 1),
        "xy_wav_path": wav_str,
    }


def generate_swan_ganz_pullback() -> dict[str, Any]:
    """Model Swan-Ganz Pulmonary Artery Catheter chamber progression & synth mappings."""
    chambers = [
        {"stage": 1, "chamber": "Right Atrium (RA)", "pressure_mmhg": "2-8 (mean 5)", "landmarks": ["a-wave (atrial kick)", "c-wave (TV bulge)", "v-wave (passive fill)"], "synth_timbre": "Soft low-pressure triple-lobe sine swell (180 Hz)"},
        {"stage": 2, "chamber": "Right Ventricle (RV)", "pressure_mmhg": "25 / 4", "landmarks": ["Steep systolic upstroke", "Zero diastolic baseline"], "synth_timbre": "Sawtooth percussive spike (260 Hz)"},
        {"stage": 3, "chamber": "Pulmonary Artery (PA)", "pressure_mmhg": "25 / 10", "landmarks": ["Elevated diastolic floor", "Dicrotic notch (pulmonic closure)"], "synth_timbre": "Resonant filter step-up + crisp dicrotic notch click (340 Hz)"},
        {"stage": 4, "chamber": "PCWP (Wedge)", "pressure_mmhg": "6-12 (mean 9)", "landmarks": ["Damped LA a-v waves"], "synth_timbre": "Deeply low-pass damped stereo pad (150 Hz)"},
    ]
    return {"schema": "swan_ganz_v4", "stages": chambers}


def generate_ffr_ifr_pullback(
    lesion_ffr: float = 0.72,
    lesion_ifr: float = 0.81,
    agatston_calcium_score: int = 420,
    virtual_pci_post_ffr: float = 0.94,
) -> dict[str, Any]:
    """Map coronary pressure-wire pullback (Pa vs Pd) and CT Agatston calcium into dual-voice pitch detune."""
    significant = (lesion_ffr <= 0.80) or (lesion_ifr <= 0.89)
    # 1.00 = unison (0 st); 0.72 -> -5.6 semitones downward tension pull
    detune_semitones = round((lesion_ffr - 1.0) * 20.0, 2)
    post_detune = round((virtual_pci_post_ffr - 1.0) * 20.0, 2)
    calc_tier = "none" if agatston_calcium_score == 0 else ("mild" if agatston_calcium_score < 100 else ("moderate" if agatston_calcium_score < 400 else "severe_calcification"))
    return {
        "lesion_ffr": lesion_ffr, "lesion_ifr": lesion_ifr,
        "hemodynamically_significant": significant,
        "pd_pa_pitch_detune_semitones": detune_semitones,
        "virtual_pci_post_ffr": virtual_pci_post_ffr,
        "post_pci_detune_semitones": post_detune,
        "agatston_score": agatston_calcium_score,
        "calcium_tier": calc_tier,
        "recommended_devices": ["rotablator", "shockwave_ivl", "stent_deploy"] if agatston_calcium_score >= 400 else ["balloon_indeflator", "stent_deploy"],
    }


# ---------------------------------------------------------------------------
# 4. 3D/4D Spatial Mapping: CARTO LAT/Scar, 4D Flow MRI & 17-Segment GLS Choir
# ---------------------------------------------------------------------------

def generate_carto_3d_isochrones(scar_segments: list[int] | None = None) -> dict[str, Any]:
    """Map 3D CARTO Local Activation Time (LAT) isochrones around scar into Ambisonic azimuth/elevation."""
    scar = set(scar_segments or [6, 7])
    nodes = []
    for i in range(12):
        az_deg = round(-180.0 + i * 30.0, 1)
        is_scar = i in scar
        lat_ms = None if is_scar else round(i * 14.5 + (28.0 if (i - 1) in scar else 0.0), 1)
        nodes.append({"node": i, "azimuth_deg": az_deg, "elevation_deg": round(25.0 * math.sin(i * 0.5), 1), "is_scar": is_scar, "lat_ms": lat_ms, "gain": 0.0 if is_scar else 0.85})
    return {"schema": "carto_3d_lat_v4", "scar_nodes": sorted(scar), "spatial_nodes": nodes}


def generate_4d_flow_mri_field(vorticity_s_inv: float = -42.0, helicity_m_s2: float = 18.5, wss_pa: float = 2.4, tke_j_m3: float = 145.0) -> dict[str, Any]:
    """Map 4D Flow MRI vorticity, helicity, WSS & TKE to rotary stereo & granular energy parameters."""
    return {
        "vorticity_s_inv": vorticity_s_inv,
        "vortex_direction": "clockwise_left_spin" if vorticity_s_inv < 0 else "counterclockwise_right_spin",
        "leslie_rotary_hz": round(min(12.0, abs(vorticity_s_inv) / 8.0), 2),
        "helicity_spiral_depth": round(min(1.0, abs(helicity_m_s2) / 30.0), 3),
        "wss_brightness_hz": round(800.0 + wss_pa * 650.0, 1),
        "tke_granular_density_hz": round(min(120.0, tke_j_m3 * 0.45), 1),
    }


def generate_gls_17segment_choir(segment_strains_pct: list[float] | None = None) -> dict[str, Any]:
    """
    Map 17-segment LV Speckle-Tracking Global Longitudinal Strain (GLS) Bull's-Eye
    into a 17-voice polyphonic choir: normal <= -18%, hypokinetic lag, akinetic 0% silent, dyskinetic > 0% inverted.
    """
    strains = segment_strains_pct if (segment_strains_pct and len(segment_strains_pct) == 17) else [
        -20.5, -19.8, -21.0, -18.5, -19.2, -20.0,  # Basal (1-6)
        -19.0, -18.4, -11.0, -4.5, 0.0, -18.2,     # Mid (7-12; inferior/lateral hypokinesis + akinesis)
        -19.5, -18.8, +3.2, -16.0, -17.5,          # Apical + Apex (13-17; seg 15 dyskinetic bulge)
    ]
    voices = []
    for idx, gls in enumerate(strains, start=1):
        if gls <= -18.0:
            state, gain, phase_inv, lag_ms = "normal", 0.85, False, 0.0
        elif gls < -5.0:
            state, gain, phase_inv, lag_ms = "hypokinetic", 0.48, False, round((18.0 + gls) * 4.0, 1)
        elif abs(gls) <= 1.0:
            state, gain, phase_inv, lag_ms = "akinetic_silent", 0.0, False, 0.0
        elif gls > 1.0:
            state, gain, phase_inv, lag_ms = "dyskinetic_inverted", 0.60, True, 65.0
        else:
            state, gain, phase_inv, lag_ms = "severely_hypokinetic", 0.25, False, 48.0
        voices.append({"segment": idx, "gls_pct": gls, "motion": state, "gain": gain, "phase_inverted": phase_inv, "onset_lag_ms": lag_ms})
    return {"mean_gls_pct": round(float(np.mean(strains)), 2), "voices": voices}


# ---------------------------------------------------------------------------
# 5. Unique Physiologies (Transplant Double-Heart, MFCC, Congenital, Pericardial)
# ---------------------------------------------------------------------------

def generate_transplant_double_heart(donor_bpm: float = 96.0, recipient_atrial_bpm: float = 72.0, duration_sec: float = 20.0) -> dict[str, Any]:
    """Post-heart transplant bi-atrial dissociation: denervated donor heart + independent native recipient P-waves."""
    donor_beats = [round(t, 4) for t in np.arange(0.25, duration_sec - 0.2, 60.0 / donor_bpm)]
    recip_p = [round(t, 4) for t in np.arange(0.18, duration_sec - 0.2, 60.0 / recipient_atrial_bpm)]
    return {
        "physiology": "transplant_double_heart",
        "donor_bpm": donor_bpm, "recipient_atrial_bpm": recipient_atrial_bpm,
        "denervated_hrv_rmssd_ms": 4.2,  # Surgical denervation removes vagal variability
        "donor_qrs_times_s": donor_beats,
        "recipient_unconducted_p_times_s": recip_p,
        "polyrhythm_ratio": round(donor_bpm / recipient_atrial_bpm, 3),
    }


def generate_maternal_fetal_coupling(maternal_bpm: float = 72.0, coupling_ratio: tuple[int, int] = (2, 1), duration_sec: float = 20.0) -> dict[str, Any]:
    """Maternal-Fetal Cardiac Coupling (MFCC): phase-locked maternal + fetal Doppler rhythms (e.g., 2:1 or 3:2)."""
    fetal_bpm = round(maternal_bpm * (coupling_ratio[0] / coupling_ratio[1]), 1)
    m_times = [round(t, 4) for t in np.arange(0.2, duration_sec - 0.2, 60.0 / maternal_bpm)]
    f_times = [round(t, 4) for t in np.arange(0.2, duration_sec - 0.2, 60.0 / fetal_bpm)]
    return {
        "physiology": "maternal_fetal_coupling",
        "maternal_bpm": maternal_bpm, "fetal_bpm": fetal_bpm,
        "phase_lock_ratio": f"{coupling_ratio[0]}:{coupling_ratio[1]}",
        "maternal_beats": len(m_times), "fetal_beats": len(f_times),
        "maternal_times_s": m_times, "fetal_times_s": f_times,
    }


def generate_congenital_or_pericardial_profile(condition: str) -> dict[str, Any]:
    profiles = {
        "pda_machinery_closure": {"name": "Patent Ductus Arteriosus (Continuous Machinery Murmur -> Device Closure)", "continuous_murmur_hz": [280, 1450], "closure_cuts_to_silence": True},
        "fontan_passive_respiratory": {"name": "Fontan Single-Ventricle (Respiration-Driven Passive Pulmonary Flow)", "rv_pump_absent": True, "inspiratory_flow_gain_boost": 1.65},
        "pericardial_friction_rub": {"name": "Acute Pericarditis (Triphasic High-Frequency Friction Rub)", "phases": ["atrial_systole", "ventricular_systole", "ventricular_diastole"], "band_hz": [1200, 5800]},
        "tamponade_pulsus_paradoxus": {"name": "Cardiac Tamponade (Pulsus Paradoxus >10 mmHg Inspiratory Drop)", "inspiratory_systolic_drop_pct": 38.0, "electrical_alternans": True},
    }
    if condition not in profiles:
        raise ValueError(f"Unknown condition '{condition}'. Valid: {list(profiles)}")
    return {"condition": condition, **profiles[condition]}


# ---------------------------------------------------------------------------
# 6. Live Cardiac Pharmacology FX Rack & Automated Psychoacoustic Salience Director
# ---------------------------------------------------------------------------

def apply_pharmacology_bolus(drug: str, base_bpm: float = 110.0) -> dict[str, Any]:
    """Compute real-time performance macro curves for clinical drug boluses & Valsalva."""
    drug_k = drug.strip().lower()
    if drug_k == "adenosine":
        return {
            "drug": "adenosine", "onset_s": 1.5, "pause_duration_s": 12.0,
            "av_block_asystole": True, "post_bolus_bpm": 72.0,
            "musical_effect": "Sudden 12 s AV-nodal breakdown silence (Track 6 pad floats alone) -> clean sinus snapback.",
        }
    if drug_k == "epinephrine":
        return {
            "drug": "epinephrine", "target_bpm": min(175.0, base_bpm * 1.45),
            "ees_boost": 1.55, "pvc_probability": 0.28,
            "musical_effect": "Accelerando, sharper FM sidebands, higher Markov entropy, increased ectopic syncopation.",
        }
    if drug_k == "esmolol":
        return {
            "drug": "esmolol", "target_bpm": max(52.0, base_bpm * 0.72),
            "lpf_damp_hz": 1250.0, "pvc_probability": 0.02,
            "musical_effect": "Smooth beta-blocker ritardando, warmed low-pass filter, stabilized sinus rhythm.",
        }
    if drug_k == "valsalva_4phase":
        return {
            "drug": "valsalva_4phase",
            "phases": [
                {"phase": "I (Strain Onset)", "bpm": base_bpm * 0.92, "as_murmur_gain": 1.0, "hocm_murmur_gain": 0.85},
                {"phase": "II (Preload Drop)", "bpm": base_bpm * 1.24, "as_murmur_gain": 0.55, "hocm_murmur_gain": 1.65},
                {"phase": "III (Release Dip)", "bpm": base_bpm * 1.28, "as_murmur_gain": 0.50, "hocm_mur_gain": 1.50},
                {"phase": "IV (Baroreflex Overshoot)", "bpm": base_bpm * 0.78, "as_murmur_gain": 1.15, "hocm_murmur_gain": 0.75},
            ],
        }
    raise ValueError(f"Unknown pharmacology macro '{drug}'. Valid: adenosine, epinephrine, esmolol, valsalva_4phase")


def compute_salience_mix_gains(
    acute_event: str = "none",
    base_gains: dict[str, float] | None = None,
) -> dict[str, Any]:
    """
    Automated Psychoacoustic Salience Director (mitigates 9-track masking & alarm fatigue):
    Ducks non-critical beds dynamically during acute clinical events.
    """
    gains = dict(base_gains or {
        "g1_ventricular": 0.80, "g2_atrial": 0.56, "g3_systolic": 0.62,
        "g4_diastolic": 0.60, "g5_pcg": 0.66, "g6_pad": 0.48,
        "g7_devices": 0.55, "g8_mcs": 0.45, "g9_ventilator": 0.42,
    })
    ev = acute_event.strip().lower()
    if ev == "vt_or_torsades":
        gains.update({"g1_ventricular": 0.95, "g2_atrial": 0.25, "g4_diastolic": 0.25, "g6_pad": 0.28, "g9_ventilator": 0.20})
    elif ev == "cath_intervention":
        gains.update({"g7_devices": 0.90, "g6_pad": 0.24, "g2_atrial": 0.30, "g9_ventilator": 0.22})
    elif ev == "cpb_stopped_heart":
        gains.update({"g1_ventricular": 0.0, "g2_atrial": 0.0, "g3_systolic": 0.0, "g4_diastolic": 0.0, "g5_pcg": 0.0, "g8_mcs": 0.85, "g6_pad": 0.52})
    elif ev == "adenosine_pause":
        gains.update({"g1_ventricular": 0.0, "g3_systolic": 0.0, "g4_diastolic": 0.0, "g5_pcg": 0.0, "g2_atrial": 0.45, "g6_pad": 0.68})
    elif ev == "st_ischemia_surge":
        gains.update({"g6_pad": 0.78, "g1_ventricular": 0.72, "g7_devices": 0.25})
    return {"acute_event": ev, "gains": gains}
