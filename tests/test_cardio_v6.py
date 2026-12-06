"""Automated verification suite for CardioSynth Studio v6.0 (P0 Security/DICOM + P1 Timing/Psychoacoustic QA)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "scripts"), str(REPO_ROOT / "mcp_servers")):
    if p not in sys.path:
        sys.path.insert(0, p)

import cardio_6track_engine as eng
import dicom_cardiac_extractor as dcm_ext
import psychoacoustic_qa as pqa
from security_sandbox import safe_resolve_path
import streamable_http_gateway as http_gw


def test_mcp_realpath_sandbox_blocks_traversal():
    blocked = False
    try:
        safe_resolve_path("../../../../../../etc/passwd")
    except PermissionError:
        blocked = True
    assert blocked, "Sandbox must reject path traversal outside workspace"
    ok_p = safe_resolve_path("README.md", must_exist=True)
    assert ok_p.name == "README.md"


def test_streamable_http_origin_validation_and_dispatch():
    assert http_gw.validate_origin_header("http://localhost:8080") is True
    assert http_gw.validate_origin_header("http://127.0.0.1:8080") is True
    assert http_gw.validate_origin_header("https://evil.example.com") is False
    assert http_gw.validate_origin_header(None) is False

    resp = http_gw.handle_jsonrpc_payload({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert any(t["name"] == "list_cardiac_rhythm_presets" for t in resp["result"]["tools"])


def test_hipaa_safe_harbor_random_uuid4():
    raw = eng.generate_cardiac_score(rhythm="normal_rsa", duration_sec=8, seed=42)
    a1 = eng.anonymize_score_biometrics(raw, seed=42)
    a2 = eng.anonymize_score_biometrics(raw, seed=42)
    # Random uuid4 must NEVER produce identical deterministic IDs across runs
    assert a1["metadata"]["anonymized_session_uuid"] != a2["metadata"]["anonymized_session_uuid"]


def test_enhanced_dicom_ybr_bt601_and_sr_extractor(tmp_path: Path):
    # YBR_FULL (Y=128, Cb=128, Cr=128 -> neutral gray 128,128,128 RGB)
    ybr = np.full((8, 8, 3), 128, dtype=np.uint8)
    rgb = dcm_ext.ybr_to_rgb_bt601(ybr, "YBR_FULL_422")
    assert rgb.shape == (8, 8, 3) and int(rgb[0, 0, 0]) == 128

    # Structured Report TID 5200 JSON fixture extraction
    tmp_path.mkdir(parents=True, exist_ok=True)
    sr_json = tmp_path / "echo_tid5200.json"
    sr_json.write_text(json.dumps({
        "template_id": "TID_5200",
        "measurements": [{"concept": "Left Ventricular Ejection Fraction", "value": 61.5, "unit": "%"}],
    }), encoding="utf-8")
    sr_res = dcm_ext.extract_dicom_sr_measurements(sr_json)
    assert sr_res["template_id"] == "TID_5200" and sr_res["measurements"][0]["value"] == 61.5

    fixtures = dcm_ext.generate_test_cardiac_dicoms(tmp_path / "enh")
    insp = dcm_ext.inspect_enhanced_dicom_functional_groups(fixtures["ct"])
    assert insp["is_htj2k"] is False and insp["shared_rescale_intercept"] == -1024.0


def test_ten_gate_psychoacoustic_zwicker_qa(tmp_path: Path):
    score = eng.generate_cardiac_score(rhythm="normal_rsa", duration_sec=8, emd_ms=35.0, seed=17)
    stems = eng.render_six_track_wavs(score, tmp_path / "qa10", sample_rate=22050)
    res = pqa.audit_10_gates(Path(stems["master_mix"]["path"]), score)
    assert len(res["gates"]) == 10
    assert res["passed"], json.dumps(res, indent=2)


def test_scoped_3_mcp_servers_tool_counts():
    import cardio_synth_core_mcp as s1
    import cardio_dicom_prep_mcp as s2
    import cardio_holter_live_mcp as s3

    c1 = len(getattr(s1.mcp, "tools", []))
    c2 = len(getattr(s2.mcp, "tools", []))
    c3 = len(getattr(s3.mcp, "tools", []))
    assert (c1, c2, c3) == (10, 7, 11), (c1, c2, c3)
    assert max(c1, c2, c3) <= 15  # Strictly well below 30-40 tool degradation threshold
