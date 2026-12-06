"""
CardioSynth v6.0 — OWASP MCP Security Sandbox (Canonical realpath Root-Jail)
============================================================================
Every filesystem path received by any FastMCP tool is treated as untrusted input.
Resolves symlinks and relative segments (`..`) via os.path.realpath() and enforces
strict containment inside approved workspace directories before any read/write.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_ALLOWED_ROOTS: tuple[Path, ...] = (
    REPO_ROOT,
    Path(os.environ.get("CARDIOSYNTH_WORKSPACE", str(REPO_ROOT))).resolve(),
)


def get_allowed_roots(extra_roots: list[Path] | None = None) -> list[Path]:
    """Return canonical allowed root directories (honoring CARDIOSYNTH_ALLOWED_DIRS env)."""
    roots: list[Path] = [Path(os.path.realpath(str(r))) for r in DEFAULT_ALLOWED_ROOTS]
    env_dirs = os.environ.get("CARDIOSYNTH_ALLOWED_DIRS", "").strip()
    if env_dirs:
        for item in env_dirs.split(os.pathsep):
            if item.strip():
                roots.append(Path(os.path.realpath(item.strip())))
    if extra_roots:
        for r in extra_roots:
            roots.append(Path(os.path.realpath(str(r))))
    # Deduplicate preserving order
    seen: set[str] = set()
    uniq: list[Path] = []
    for r in roots:
        s = str(r)
        if s not in seen:
            seen.add(s)
            uniq.append(r)
    return uniq


def safe_resolve_path(
    user_path: str | Path,
    *,
    must_exist: bool = False,
    allow_temp: bool = True,
    extra_roots: list[Path] | None = None,
) -> Path:
    """
    Canonicalize `user_path` using os.path.realpath() and verify it resides inside
    an allowed workspace root (or system temp dir when allow_temp=True for tests/exports).
    Raises PermissionError on any path-traversal or symlink escape attempt.
    """
    import tempfile

    if not user_path or "\x00" in str(user_path):
        raise PermissionError("Invalid or null-byte path rejected by MCP sandbox.")

    raw_p = Path(user_path)
    if not raw_p.is_absolute():
        raw_p = REPO_ROOT / raw_p
    resolved = Path(os.path.realpath(str(raw_p)))

    allowed = get_allowed_roots(extra_roots)
    if allow_temp:
        allowed.append(Path(os.path.realpath(tempfile.gettempdir())))

    if not any(resolved == root or resolved.is_relative_to(root) for root in allowed):
        raise PermissionError(
            f"MCP Sandbox Blocked Path Traversal: '{user_path}' resolves outside allowed roots."
        )
    if must_exist and not resolved.exists():
        raise FileNotFoundError(f"Path not found inside allowed workspace: {resolved.name}")
    return resolved


def attach_tools_compat(mcp_server: object, registered_tools: list[object]) -> None:
    """Attach `.tools` list on FastMCP >=3.0/4.x instances for synchronous introspection."""
    if not hasattr(mcp_server, "tools"):
        setattr(mcp_server, "tools", list(registered_tools))
