# CardioSynth Studio v7.0 — Architecture, Scoped FastMCP Servers & Privacy Guide

> **Non-Diagnostic & Biometric Privacy Notice:** CardioSynth Studio v7.0 is strictly for creative composition, algorithmic sound design, and educational auditory display—**not** clinical diagnosis, patient monitoring, or Software as a Medical Device (SaMD).

## 1. System Topology

```mermaid
flowchart TD
    subgraph Bio["Biological & Clinical Inputs (Open-Source / Synthetic Only)"]
        GEN["20-Tone Protein Genomics\n(KCNQ1, SCN5A, MYH7, LMNA, TTN, CVB3)"]
        ECG["10 Arrhythmias + PhysioNet WFDB\n(MIT-BIH .atr & 8 kHz EPHNOGRAM)"]
        HOL["Binary Clinical Holters\n(ISHNE 1.0 CRC-CCITT & EDF+ TALs)"]
        DCM["Open-Source Cardiac DICOM\n(CT HU/CAC, MR Cine, US Doppler, ECG Waveform)"]
        TWIN["Biophysical Digital Twins\n(openCARP CellML & SimVascular CFD)"]
    end

    subgraph MCP["4 Scoped OWASP-Sandboxed FastMCP Servers (36 Tools)"]
        S1["cardio-synth-core (10 tools)\nScores, Genomics, 25 Devices, 6-Stem WAV, 10-Gate QA"]
        S2["cardio-dicom-prep (7 tools)\nCatalog, Enhanced FG, YBR->RGB, TID 1500/5200, PS3.15"]
        S3["cardio-holter-live (11 tools)\nWFDB, ISHNE/EDF+, CPB, Vent/ETCO2, PV/FFR, 3D/4D"]
        S4["cardio-pro-stage (8 tools)\nMIDI 2.0 UMP, Link, RAVE/DDSP, SUBPAC, DMX, Showcase"]
        SBX["security_sandbox.py\nos.path.realpath() Root-Jail Containment"]
    end

    subgraph Out["Studio, Stage & Showcase Outputs"]
        WAV["6 Anti-Masked Stems + Sidechained Master WAV\n+ 25-160 Hz SUBPAC Haptic Stem"]
        SC["SuperCollider 9-Track Qt + ATK 3D FOA\n+ 10-Stem Atomic DiskOut"]
        WEB["Zero-Drift Web AudioWorklet + COOP/COEP SAB\n+ GitHub Pages Showcase Gallery"]
        STAGE["64-bit MIDI 2.0 UMP + OSC 1.0 NTP #bundle\n+ MPE RP-53 + Art-Net 4 DMX512"]
    end

    Bio --> MCP
    SBX --- S1 & S2 & S3 & S4
    MCP --> Out
```

## 2. Scoped MCP Server Inventory (36 Tools)

Keeping each FastMCP server at **7–11 tools** avoids LLM tool-routing degradation (which occurs above ~30 tools per server) while maintaining clean domain separation:

| Server | Script | Tools | Responsibility |
|---|---|---:|---|
| `cardio-synth-core` | `mcp_servers/cardio_synth_core_mcp.py` | 10 | Core cardiac score synthesis, 20-tone genomics, 25 cath-lab/OR/MCS devices, 6-stem WAV rendering, OSC/MPE/Strudel export, Salience Director, 10-gate Zwicker QA |
| `cardio-dicom-prep` | `mcp_servers/cardio_dicom_prep_mcp.py` | 7 | CC0/CC BY 4.0/MIT cardiac DICOM catalog, CT/MR/US/Waveform feature extraction, Enhanced MR/CT Functional Groups, `TID 1500/5200` SR parsing, fail-closed PS3.15 de-identification, morphing wavetables |
| `cardio-holter-live` | `mcp_servers/cardio_holter_live_mcp.py` | 11 | PhysioNet MIT-BIH/EPHNOGRAM WFDB, ISHNE 1.0 & EDF+ Holter parsing, 24h circadian & 5-act CPB symphonies, Track 9 Ventilator/Capnography, PV-Loop/Swan-Ganz/FFR, CARTO/4D Flow/17-Seg GLS, Transplant/MFCC, Pharmacology FX, Blind A/B eval |
| `cardio-pro-stage` | `mcp_servers/cardio_pro_stage_mcp.py` | 8 | 64-bit MIDI 2.0 UMP, Ableton Link, IRCAM RAVE/DDSP latent mapping, openCARP/SimVascular twin import, IEC 60601-1-8 auditory icons, 25–160 Hz SUBPAC haptic stems, Art-Net 4 DMX/WebXR, 4-axis Aesthetics QA, GitHub Showcase builder |

## 3. Security, Privacy & Psychoacoustic Guardrails

1. **OWASP Canonical Path Containment (`mcp_servers/security_sandbox.py`)**:
   Every file/directory argument is canonicalized via `os.path.realpath()` and checked against `REPO_ROOT` (`CARDIOSYNTH_WORKSPACE` / `CARDIOSYNTH_ALLOWED_DIRS`), rejecting null bytes, `..` traversal, and symlink escapes with `PermissionError`.
2. **HIPAA Safe Harbor & Biometric Anonymization**:
   `anonymize_score_biometrics()` strips source identifiers, generates non-deterministic `uuid.uuid4()` session IDs, and applies physiological timing jitter so ECG RR morphology cannot be used for biometric re-identification.
3. **Fail-Closed DICOM PS3.15 Ultrasound Redaction**:
   `deidentify_dicom_ps315()` scrubs PHI tags (`PatientName`, `PatientID`, dates, accession/institution tags), removes odd-group private tags, and raises `RuntimeError` if `US`/`SC`/`OT`/`XA` pixel banner masking is disabled.
4. **10-Gate Engineering & ISO 532-1 Psychoacoustic Floor (`scripts/psychoacoustic_qa.py`)**:
   Verifies sample frames, peak ceiling ($\le 0.985$), DC offset ($< 0.005$), RMS audibility, stereo imaging decorrelation, R-S1 electromechanical ordering, spectral centroid bounds, ISO 532-1 Zwicker loudness (sones), Daniel-Weber roughness (asper) + DIN sharpness (acum), and dynamic crest factor (dB).
