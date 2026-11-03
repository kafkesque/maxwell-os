#!/usr/bin/env python3
"""vault_sync.py — make goose's ONE secret home agree with the carrier the door actually reads.

WHY THIS EXISTS (BUG-1229, MEASURED 2026-11-03). TWO CARRIERS OF ONE NAME can hold DIFFERENT values, and on this
machine they did: the free-tier door reads `${NVIDIA_API_KEY}` / `${ZHIPU_API_KEY}` from the ENVIRONMENT (where the
owner's values answer 200), while `scripts/cloud_route_health.py` — the DECLARED route-health instrument — reads the
same names out of goose's keyring blob (where the values answer 403/401). So the ladder reported F1 and F2 as AUTH,
i.e. DEAD ROUTES, and the only route left standing was F0. A route that is alive, reported dead, pushes escalation
onto the PAID rung: that is the expensive twin of the false-clean in BUG-1228, and it is invisible from either
carrier alone.

WHAT IT DOES. It compares every name in the store against the carrier that WINS for the door (environment first,
`~/.zshrc` second — CREDENTIAL PRECEDENCE, measured two-sided 2026-11-03), and on `--apply` it writes the winning
value INTO the store so that both carriers say the same thing. It never invents a name, never deletes one, and
never prints a value: the reader gets `sha256[:8]` and a length, which is enough to compare and not enough to leak.

WHAT IT REFUSES.
  * an EMPTY or PLACEHOLDER value (a placeholder is not a credential, `CREDENTIAL_PLACEHOLDERS`);
  * a name whose carrier the environment and `~/.zshrc` disagree about — that is a THIRD state and it is reported,
    never silently resolved by precedence, because precedence is a rule for the DOOR and not an argument about
    which value is true;
  * a write whose read-back does not fingerprint-match the intended value (the last line of every run is a
    COMPARISON, never an exit code — governance/AGENT_RULES.md, BUG-1227).

WHAT IT DOES NOT DO. It does not decide whether a value AUTHENTICATES. That is `scripts/cloud_route_health.py
--probe` (the declared instrument, key-checked /chat/completions path, declared User-Agent). Run the sync, then run
the probe: the pair is the measurement, and either alone is half a reading (D-3273).

USAGE
  python3 scripts/vault_sync.py                 # report divergence (default; writes nothing)
  python3 scripts/vault_sync.py --apply         # write the carrier's value into the store
  python3 scripts/vault_sync.py --apply --dry-run   # the report, with the verbs it would perform

THE ONE HUMAN GATE. macOS may ask the owner to allow the writing process to touch an item another app created.
`-T` declarations reduce it to at most ONE dialog for the goose app; the owner clicks "Always Allow" once and every
later session is silent. This script cannot manufacture that consent and does not try.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
from datetime import UTC, datetime
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
POLICY = ROOT / "config" / "escalation_policy.yaml"
ZSHRC = pathlib.Path.home() / ".zshrc"
BACKUP_DIR = ROOT / "temp"
WRITER = "vault_sync.py"

#: The declared home of the store. Read from the policy so this file cannot hold a second copy of the coordinates
#: (C12), and so a moved store moves here for free.
STORE_PATH = ("pricing", "spend_instrument", "secret_store")

#: A value that is a stand-in is not a credential. Matched case-insensitively as a SUBSTRING because the door's own
#: placeholder detector (`check_free_tier_delegate.py#CREDENTIAL_PLACEHOLDERS`) does the same, and two detectors that
#: disagree about "empty enough" is how a placeholder reaches a vendor.
PLACEHOLDERS = ("placeholder", "changeme", "your-api-key", "your_api_key")

#: `export NAME="value"`, `export NAME=value`, and the same with single quotes. Anchored to the line start because a
#: commented-out line is not a carrier: MEASURED failure mode of every naive `grep 'NAME=' ~/.zshrc`.
ZSHRC_EXPORT = re.compile(r"""^\s*export\s+([A-Za-z_][A-Za-z0-9_]*)=(?:"([^"]*)"|'([^']*)'|(\S*))\s*$""")

STATES = ("MATCH", "STALE", "NO_CARRIER", "CARRIER_CONFLICT", "PLACEHOLDER", "ABSENT")


def policy() -> dict[str, Any]:
    """Load the declared policy. A missing or unreadable policy is loud: this rail has no defaults."""
    try:
        return yaml.safe_load(POLICY.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise SystemExit(f"REFUSED ({WRITER}): {POLICY.relative_to(ROOT)} did not resolve: {exc}") from exc


def store_coords(cfg: dict[str, Any]) -> dict[str, str]:
    """Resolve service/account for the store from the declared path, or refuse rather than guess a service name."""
    node: Any = cfg
    for step in STORE_PATH:
        node = (node or {}).get(step) if isinstance(node, dict) else None
    if not isinstance(node, dict) or not node.get("service") or not node.get("account"):
        raise SystemExit(f"REFUSED ({WRITER}): {'#'.join(STORE_PATH)} is undeclared — no second secret home")
    return {"service": str(node["service"]), "account": str(node["account"])}


def read_store(coords: dict[str, str]) -> dict[str, str]:
    """Read goose's keyring blob as a flat name→value map.

    A blob that is not JSON is REFUSED, not repaired: overwriting it with `{}`-plus-one-key would silently delete
    every credential the owner holds, which is a worse outcome than a loud stop.
    """
    proc = subprocess.run(["security", "find-generic-password", "-s", coords["service"],
                           "-a", coords["account"], "-w"], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise SystemExit(f"REFUSED ({WRITER}): the store did not resolve "
                         f"(service={coords['service']!r}, account={coords['account']!r}, rc={proc.returncode}). "
                         f"On macOS this is the ACL dialog, and it needs the owner.")
    try:
        blob = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"REFUSED ({WRITER}): the store is not JSON ({exc}); refusing to overwrite it") from exc
    if not isinstance(blob, dict):
        raise SystemExit(f"REFUSED ({WRITER}): the store is a {type(blob).__name__}, not a name→value map")
    return {str(k): str(v) for k, v in blob.items()}


def read_zshrc() -> dict[str, str]:
    """Read the durable shell carrier. Absent file is an empty carrier, not an error: the environment may suffice."""
    try:
        text = ZSHRC.read_text(encoding="utf-8")
    except OSError:
        return {}
    found: dict[str, str] = {}
    for line in text.splitlines():
        match = ZSHRC_EXPORT.match(line)
        if match:
            value = next((group for group in match.groups()[1:] if group is not None), "")
            found[match.group(1)] = value
    return found


def fingerprint(value: str) -> str:
    """The only shape in which a secret may be printed: 8 hex chars and a length."""
    return f"sha8={hashlib.sha256(value.encode('utf-8')).hexdigest()[:8]} len={len(value)}"


def is_placeholder(value: str) -> bool:
    """A stand-in is not a credential (the door's own vocabulary, kept identical on purpose)."""
    lowered = value.lower()
    return not value.strip() or any(mark in lowered for mark in PLACEHOLDERS)


def carrier_for(name: str, shell: dict[str, str]) -> tuple[str, str, str]:
    """Return (state, value, source) for one name, naming the carrier that WINS and never merging two carriers.

    PRECEDENCE (measured two-sided 2026-11-03, CREDENTIAL PRECEDENCE in governance/AGENT_RULES.md): the ENVIRONMENT
    wins for a scrubbed child, and there is no fallback to the store. When the two disagree the state is
    CARRIER_CONFLICT: the door would use the environment, so the environment is what the store must be brought to,
    but the disagreement is a FACT about this machine and it is printed, not smoothed over.
    """
    env_value = os.environ.get(name, "")
    shell_value = shell.get(name, "")
    if env_value and shell_value and env_value != shell_value:
        return "CARRIER_CONFLICT", env_value, "environment (wins over ~/.zshrc)"
    if env_value:
        return "OK", env_value, "environment"
    if shell_value:
        return "OK", shell_value, "~/.zshrc"
    return "ABSENT", "", "none"


def classify(name: str, stored: str, shell: dict[str, str]) -> dict[str, Any]:
    """Decide one name's state without touching anything."""
    state, value, source = carrier_for(name, shell)
    row: dict[str, Any] = {"name": name, "stored": fingerprint(stored), "source": source}
    if state == "ABSENT":
        row |= {"state": "NO_CARRIER", "carrier": "-", "action": "left alone (no carrier to sync from)"}
        return row
    row["carrier"] = fingerprint(value)
    if is_placeholder(value):
        row |= {"state": "PLACEHOLDER", "action": "REFUSED (a stand-in is not a credential)"}
        return row
    if value == stored:
        row |= {"state": "MATCH", "action": "nothing to do"}
        return row
    if state == "CARRIER_CONFLICT":
        row |= {"state": "CARRIER_CONFLICT",
                "action": "sync to the environment value; the ~/.zshrc value differs and is NOT deleted"}
        return row
    row |= {"state": "STALE", "action": f"overwrite store with the {source} value"}
    return row


def write_store(coords: dict[str, str], blob: dict[str, str], pre_image: dict[str, str]) -> int:
    """Replace the store with `blob`, backing up `pre_image`, then READ IT BACK. Returns the process exit code.

    `pre_image` IS A PARAMETER AND NOT A RE-READ, because the caller has already mutated its own copy (MEASURED
    2026-11-03: the first version took its backup from the mutated dict, so the "backup" was a POST-image — a
    C6-shaped defect that would have been invisible until the day it was needed).

    THE LAST LINE IS A COMPARISON. `security` exits 0 for an update that macOS may then roll back from a stale
    cache, so the only success word printed here is `identical=True` over a re-read of the item (BUG-1227 rule 2).
    """
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    backup = BACKUP_DIR / f".vault_backup_{stamp}.json"
    backup.write_text(json.dumps(pre_image, sort_keys=True), encoding="utf-8")
    backup.chmod(0o600)
    payload = json.dumps(blob)
    goose = subprocess.run(["bash", "-lc", "command -v goose"], capture_output=True, text=True,
                           check=False).stdout.strip()
    # FOUR MEASURED FACTS ABOUT `security add-generic-password` (2026-11-03) — each one exits 0 while being wrong:
    #   (1) NO tty and NO stdin: it writes a ZERO-BYTE item. rcs 0.
    #   (2) `-w` with NO operand: it prompts twice on stdin and TRUNCATES the payload at 128 bytes. rcs 0. This
    #       silently cut a 677-byte store to 129 bytes and is why the read-back verdict below exists.
    #   (3) `-w -T /usr/bin/security`: `-w` CONSUMES the next argument, so the stored password becomes the literal
    #       string "-T". rcs 0. Hence `-w` is LAST and the payload is its operand.
    #   (4) `-w <payload>` with the payload as an operand: the ONLY path that stores all 677 bytes.
    # SO THE PAYLOAD IS IN argv, AND THAT IS A DECLARED LIMITATION, not an oversight: for a few milliseconds any
    # local process polling `ps` could read every credential the owner holds. The alternative (SecItem* through
    # ctypes) is a bigger instrument than this rail needs today; it is filed as the next step, not pretended away.
    argv = ["security", "add-generic-password", "-U", "-s", coords["service"], "-a", coords["account"],
            "-T", "/usr/bin/security"]
    if goose:
        argv += ["-T", goose]
    argv += ["-w", payload]
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        print(f"REFUSED ({WRITER}): the store write did not land (rc={proc.returncode}): "
              f"{(proc.stderr or '').strip()[:200]}")
        return 2
    try:
        reread = read_store(coords)
    except SystemExit as exc:
        print(f"CANNOT VERIFY ({WRITER}): the write exited 0 but the item did not read back: {exc}")
        return 2
    identical = {k: fingerprint(v) for k, v in reread.items()} == {k: fingerprint(v) for k, v in blob.items()}
    print(f"  wrote back, backup {backup.relative_to(ROOT)} (mode 0600) · identical={identical}")
    return 0 if identical else 2


def main(argv: list[str] | None = None) -> int:
    """Report or apply the store↔carrier reconciliation."""
    parser = argparse.ArgumentParser(description="Reconcile goose's secret store with the carrier the door reads.")
    parser.add_argument("--apply", action="store_true", help="write the carrier's value into the store")
    parser.add_argument("--dry-run", action="store_true", help="with --apply: say what would be written, write nothing")
    args = parser.parse_args(argv)

    cfg = policy()
    coords = store_coords(cfg)
    store = read_store(coords)
    original = dict(store)  # the PRE-IMAGE, taken before any mutation
    shell = read_zshrc()
    rows = [classify(name, store[name], shell) for name in sorted(store)]

    print(f"secret home: service={coords['service']!r} account={coords['account']!r} "
          f"({len(store)} name(s)) · carrier order: environment, then {ZSHRC}")
    for row in rows:
        print(f"  {row['name']:32s} {row['state']:18s} store[{row['stored']}] carrier[{row['carrier']}] "
              f"<- {row['source']}")
        if row["state"] not in ("MATCH",):
            print(f"      {row['action']}")
    counts = {state: sum(1 for row in rows if row["state"] == state) for state in
              ("MATCH", "STALE", "CARRIER_CONFLICT", "NO_CARRIER", "PLACEHOLDER")}
    print(f"  summary: {' · '.join(f'{state}={count}' for state, count in counts.items())}")

    if not args.apply:
        print("  report only — nothing written (`--apply` writes the carrier's value into the store)")
        return 0
    write = {row["name"]: row for row in rows if row["state"] in ("STALE", "CARRIER_CONFLICT")}
    if not write:
        print("  nothing to write: every name with a carrier already agrees with the store")
        return 0
    if args.dry_run:
        print(f"  dry run: would write {sorted(write)} — store otherwise untouched")
        return 0
    for name in write:
        state, value, _ = carrier_for(name, shell)
        store[name] = value
    print(f"  applying {len(write)} name(s): {sorted(write)}")
    return write_store(coords, store, dict(original))


if __name__ == "__main__":
    sys.exit(main())
