"""Automated pytest suite for CardioSynth v3.0 (Genomics, 15 Devices, 24h Holter, 13-Tool MCP)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import cardio_v3_extensions as v3


def test_genomic_presets_and_custom_fasta():
    kcnq1 = v3.encode_genomic_strain_blueprint("KCNQ1_LQT1")
    myh7 = v3.encode_genomic_strain_blueprint("MYH7_HCM")
    cvb3 = v3.encode_genomic_strain_blueprint("CVB3_MYOCARDITIS")
    custom = v3.encode_genomic_strain_blueprint(">test_seq\nATGGCCGCGGCCTCCTCCCCGCCC")

    assert kcnq1["phenotype_overrides"]["qtc_ms"] > 500.0
    assert len({kcnq1["genomic_fingerprint"], myh7["genomic_fingerprint"], cvb3["genomic_fingerprint"]}) == 3
    assert len(custom["derived_scale_intervals"]) >= 3


def test_all_15_cardiac_devices_pass_acoustic_gates(tmp_path: Path):
    assert len(v3.CARDIAC_DEVICES) >= 15
    for dev in v3.CARDIAC_DEVICES:
        res = v3.save_device_wav(dev, tmp_path / f"{dev}.wav", duration_sec=2.5)
        assert res["peak"] <= 0.99, (dev, res)
        assert res["dc_offset"] < 0.005, (dev, res)
        assert res["rms"] >= 0.01, (dev, res)


def test_holter_circadian_symphony_autonomic_trajectory():
    sym = v3.generate_holter_circadian_symphony("MYH7_HCM", compressed_duration_sec=120.0)
    assert len(sym["movements"]) == 6
    sleep_m, peak_m = sym["movements"][0], sym["movements"][3]
    assert peak_m["bpm"] > sleep_m["bpm"]
    assert sleep_m["rmssd_ms"] > peak_m["rmssd_ms"]
    assert "rotablator" in peak_m["devices"] and "shockwave_ivl" in peak_m["devices"]


def test_v3_mcp_tool_exports(tmp_path: Path):
    from mcp_servers import cardio_synth_mcp as m

    devs = json.loads(m.list_cardiac_devices())
    assert devs["count"] >= 15
    bp = json.loads(m.encode_genomic_strain_blueprint("LMNA_CONDUCTION"))
    assert bp["phenotype_overrides"]["rhythm"] == "complete_av_block"
    sfx = json.loads(m.synthesize_cardiac_device_sfx("shockwave_ivl", str(tmp_path / "ivl.wav"), duration_sec=2.5))
    assert Path(sfx["path"]).exists()
