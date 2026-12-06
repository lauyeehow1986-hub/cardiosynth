"""
FastMCP Stdio Server v4.0 (22 Tools): CardioSynth Multimodal Cardiothoracic Orchestrator
Unites:
  - 10 Synthetic Arrhythmias + PhysioNet MIT-BIH & EPHNOGRAM WFDB + ISHNE 1.0 & EDF+ Binary Holters
  - Genomic Blueprints + 20-Tone Amino-Acid Vibrational Protein Scale
  - 25 Procedural Cath-Lab, Implantable & Cardiothoracic OR Devices (Tracks 7 & 8)
  - Cardiopulmonary Bypass (CPB) 5-Act Arc, Track 9 Ventilator/Capnography (ETCO2/PPV)
  - Invasive Hemodynamics (PV-Loop Vector Synth, Swan-Ganz, FFR/iFR + Agatston Calcium)
  - 3D CARTO LAT/Scar, 4D Flow MRI Vorticity/Helicity, 17-Segment GLS Bull's-Eye Choir
  - Unique Physiologies (Transplant Double-Heart, Maternal-Fetal Coupling, PDA/Fontan/Pericardial)
  - Live Cardiac Pharmacology FX (Adenosine, Epinephrine, Esmolol, Valsalva)
  - Automated Salience Director, Psychoacoustic A/B Harness & PDPA/HIPAA Biometric Anonymizer

Pure JSON-RPC stdio: zero print() to stdout; diagnostics strictly to sys.stderr.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1] / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import cardio_6track_engine as eng          # noqa: E402
import cardio_v3_extensions as v3           # noqa: E402
import cardio_v4_cardiothoracic as v4       # noqa: E402
import holter_binary_parser as holter       # noqa: E402
import psychoacoustic_ab_eval as ab_eval    # noqa: E402
import dicom_cardiac_extractor as dcm_ext  # noqa: E402
import psychoacoustic_qa as pqa  # noqa: E402
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from security_sandbox import safe_resolve_path  # noqa: E402

try:
    from fastmcp import FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP  # type: ignore

mcp = FastMCP("cardio-rhythm-synth")


# --- Core v2.1 & v3.0 Tools (13) ---

@mcp.tool()
def list_cardiac_rhythm_presets() -> str:
    """List all 10 arrhythmia presets, 6 harmonic scales, 6 genomic presets, and 25 cardiac/OR devices."""
    return json.dumps({
        "presets": eng.RHYTHM_PRESETS,
        "scales": list(eng.SCALES.keys()),
        "genomic_presets": list(v3.GENOMIC_STRAIN_PRESETS.keys()),
        "cardiac_devices_count": len(v3.CARDIAC_DEVICES),
        "cardiac_devices": v3.CARDIAC_DEVICES,
    }, indent=2)


@mcp.tool()
def generate_cardiac_score_events(
    rhythm: str = "normal_rsa", bpm: float | None = None, atrial_bpm: float | None = None,
    duration_sec: float = 24.0, emd_ms: float = 35.0, dyssynchrony_ms: float = 0.0,
    reynolds_number: float | None = None, st_deviation_mv: float = 0.0,
    scale: str = "dorian", root_midi: int = 48, seed: int = 42, privacy_anonymize: bool = False,
) -> str:
    """Generate a seeded multi-track cardiac score JSON (optional PDPA/HIPAA biometric anonymization)."""
    score = eng.generate_cardiac_score(
        rhythm=rhythm, bpm=bpm, atrial_bpm=atrial_bpm, duration_sec=duration_sec,
        emd_ms=emd_ms, dyssynchrony_ms=dyssynchrony_ms, reynolds_number=reynolds_number,
        st_deviation_mv=st_deviation_mv, scale=scale, root_midi=root_midi, seed=seed,
    )
    if privacy_anonymize:
        score = eng.anonymize_score_biometrics(score, seed=seed)
    return json.dumps(score, indent=2)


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
    """Ingest a local clinical RR-interval CSV (column 'rr_ms') into a 6-track cardiac score JSON."""
    score = eng.generate_cardiac_score(
        emd_ms=emd_ms, reynolds_number=reynolds_number, scale=scale, seed=seed, rr_csv_path=safe_resolve_path(file_path, must_exist=True),
    )
    if privacy_anonymize:
        score = eng.anonymize_score_biometrics(score, seed=seed)
    return json.dumps(score, indent=2)


@mcp.tool()
def synthesize_cardiac_stems_wav(score_json_path: str, output_dir: str, sample_rate: int = 44100) -> str:
    """Render 6 anti-masked 16-bit stereo WAV stems plus a sidechained master mix from score JSON."""
    sp = safe_resolve_path(score_json_path, must_exist=True)
    od = safe_resolve_path(output_dir, must_exist=False)
    score = json.loads(sp.read_text(encoding="utf-8"))
    stems = eng.render_six_track_wavs(score, od, sample_rate=sample_rate)
    return json.dumps({"files": {k: v["path"] for k, v in stems.items()}, "stats": stems, "sample_rate": sample_rate}, indent=2)


@mcp.tool()
def export_osc_mpe_bundle(score_json_path: str, output_path: str) -> str:
    """Export OSC 1.0 time-tagged messages and MPE RP-53 per-note events from a score JSON."""
    sp = safe_resolve_path(score_json_path, must_exist=True)
    out_p = safe_resolve_path(output_path, must_exist=False)
    score = json.loads(sp.read_text(encoding="utf-8"))
    osc_msgs, mpe_events = eng.build_osc_and_mpe_events(score)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps({"osc_version": "1.0-ntp-bundles", "mpe_spec": "RP-53", "osc_bundle": osc_msgs, "mpe_events": mpe_events}, indent=2), encoding="utf-8")
    return json.dumps({"output_path": str(out_p), "osc_count": len(osc_msgs), "mpe_count": len(mpe_events)}, indent=2)


@mcp.tool()
def export_strudel_and_tonejs_patch(score_json_path: str, output_path: str) -> str:
    """Export a live-coding Strudel pattern and Tone.js Web Audio event bundle."""
    sp = safe_resolve_path(score_json_path, must_exist=True)
    out_p = safe_resolve_path(output_path, must_exist=False)
    score = json.loads(sp.read_text(encoding="utf-8"))
    meta = score["metadata"]
    qrs_notes = [str(ev["midi"]) for ev in score["ecg_events"] if ev["kind"] in ("QRS", "PVC_QRS")][:16]
    notes = " ".join(qrs_notes) if qrs_notes else "48 50 51 55"
    q_val = meta.get("doppler_filter_q", 3.5)
    cps = round(float(meta["bpm"]) / 240.0, 3)
    code = (
        f"// CardioSynth v4: {meta['rhythm_name']}\n"
        f"setcps({cps})\n"
        f'stack(note("{notes}").s("triangle"), s("bd ~ sd ~").lpf(140), s("hh*4").bandpass(1350).bpq({q_val}))\n'
    )
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps({"metadata": meta, "strudel_code": code, "score": score}, indent=2), encoding="utf-8")
    return json.dumps({"output_path": str(out_p), "strudel_preview": code}, indent=2)


@mcp.tool()
def generate_multi_piece_suite(
    rhythms: list[str], seeds_per_rhythm: int = 2, emd_ms: float = 35.0,
    duration_sec: float = 18.0, output_dir: str = "cardio_suite_v4",
) -> str:
    """Batch-generate a multi-piece generative suite verifying 100% unique SHA-256 fingerprints."""
    out = safe_resolve_path(output_dir, must_exist=False); out.mkdir(parents=True, exist_ok=True)
    manifest, fps, scales = [], set(), list(eng.SCALES.keys())
    for ri, r in enumerate(rhythms):
        for si in range(seeds_per_rhythm):
            seed, sc = 4000 + ri * 100 + si * 23, scales[(ri + si) % len(scales)]
            pdir = out / f"{r}_seed{seed}"; pdir.mkdir(parents=True, exist_ok=True)
            score = eng.generate_cardiac_score(rhythm=r, duration_sec=duration_sec, emd_ms=emd_ms, scale=sc, seed=seed)
            sp = pdir / "score.json"; sp.write_text(json.dumps(score, indent=2), encoding="utf-8")
            stems = eng.render_six_track_wavs(score, pdir)
            fps.add(score["piece_fingerprint"])
            manifest.append({"rhythm": r, "seed": seed, "scale": sc, "fingerprint": score["piece_fingerprint"][:16], "master_mix": stems["master_mix"]["path"]})
    summary = {"total_pieces": len(manifest), "unique_fingerprints": len(fps), "all_unique": len(manifest) == len(fps), "pieces": manifest}
    (out / "suite_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return json.dumps(summary, indent=2)


@mcp.tool()
def audit_cardiac_music_quality(wav_path: str, score_json_path: str) -> str:
    """Run the 7-gate acoustic & physiological quality audit on rendered WAV + score JSON."""
    sp = safe_resolve_path(score_json_path, must_exist=True)
    score = json.loads(sp.read_text(encoding="utf-8"))
    return json.dumps(pqa.audit_10_gates(safe_resolve_path(wav_path, must_exist=True), score), indent=2)


@mcp.tool()
def encode_genomic_strain_blueprint(preset_or_fasta: str = "KCNQ1_LQT1", mutant_fasta: str | None = None) -> str:
    """Encode human cardiac genes, viral strains, or FASTA into dinucleotide scales + 20-tone vibrational protein models."""
    return json.dumps(v3.encode_genomic_strain_blueprint(preset_or_fasta, mutant_fasta), indent=2)


@mcp.tool()
def list_cardiac_devices() -> str:
    """List all 25 procedurally synthesized cath-lab, implantable & cardiothoracic OR devices (Tracks 7 & 8)."""
    return json.dumps({"count": len(v3.CARDIAC_DEVICES), "devices": v3.CARDIAC_DEVICES}, indent=2)


@mcp.tool()
def synthesize_cardiac_device_sfx(
    device: str, output_wav_path: str, duration_sec: float = 4.0,
    sample_rate: int = 44100, param_a: float = 1.0, param_b: float = 0.5,
) -> str:
    """Procedurally synthesize any of the 25 Track 7/8 cardiac or cardiothoracic OR device WAV cues."""
    return json.dumps(v3.save_device_wav(device, safe_resolve_path(output_wav_path, must_exist=False), duration_sec, sample_rate, param_a, param_b), indent=2)


@mcp.tool()
def generate_holter_circadian_symphony(
    genomic_preset: str = "MYH7_HCM", compressed_duration_sec: float = 180.0,
    include_cath_intervention: bool = True,
) -> str:
    """Generate a 6-movement 24-hour Holter circadian symphony manifest linked to a genomic blueprint."""
    return json.dumps(v3.generate_holter_circadian_symphony(genomic_preset, compressed_duration_sec, include_cath_intervention), indent=2)


# --- New v4.0 Cardiothoracic, Binary Holter, Hemodynamics, Spatial & Pharmacology Tools (9) ---

@mcp.tool()
def parse_clinical_holter_binary(file_path: str, format_hint: str = "auto", start_sec: float = 0.0, duration_sec: float = 60.0) -> str:
    """Parse real binary ISHNE 1.0 (.ecg) or EDF+ (.edf) ambulatory Holter files and scan for LTSTDB ST episodes (>=75 uV, >=30 s)."""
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
def generate_cpb_surgical_symphony(total_duration_sec: float = 150.0, cooling_target_c: float = 28.0) -> str:
    """Generate the 5-act open-heart Cardiopulmonary Bypass (CPB) surgical symphony ('The Stopped Heart')."""
    return json.dumps(v4.generate_cpb_surgical_symphony(total_duration_sec, cooling_target_c), indent=2)


@mcp.tool()
def synthesize_ventilator_capnography_track(
    mode: str = "normal", resp_rate_bpm: float = 14.0, etco2_mmhg: float = 38.0,
    peep_cmh2o: float = 5.0, ppv_pct: float = 16.0, duration_sec: float = 12.0,
    output_wav_path: str | None = None,
) -> str:
    """Synthesize Track 9 (Mechanical Ventilation, PEEP, PPV >13% LFO & 4-Phase Capnography ETCO2)."""
    out_p = safe_resolve_path(output_wav_path, must_exist=False) if output_wav_path else None
    return json.dumps(v4.synthesize_ventilator_capnogram_track(mode, resp_rate_bpm, etco2_mmhg, peep_cmh2o, ppv_pct, duration_sec, 44100, out_p), indent=2)


@mcp.tool()
def generate_invasive_hemodynamics(
    modality: str = "pv_loop",
    edv_ml: float = 120.0, esv_ml: float = 50.0, esp_mmhg: float = 120.0,
    lesion_ffr: float = 0.72, lesion_ifr: float = 0.81, agatston_score: int = 420,
    output_xy_wav: str | None = None,
) -> str:
    """Generate Invasive Hemodynamic synthesis data: 'pv_loop' (XY vector synth), 'swan_ganz', or 'ffr_ifr' (+ Agatston calcium)."""
    mod = modality.strip().lower()
    if mod == "pv_loop":
        return json.dumps(v4.generate_pv_loop_vector_synth(edv_ml, esv_ml, esp_mmhg, out_xy_wav=safe_resolve_path(output_xy_wav, must_exist=False) if output_xy_wav else None), indent=2)
    if mod == "swan_ganz":
        return json.dumps(v4.generate_swan_ganz_pullback(), indent=2)
    if mod == "ffr_ifr":
        return json.dumps(v4.generate_ffr_ifr_pullback(lesion_ffr, lesion_ifr, agatston_score), indent=2)
    raise ValueError("modality must be 'pv_loop', 'swan_ganz', or 'ffr_ifr'")


@mcp.tool()
def generate_spatial_3d_4d_cardiac_map(modality: str = "gls_17segment") -> str:
    """Generate 3D/4D spatial cardiac mapping: 'carto_3d' (LAT/scar), '4d_flow_mri' (vorticity/helicity/WSS/TKE), or 'gls_17segment' (17-voice choir)."""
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
    """Generate unique cardiac physiologies: 'transplant_double_heart', 'maternal_fetal_coupling', 'pda_machinery_closure', 'fontan_passive_respiratory', 'pericardial_friction_rub', or 'tamponade_pulsus_paradoxus'."""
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
def compute_salience_director_mix(acute_event: str = "vt_or_torsades") -> str:
    """Compute dynamic 9-track anti-alarm-fatigue Salience Director mix gains for acute clinical events."""
    return json.dumps(v4.compute_salience_mix_gains(acute_event), indent=2)


@mcp.tool()
def create_psychoacoustic_ab_evaluation(seed: int = 2026) -> str:
    """Generate a randomized blind A/B perceptual listening evaluation protocol (accuracy, latency, fatigue)."""
    return json.dumps(ab_eval.create_blind_ab_protocol(seed), indent=2)




# --- New v5.0 Open-Source Cardiac DICOM & Imaging Synthesis Tools (6) ---

@mcp.tool()
def list_opensource_cardiac_dicom_catalog() -> str:
    """List license-audited open-source native cardiac DICOM datasets (CC0 / CC BY 4.0 / MIT) and explicit exclusions."""
    return json.dumps({
        "open_source_native_dicom": dcm_ext.OPEN_SOURCE_DICOM_CATALOG,
        "excluded_or_non_dicom_warnings": dcm_ext.EXCLUDED_OR_NON_DICOM_NOTES,
    }, indent=2)


@mcp.tool()
def extract_dicom_cardiac_features(dicom_path: str) -> str:
    """Auto-detect CT (HU/Agatston), MR (Cine Wave-Terrain + LGE entropy), US (Doppler/M-mode), or ECG Waveform (5400,0100) DICOM."""
    return json.dumps(dcm_ext.extract_dicom_cardiac_features(safe_resolve_path(dicom_path, must_exist=True)), indent=2)


@mcp.tool()
def deidentify_cardiac_dicom_ps315(
    in_dicom_path: str,
    out_dicom_path: str,
    mask_ultrasound_banners: bool = True,
) -> str:
    """Run fail-closed DICOM PS3.15 header scrubbing + Ultrasound burned-in pixel banner redaction."""
    ip = safe_resolve_path(in_dicom_path, must_exist=True)
    op = safe_resolve_path(out_dicom_path, must_exist=False)
    return json.dumps(dcm_ext.deidentify_dicom_ps315(ip, op, mask_ultrasound_banners), indent=2)


@mcp.tool()
def synthesize_dicom_wavetable_wav(
    dicom_path: str,
    output_wav_path: str,
    fundamental_hz: float = 130.81,
    duration_sec: float = 4.0,
    brightness_hz: float = 2800.0,
) -> str:
    """Extract wavetables from an MR Cine or US Echo DICOM and synthesize a morphing stereo WAV stem."""
    dp = safe_resolve_path(dicom_path, must_exist=True)
    op = safe_resolve_path(output_wav_path, must_exist=False)
    feats = dcm_ext.extract_dicom_cardiac_features(dp)
    wt = feats.get("wavetables") or ([feats["wavetable_256"]] if "wavetable_256" in feats else None)
    if not wt:
        raise ValueError(f"DICOM modality '{feats.get('modality')}' does not produce a wavetable; use MR or US.")
    fb = float(feats.get("reentry_echo_feedback", 0.25))
    return json.dumps(dcm_ext.synthesize_dicom_wavetable_wav(wt, op, fundamental_hz, duration_sec, brightness_hz, fb), indent=2)


@mcp.tool()
def query_idc_open_dicom_collection(collection_id: str = "nlst", modality: str = "CT", limit: int = 5) -> str:
    """Generate a zero-login NCI Imaging Data Commons (CC BY 4.0 `idc-index`) SQL query and download snippet."""
    return json.dumps(dcm_ext.build_idc_query_recipe(collection_id, modality, limit), indent=2)


@mcp.tool()
def import_deepcac2_cac_report(cacs_agatston: float, heart_volume_ml: float = 680.0, lesion_count: int = 3) -> str:
    """Map Zenodo DeepCAC2 (CC BY 4.0 NLST) Agatston CAC metrics into Karplus-Strong stiffness & cath-lab device cues."""
    return json.dumps(dcm_ext.import_deepcac2_cac_report(cacs_agatston, heart_volume_ml, lesion_count), indent=2)


if __name__ == "__main__":
    print("Starting CardioSynth v5.0 (28-Tool Open-Source DICOM + Cardiothoracic + Genomics + Holter) FastMCP server on stdio...", file=sys.stderr)
    mcp.run(transport="stdio")
