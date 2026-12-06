"""
Scoped FastMCP Server 2/3: `cardio-dicom-prep` (7 Tools)
License-audited open-source cardiac DICOM preprocessing, Enhanced MR/CT Functional Groups,
YBR_FULL_422/HTJ2K inspection, TID 1500/5200 SR parsing, fail-closed PS3.15 de-identification,
and morphing wavetable WAV synthesis. Enforces OWASP realpath root-jail sandboxing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_ROOT), str(_ROOT / "scripts"), str(_ROOT / "mcp_servers")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import dicom_cardiac_extractor as dcm_ext       # noqa: E402
from security_sandbox import attach_tools_compat, safe_resolve_path  # noqa: E402

try:
    from fastmcp import FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP  # type: ignore

mcp = FastMCP("cardio-dicom-prep")


@mcp.tool()
def list_opensource_cardiac_dicom_catalog() -> str:
    """List license-audited open-source native cardiac DICOM datasets (CC0 / CC BY 4.0 / MIT) and exclusions."""
    return json.dumps({
        "open_source_native_dicom": dcm_ext.OPEN_SOURCE_DICOM_CATALOG,
        "excluded_or_non_dicom_warnings": dcm_ext.EXCLUDED_OR_NON_DICOM_NOTES,
    }, indent=2)


@mcp.tool()
def extract_dicom_cardiac_features(dicom_path: str) -> str:
    """Auto-detect CT (HU/Agatston), MR (Cine Wave-Terrain + LGE entropy), US (Doppler/M-mode), or Waveform ECG DICOM."""
    dp = safe_resolve_path(dicom_path, must_exist=True)
    feats = dcm_ext.extract_dicom_cardiac_features(dp)
    feats["enhanced_inspection"] = dcm_ext.inspect_enhanced_dicom_functional_groups(dp)
    return json.dumps(feats, indent=2)


@mcp.tool()
def extract_dicom_sr_measurements(sr_path: str) -> str:
    """Extract numeric cardiac measurements from DICOM Structured Reports (TID 1500 / TID 5200)."""
    sp = safe_resolve_path(sr_path, must_exist=True)
    return json.dumps(dcm_ext.extract_dicom_sr_measurements(sp), indent=2)


@mcp.tool()
def deidentify_cardiac_dicom_ps315(in_dicom_path: str, out_dicom_path: str, mask_ultrasound_banners: bool = True) -> str:
    """Run fail-closed DICOM PS3.15 header scrubbing + Ultrasound burned-in pixel banner redaction."""
    ip = safe_resolve_path(in_dicom_path, must_exist=True)
    op = safe_resolve_path(out_dicom_path, must_exist=False)
    return json.dumps(dcm_ext.deidentify_dicom_ps315(ip, op, mask_ultrasound_banners), indent=2)


@mcp.tool()
def synthesize_dicom_wavetable_wav(
    dicom_path: str, output_wav_path: str, fundamental_hz: float = 130.81,
    duration_sec: float = 4.0, brightness_hz: float = 2800.0,
) -> str:
    """Extract wavetables from an MR Cine or US Echo DICOM and synthesize a morphing stereo WAV stem."""
    dp = safe_resolve_path(dicom_path, must_exist=True)
    op = safe_resolve_path(output_wav_path, must_exist=False)
    feats = dcm_ext.extract_dicom_cardiac_features(dp)
    wt = feats.get("wavetables") or ([feats["wavetable_256"]] if "wavetable_256" in feats else None)
    if not wt:
        raise ValueError(f"DICOM modality '{feats.get('modality')}' has no wavetable; use MR or US.")
    return json.dumps(dcm_ext.synthesize_dicom_wavetable_wav(wt, op, fundamental_hz, duration_sec, brightness_hz, float(feats.get("reentry_echo_feedback", 0.25))), indent=2)


@mcp.tool()
def query_idc_open_dicom_collection(collection_id: str = "nlst", modality: str = "CT", limit: int = 5) -> str:
    """Generate a zero-login NCI Imaging Data Commons (CC BY 4.0 `idc-index`) SQL query and download snippet."""
    return json.dumps(dcm_ext.build_idc_query_recipe(collection_id, modality, limit), indent=2)


@mcp.tool()
def import_deepcac2_cac_report(cacs_agatston: float, heart_volume_ml: float = 680.0, lesion_count: int = 3) -> str:
    """Map Zenodo DeepCAC2 (CC BY 4.0 NLST) Agatston CAC metrics into Karplus-Strong stiffness & cath-lab cues."""
    return json.dumps(dcm_ext.import_deepcac2_cac_report(cacs_agatston, heart_volume_ml, lesion_count), indent=2)


attach_tools_compat(mcp, [
    list_opensource_cardiac_dicom_catalog,
    extract_dicom_cardiac_features,
    extract_dicom_sr_measurements,
    deidentify_cardiac_dicom_ps315,
    synthesize_dicom_wavetable_wav,
    query_idc_open_dicom_collection,
    import_deepcac2_cac_report,
])


if __name__ == "__main__":
    print("Starting Scoped FastMCP Server [cardio-dicom-prep] (7 tools) on stdio...", file=sys.stderr)
    mcp.run(transport="stdio")
