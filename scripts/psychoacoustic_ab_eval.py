#!/usr/bin/env python3
"""
CardioSynth v4.0 Perceptual A/B Listening Evaluation Harness
Generates randomized blind A/B trial manifests (e.g., IEC 60601-1-8 melodic alert vs.
ecological Salience Director mix, or Laminar Re=1400 vs. Turbulent Re=3800) and scores
identification accuracy, reaction latency, and NASA-TLX fatigue ratings.
"""

from __future__ import annotations

import json
import random
from typing import Any


def create_blind_ab_protocol(seed: int = 2026) -> dict[str, Any]:
    rng = random.Random(seed)
    contrasts = [
        {"id": "C1_reynolds_turbulence", "prompt": "Which clip represents TURBULENT stenotic flow (Re=3800)?", "A": "laminar_re1400", "B": "turbulent_re3800", "target": "turbulent_re3800"},
        {"id": "C2_av_dissociation", "prompt": "Which clip exhibits Complete AV Block dual-clock dissociation?", "A": "normal_rsa", "B": "complete_av_block", "target": "complete_av_block"},
        {"id": "C3_salience_vs_flat", "prompt": "Which mix is less fatiguing while keeping acute VT salient?", "A": "flat_8track_mix", "B": "salience_director_mix", "target": "salience_director_mix"},
        {"id": "C4_capnogram_bronchospasm", "prompt": "Which breath pad represents shark-fin bronchospasm?", "A": "capno_normal", "B": "capno_shark_fin", "target": "capno_shark_fin"},
    ]
    trials = []
    for c in contrasts:
        flip = rng.choice([True, False])
        opt_a, opt_b = (c["B"], c["A"]) if flip else (c["A"], c["B"])
        correct_choice = "A" if opt_a == c["target"] else "B"
        trials.append({"trial_id": c["id"], "prompt": c["prompt"], "blind_A": opt_a, "blind_B": opt_b, "answer_key": correct_choice})
    rng.shuffle(trials)
    return {"protocol_version": "4.0-psychoacoustic-ab", "seed": seed, "trials": trials}


def score_ab_responses(protocol: dict[str, Any], responses: list[dict[str, Any]]) -> dict[str, Any]:
    key_map = {t["trial_id"]: t["answer_key"] for t in protocol["trials"]}
    correct = sum(1 for r in responses if key_map.get(r["trial_id"]) == r.get("choice"))
    latencies = [float(r["latency_ms"]) for r in responses if "latency_ms" in r]
    fatigues = [float(r["fatigue_1_to_7"]) for r in responses if "fatigue_1_to_7" in r]
    total = max(1, len(responses))
    return {
        "total_trials": len(responses),
        "accuracy_pct": round((correct / total) * 100.0, 1),
        "mean_latency_ms": round(sum(latencies) / max(1, len(latencies)), 1),
        "mean_fatigue_score": round(sum(fatigues) / max(1, len(fatigues)), 2),
    }


if __name__ == "__main__":
    print(json.dumps(create_blind_ab_protocol(), indent=2))
