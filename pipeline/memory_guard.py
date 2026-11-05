#!/usr/bin/env python3
"""
memory_guard.py — Prevent OMLX kernel-level wired memory leaks.

GitHub #2184: macOS jetsam kills leak wired memory → reboot-only recovery.
GitHub #702:  OMLX process memory enforcer can't prevent jetsam kills.

This module adds a pre-flight memory check to the pipeline — refuse to
run if free memory is below the safety threshold.
"""

import sys
from pathlib import Path

#: BUG-1248: the ONE home of the host's memory floor. The path is derived from THIS file (never typed), and the
#: key is read through `declared_memory_floor_gb` - so a caller that needs a stricter floor passes it EXPLICITLY and
#: is visible as an override, while every default reader answers the same number.
CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "pipeline_config.yaml"
FLOOR_KEY = "memory_floor_gb"


def declared_memory_floor_gb() -> float:
    """The declared floor, or a NAMED refusal - never a code default (BUG-1248, C12/C16).

    A missing key, an unreadable file or a non-numeric value is FAIL-CLOSED: a floor nobody declared is a floor each
    caller invents, which is exactly the state this function replaced (6 on one face, 8 on another).
    """
    try:
        import yaml
        doc = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
    except (OSError, ImportError, ValueError) as exc:
        raise SystemExit(f"FAIL-CLOSED (memory_guard): the declared memory floor cannot be read from "
                         f"{CONFIG_PATH} ({type(exc).__name__}: {exc})") from None
    value = (doc.get("resources") or {}).get(FLOOR_KEY)
    if value is None:
        raise SystemExit(f"FAIL-CLOSED (memory_guard): {CONFIG_PATH.name}#resources.{FLOOR_KEY} is absent - a "
                         f"floor nobody declared is a floor each caller invents (BUG-1248)")
    try:
        return float(value)
    except (TypeError, ValueError):
        raise SystemExit(f"FAIL-CLOSED (memory_guard): resources.{FLOOR_KEY} is not a number: {value!r}") from None


def _free_memory_gb() -> float:
    """Get available memory in GB (reclaimable, not just 'free' pages).

    D2208: Use psutil.virtual_memory().available instead of vm_stat Pages free.
    macOS keeps substantial memory in 'inactive' and 'purgeable' states that
    are instantly reclaimable. vm_stat Pages free alone (often <1 GB) causes
    false alarms when 15-20 GB is actually available. psutil.available includes
    inactive + purgeable — the correct measure for 'can OMLX allocate more?'.
    """
    try:
        import psutil
        mem = psutil.virtual_memory()
        return mem.available / (1024 ** 3)
    except ImportError:
        pass
    # Fallback: vm_stat (sum free + inactive + purgeable for macOS)
    try:
        import subprocess
        result = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5)
        if result.returncode != 0:
            return -1.0
        stats = {}
        for line in result.stdout.splitlines():
            if ":" in line:
                key, val = line.rsplit(":", 1)
                try:
                    stats[key.strip()] = int(val.strip().rstrip("."))
                except ValueError:
                    pass
        page_size = stats.get("page size of", 16384)
        free_pages = stats.get("Pages free", 0)
        inactive_pages = stats.get("Pages inactive", 0)
        purgeable_pages = stats.get("Pages purgeable", 0)
        total_reclaimable = free_pages + inactive_pages + purgeable_pages
        return (total_reclaimable * page_size) / (1024 ** 3)
    except Exception:
        return -1.0


def check_memory(min_free_gb: float | None = None, verbose: bool = True) -> bool:
    """Check if enough free memory is available for OMLX pipeline work.

    Refuses to proceed if free memory is below min_free_gb — this prevents
    macOS jetsam from killing OMLX and leaking wired memory (reboot-only fix).

    Args:
        min_free_gb: Minimum free memory in GB. None (the default) reads the
                     ONE declared home, config/pipeline_config.yaml#resources.memory_floor_gb
                     (BUG-1248); a caller passing a value is an explicit override.
        verbose: Print status to stdout.

    Returns:
        True if safe to proceed.
    """
    if min_free_gb is None:
        min_free_gb = declared_memory_floor_gb()
    free = _free_memory_gb()
    if verbose:
        print(f"  Free memory: {free:.1f} GB (need ≥{min_free_gb:.0f} GB)")

    if free < 0:
        if verbose:
            print("  ⚠️  Could not determine free memory — proceeding with caution")
        return True  # Don't block if we can't measure

    if free < min_free_gb:
        if verbose:
            print(f"  ❌ INSUFFICIENT MEMORY — {free:.1f} GB free, need ≥{min_free_gb:.0f} GB")
            print("  Risk: macOS jetsam may kill OMLX → wired memory leak → reboot required")
            print("  Action: Close applications or reboot before running pipeline")
        return False

    if verbose:
        print(f"  ✅ Memory OK ({free:.1f} GB free)")
    return True


# ── CLI ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="Check memory before pipeline run")
    p.add_argument("--min-gb", type=float, default=None,
                   help="Min free memory in GB; default reads config/pipeline_config.yaml#resources.memory_floor_gb")
    args = p.parse_args()
    ok = check_memory(min_free_gb=args.min_gb, verbose=True)
    sys.exit(0 if ok else 1)
