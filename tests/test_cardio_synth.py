"""Automated verification suite for CardioSynth Studio v2.1 (Synthetic + PhysioNet WFDB + OSC/MPE + 7-Gate QA)."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import numpy as np

try:
    import pytest
except ImportError:
    pytest = None  # Allows standalone direct execution when pytest is absent

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import cardio_6track_engine as eng


def test_all_10_presets_present():
    expected = {
        "normal_rsa", "atrial_flutter_3_1", "atrial_flutter_var",
        "ventricular_bigeminy", "wenckebach_4_3", "mobitz_ii_3_1",
        "complete_av_block", "atrial_fibrillation",
        "ventricular_tachycardia", "torsades_de_pointes",
    }
    assert expected.issubset(set(eng.RHYTHM_PRESETS.keys()))


def test_complete_av_block_dual_clock_dissociation():
    score = eng.generate_cardiac_score(rhythm="complete_av_block", bpm=38, atrial_bpm=85, duration_sec=20, seed=11)
    p_count = sum(1 for e in score["ecg_events"] if e["kind"] == "P_wave")
    qrs_count = sum(1 for e in score["ecg_events"] if e["kind"] == "QRS")
    assert score["metadata"]["dissociated"] is True
    assert p_count > qrs_count * 1.8


def test_afib_mutes_mitral_a_wave_and_turbulence_lowers_q():
    assert eng.reynolds_to_filter_q(1400.0) > eng.reynolds_to_filter_q(3800.0) * 3.0
    score = eng.generate_cardiac_score(rhythm="atrial_fibrillation", reynolds_number=3800.0, duration_sec=16, seed=99)
    assert len([e for e in score["doppler_events"] if e["kind"] == "mitral_A"]) == 0
    assert len([e for e in score["doppler_events"] if e.get("alias_flag")]) > 0


def test_multi_seed_uniqueness():
    fps = {eng.generate_cardiac_score(rhythm="atrial_flutter_var", duration_sec=14, seed=s)["piece_fingerprint"] for s in (101, 202, 303)}
    assert len(fps) == 3


def test_osc_payload_and_binary_framing_matches_supercollider():
    score = eng.generate_cardiac_score(rhythm="normal_rsa", duration_sec=10, seed=7)
    osc_msgs, mpe_events = eng.build_osc_and_mpe_events(score)
    addrs = {m["address"] for m in osc_msgs}
    required = {
        "/cardio/hrv/macro", "/cardio/ecg/qrs", "/cardio/ecg/p_wave", "/cardio/ecg/st_t",
        "/cardio/doppler/aortic", "/cardio/doppler/mitral", "/cardio/doppler/turbulence", "/cardio/pcg/valve",
    }
    assert required.issubset(addrs)
    assert len(mpe_events) > 0
    for m in osc_msgs:
        pkt = eng._encode_osc_message_raw(m["address"], m["args"])
        assert len(pkt) % 4 == 0 and pkt.startswith(b"/cardio/")


def test_mitdb_annotation_ingestion_and_audit(tmp_path: Path):
    """Verify MIT-BIH .atr beat/rhythm mapping (PVC, RBBB, blocked P-wave, AFIB -> N transition)."""
    fs = 360.0
    n = int(16 * fs)
    t = np.arange(n) / fs
    sig = np.column_stack([0.02 * np.sin(2 * np.pi * 1.2 * t), 0.015 * np.cos(2 * np.pi * 1.2 * t)])
    ann_samples, ann_syms, ann_aux = [10], ["+"], ["(N"]
    beat_times = [0.6, 1.4, 2.2, 2.75, 3.85, 4.65, 5.4, 6.0, 6.45, 7.1, 7.6, 8.35, 9.0, 9.8, 10.6, 11.4, 12.2, 13.0, 13.8, 14.6]
    for i, bt in enumerate(beat_times):
        smp = int(bt * fs)
        if i == 6:
            ann_samples.append(smp - 20); ann_syms.append("+"); ann_aux.append("(AFIB")
        if i == 12:
            ann_samples.append(smp - 20); ann_syms.append("+"); ann_aux.append("(N")
        if i == 15:
            ann_samples.append(smp - 80); ann_syms.append("x"); ann_aux.append("")
        sym = "V" if i == 3 else ("R" if i == 13 else "N")
        sig[max(0, smp - 4):min(n, smp + 5), 0] += 1.1
        ann_samples.append(smp); ann_syms.append(sym); ann_aux.append("")

    mock_rec = types.SimpleNamespace(fs=fs, p_signal=sig, sig_name=["MLII", "V1"])
    mock_ann = types.SimpleNamespace(sample=np.array(ann_samples), symbol=ann_syms, aux_note=ann_aux)
    score = eng.score_from_mitdb_record("201_mock", duration_sec=16.0, preloaded_record=mock_rec, preloaded_ann=mock_ann)

    summary = score["metadata"]["annotation_summary"]
    assert summary["pvc_beats"] == 1 and summary["bbb_beats"] == 1 and summary["blocked_p_waves"] == 1
    assert "(AFIB" in summary["rhythms_seen"] and "(N" in summary["rhythms_seen"]
    assert len(score["hrv_updates"]) >= 2

    stems = eng.render_six_track_wavs(score, tmp_path / "mitdb", sample_rate=22050)
    audit = eng.audit_master_wav(Path(stems["master_mix"]["path"]), score)
    assert audit["passed"], json.dumps(audit, indent=2)


def test_ephnogram_ecg_pcg_hilbert_and_murmur_reynolds(tmp_path: Path):
    """Verify 8 kHz EPHNOGRAM ECG+PCG extraction of real R-S1 EMD, S1/S2 Hz, and systolic murmur Reynolds rise."""
    fs = 8000.0
    t = np.arange(int(12 * fs)) / fs
    ecg = np.random.default_rng(10).normal(0, 0.02, len(t))
    pcg = np.random.default_rng(11).normal(0, 0.015, len(t))
    for i, tr in enumerate(np.arange(0.5, 11.2, 0.78)):
        ecg += 1.2 * np.exp(-0.5 * ((t - tr) / 0.011) ** 2)
        s1_t, s2_t = tr + 0.044, tr + 0.315
        m1 = (t >= s1_t) & (t < s1_t + 0.09)
        pcg[m1] += 0.9 * np.sin(2 * np.pi * 58.0 * (t[m1] - s1_t)) * np.exp(-32.0 * (t[m1] - s1_t))
        m2 = (t >= s2_t) & (t < s2_t + 0.07)
        pcg[m2] += 0.7 * np.sin(2 * np.pi * 92.0 * (t[m2] - s2_t)) * np.exp(-38.0 * (t[m2] - s2_t))
        if i >= 8:
            mm = (t >= s1_t + 0.04) & (t < s2_t - 0.02)
            pcg[mm] += 0.22 * np.sin(2 * np.pi * 330.0 * (t[mm] - s1_t))

    mock_rec = types.SimpleNamespace(fs=fs, p_signal=np.column_stack([ecg, pcg]), sig_name=["ECG", "PCG"])
    score = eng.score_from_ephnogram_record("ECGPCG0001_mock", duration_sec=12.0, preloaded_record=mock_rec)

    pcg_sum = score["metadata"]["pcg_summary"]
    assert pcg_sum["beats_extracted"] >= 12
    assert 35.0 <= pcg_sum["mean_r_s1_emd_ms"] <= 75.0
    assert 45.0 <= pcg_sum["mean_s1_hz"] <= 75.0
    assert 75.0 <= pcg_sum["mean_s2_hz"] <= 110.0
    # Verify murmur beats raised Reynolds significantly above clean beats
    re_vals = [e["reynolds"] for e in score["turb_events"]]
    assert re_vals[-1] > re_vals[0] + 1200.0

    stems = eng.render_six_track_wavs(score, tmp_path / "eph", sample_rate=22050)
    audit = eng.audit_master_wav(Path(stems["master_mix"]["path"]), score)
    assert audit["passed"], json.dumps(audit, indent=2)


def test_clinical_rr_csv_ingestion(tmp_path: Path):
    score = eng.generate_cardiac_score(rr_csv_path=REPO_ROOT / "data" / "sample_rr_afib.csv", emd_ms=35.0, reynolds_number=1600.0, seed=77)
    stems = eng.render_six_track_wavs(score, tmp_path / "csv", sample_rate=22050)
    audit = eng.audit_master_wav(Path(stems["master_mix"]["path"]), score)
    assert audit["passed"], audit


def test_synthetic_presets_seven_gate_audit(tmp_path: Path):
    for rhythm, reynolds in [
        ("normal_rsa", 1400.0),
        ("wenckebach_4_3", 1500.0),
        ("complete_av_block", 1380.0),
        ("atrial_fibrillation", 3800.0),
        ("torsades_de_pointes", 3250.0),
    ]:
        score = eng.generate_cardiac_score(rhythm=rhythm, duration_sec=10, emd_ms=38.0, reynolds_number=reynolds, seed=42)
        stems = eng.render_six_track_wavs(score, tmp_path / rhythm, sample_rate=22050)
        assert len(stems) == 7
        audit = eng.audit_master_wav(Path(stems["master_mix"]["path"]), score)
        assert audit["passed"], f"{rhythm}: {audit}"
