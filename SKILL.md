---
name: cardio-rhythm-synth-orchestrator
description: Architect, compose, harden, audit, and publish a 9-track multimodal cardiac, cardiothoracic, genomic, open-source DICOM, neural (RAVE/DDSP), DAW (MIDI 2.0/Link/CLAP/Faust), stage (Art-Net DMX/Hydra/WebXR/SUBPAC haptics), and GitHub-ready generative music studio via 4 scoped OWASP-sandboxed FastMCP servers (36 tools), SuperCollider Qt + ATK 3D + 10-stem DiskOut, Web AudioWorklet + COOP/COEP SAB, and Antigravity IDE Orchestrator (Neon High).
---

# cardio-rhythm-synth-orchestrator (v7.0 — Complete GitHub Showcase Edition)

Use this skill whenever composing, synthesizing, auditing, or publishing physiological/cardiac generative music, extracting open-source cardiac DICOM features, parsing clinical Holter binaries (ISHNE 1.0 / EDF+) or PhysioNet WFDB traces, or orchestrating the 4 scoped CardioSynth FastMCP servers.

## Scoped 4-Server MCP Architecture (36 Tools Total, Max 11 Per Server)
All local MCP servers enforce OWASP `os.path.realpath()` root-jail path sandboxing (`mcp_servers/security_sandbox.py`) and pure JSON-RPC 2.0 stdio framing (`FASTMCP_SHOW_SERVER_BANNER=false`):

1. **`cardio-synth-core` (10 tools)** — `mcp_servers/cardio_synth_core_mcp.py`
   - `list_cardiac_rhythm_presets`, `generate_cardiac_score_events`, `synthesize_cardiac_stems_wav`, `export_osc_mpe_bundle`, `export_strudel_and_tonejs_patch`, `generate_multi_piece_suite`, `encode_genomic_strain_blueprint`, `synthesize_cardiac_device_sfx`, `compute_salience_director_mix`, `audit_cardiac_music_quality`.
2. **`cardio-dicom-prep` (7 tools)** — `mcp_servers/cardio_dicom_prep_mcp.py`
   - `list_opensource_cardiac_dicom_catalog`, `extract_dicom_cardiac_features`, `extract_dicom_sr_measurements`, `deidentify_cardiac_dicom_ps315`, `synthesize_dicom_wavetable_wav`, `query_idc_open_dicom_collection`, `import_deepcac2_cac_report`.
3. **`cardio-holter-live` (11 tools)** — `mcp_servers/cardio_holter_live_mcp.py`
   - `ingest_physionet_wfdb_record`, `ingest_physionet_or_csv_rr`, `parse_clinical_holter_binary`, `generate_holter_circadian_symphony`, `generate_cpb_surgical_symphony`, `synthesize_ventilator_capnography_track`, `generate_invasive_hemodynamics`, `generate_spatial_3d_4d_cardiac_map`, `generate_unique_cardiac_physiology`, `apply_pharmacology_fx_bolus`, `create_psychoacoustic_ab_evaluation`.
4. **`cardio-pro-stage` (8 tools)** — `mcp_servers/cardio_pro_stage_mcp.py`
   - `encode_midi2_ump_events`, `import_biophysical_twin_trace`, `synthesize_iec_auditory_icon`, `map_neural_rave_ddsp_and_link`, `render_haptic_subpac_stem`, `generate_stage_visuals_and_dmx`, `score_generative_aesthetics`, `build_github_showcase_piece`.

## Progressive Reference Specifications
Consult these specifications on demand for exact signal equations, binary layouts, and privacy guardrails:
- [Antigravity Neon Master Prompt](./references/antigravity_neon_master_prompt.md) — Gated orchestration runbook for composing & publishing new pieces.
- [Cardiac Signal Mapping Spec (v2.1)](./references/cardiac_mapping_spec.md) — Doppler shift $f_d$, Reynolds Filter $Q(Re)$, MIT-BIH `.atr` & 8 kHz EPHNOGRAM Hilbert `S1`/`S2`, 6-track anti-masking bands.
- [Genomics, Devices & 24h Holter Spec (v3.0)](./references/genomic_devices_holter_spec.md) — 4-timescale biological hierarchy, 20-tone protein scale, Track 7/8 procedural device synthesis.
- [Cardiothoracic, Spatial & Privacy Spec (v4.0)](./references/v4_cardiothoracic_and_privacy_spec.md) — Unified 9-track studio, CPB 5-act arc, PV-loop/Swan-Ganz/FFR, CARTO/4D Flow/17-Seg GLS, ISHNE 1.0/EDF+ Holters, Polar H10 BLE/LSL, HIPAA `uuid4()` anonymizer.
- [Open-Source Cardiac DICOM Catalog & PS3.15 Spec (v5.0)](./references/opensource_dicom_catalog_and_spec.md) — License-audited CC0/CC BY 4.0/MIT DICOM catalog, proprietary exclusions, fail-closed PS3.15 US banner redaction.
- [OSC 1.0, MPE RP-53 & DiskOut Protocol Reference](./references/osc_mpe_protocol_reference.md) — 4-byte-aligned OSC address table (`127.0.0.1:57120`), MPE Channels 2–15, atomic `s.makeBundle` stem recording.

## Publishing a New Piece Created in Antigravity to GitHub
1. Encode genomic blueprint via `encode_genomic_strain_blueprint` (`cardio-synth-core`).
2. Compose, render, and audit via `build_github_showcase_piece` (`cardio-pro-stage`), verifying `audit_10_gates.passed == true` (10/10 gates) and `aesthetics_4axis.is_outlier == false`.
3. Wire the piece card into `web/showcase.html` and `README.md`, preserving the non-diagnostic creative/educational disclaimer.
4. Run `pytest -v tests/`, `ruff check scripts mcp_servers tests --ignore E501,E402,E701,E702`, and `bandit -r scripts mcp_servers -ll -q`.
5. Commit and push to `main`; `.github/workflows/ci.yml` verifies and emits a CycloneDX SBOM while `.github/workflows/pages.yml` publishes `web/showcase.html` live to GitHub Pages.
