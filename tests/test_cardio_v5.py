"""Automated verification suite for CardioSynth Studio v5.0 (Open-Source Cardiac DICOM & 28-Tool MCP)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT / "scripts"), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import dicom_cardiac_extractor as dcm_ext


def test_opensource_dicom_catalog_excludes_proprietary():
    assert "sunnybrook_scd" in dcm_ext.OPEN_SOURCE_DICOM_CATALOG
    assert "idc_nlst_deepcac2" in dcm_ext.OPEN_SOURCE_DICOM_CATALOG
    assert dcm_ext.OPEN_SOURCE_DICOM_CATALOG["sunnybrook_scd"]["native_dicom"] is True
    assert "osirix_library" in dcm_ext.EXCLUDED_OR_NON_DICOM_NOTES


def test_ct_mr_us_waveform_dicom_extractors_and_wavetable_synth(tmp_path: Path):
    fixtures = dcm_ext.generate_test_cardiac_dicoms(tmp_path / "dcm_fixtures")

    # 1. Cardiac CT: calibrated HU, >=130 HU Agatston calcium, >3000 HU metallic stent
    ct_f = dcm_ext.extract_dicom_cardiac_features(fixtures["ct"])
    assert ct_f["modality"] == "CT"
    assert ct_f["tissue_fractions"]["calcium_ge_130"] > 0.0
    assert ct_f["tissue_fractions"]["metal_stent_gt_3000"] > 0.0
    assert "stent_deploy" in ct_f["synth_material_profile"]["recommended_devices"]

    # 2. Cardiac MRI Cine: 12 frames Wave-Terrain wavetables, LGE entropy, cavity EF proxy
    mr_f = dcm_ext.extract_dicom_cardiac_features(fixtures["mr"])
    assert mr_f["modality"] == "MR" and mr_f["num_frames"] == 12
    assert len(mr_f["wavetables"]) == 12 and mr_f["ef_area_change_proxy_pct"] > 10.0
    mr_wav = dcm_ext.synthesize_dicom_wavetable_wav(mr_f["wavetables"], tmp_path / "mr_wt.wav", duration_sec=2.0, sample_rate=22050)
    assert mr_wav["peak"] <= 0.99 and mr_wav["dc_offset"] < 0.005 and mr_wav["rms"] >= 0.01

    # 3. Echocardiogram Spectral Doppler: calibrated US Region (0018,6014=3), velocity & wavetable
    us_f = dcm_ext.extract_dicom_cardiac_features(fixtures["us"])
    assert us_f["modality"] == "US" and us_f["region_data_type"] == 3
    assert us_f["peak_velocity_m_s"] > 0.8 and us_f["estimated_doppler_shift_hz"] > 2000.0
    us_wav = dcm_ext.synthesize_dicom_wavetable_wav([us_f["wavetable_256"]], tmp_path / "us_wt.wav", duration_sec=2.0, sample_rate=22050)
    assert us_wav["peak"] <= 0.99 and us_wav["rms"] >= 0.01

    # 4. DICOM Waveform (5400,0100) 12-Lead ECG
    wf_f = dcm_ext.extract_dicom_cardiac_features(fixtures["waveform_ecg"])
    assert wf_f["modality"] == "ECG_WAVEFORM_DICOM" and wf_f["channels"] == 12
    assert wf_f["detected_r_peaks"] >= 5


def test_ps315_fail_closed_and_ultrasound_banner_redaction(tmp_path: Path):
    fixtures = dcm_ext.generate_test_cardiac_dicoms(tmp_path / "dcm_deid")

    # Fail-closed gate must raise when US pixel masking is disabled
    failed_closed = False
    try:
        dcm_ext.deidentify_dicom_ps315(fixtures["us"], tmp_path / "bad.dcm", mask_ultrasound_banners=False)
    except RuntimeError:
        failed_closed = True
    assert failed_closed, "PS3.15 must fail closed on unmasked US modality"

    # With masking enabled, top PHI banner pixels must be zeroed and PatientName scrubbed
    res = dcm_ext.deidentify_dicom_ps315(fixtures["us"], tmp_path / "clean_us.dcm", mask_ultrasound_banners=True)
    assert res["pixel_banners_masked"] is True
    clean_info = dcm_ext._read_dicom_unified(tmp_path / "clean_us.dcm")
    assert clean_info["patient_name"] == "ANON^CARDIO"
    assert float(clean_info["pixel_array"][0:6, :].max()) == 0.0


def test_deepcac2_and_idc_recipe_and_v5_mcp_tools(tmp_path: Path):
    cac = dcm_ext.import_deepcac2_cac_report(420.0, 710.0, 5)
    assert cac["risk_category"] == 3 and "rotablator" in cac["recommended_devices"]
    idc = dcm_ext.build_idc_query_recipe("nlst", "CT", 3)
    assert "CC BY%" in idc["sql_query"]

    from mcp_servers import cardio_synth_mcp as m

    cat = json.loads(m.list_opensource_cardiac_dicom_catalog())
    assert "sunnybrook_scd" in cat["open_source_native_dicom"]
    fixtures = dcm_ext.generate_test_cardiac_dicoms(tmp_path / "mcp_dcm")
    wav_res = json.loads(m.synthesize_dicom_wavetable_wav(str(fixtures["mr"]), str(tmp_path / "mcp_mr.wav"), duration_sec=2.0))
    assert Path(wav_res["path"]).exists()
