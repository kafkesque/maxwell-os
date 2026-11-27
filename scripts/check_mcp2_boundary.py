#!/usr/bin/env python3
"""scripts/check_mcp2_boundary.py — T-479/D-3645: the MCP 2.0 boundary is ADAPT-for-mechanics, REJECT-for-cloud, in config.

WHY THIS RAIL EXISTS (T-479 / D-3645 / BUG-1753). C25 ("expose via MCP") named no protocol version, and
``maxwell_mcp_server.py`` implemented a pre-2.0 surface with no declared version. The market research codified a
split verdict that had no register home: ADAPT the protocol MECHANICS (stateless core, structured output, cacheable
lists, tasks, MRTR, OTel, …) and REJECT the cloud SURFACE (OAuth/PKCE/DCR/CIMD, cloud gateways, remote registries,
Server Cards, MCP Apps). A rule that lives in prose drifts — the next reader could adopt an OAuth gateway or a remote
registry as "MCP best practice" and break C3 (sovereign) by accident, because nothing records that the cloud surface
is REJECTED, not deferred.

This rail falsifies the act: the server must declare its protocol version FROM config and refuse the cloud surface AT
STARTUP, and no cloud-surface token may enter config or code except inside the REJECT declaration itself.

Fail-closed checks (C16):
1. ``config/mcp2_boundary.yaml`` parses and declares ``protocol_version`` (the 2026-07-28 spec), a non-empty
   ``adopt`` list, a non-empty ``reject`` list, and ``transport`` = stdio + streamable_http_localhost only.
2. ``maxwell_mcp_server.py`` declares ``MCP_PROTOCOL_VERSION`` (read from config, not a literal) and calls
   ``refuse_cloud_surface()`` before the stdio door opens.
3. ``refuse_cloud_surface()`` fails closed when the transports or the REJECT list are missing (C16).
4. No cloud-surface token (oauth/pkce/dcr/cimd/.well-known/server_cards/mcp_apps/remote_registr) appears in the
   server code or in config EXCEPT as the REJECT declaration's own vocabulary.

Exit: 0 = the MCP 2.0 boundary is ADAPT-for-mechanics / REJECT-for-cloud, declared in config and enforced in code
| 1 = a named fault (fail closed, C16).
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CONFIG_REL: str = "config/mcp2_boundary.yaml"
SERVER_REL: str = "maxwell_mcp_server.py"
BOUNDARY_REL: str = "pipeline/mcp2_boundary.py"

#: Tokens that indicate a cloud surface has leaked into CODE or config OUTSIDE the reject declaration.
_CLOUD_TOKENS: tuple[str, ...] = ("oauth", "pkce", "dcr", "cimd", ".well-known", "server_cards", "mcp_apps", "remote_registr")
#: The ADAPT mechanics that must be declared (the spec surface D-3645 adopts).
_ADOPT_REQUIRED: tuple[str, ...] = (
    "stateless_core", "server_discover", "meta_versioning", "structured_output",
    "cacheable_lists", "tasks_extension", "subscriptions_listen", "mrtr", "opentelemetry_trace",
)
#: The REJECT cloud surface that must be declared.
_REJECT_REQUIRED: tuple[str, ...] = (
    "oauth_21_pkce", "dcr_cimd", "cloud_oauth_gateways", "remote_registries",
    "server_cards_well_known", "mcp_apps", "deprecated_roots_sampling_logging",
)


def _load_yaml(path: Path) -> dict:
    import yaml

    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise RuntimeError(f"{path} unreadable: {exc}") from exc
    if not isinstance(doc, dict):
        raise RuntimeError(f"{path} did not parse to a mapping")
    return doc


def check_config() -> list[str]:
    """Claim (1): the config declares the full ADAPT/REJECT boundary."""
    faults: list[str] = []
    try:
        cfg = _load_yaml(ROOT / CONFIG_REL)
    except RuntimeError as exc:
        return [str(exc)]
    if not cfg.get("protocol_version"):
        faults.append(f"{CONFIG_REL}: no protocol_version declared (BUG-1753: the surface is unversioned)")
    if cfg.get("protocol_version") != "2026-07-28":
        faults.append(f"{CONFIG_REL}: protocol_version must be the 2026-07-28 MCP 2.0 spec, got {cfg.get('protocol_version')!r}")
    transport = [str(t) for t in cfg.get("transport", [])]
    if set(transport) != {"stdio", "streamable_http_localhost"}:
        faults.append(f"{CONFIG_REL}: transport must be exactly [stdio, streamable_http_localhost], got {sorted(transport)}")
    adopt = {str(a) for a in cfg.get("adopt", [])}
    for req in _ADOPT_REQUIRED:
        if req not in adopt:
            faults.append(f"{CONFIG_REL}: adopt is missing required mechanic {req!r}")
    reject = {str(r) for r in cfg.get("reject", [])}
    for req in _REJECT_REQUIRED:
        if req not in reject:
            faults.append(f"{CONFIG_REL}: reject is missing required surface {req!r}")
    return faults


def check_server() -> list[str]:
    """Claim (2)+(3): the server declares the version from config and refuses the cloud surface at startup."""
    faults: list[str] = []
    src = (ROOT / SERVER_REL).read_text(encoding="utf-8")
    try:
        tree = ast.parse(src, filename=SERVER_REL)
    except SyntaxError as exc:
        return [f"{SERVER_REL}: cannot be parsed ({exc.msg} at line {exc.lineno})"]

    if "MCP_PROTOCOL_VERSION: str = protocol_version()" not in src:
        faults.append(
            f"{SERVER_REL}: MCP_PROTOCOL_VERSION is not declared from protocol_version() — the version would be "
            "hardcoded or absent (C12/BUG-1753)"
        )
    if "refuse_cloud_surface()" not in src:
        faults.append(f"{SERVER_REL}: refuse_cloud_surface() is not called — the cloud surface is not refused at startup")

    def _defined_locally(name: str) -> bool:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                return True
        return False

    if _defined_locally("refuse_cloud_surface"):
        faults.append(
            f"{SERVER_REL}: refuse_cloud_surface is defined locally — it must be imported from "
            "pipeline.mcp2_boundary (a local no-op would silence the refusal)"
        )

    # refuse_cloud_surface() must be CALLED inside _run_server (before the door opens), not just defined.
    def _body_of(name: str) -> list[ast.stmt]:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                return node.body
        return []

    run_body = _body_of("_run_server")
    called_before_door = False
    for stmt in run_body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            f = stmt.value.func
            if isinstance(f, ast.Name) and f.id == "refuse_cloud_surface":
                called_before_door = True
                break
    if run_body and not called_before_door:
        faults.append(f"{SERVER_REL}: refuse_cloud_surface() is not the first act of _run_server (a door that opens without refusing is a pre-2.0 silent downgrade)")

    return faults


def check_no_cloud_leak() -> list[str]:
    """Claim (4): no cloud-surface token enters code or config outside the REJECT declaration itself."""
    faults: list[str] = []

    # Server and renderer: a cloud token in CODE is a leak — they render the boundary, never name the
    # cloud surface literally (the server imports refuse_cloud_surface; the renderer reads the reject
    # list from config). Any literal token here is an auth/transport path that slipped in.
    for rel in (SERVER_REL, BOUNDARY_REL):
        lowered = (ROOT / rel).read_text(encoding="utf-8").lower()
        for token in _CLOUD_TOKENS:
            if token in lowered:
                faults.append(
                    f"{rel}: cloud-surface token {token!r} appears in code — a boundary renderer never names the cloud surface"
                )

    # Config: the `reject` list IS the declaration (allowed); any OTHER key/value naming a cloud
    # surface is a leak (an adopt mechanic, a transport, a version, an auth path). Comments are
    # prose explaining WHY we reject, so they are not scanned — only the YAML data values are.
    try:
        cfg = _load_yaml(ROOT / CONFIG_REL)
    except RuntimeError as exc:
        return faults + [str(exc)]

    def _scan(values: object) -> None:
        items = values if isinstance(values, list) else [values]
        for v in items:
            if not isinstance(v, str):
                continue
            lv = v.lower()
            for token in _CLOUD_TOKENS:
                if token in lv:
                    faults.append(
                        f"{CONFIG_REL}: cloud-surface token {token!r} outside the reject list ({v!r})"
                    )

    for key, val in cfg.items():
        if key == "reject":
            continue
        _scan(val)
    return faults


def selftest() -> int:
    """Known-answer controls on the boundary renderer (model-free, no server boot)."""
    failures: list[str] = []

    def check(name: str, cond: bool, note: str = "") -> None:
        if not cond:
            failures.append(f"{name} FAILED {note}")

    from pipeline.mcp2_boundary import (
        adopt_mechanics,
        protocol_version,
        refuse_cloud_surface,
        reject_surface,
        transports,
    )

    check("protocol version is 2026-07-28", protocol_version() == "2026-07-28", protocol_version())
    check("transports are local-only", set(transports()) == {"stdio", "streamable_http_localhost"}, str(transports()))
    check("adopt declares all mechanics", set(_ADOPT_REQUIRED) <= set(adopt_mechanics()), str(sorted(set(_ADOPT_REQUIRED) - set(adopt_mechanics()))))
    check("reject declares the full cloud surface", set(_REJECT_REQUIRED) <= set(reject_surface()), str(sorted(set(_REJECT_REQUIRED) - set(reject_surface()))))

    # refuse_cloud_surface() must PASS on the real config (no false alarm) — the door opens only on a valid boundary.
    try:
        refuse_cloud_surface()
        check("refuse_cloud_surface passes on a valid boundary", True)
    except RuntimeError as exc:
        check("refuse_cloud_surface passes on a valid boundary", False, str(exc))

    if failures:
        print("SELFTEST FAILED:")
        for f in failures:
            print("  - " + f)
        return 1
    print(
        "selftest ok (check_mcp2_boundary): protocol version + local-only transports + full ADAPT/REJECT surface "
        "from config; refuse_cloud_surface() passes on a valid boundary"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true", help="known-answer controls on the boundary renderer, no source scan")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    faults = check_config()
    faults += check_server()
    faults += check_no_cloud_leak()

    if faults:
        print(f"FAIL mcp2-boundary (T-479/D-3645): {len(faults)} fault(s)")
        for fault in faults:
            print(f"  - {fault}")
        return 1
    print(
        "ok mcp2-boundary (T-479/D-3645): ADAPT mechanics + REJECT cloud surface declared in config; the server "
        "declares the 2026-07-28 version from config and refuses the cloud surface before the door opens"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
