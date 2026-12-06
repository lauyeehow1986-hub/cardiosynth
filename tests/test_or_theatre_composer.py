"""Verification tests for the Operating Theatre 5-Suite Stereo Composer & OR-Safety Auditor."""
from __future__ import annotations

import json
import sys
import wave
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(REPO_ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import or_theatre_composer as otc
import serve_web_studio as sws


def test_all_or_suites_pass_safety_and_stereo_gates(tmp_path: Path):
    assert len(otc.OR_SUITE_PRESETS) == 6
    assert "or_06_watchers_of_the_abyss" in otc.OR_SUITE_PRESETS
    for sid in otc.OR_SUITE_PRESETS:
        res = otc.compose_or_suite(sid, output_dir=tmp_path / sid, duration_sec=12.0, sample_rate=44100)
        wav_p = tmp_path / sid / "master_mix.wav"
        png_p = tmp_path / sid / "or_visual.png"
        man_p = tmp_path / sid / "or_manifest.json"
        assert wav_p.exists() and png_p.exists() and man_p.exists(), f"Missing artifacts for {sid}"

        with wave.open(str(wav_p), "rb") as wf:
            assert wf.getnchannels() == 2, f"{sid} must be stereo"
            assert wf.getframerate() == 44100, f"{sid} must be 44.1 kHz"

        audit = res["audit_or"]
        assert audit["passed"] is True, f"{sid} failed OR audit gates: {audit['gates']}"
        assert audit["perceptual_gates_passed"] is True, f"{sid} failed ISO 532-1 perceptual gates"
        assert audit["aesthetics_4axis"]["is_outlier"] is False, f"{sid} flagged aesthetic outlier"
        assert res["wav_sha256"] == json.loads(man_p.read_text(encoding="utf-8"))["wav_sha256"]


def test_compose_or_suite_rejects_unknown_or_traversal_id(tmp_path: Path):
    rejected = False
    try:
        otc.compose_or_suite("../etc/passwd", output_dir=tmp_path / "bad")
    except ValueError:
        rejected = True
    assert rejected, "compose_or_suite must reject non-allowlisted suite IDs"


def test_web_studio_path_traversal_stays_inside_web_dir():
    dummy = object.__new__(sws._COOPCOEPHandler)
    escaped = Path(sws._COOPCOEPHandler.translate_path(dummy, "/../../etc/passwd")).resolve()
    assert escaped.is_relative_to(REPO_ROOT / "web")
