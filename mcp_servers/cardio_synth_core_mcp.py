"""
Scoped FastMCP Server 1/3: `cardio-synth-core` (10 Tools)
Core generative cardiac synthesis, 10 arrhythmias, 20-tone genomics, 25 devices,
WAV stems, OSC/MPE, Strudel, Salience Director, and 10-gate Psychoacoustic QA.
All filesystem inputs are enforced through OWASP realpath root-jail sandboxing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_ROOT), str(_ROOT / "scripts"), str(_ROOT / "mcp_servers")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import cardio_6track_engine as eng      # noqa: E402
import cardio_v3_extensions as v3       # noqa: E402
import cardio_v4_cardiothoracic as v4   # noqa: E402
import psychoacoustic_qa as pqa         # noqa: E402
from security_sandbox import attach_tools_compat, safe_resolve_path  # noqa: E402

try:
    from fastmcp import FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP  # type: ignore

mcp = FastMCP("cardio-synth-core")


@mcp.tool()
def list_cardiac_rhythm_presets() -> str:
    """List all 10 arrhythmia presets, 6 scales, 6 genomic presets, and 25 cardiac/OR devices."""
    return json.dumps({
        "presets": eng.RHYTHM_PRESETS, "scales": list(eng.SCALES.keys()),
        "genomic_presets": list(v3.GENOMIC_STRAIN_PRESETS.keys()),
        "cardiac_devices_count": len(v3.CARDIAC_DEVICES), "cardiac_devices": v3.CARDIAC_DEVICES,
    }, indent=2)


@mcp.tool()
def generate_cardiac_score_events(
    rhythm: str = "normal_rsa", bpm: float | None = None, atrial_bpm: float | None = None,
    duration_sec: float = 24.0, emd_ms: float = 35.0, dyssynchrony_ms: float = 0.0,
    reynolds_number: float | None = None, st_deviation_mv: float = 0.0,
    scale: str = "dorian", root_midi: int = 48, seed: int = 42, privacy_anonymize: bool = False,
) -> str:
    """Generate a seeded multi-track cardiac score JSON (with optional HIPAA Safe Harbor uuid4 anonymization)."""
    score = eng.generate_cardiac_score(
        rhythm=rhythm, bpm=bpm, atrial_bpm=atrial_bpm, duration_sec=duration_sec,
        emd_ms=emd_ms, dyssynchrony_ms=dyssynchrony_ms, reynolds_number=reynolds_number,
        st_deviation_mv=st_deviation_mv, scale=scale, root_midi=root_midi, seed=seed,
    )
    if privacy_anonymize:
        score = eng.anonymize_score_biometrics(score, seed=seed)
    return json.dumps(score, indent=2)


@mcp.tool()
def synthesize_cardiac_stems_wav(score_json_path: str, output_dir: str, sample_rate: int = 44100) -> str:
    """Render 6 anti-masked 16-bit stereo WAV stems + sidechained master mix (sandboxed paths)."""
    sp = safe_resolve_path(score_json_path, must_exist=True)
    od = safe_resolve_path(output_dir, must_exist=False)
    score = json.loads(sp.read_text(encoding="utf-8"))
    stems = eng.render_six_track_wavs(score, od, sample_rate=sample_rate)
    return json.dumps({"files": {k: v["path"] for k, v in stems.items()}, "stats": stems, "sample_rate": sample_rate}, indent=2)


@mcp.tool()
def export_osc_mpe_bundle(score_json_path: str, output_path: str) -> str:
    """Export 64-bit NTP-compatible OSC 1.0 messages and MPE RP-53 per-note events."""
    sp = safe_resolve_path(score_json_path, must_exist=True)
    op = safe_resolve_path(output_path, must_exist=False)
    score = json.loads(sp.read_text(encoding="utf-8"))
    osc_msgs, mpe_events = eng.build_osc_and_mpe_events(score)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps({"osc_version": "1.0-ntp-bundles", "mpe_spec": "RP-53", "osc_bundle": osc_msgs, "mpe_events": mpe_events}, indent=2), encoding="utf-8")
    return json.dumps({"output_path": str(op), "osc_count": len(osc_msgs), "mpe_count": len(mpe_events)}, indent=2)


@mcp.tool()
def export_strudel_and_tonejs_patch(score_json_path: str, output_path: str) -> str:
    """Export a live-coding Strudel pattern and Tone.js Web Audio event bundle."""
    sp = safe_resolve_path(score_json_path, must_exist=True)
    op = safe_resolve_path(output_path, must_exist=False)
    score = json.loads(sp.read_text(encoding="utf-8"))
    meta = score["metadata"]
    qrs_notes = [str(ev["midi"]) for ev in score["ecg_events"] if ev["kind"] in ("QRS", "PVC_QRS")][:16]
    notes = " ".join(qrs_notes) if qrs_notes else "48 50 51 55"
    q_val, cps = meta.get("doppler_filter_q", 3.5), round(float(meta["bpm"]) / 240.0, 3)
    code = f'// CardioSynth v6: {meta["rhythm_name"]}\nsetcps({cps})\nstack(note("{notes}").s("triangle"), s("bd ~ sd ~").lpf(140), s("hh*4").bandpass(1350).bpq({q_val}))\n'
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps({"metadata": meta, "strudel_code": code, "score": score}, indent=2), encoding="utf-8")
    return json.dumps({"output_path": str(op), "strudel_preview": code}, indent=2)


@mcp.tool()
def generate_multi_piece_suite(
    rhythms: list[str], seeds_per_rhythm: int = 2, emd_ms: float = 35.0,
    duration_sec: float = 16.0, output_dir: str = "cardio_suite_v6",
) -> str:
    """Batch-generate a multi-piece generative suite verifying 100% unique SHA-256 fingerprints."""
    out = safe_resolve_path(output_dir, must_exist=False)
    out.mkdir(parents=True, exist_ok=True)
    manifest, fps, scales = [], set(), list(eng.SCALES.keys())
    for ri, r in enumerate(rhythms):
        for si in range(seeds_per_rhythm):
            seed, sc = 6000 + ri * 100 + si * 23, scales[(ri + si) % len(scales)]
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
def encode_genomic_strain_blueprint(preset_or_fasta: str = "KCNQ1_LQT1", mutant_fasta: str | None = None) -> str:
    """Encode cardiac genes, viral strains, or FASTA into dinucleotide scales + 20-tone vibrational protein models."""
    return json.dumps(v3.encode_genomic_strain_blueprint(preset_or_fasta, mutant_fasta), indent=2)


@mcp.tool()
def synthesize_cardiac_device_sfx(
    device: str, output_wav_path: str, duration_sec: float = 4.0,
    sample_rate: int = 44100, param_a: float = 1.0, param_b: float = 0.5,
) -> str:
    """Procedurally synthesize any of the 25 Track 7/8 cardiac or cardiothoracic OR device WAV cues."""
    op = safe_resolve_path(output_wav_path, must_exist=False)
    return json.dumps(v3.save_device_wav(device, op, duration_sec, sample_rate, param_a, param_b), indent=2)


@mcp.tool()
def compute_salience_director_mix(acute_event: str = "vt_or_torsades") -> str:
    """Compute dynamic 9-track anti-alarm-fatigue Salience Director mix gains."""
    return json.dumps(v4.compute_salience_mix_gains(acute_event), indent=2)


@mcp.tool()
def audit_cardiac_music_quality(wav_path: str, score_json_path: str) -> str:
    """Run all 10 QA gates (7 engineering/physiological + 3 ISO 532-1 Zwicker/roughness/crest gates)."""
    wp = safe_resolve_path(wav_path, must_exist=True)
    sp = safe_resolve_path(score_json_path, must_exist=True)
    score = json.loads(sp.read_text(encoding="utf-8"))
    return json.dumps(pqa.audit_10_gates(wp, score), indent=2)


attach_tools_compat(mcp, [
    list_cardiac_rhythm_presets,
    generate_cardiac_score_events,
    synthesize_cardiac_stems_wav,
    export_osc_mpe_bundle,
    export_strudel_and_tonejs_patch,
    generate_multi_piece_suite,
    encode_genomic_strain_blueprint,
    synthesize_cardiac_device_sfx,
    compute_salience_director_mix,
    audit_cardiac_music_quality,
])


if __name__ == "__main__":
    print("Starting Scoped FastMCP Server [cardio-synth-core] (10 tools) on stdio...", file=sys.stderr)
    mcp.run(transport="stdio")
