#!/usr/bin/env python3
"""
CardioSynth v7.0 — Localhost Cross-Origin-Isolated Web Studio & Showcase Server
Serves `web/` (plus `/showcase/*` audio/spectrograms) on 127.0.0.1 with COOP/COEP headers,
plus validated local `/api/or_suites` & `/api/compose_or_suite` endpoints for browser composition.
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
WEB_DIR = REPO_ROOT / "web"
SHOWCASE_DIR = REPO_ROOT / "showcase"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import or_theatre_composer as otc  # noqa: E402

_MAX_POST_BYTES = 16 * 1024


class _COOPCOEPHandler(SimpleHTTPRequestHandler):
    def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def translate_path(self, path: str) -> str:
        clean = unquote(path.split("?", 1)[0].split("#", 1)[0]).replace("\\", "/")
        norm = posixpath.normpath(clean)
        if norm == "/showcase" or norm.startswith("/showcase/"):
            rel = norm[len("/showcase") :].lstrip("/")
            candidate = Path(os.path.realpath(str(SHOWCASE_DIR / rel)))
            showcase_real = Path(os.path.realpath(str(SHOWCASE_DIR)))
            if candidate == showcase_real or candidate.is_relative_to(showcase_real):
                return str(candidate)
            return str(WEB_DIR / "__blocked__")
        rel_web = norm.lstrip("/")
        if rel_web in ("", "."):
            rel_web = "index.html"
        candidate_web = Path(os.path.realpath(str(WEB_DIR / rel_web)))
        web_real = Path(os.path.realpath(str(WEB_DIR)))
        if candidate_web == web_real or candidate_web.is_relative_to(web_real):
            return str(candidate_web)
        return str(WEB_DIR / "__blocked__")

    def end_headers(self) -> None:
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        super().end_headers()

    def copyfile(self, source: Any, outputfile: Any) -> None:
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Browsers frequently abort range/metadata probes on media or navigation
            return

    def do_GET(self) -> None:
        clean_path = unquote(self.path.split("?", 1)[0].split("#", 1)[0])
        if clean_path == "/api/or_suites":
            presets = [
                {
                    "suite_id": p["suite_id"],
                    "title": p["title"],
                    "genre": p["genre"],
                    "surgical_phase": p["surgical_phase"],
                    "key": p["key"],
                    "bpm": p["bpm"],
                    "duration_sec": p["duration_sec"],
                    "seed": p["seed"],
                    "reverb_wet": p["reverb_wet"],
                }
                for p in otc.OR_SUITE_PRESETS.values()
            ]
            rendered: dict[str, Any] = {}
            showcase_real = Path(os.path.realpath(str(SHOWCASE_DIR)))
            for suite_id in otc.OR_SUITE_PRESETS:
                man_path = Path(os.path.realpath(str(SHOWCASE_DIR / suite_id / "or_manifest.json")))
                if man_path.is_relative_to(showcase_real) and man_path.is_file():
                    try:
                        rendered[suite_id] = json.loads(man_path.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        continue
            self._send_json(200, {"presets": presets, "rendered": rendered})
            return
        super().do_GET()

    def do_POST(self) -> None:
        clean_path = unquote(self.path.split("?", 1)[0].split("#", 1)[0])
        if clean_path != "/api/compose_or_suite":
            self._send_json(404, {"error": f"Unknown endpoint: {clean_path}"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length header"})
            return

        if length <= 0 or length > _MAX_POST_BYTES:
            self._send_json(400, {"error": f"Request body size must be 1..{_MAX_POST_BYTES} bytes"})
            return

        try:
            body_raw = self.rfile.read(length)
            data = json.loads(body_raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON payload must be an object")
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid JSON payload: {exc}"})
            return

        suite_id = str(data.get("suite_id", "")).strip()
        if suite_id not in otc.OR_SUITE_PRESETS:
            self._send_json(400, {"error": f"Invalid suite_id '{suite_id}'. Expected one of {sorted(otc.OR_SUITE_PRESETS)}"})
            return

        try:
            dur = float(data.get("duration_sec", otc.OR_SUITE_PRESETS[suite_id]["duration_sec"]))
        except (TypeError, ValueError):
            dur = float(otc.OR_SUITE_PRESETS[suite_id]["duration_sec"])
        dur = max(8.0, min(90.0, dur))

        seed_raw = data.get("seed")
        seed: int | None = None
        if seed_raw is not None and str(seed_raw).strip() != "":
            try:
                seed = int(seed_raw)
            except (TypeError, ValueError):
                self._send_json(400, {"error": "seed must be an integer"})
                return

        try:
            notch_db = float(data.get("or_notch_db", -5.5))
        except (TypeError, ValueError):
            notch_db = -5.5
        notch_db = max(-12.0, min(0.0, notch_db))

        rev_raw = data.get("reverb_wet")
        rev_wet: float | None = None
        if rev_raw is not None and str(rev_raw).strip() != "":
            try:
                rev_wet = max(0.0, min(0.7, float(rev_raw)))
            except (TypeError, ValueError):
                rev_wet = None

        showcase_real = Path(os.path.realpath(str(SHOWCASE_DIR)))
        out_dir = Path(os.path.realpath(str(SHOWCASE_DIR / suite_id)))
        if not out_dir.is_relative_to(showcase_real):
            self._send_json(403, {"error": "Blocked unsafe output path"})
            return

        try:
            manifest = otc.compose_or_suite(
                suite_id=suite_id,
                output_dir=out_dir,
                duration_sec=dur,
                seed=seed,
                or_notch_db=notch_db,
                reverb_wet=rev_wet,
                sample_rate=44100,
            )
            self._send_json(200, manifest)
        except Exception as exc:
            self._send_json(500, {"error": f"Composition failed: {exc}"})


class _StudioHTTPServer(ThreadingHTTPServer):
    request_queue_size = 64
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    p = argparse.ArgumentParser(description="Serve CardioSynth v7.0 Web Studio + Showcase with COOP/COEP headers")
    p.add_argument("--port", type=int, default=8080)
    args = p.parse_args()
    print(f"CardioSynth v7.0 Studio    -> http://127.0.0.1:{args.port}/index.html")
    print(f"CardioSynth v7.0 Showcase  -> http://127.0.0.1:{args.port}/showcase.html")
    print(f"CardioSynth OR Studio      -> http://127.0.0.1:{args.port}/or_studio.html")
    _StudioHTTPServer(("127.0.0.1", args.port), _COOPCOEPHandler).serve_forever()


if __name__ == "__main__":
    main()
