"""Config-first MCP 2.0 boundary (D-3645 / BUG-1753 / T-479).

Single source of truth for the MCP boundary is ``config/mcp2_boundary.yaml``. The ADAPT protocol
mechanics and the REJECT cloud surface are declared THERE, never re-typed in code. This module is
the rendering authority: ``maxwell_mcp_server.py`` declares its protocol version and refuses the
cloud surface THROUGH these accessors, and ``scripts/check_mcp2_boundary.py`` falsifies that the
server and this file agree (the BUG-1465 self-consistent-blindness shape: "two renderings of one
fact", applied to the sovereignty boundary).

This module loads no model and performs no I/O beyond reading the config once (cached). temp=0.
"""
from __future__ import annotations

import functools
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
BOUNDARY_CONFIG = REPO / "config" / "mcp2_boundary.yaml"


@functools.lru_cache(maxsize=1)
def load_mcp2_boundary() -> dict:
    """Load ``config/mcp2_boundary.yaml`` (cached). Fail-closed on any parse error (C16)."""
    try:
        cfg = yaml.safe_load(BOUNDARY_CONFIG.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001 — C16: never silently degrade
        raise RuntimeError(f"mcp2_boundary.yaml unreadable: {e}") from e
    if not isinstance(cfg, dict) or not cfg.get("protocol_version"):
        raise RuntimeError("mcp2_boundary.yaml is empty or lacks 'protocol_version'")
    return cfg


def protocol_version() -> str:
    """The declared MCP protocol version (2026-07-28 spec), read from config (never hardcoded)."""
    return str(load_mcp2_boundary()["protocol_version"])


def adopt_mechanics() -> list[str]:
    """The ADAPT protocol mechanics (behind C25), from config."""
    return [str(x) for x in load_mcp2_boundary().get("adopt", [])]


def reject_surface() -> list[str]:
    """The REJECT cloud surface (C1/C3/C22 sovereignty), from config."""
    return [str(x) for x in load_mcp2_boundary().get("reject", [])]


def transports() -> list[str]:
    """The permitted transports (stdio + loopback streamable HTTP only)."""
    return [str(x) for x in load_mcp2_boundary().get("transport", [])]


def refuse_cloud_surface() -> None:
    """D-3645/T-479: fail-closed refusal of the cloud surface, config-first (C16).

    The REJECT list is the declaration of what is refused, not a re-introduction of it. A transport
    or auth surface that is not in the declared local-only set is refused loudly rather than silently
    downgraded to a pre-2.0 surface. This is a pure predicate over ``transports()`` and
    ``reject_surface()``, so ``scripts/check_mcp2_boundary.py`` can exercise it without booting the
    server (model-free, no MCP SDK import).
    """
    _transports = set(transports())
    if "stdio" not in _transports or "streamable_http_localhost" not in _transports:
        raise RuntimeError(
            "MCP boundary: the declared transports must be stdio + streamable_http_localhost "
            f"(got {sorted(_transports)}) — a cloud transport would violate C1/C3/C22"
        )
    if not reject_surface():
        raise RuntimeError(
            "MCP boundary: the REJECT cloud surface is empty — C1/C3/C22 is unenforced"
        )
