"""
Scoped FastMCP Server 4/4: `cardio-pro-stage` (8 Tools)
Pro Studio, Neural Audio (RAVE/DDSP), MIDI 2.0 UMP, Ableton Link, Biophysical Digital Twins
(openCARP / SimVascular), IEC 60601-1-8 Auditory Icons, SUBPAC Haptics, Art-Net DMX Stage
Lighting, Automated Aesthetics QA, and GitHub Showcase Publisher.
All filesystem arguments are strictly sandboxed via OWASP realpath containment.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_ROOT), str(_ROOT / "scripts"), str(_ROOT / "mcp_servers")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import p2_pro_studio_bridges as p2             # noqa: E402
import p3_stage_haptics_aesthetics as p3       # noqa: E402
import publish_github_showcase as pub          # noqa: E402
from security_sandbox import attach_tools_compat, safe_resolve_path  # noqa: E402

try:
    from fastmcp import FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP  # type: ignore

mcp = FastMCP("cardio-pro-stage")


@mcp.tool()
def encode_midi2_ump_events(score_json_path: str, group: int = 0) -> str:
    """Convert a CardioSynth score JSON into 64-bit MIDI 2.0 UMP (32-bit per-note controllers) for Network MIDI 2.0."""
    sp = safe_resolve_path(score_json_path, must_exist=True)
    score = json.loads(sp.read_text(encoding="utf-8"))
    return json.dumps(p2.score_to_midi2_ump_stream(score, group), indent=2)


@mcp.tool()
def import_biophysical_twin_trace(simulator: str, csv_path: str) -> str:
    """Import an 'opencarp' (CellML Vm/APD90) or 'simvascular' (CFD flow/pressure -> Reynolds-Q) CSV."""
    fp = safe_resolve_path(csv_path, must_exist=True)
    sim = simulator.strip().lower()
    if sim == "opencarp":
        return json.dumps(p2.import_opencarp_trace(fp), indent=2)
    if sim == "simvascular":
        return json.dumps(p2.import_simvascular_flow(fp), indent=2)
    raise ValueError("simulator must be 'opencarp' or 'simvascular'")


@mcp.tool()
def synthesize_iec_auditory_icon(category: str = "cardiovascular", priority: str = "medium", output_wav_path: str | None = None) -> str:
    """Synthesize an IEC 60601-1-8:2006/Amd 2:2020 auditory icon + pointer (150-1000 Hz, >=5 harmonics) for clinical sim."""
    op = safe_resolve_path(output_wav_path, must_exist=False) if output_wav_path else None
    return json.dumps(p2.synthesize_iec_auditory_icon(category, priority, op), indent=2)


@mcp.tool()
def map_neural_rave_ddsp_and_link(rmssd_ms: float = 45.0, reynolds_number: float = 1600.0, bpm: float = 84.0) -> str:
    """Return IRCAM RAVE (`NN.ar`) + `ddsp-realtime` latent vectors and Ableton Link / Link Audio sync plan."""
    return json.dumps({
        "neural": p2.map_cardiac_to_rave_ddsp_latents(rmssd_ms, reynolds_number),
        "ableton_link": p2.build_ableton_link_session_plan(bpm),
    }, indent=2)


@mcp.tool()
def render_haptic_subpac_stem(score_json_path: str, output_wav_path: str) -> str:
    """Render a 25-160 Hz vibrotactile accessibility WAV stem (SUBPAC / exciter) for Deaf & HoH audiences."""
    sp = safe_resolve_path(score_json_path, must_exist=True)
    op = safe_resolve_path(output_wav_path, must_exist=False)
    score = json.loads(sp.read_text(encoding="utf-8"))
    return json.dumps(p3.render_haptic_subpac_stem(score, op), indent=2)


@mcp.tool()
def generate_stage_visuals_and_dmx(score_json_path: str) -> str:
    """Generate Art-Net 4 DMX512 stage lighting packets, Hydra sketch reference, and WebXR 6DoF scene."""
    sp = safe_resolve_path(score_json_path, must_exist=True)
    score = json.loads(sp.read_text(encoding="utf-8"))
    return json.dumps(p3.generate_stage_visuals_and_dmx(score), indent=2)


@mcp.tool()
def score_generative_aesthetics(wav_path: str) -> str:
    """Score rendered music along Meta Audiobox Aesthetics 4 axes (PQ/PC/CE/CU) + outlier flag."""
    wp = safe_resolve_path(wav_path, must_exist=True)
    return json.dumps(p3.score_generative_aesthetics(wp), indent=2)


@mcp.tool()
def build_github_showcase_piece(
    title: str = "Cardiac Suite Showcase",
    genomic_preset: str = "KCNQ1_LQT1",
    rhythm: str = "complete_av_block",
    output_dir: str = "showcase/new_piece",
    duration_sec: float = 16.0,
    seed: int = 2026,
) -> str:
    """Compose, render (6 stems + haptic + master), 10-gate audit, plot spectrogram, and write GitHub Showcase Markdown."""
    od = safe_resolve_path(output_dir, must_exist=False)
    return json.dumps(pub.generate_showcase_piece(title, genomic_preset, rhythm, od, duration_sec, seed), indent=2)


attach_tools_compat(mcp, [
    encode_midi2_ump_events,
    import_biophysical_twin_trace,
    synthesize_iec_auditory_icon,
    map_neural_rave_ddsp_and_link,
    render_haptic_subpac_stem,
    generate_stage_visuals_and_dmx,
    score_generative_aesthetics,
    build_github_showcase_piece,
])


if __name__ == "__main__":
    print("Starting Scoped FastMCP Server [cardio-pro-stage] (8 tools) on stdio...", file=sys.stderr)
    mcp.run(transport="stdio")
