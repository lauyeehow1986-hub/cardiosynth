"""Automated verification suite for CardioSynth Studio v4.0 (All Tier 1, 2 & 3 Features)."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT / "scripts"), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import cardio_6track_engine as eng
import cardio_v3_extensions as v3
import cardio_v4_cardiothoracic as v4
import holter_binary_parser as holter
import polar_lsl_bridge as polar
import psychoacoustic_ab_eval as ab_eval


def test_ntp_osc_bundle_and_biometric_anonymizer():
    pkt = eng.encode_osc_bundle([("/cardio/ecg/qrs", [800.0, 90.0, 45.0, 0, 2.0])], 1764800000.25)
    assert pkt.startswith(b"#bundle\x00") and len(pkt) > 20 and len(pkt) % 4 == 0

    raw = eng.generate_cardiac_score(rhythm="normal_rsa", duration_sec=10, seed=7)
    anon = eng.anonymize_score_biometrics(raw, jitter_ms=4.5, seed=99)
    assert anon["metadata"]["anonymized"] is True
    assert anon["piece_fingerprint"] != raw["piece_fingerprint"]


def test_protein_20tone_scale_and_25_devices(tmp_path: Path):
    bp = v3.encode_genomic_strain_blueprint("KCNQ1_LQT1")
    prot = bp["protein_20tone_model"]
    assert len(prot["vibrational_hz_sequence"]) >= 10
    assert prot["mutation_count"] >= 1

    assert len(v3.CARDIAC_DEVICES) == 25
    for dev in v3.CARDIAC_DEVICES:
        res = v3.save_device_wav(dev, tmp_path / f"{dev}.wav", duration_sec=2.2, sample_rate=22050)
        assert res["peak"] <= 0.99 and res["dc_offset"] < 0.005 and res["rms"] >= 0.01, (dev, res)


def test_ishne10_and_edf_plus_binary_holters_and_st_scan(tmp_path: Path):
    fs = 200
    t = np.arange(fs * 45) / fs
    ecg = 0.01 * np.sin(2 * np.pi * 1.2 * t)
    # Inject a 35-second sustained +0.12 mV (120 uV >= 75 uV) ST elevation episode
    ecg[fs * 5 : fs * 40] += 0.12

    ishne_p = holter.write_sample_ishne10(tmp_path / "sample.ecg", ecg, fs_hz=fs, pacemaker_code=2)
    p_ish = holter.parse_ishne10(ishne_p, duration_sec=45.0)
    assert p_ish["crc_valid"] is True and p_ish["pacemaker_code"] == 2 and p_ish["fs_hz"] == fs
    scan_ish = holter.scan_holter_st_and_arrhythmia_episodes(p_ish["signals_mv"][:, 0], fs)
    assert scan_ish["st_episode_count"] >= 1

    edf_p = holter.write_sample_edf_plus(tmp_path / "sample.edf", ecg, fs_hz=fs, annotations=[(12.5, "AFIB_ONSET"), (30.0, "ST_PEAK")])
    p_edf = holter.parse_edf_plus(edf_p)
    assert p_edf["format"] == "EDF+C" and len(p_edf["annotations"]) == 2
    assert p_edf["annotations"][0]["label"] == "AFIB_ONSET"


def test_cpb_ventilator_capnography_and_pharmacology(tmp_path: Path):
    cpb = v4.generate_cpb_surgical_symphony(150.0, 28.0)
    assert len(cpb["acts"]) == 5 and cpb["acts"][1]["bpm_sweep"] == [0.0, 0.0]

    for mode in ("normal", "shark_fin_bronchospasm", "curare_cleft", "cardiogenic_oscillations", "rosc_surge"):
        res = v4.synthesize_ventilator_capnogram_track(mode=mode, ppv_pct=18.0, duration_sec=6.0, sample_rate=22050, out_wav_path=tmp_path / f"cap_{mode}.wav")
        assert res["volume_responsive"] is True and res["ppv_heart_lfo_depth"] > 0.0 and Path(res["wav_path"]).exists()

    aden = v4.apply_pharmacology_bolus("adenosine", 120.0)
    assert aden["av_block_asystole"] is True and aden["pause_duration_s"] == 12.0
    vals = v4.apply_pharmacology_bolus("valsalva_4phase", 80.0)
    ph2 = vals["phases"][1]
    assert ph2["hocm_murmur_gain"] > ph2["as_murmur_gain"]


def test_invasive_hemodynamics_spatial_and_unique_physiologies(tmp_path: Path):
    pv = v4.generate_pv_loop_vector_synth(out_xy_wav=tmp_path / "pv_xy.wav")
    assert pv["ef_pct"] > 50.0 and Path(pv["xy_wav_path"]).exists()
    assert len(v4.generate_swan_ganz_pullback()["stages"]) == 4
    ffr = v4.generate_ffr_ifr_pullback(0.72, 0.81, 450)
    assert ffr["hemodynamically_significant"] is True and "rotablator" in ffr["recommended_devices"]

    assert len(v4.generate_carto_3d_isochrones()["spatial_nodes"]) == 12
    assert v4.generate_4d_flow_mri_field()["vortex_direction"] == "clockwise_left_spin"
    gls = v4.generate_gls_17segment_choir()
    assert len(gls["voices"]) == 17 and any(x["phase_inverted"] for x in gls["voices"])

    dh = v4.generate_transplant_double_heart(96.0, 72.0, 15.0)
    assert len(dh["donor_qrs_times_s"]) > len(dh["recipient_unconducted_p_times_s"])
    mfcc = v4.generate_maternal_fetal_coupling(72.0, (2, 1), 15.0)
    assert mfcc["fetal_bpm"] == 144.0
    assert v4.generate_congenital_or_pericardial_profile("pda_machinery_closure")["closure_cuts_to_silence"] is True


def test_polar_ble_parser_salience_and_psychoacoustic_ab():
    # BLE GATT 0x2A37: flags=0x10 (8-bit HR + RR present), HR=72, RR=820/1024s (~800.78 ms)
    pkt = bytes([0x10, 72]) + (820).to_bytes(2, "little")
    hr, rrs = polar.parse_ble_hr_rr_packet(pkt)
    assert hr == 72 and len(rrs) == 1 and 799.0 <= rrs[0] <= 802.0

    sim = polar.run_simulated_polar_stream(duration_sec=3.0, anonymize=True, dry_run=True)
    assert sim["beats_streamed"] >= 3 and sim["anonymized"] is True

    sal = v4.compute_salience_mix_gains("cpb_stopped_heart")
    assert sal["gains"]["g1_ventricular"] == 0.0 and sal["gains"]["g8_mcs"] > 0.8

    proto = ab_eval.create_blind_ab_protocol(seed=10)
    resps = [{"trial_id": t["trial_id"], "choice": t["answer_key"], "latency_ms": 1150, "fatigue_1_to_7": 2} for t in proto["trials"]]
    scored = ab_eval.score_ab_responses(proto, resps)
    assert scored["accuracy_pct"] == 100.0
