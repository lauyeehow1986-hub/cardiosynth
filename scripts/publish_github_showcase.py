#!/usr/bin/env python3
"""
CardioSynth v7.0 — GitHub Showcase Piece Builder & Visual Spectrogram Publisher
===============================================================================
Generates a complete, reproducible GitHub showcase composition combining:
  - Genomic Strain Blueprint (20-tone vibrational protein scale + phenotype)
  - Multi-track Cardiac Arrhythmia + Doppler Reynolds-Q + PCG + Pad WAVs
  - Dedicated SUBPAC Vibrotactile Haptic Accessibility Stem (25-160 Hz)
  - Procedural Cath-Lab Cue (Rotablator + Shockwave IVL)
  - 64-bit NTP OSC 1.0, MPE RP-53, MIDI 2.0 UMP & Strudel live-code exports
  - 10-Gate Psychoacoustic QA Audit + 4-Axis Aesthetic Score (PQ/PC/CE/CU)
  - Publication-grade Waveform & Spectrogram Showcase PNG (`showcase_visual.png`)
  - GitHub-ready `SHOWCASE_PIECE.md` with reproducible command & SHA-256 fingerprint
"""

from __future__ import annotations

import argparse
import json
import sys
import wave
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import cardio_6track_engine as eng             # noqa: E402
import cardio_v3_extensions as v3              # noqa: E402
import p2_pro_studio_bridges as p2             # noqa: E402
import p3_stage_haptics_aesthetics as p3       # noqa: E402
import psychoacoustic_qa as pqa                # noqa: E402


def _render_showcase_png(master_wav: Path, out_png: Path, title: str, score: dict[str, Any], audit: dict[str, Any]) -> bool:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False

    with wave.open(str(master_wav), "rb") as wf:
        n_ch, sr = wf.getnchannels(), wf.getframerate()
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
    stereo = raw.reshape(-1, n_ch)
    mono = 0.5 * (stereo[:, 0] + stereo[:, 1]) if n_ch == 2 else stereo[:, 0]
    t = np.arange(len(mono)) / sr

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 5.4), facecolor="#0e131a", gridspec_kw={"height_ratios": [1, 1.35]})
    for ax in (ax1, ax2):
        ax.set_facecolor("#090d12")
        ax.tick_params(colors="#9db2cb", labelsize=9)
        for sp in ax.spines.values():
            sp.set_color("#263247")

    # Top: Stereo Waveform + QRS / P-wave markers
    ax1.plot(t, stereo[:, 0], color="#46c3e1", lw=0.65, alpha=0.85, label="Left (Mitral E/A + Ventricular)")
    if n_ch == 2:
        ax1.plot(t, stereo[:, 1], color="#f59b5a", lw=0.55, alpha=0.60, label="Right (Aortic Systolic + Atrial KS)")
    qrs_t = [e["time_s"] for e in score["ecg_events"] if e["kind"] in ("QRS", "PVC_QRS")]
    for qt in qrs_t:
        ax1.axvline(qt, color="#8de6b3", ls=":", lw=0.7, alpha=0.45)
    ax1.set_title(
        f"{title}  |  FP: {score['piece_fingerprint'][:12]}  |  10-Gate QA: {'PASS' if audit['passed'] else 'FAIL'}",
        color="#e8eef6", fontsize=11, fontweight="bold", pad=8,
    )
    ax1.set_ylabel("Amplitude", color="#9db2cb", fontsize=9)
    ax1.legend(loc="upper right", facecolor="#161d29", edgecolor="#263247", labelcolor="#e8eef6", fontsize=8)
    ax1.set_xlim(0, t[-1])

    # Bottom: Log-Frequency Spectrogram showing Anti-Masked Bregman Bands
    ax2.specgram(mono + 1e-7 * np.random.default_rng(0).standard_normal(len(mono)), NFFT=512, Fs=sr, noverlap=384, cmap="magma", vmin=-95, vmax=-15)
    ax2.set_ylim(20, min(8000, sr * 0.48))
    ax2.set_ylabel("Frequency (Hz)", color="#9db2cb", fontsize=9)
    ax2.set_xlabel("Time (seconds)", color="#9db2cb", fontsize=9)

    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(out_png), dpi=130, facecolor=fig.get_facecolor())
    plt.close(fig)
    return True


def generate_showcase_piece(
    title: str = "Suite No. 1: KCNQ1 Dissociation & Cath-Lab Resolution",
    genomic_preset: str = "KCNQ1_LQT1",
    rhythm: str = "complete_av_block",
    output_dir: Path = Path("showcase/piece_01_kcnq1_cathlab"),
    duration_sec: float = 12.0,
    seed: int = 2026,
    sample_rate: int = 22050,
) -> dict[str, Any]:
    """Compose, render, 10-gate audit, and package a complete GitHub-ready showcase piece."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    genome = v3.encode_genomic_strain_blueprint(genomic_preset)
    ov = genome.get("phenotype_overrides", {})
    score = eng.generate_cardiac_score(
        rhythm=rhythm,
        bpm=float(ov["bpm"]) if (rhythm == "complete_av_block" and "bpm" in ov) else (38.0 if rhythm == "complete_av_block" else None),
        atrial_bpm=float(ov["atrial_bpm"]) if (rhythm == "complete_av_block" and "atrial_bpm" in ov) else (85.0 if rhythm == "complete_av_block" else None),
        duration_sec=duration_sec,
        emd_ms=float(ov.get("emd_ms", 38.0)),
        reynolds_number=float(ov.get("reynolds_number", 2650.0)),
        st_deviation_mv=float(ov.get("st_deviation_mv", 0.0)),
        scale="dorian",
        scale_intervals=genome.get("derived_scale_intervals"),
        dt_ms=float(ov["dt_ms"]) if "dt_ms" in ov else None,
        qtc_ms=float(ov["qtc_ms"]) if "qtc_ms" in ov else None,
        root_midi=int(ov.get("root_midi", 46)),
        seed=seed,
    )
    score["genomic_blueprint"] = genome

    score_p = out / "score.json"
    score_p.write_text(json.dumps(score, indent=2), encoding="utf-8")

    # Render core 6 stems + master mix
    stems = eng.render_six_track_wavs(score, out, sample_rate=sample_rate)
    master_p = Path(stems["master_mix"]["path"])

    # Render SUBPAC vibrotactile haptic accessibility stem (25-160 Hz)
    haptic = p3.render_haptic_subpac_stem(score, out / "stem_haptic_subpac.wav", sample_rate=sample_rate)
    rel_out = out.resolve().relative_to(_REPO_ROOT).as_posix() if out.resolve().is_relative_to(_REPO_ROOT) else out.as_posix()
    haptic["path"] = f"{rel_out}/stem_haptic_subpac.wav"

    # Render procedural cath-lab accent cue (Shockwave IVL)
    ivl_cue = v3.save_device_wav("shockwave_ivl", out / "cue_shockwave_ivl.wav", duration_sec=3.0, sample_rate=sample_rate)
    ivl_cue["path"] = f"{rel_out}/cue_shockwave_ivl.wav"

    # Export OSC 1.0, MPE RP-53, MIDI 2.0 UMP & Art-Net DMX cues
    osc_msgs, mpe_events = eng.build_osc_and_mpe_events(score)
    midi2_ump = p2.score_to_midi2_ump_stream(score)
    stage_dmx = p3.generate_stage_visuals_and_dmx(score)
    (out / "control_bundle_osc_mpe_ump_dmx.json").write_text(
        json.dumps({"osc_messages": osc_msgs, "mpe_events": mpe_events, "midi2_ump": midi2_ump, "stage_dmx": stage_dmx}, indent=2),
        encoding="utf-8",
    )

    # Run 10-gate Psychoacoustic QA & 4-axis Aesthetic evaluation
    audit_10 = pqa.audit_10_gates(master_p, score)
    aesthetics = p3.score_generative_aesthetics(master_p)

    # Render Matplotlib waveform + spectrogram PNG
    png_p = out / "showcase_visual.png"
    has_png = _render_showcase_png(master_p, png_p, title, score, audit_10)

    # Write showcase metadata manifest + GitHub-ready SHOWCASE_PIECE.md
    manifest = {
        "title": title,
        "piece_fingerprint": score["piece_fingerprint"],
        "genomic_preset": genomic_preset,
        "genomic_fingerprint": genome["genomic_fingerprint"],
        "rhythm": rhythm,
        "duration_sec": duration_sec,
        "seed": seed,
        "sample_rate": sample_rate,
        "audit_10_gates": audit_10,
        "aesthetics_4axis": aesthetics,
        "haptic_stats": haptic,
        "ivl_cue_stats": ivl_cue,
        "files": {
            "master_mix": "master_mix.wav",
            "haptic_subpac": "stem_haptic_subpac.wav",
            "shockwave_cue": "cue_shockwave_ivl.wav",
            "visual_png": "showcase_visual.png" if has_png else None,
            "score_json": "score.json",
            "control_bundle": "control_bundle_osc_mpe_ump_dmx.json",
        },
    }
    (out / "showcase_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    md = f"""# {title}

> Generated reproducibly with **CardioSynth Studio v7.0** (Antigravity IDE Orchestrator Neon High).
> *Creative composition & educational auditory display—not clinical diagnosis.*

{('![Waveform & Spectrogram Showcase](showcase_visual.png)' if has_png else '')}

## Composition Fingerprint & Biological Grammar
- **SHA-256 Piece Fingerprint:** `{score['piece_fingerprint'][:16]}` (seed `{seed}`)
- **Genomic DNA Blueprint:** `{genome['label']}` (GC `{genome['gc_content_pct']}%`, 20-tone protein scale `{genome['protein_20tone_model']['amino_acid_sequence'][:18]}...`, mutations: `{genome['protein_20tone_model']['mutation_count']}`)
- **Cardiac Arrhythmia Grammar:** `{score['metadata']['rhythm_name']}` (Ventricular `{score['metadata']['bpm']} BPM`, Atrial `{score['metadata']['atrial_bpm']} BPM`, EMD `{score['metadata']['emd_ms']} ms`)
- **Doppler Hemodynamics:** Reynolds `{score['metadata']['reynolds_number']}` -> Bandpass Filter `Q = {score['metadata']['doppler_filter_q']}`

## Automated Verification & Aesthetic Scores
- **10-Gate Psychoacoustic Audit:** `{'10/10 PASS' if audit_10['passed'] else 'CHECK GATES'}`
  - Peak: `{audit_10['metrics']['peak']}` (-1 dBFS ceiling) | DC Offset: `{audit_10['metrics']['dc_offset']}` | RMS: `{audit_10['metrics']['rms']}`
  - Zwicker Loudness: `{audit_10['metrics']['zwicker_loudness_sones']} sones` | Sharpness: `{audit_10['metrics']['sharpness_acum']} acum` | Roughness: `{audit_10['metrics']['roughness_asper']} asper` | Crest: `{audit_10['metrics']['crest_factor_db']} dB`
- **4-Axis Aesthetic Score (1–10):** PQ `{aesthetics['axes_1_to_10']['PQ']}` | PC `{aesthetics['axes_1_to_10']['PC']}` | CE `{aesthetics['axes_1_to_10']['CE']}` | CU `{aesthetics['axes_1_to_10']['CU']}` (Outlier: `{aesthetics['is_outlier']}`)

## Included Artifacts
- `master_mix.wav` — Balanced 6-track stereo mix
- `track1_ventricular_fm.wav` .. `track6_autonomic_pad.wav` — Individual anti-masked stems
- `stem_haptic_subpac.wav` — Dedicated 25–160 Hz vibrotactile accessibility stem (SUBPAC / exciters)
- `cue_shockwave_ivl.wav` — Procedural 1 Hz Shockwave IVL cath-lab percussion cue
- `control_bundle_osc_mpe_ump_dmx.json` — Live OSC 1.0, MPE RP-53, MIDI 2.0 UMP & Art-Net 4 DMX cues

## Reproduce This Exact Piece
```bash
python scripts/publish_github_showcase.py \\
  --title "{title}" \\
  --genome {genomic_preset} \\
  --rhythm {rhythm} \\
  --duration {duration_sec} \\
  --seed {seed} \\
  --out-dir {rel_out}
```
"""
    (out / "SHOWCASE_PIECE.md").write_text(md.strip() + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Build a complete GitHub-ready CardioSynth v7.0 Showcase Piece")
    p.add_argument("--title", default="Suite No. 1: KCNQ1 Dissociation & Cath-Lab Resolution")
    p.add_argument("--genome", default="KCNQ1_LQT1")
    p.add_argument("--rhythm", default="complete_av_block")
    p.add_argument("--duration", type=float, default=12.0)
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--sample-rate", type=int, default=22050)
    p.add_argument("--out-dir", type=Path, default=Path("showcase/piece_01_kcnq1_cathlab"))
    a = p.parse_args()
    print(json.dumps(generate_showcase_piece(a.title, a.genome, a.rhythm, a.out_dir, a.duration, a.seed, a.sample_rate), indent=2))
