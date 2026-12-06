"""
Scoped FastMCP Server 3/3: `cardio-holter-live` (11 Tools)
PhysioNet MIT-BIH/EPHNOGRAM WFDB, ISHNE 1.0 & EDF+ Binary Holters, 24h Circadian Symphony,
Cardiopulmonary Bypass (CPB), Track 9 Ventilator/Capnography, Invasive Hemodynamics,
3D/4D Spatial Maps, Unique Physiologies, Pharmacology FX & Perceptual A/B Evaluation.
Enforces OWASP realpath root-jail sandboxing on all filesystem paths.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_ROOT), str(_ROOT / "scripts"), str(_ROOT / "mcp_servers")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import cardio_6track_engine as eng          # noqa: E402
import cardio_v3_extensions as v3           # noqa: E402
import cardio_v4_cardiothoracic as v4       # noqa: E402
import holter_binary_parser as holter       # noqa: E402
import psychoacoustic_ab_eval as ab_eval    # noqa: E402
from security_sandbox import attach_tools_compat, safe_resolve_path  # noqa: E402

try:
    from fastmcp import FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP  # type: ignore

mcp = FastMCP("cardio-holter-live")


@mcp.tool()
def ingest_physionet_wfdb_record(
    database: str, record_name: str, start_sec: float = 0.0, duration_sec: float = 30.0,
    emd_ms: float = 35.0, reynolds_override: float | None = None,
    scale: str = "dorian", root_midi: int = 48, seed: int = 42,
    local_dir: str | None = None, privacy_anonymize: bool = False,
) -> str:
    """Ingest real PhysioNet 'mitdb' (360 Hz + .atr) or 'ephnogram' (8 kHz ECG+PCG) record via wfdb."""
    ldir = safe_resolve_path(local_dir, must_exist=True) if local_dir else None
    db = database.strip().lower()
    if db == "mitdb":
        score = eng.score_from_mitdb_record(record_name, start_sec, duration_sec, emd_ms, reynolds_override, scale, root_midi, seed, ldir)
    elif db == "ephnogram":
        score = eng.score_from_ephnogram_record(record_name, start_sec, duration_sec, reynolds_override, scale, root_midi, seed, ldir)
    else:
        raise ValueError("database must be 'mitdb' or 'ephnogram'")
    if privacy_anonymize:
        score = eng.anonymize_score_biometrics(score, seed=seed)
    return json.dumps(score, indent=2)


@mcp.tool()
def ingest_physionet_or_csv_rr(
    file_path: str, emd_ms: float = 35.0, reynolds_number: float = 1500.0,
    scale: str = "dorian", seed: int = 77, privacy_anonymize: bool = False,
) -> str:
    """Ingest a sandboxed clinical RR-interval CSV (column 'rr_ms') into a 6-track cardiac score JSON."""
    fp = safe_resolve_path(file_path, must_exist=True)
    score = eng.generate_cardiac_score(emd_ms=emd_ms, reynolds_number=reynolds_number, scale=scale, seed=seed, rr_csv_path=fp)
    if privacy_anonymize:
        score = eng.anonymize_score_biometrics(score, seed=seed)
    return json.dumps(score, indent=2)


@mcp.tool()
def parse_clinical_holter_binary(file_path: str, format_hint: str = "auto", start_sec: float = 0.0, duration_sec: float = 60.0) -> str:
    """Parse real binary ISHNE 1.0 (.ecg) or EDF+ (.edf) Holters and scan for LTSTDB ST episodes (>=75 uV, >=30 s)."""
    p = safe_resolve_path(file_path, must_exist=True)
    fmt = format_hint.lower()
    if fmt == "ishne" or (fmt == "auto" and p.suffix.lower() in (".ecg", ".ishne")):
        parsed = holter.parse_ishne10(p, start_sec=start_sec, duration_sec=duration_sec)
        scan = holter.scan_holter_st_and_arrhythmia_episodes(parsed["signals_mv"][:, 0], parsed["fs_hz"])
        out = {k: val for k, val in parsed.items() if k != "signals_mv"}
        out["episode_scan"] = scan
        return json.dumps(out, indent=2)
    parsed = holter.parse_edf_plus(p)
    scan = holter.scan_holter_st_and_arrhythmia_episodes(parsed["ecg_mv"], parsed["fs_hz"])
    out = {k: val for k, val in parsed.items() if k != "ecg_mv"}
    out["episode_scan"] = scan
    return json.dumps(out, indent=2)


@mcp.tool()
def generate_holter_circadian_symphony(genomic_preset: str = "MYH7_HCM", compressed_duration_sec: float = 180.0, include_cath_intervention: bool = True) -> str:
    """Generate a 6-movement 24-hour Holter circadian symphony manifest linked to a genomic blueprint."""
    return json.dumps(v3.generate_holter_circadian_symphony(genomic_preset, compressed_duration_sec, include_cath_intervention), indent=2)


@mcp.tool()
def generate_cpb_surgical_symphony(total_duration_sec: float = 150.0, cooling_target_c: float = 28.0) -> str:
    """Generate the 5-act open-heart Cardiopulmonary Bypass (CPB) surgical symphony ('The Stopped Heart')."""
    return json.dumps(v4.generate_cpb_surgical_symphony(total_duration_sec, cooling_target_c), indent=2)


@mcp.tool()
def synthesize_ventilator_capnography_track(
    mode: str = "normal", resp_rate_bpm: float = 14.0, etco2_mmhg: float = 38.0,
    peep_cmh2o: float = 5.0, ppv_pct: float = 16.0, duration_sec: float = 12.0, output_wav_path: str | None = None,
) -> str:
    """Synthesize Track 9 (Mechanical Ventilation, PEEP, PPV >13% LFO & 4-Phase Capnography ETCO2)."""
    out_p = safe_resolve_path(output_wav_path, must_exist=False) if output_wav_path else None
    return json.dumps(v4.synthesize_ventilator_capnogram_track(mode, resp_rate_bpm, etco2_mmhg, peep_cmh2o, ppv_pct, duration_sec, 44100, out_p), indent=2)


@mcp.tool()
def generate_invasive_hemodynamics(
    modality: str = "pv_loop", edv_ml: float = 120.0, esv_ml: float = 50.0, esp_mmhg: float = 120.0,
    lesion_ffr: float = 0.72, lesion_ifr: float = 0.81, agatston_score: int = 420, output_xy_wav: str | None = None,
) -> str:
    """Generate Invasive Hemodynamic synthesis data: 'pv_loop', 'swan_ganz', or 'ffr_ifr' (+ Agatston calcium)."""
    mod = modality.strip().lower()
    if mod == "pv_loop":
        out_p = safe_resolve_path(output_xy_wav, must_exist=False) if output_xy_wav else None
        return json.dumps(v4.generate_pv_loop_vector_synth(edv_ml, esv_ml, esp_mmhg, out_xy_wav=out_p), indent=2)
    if mod == "swan_ganz":
        return json.dumps(v4.generate_swan_ganz_pullback(), indent=2)
    if mod == "ffr_ifr":
        return json.dumps(v4.generate_ffr_ifr_pullback(lesion_ffr, lesion_ifr, agatston_score), indent=2)
    raise ValueError("modality must be 'pv_loop', 'swan_ganz', or 'ffr_ifr'")


@mcp.tool()
def generate_spatial_3d_4d_cardiac_map(modality: str = "gls_17segment") -> str:
    """Generate 3D/4D spatial cardiac mapping: 'carto_3d', '4d_flow_mri', or 'gls_17segment'."""
    mod = modality.strip().lower()
    if mod == "carto_3d":
        return json.dumps(v4.generate_carto_3d_isochrones(), indent=2)
    if mod == "4d_flow_mri":
        return json.dumps(v4.generate_4d_flow_mri_field(), indent=2)
    if mod == "gls_17segment":
        return json.dumps(v4.generate_gls_17segment_choir(), indent=2)
    raise ValueError("modality must be 'carto_3d', '4d_flow_mri', or 'gls_17segment'")


@mcp.tool()
def generate_unique_cardiac_physiology(scenario: str = "transplant_double_heart", duration_sec: float = 20.0) -> str:
    """Generate unique cardiac physiologies (Transplant Double-Heart, Maternal-Fetal Coupling, PDA/Fontan/Pericardial)."""
    sc = scenario.strip().lower()
    if sc == "transplant_double_heart":
        return json.dumps(v4.generate_transplant_double_heart(duration_sec=duration_sec), indent=2)
    if sc == "maternal_fetal_coupling":
        return json.dumps(v4.generate_maternal_fetal_coupling(duration_sec=duration_sec), indent=2)
    return json.dumps(v4.generate_congenital_or_pericardial_profile(sc), indent=2)


@mcp.tool()
def apply_pharmacology_fx_bolus(drug: str = "adenosine", base_bpm: float = 110.0) -> str:
    """Compute real-time cardiac pharmacology performance macro ('adenosine', 'epinephrine', 'esmolol', 'valsalva_4phase')."""
    return json.dumps(v4.apply_pharmacology_bolus(drug, base_bpm), indent=2)


@mcp.tool()
def create_psychoacoustic_ab_evaluation(seed: int = 2026) -> str:
    """Generate a randomized blind A/B perceptual listening evaluation protocol."""
    return json.dumps(ab_eval.create_blind_ab_protocol(seed), indent=2)


attach_tools_compat(mcp, [
    ingest_physionet_wfdb_record,
    ingest_physionet_or_csv_rr,
    parse_clinical_holter_binary,
    generate_holter_circadian_symphony,
    generate_cpb_surgical_symphony,
    synthesize_ventilator_capnography_track,
    generate_invasive_hemodynamics,
    generate_spatial_3d_4d_cardiac_map,
    generate_unique_cardiac_physiology,
    apply_pharmacology_fx_bolus,
    create_psychoacoustic_ab_evaluation,
])


if __name__ == "__main__":
    print("Starting Scoped FastMCP Server [cardio-holter-live] (11 tools) on stdio...", file=sys.stderr)
    mcp.run(transport="stdio")
