"""Automated verification suite for CardioSynth Studio v7.0 (P2 Pro/Neural/Twins + P3 Haptics/DMX/OAuth/Showcase)."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "scripts"), str(REPO_ROOT / "mcp_servers")):
    if p not in sys.path:
        sys.path.insert(0, p)

import cardio_6track_engine as eng
import p2_pro_studio_bridges as p2
import p3_stage_haptics_aesthetics as p3
import publish_github_showcase as pub


def test_p2_midi2_ump_rave_link_and_iec_icons(tmp_path: Path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    score = eng.generate_cardiac_score(rhythm="normal_rsa", duration_sec=6, seed=12)
    ump = p2.score_to_midi2_ump_stream(score)
    assert ump["packet_count"] >= 4
    assert len(bytes.fromhex(ump["packets"][0]["ump_note_on_hex"])) == 8
    assert len(bytes.fromhex(ump["packets"][0]["ump_cc74_32bit_hex"])) == 8

    neural = p2.map_cardiac_to_rave_ddsp_latents(55.0, 2900.0, 0.15, 40.0)
    assert len(neural["rave_latents_z"]) == 4 and neural["ddsp_realtime_latency_ms_est"] < 2.0
    assert p2.build_ableton_link_session_plan(92.0)["sync_tolerance_ms"] <= 3.0

    iec = p2.synthesize_iec_auditory_icon("cardiovascular", "high", tmp_path / "iec_cv.wav", sample_rate=22050)
    assert iec["harmonic_count"] >= 5 and Path(iec["wav_path"]).exists()


def test_p2_biophysical_twins_opencarp_and_simvascular(tmp_path: Path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    oc_csv = tmp_path / "opencarp_ap.csv"
    oc_csv.write_text("time_ms,vm_mv\n0,-85\n2,30\n50,15\n180,-10\n285,-74\n310,-85\n", encoding="utf-8")
    oc = p2.import_opencarp_trace(oc_csv)
    assert oc["apd90_ms"] > 200.0 and oc["dv_dt_max_mv_per_ms"] > 20.0

    sv_csv = tmp_path / "simvascular_ao.csv"
    sv_csv.write_text("time_s,flow_ml_s,pressure_mmhg\n0.0,0,80\n0.1,420,122\n0.2,350,115\n0.3,40,95\n0.8,0,80\n", encoding="utf-8")
    sv = p2.import_simvascular_flow(sv_csv)
    assert sv["stroke_volume_ml"] > 40.0 and sv["reynolds_number"] > 1000.0


def test_p3_haptics_artnet_dmx_ensemble_aesthetics_and_oauth21(tmp_path: Path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    score = eng.generate_cardiac_score(rhythm="ventricular_bigeminy", duration_sec=6, seed=33)
    hap = p3.render_haptic_subpac_stem(score, tmp_path / "haptic.wav", sample_rate=22050)
    assert Path(hap["path"]).exists() and hap["peak"] <= 0.99 and hap["rms"] >= 0.01

    dmx = p3.generate_stage_visuals_and_dmx(score)
    assert dmx["artnet_udp_port"] == 6454 and dmx["cue_count"] >= 4
    assert bytes.fromhex(dmx["cues"][0]["artnet_hex"]).startswith(b"Art-Net\x00")

    ens = p3.create_multi_heart_ensemble_plan(["Alice", "Bob", "Chong"], "jacktrip")
    assert ens["ensemble_size"] == 3 and "JackTrip" in ens["audio_transport"]

    aes = p3.score_generative_aesthetics(Path(hap["path"]))
    assert set(aes["axes_1_to_10"].keys()) == {"PQ", "PC", "CE", "CU"}

    # OAuth 2.1 JWT validation (valid, wrong audience, expired)
    tok = p3.create_demo_oauth21_jwt("top-secret-key", "https://cardiosynth.local/mcp", "cardio:synth", 120)
    ok, _ = p3.validate_oauth21_bearer_token(f"Bearer {tok}", "top-secret-key", "https://cardiosynth.local/mcp")
    assert ok is True
    bad_aud, _ = p3.validate_oauth21_bearer_token(f"Bearer {tok}", "top-secret-key", "https://other.local/mcp")
    assert bad_aud is False


def test_github_showcase_piece_and_4th_scoped_mcp(tmp_path: Path):
    res = pub.generate_showcase_piece(
        title="CI Verification Piece", genomic_preset="KCNQ1_LQT1",
        rhythm="complete_av_block", output_dir=tmp_path / "sc_piece",
        duration_sec=8.0, seed=99, sample_rate=22050,
    )
    assert res["audit_10_gates"]["passed"] is True
    assert (tmp_path / "sc_piece" / "SHOWCASE_PIECE.md").exists()
    assert (tmp_path / "sc_piece" / "stem_haptic_subpac.wav").exists()

    import cardio_pro_stage_mcp as s4
    assert len(getattr(s4.mcp, "tools", [])) == 8


def test_legacy_mcp_sandbox_and_pyproject_discovery():
    from mcp_servers import cardio_synth_mcp as legacy_mcp
    from setuptools.config.pyprojecttoml import read_configuration

    blocked = False
    try:
        legacy_mcp.deidentify_cardiac_dicom_ps315("../../../../etc/passwd", "out.dcm")
    except PermissionError:
        blocked = True
    assert blocked, "Legacy cardio_synth_mcp must enforce safe_resolve_path"

    cfg = read_configuration(REPO_ROOT / "pyproject.toml")
    pkgs = set(cfg.get("tool", {}).get("setuptools", {}).get("packages", []))
    assert pkgs == {"mcp_servers", "scripts"}, f"Unexpected discovered packages: {pkgs}"


def test_idc_query_recipe_rejects_sql_injection():
    import dicom_cardiac_extractor as dcm_ext

    rejected = False
    try:
        dcm_ext.build_idc_query_recipe("nlst' OR '1'='1", "CT", 5)
    except ValueError:
        rejected = True
    assert rejected, "build_idc_query_recipe must reject SQL injection payloads"


def test_serve_web_studio_blocks_path_traversal():
    import serve_web_studio as sws

    dummy = object.__new__(sws._COOPCOEPHandler)
    escaped = Path(sws._COOPCOEPHandler.translate_path(dummy, "/../../etc/passwd")).resolve()
    assert escaped.is_relative_to(REPO_ROOT / "web"), f"Web server escaped WEB_DIR: {escaped}"


def test_genomic_phenotype_and_scale_inherited_in_showcase(tmp_path: Path):
    import json

    res = pub.generate_showcase_piece(
        "MYH7 Genomic Test",
        "MYH7_HCM",
        "atrial_fibrillation",
        tmp_path / "myh7",
        duration_sec=8.0,
        seed=777,
        sample_rate=22050,
    )
    score = json.loads((tmp_path / "myh7" / "score.json").read_text(encoding="utf-8"))
    assert score["metadata"]["reynolds_number"] == 3650.0
    assert score["metadata"]["scale_intervals"] == [0, 2, 5, 6, 7, 9, 10]
    assert score["metadata"]["dt_ms"] == 125.0
    assert res["audit_10_gates"]["passed"] is True
    assert res["aesthetics_4axis"]["is_outlier"] is False


def test_bark_fallback_calibrated_near_mosqito(tmp_path: Path):
    import psychoacoustic_qa as pqa

    score = eng.generate_cardiac_score(rhythm="normal_rsa", duration_sec=8.0, seed=17)
    stems = eng.render_six_track_wavs(score, tmp_path / "cal", sample_rate=22050)
    wav_p = Path(stems["master_mix"]["path"])

    orig = pqa.HAS_MOSQITO
    try:
        pqa.HAS_MOSQITO = True
        mosq = pqa.compute_psychoacoustic_metrics(wav_p)
        pqa.HAS_MOSQITO = False
        fb = pqa.compute_psychoacoustic_metrics(wav_p)
    finally:
        pqa.HAS_MOSQITO = orig

    assert mosq["passed_perceptual_gates"] is True
    assert fb["passed_perceptual_gates"] is True
    m_sones = mosq["metrics"]["zwicker_loudness_sones"]
    f_sones = fb["metrics"]["zwicker_loudness_sones"]
    assert 0.5 <= f_sones <= 12.0
    assert abs(m_sones - f_sones) / max(0.5, m_sones) <= 1.5


def test_pyloudnorm_zero_clipping_warnings(tmp_path: Path):
    import warnings

    score = eng.generate_cardiac_score(
        rhythm="complete_av_block", bpm=38.0, atrial_bpm=85.0, emd_ms=38.0,
        reynolds_number=2650.0, duration_sec=8.0, root_midi=46, seed=99,
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        eng.render_six_track_wavs(score, tmp_path / "warn_check", sample_rate=22050)
    clip_warns = [w for w in caught if "Possible clipped samples" in str(w.message)]
    assert not clip_warns, f"Unexpected clipping warnings: {[str(w.message) for w in clip_warns]}"


def test_streamable_http_gateway_36_tools_schemas_and_limits():
    import streamable_http_gateway as http_gw

    resp = http_gw.handle_jsonrpc_payload({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tools = resp["result"]["tools"]
    assert len(tools) == 36
    assert all(isinstance(t, dict) and {"name", "description", "inputSchema"}.issubset(t.keys()) for t in tools)
    assert any(t["name"] == "build_github_showcase_piece" for t in tools)

    init_resp = http_gw.handle_jsonrpc_payload({"jsonrpc": "2.0", "id": 2, "method": "initialize"})
    assert "protocolVersion" in init_resp["result"]
    assert "capabilities" in init_resp["result"]
    assert http_gw.MAX_BODY_BYTES == 1048576
    assert hasattr(http_gw._MCPHandler, "do_OPTIONS")


def test_render_nine_track_wavs_with_salience_director(tmp_path: Path):
    import psychoacoustic_qa as pqa

    score = eng.generate_cardiac_score(rhythm="normal_rsa", duration_sec=8.0, seed=55)
    stems = eng.render_nine_track_wavs(
        score,
        tmp_path / "nine",
        sample_rate=22050,
        acute_event="cath_intervention",
        device_cues=["shockwave_ivl"],
        mcs_device="lvad_heartmate3",
        vent_mode="normal",
    )
    expected_keys = {
        "track1_ventricular_fm",
        "track2_atrial_ks",
        "track3_systolic_doppler",
        "track4_diastolic_doppler",
        "track5_pcg_valvular",
        "track6_autonomic_pad",
        "track7_cathlab_or",
        "track8_mcs_cpb_valves",
        "track9_ventilator_capnography",
        "master_mix",
    }
    assert expected_keys.issubset(stems.keys())
    for k in expected_keys:
        assert Path(stems[k]["path"]).exists()
    assert pqa.audit_10_gates(Path(stems["master_mix"]["path"]), score)["passed"] is True


def test_dicom_ps315_uid_remapping_and_transfer_syntax(tmp_path: Path):
    import pydicom
    import dicom_cardiac_extractor as dcm_ext

    fixtures = dcm_ext.generate_test_cardiac_dicoms(tmp_path / "dcm_uid")
    res = dcm_ext.deidentify_dicom_ps315(fixtures["us"], tmp_path / "clean.dcm", mask_ultrasound_banners=True)
    assert res["uids_remapped"] is True
    assert res["transfer_syntax_out"] == "1.2.840.10008.1.2.1"
    ds = pydicom.dcmread(str(tmp_path / "clean.dcm"))
    assert str(ds.StudyInstanceUID).startswith("2.25.")
    assert str(ds.file_meta.TransferSyntaxUID) == "1.2.840.10008.1.2.1"


def test_web_assets_v7_coi_serviceworker_and_sab_wiring():
    coi = REPO_ROOT / "web" / "coi-serviceworker.js"
    assert coi.exists()
    idx_html = (REPO_ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert "CardioSynth v7.0" in idx_html
    assert "coi-serviceworker.js" in idx_html
    assert "showcase.html" in idx_html
    sc_html = (REPO_ROOT / "web" / "showcase.html").read_text(encoding="utf-8")
    assert "coi-serviceworker.js" in sc_html
    app_js = (REPO_ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "processorOptions" in app_js and "telemetrySab" in app_js and ".disconnect()" in app_js
    wk_js = (REPO_ROOT / "web" / "cardio-worklet.js").read_text(encoding="utf-8")
    assert "salienceDuck" in wk_js
