# Security, Biometric Privacy & Clinical Scope Policy

## Non-Diagnostic Scope
CardioSynth Studio is strictly an open-source **generative music synthesis, sound design, and educational auditory display** toolkit. It is **not** a medical device (SaMD), diagnostic instrument, or bedside clinical alarm replacement.

## Built-In Security & Privacy Guardrails
1. **OWASP MCP Path Sandbox**: All 4 scoped FastMCP servers canonicalize filesystem inputs via `os.path.realpath()` (`mcp_servers/security_sandbox.py`) and block directory traversal or symlink escapes.
2. **Localhost Streamable HTTP & OAuth 2.1**: `mcp_servers/streamable_http_gateway.py` binds exclusively to `127.0.0.1`, validates `Origin` headers against DNS rebinding, and supports opt-in OAuth 2.1 JWT Bearer `aud`/`exp`/`scope` verification.
3. **Fail-Closed DICOM PS3.15 & Biometric Privacy**: `deidentify_dicom_ps315` refuses unmasked Ultrasound pixel data and blacks out burned-in display banners; `anonymize_score_biometrics` uses cryptographically random `uuid4()` session identifiers (zero unkeyed deterministic hashes) and bounded timing jitter.
4. **Open-Source Data Only**: Never commit patient-identifiable DICOMs, hospital exports, or unanonymized personal wearable ECGs to this GitHub repository.
