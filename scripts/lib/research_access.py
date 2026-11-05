#!/usr/bin/env python3
"""research_access.py - WHAT A DOOR'S DECLARATION SAYS ABOUT ACCESS: which header its key becomes, and whether its
declared quota allows one more question (D-3337, D-3341).

WHY THIS MODULE EXISTS, AND WHY IT IS NOT IN THE TRANSPORT. D-3337 made rung B re-enter through a keyed API "declared
`access: api`, `auth: key`, with its quota written beside it, and its key read from `.env`". Every one of those three
clauses is a DECLARATION fact - it is read from `config/research_sources.yaml`, never from an environment variable a
caller happens to export - so it belongs to the register's reader, not to `pipeline/acquisition/net.py` (which stays
the lane's ONE socket and knows nothing about vendors). Two vendors spell the same fact differently: Brave wants the
token raw in `X-Subscription-Token`, an OpenAI-shaped API wants `Authorization: Bearer`. A header name typed into a
transport is a second home for a vendor's API - the day the vendor rotates it, the code is the only thing that knows
(C12). So the HEADER NAME and the FORMAT are declared per door, beside the key's own variable name, and this module
joins them.

WHAT THIS MODULE REFUSES, AND WHY EACH REFUSAL IS A MEASURED ONE.
  * a door that names a key but no `auth_header` (or names `auth` with a scheme outside {none, env});
  * a door that declares a `quota` without `limit`, `period` and `unit` - a budget missing a term is not a budget;
  * a METERED CALL WITH NO LEDGER - if the register says this door is metered and the register's declared home for
    the call ledger is absent, the call is refused rather than spent unrecorded, because a quota nobody counts is a
    quota that silently ends the month early;
  * `period` outside the declared vocabulary - a "month" spelled `30d` is a different window.

THE ONE READING THAT SHAPED THIS FILE (MEASURED 2026-11-05, the sitting the key arrived). `api.search.brave.com`
answers `X-RateLimit-Limit: 50, 0` and `X-RateLimit-Remaining: 49, 0` - i.e. 50 requests/second and a MONTHLY figure
of ZERO, held constant across three back-to-back calls and unchanged after a fourth. Read as a budget it says "no
monthly allowance left", and a limiter built on that header would refuse every call forever while the door was in
fact answering 5/5. So THE HEADER IS A READING AND THE CONFIG IS THE BUDGET: `quota.limit` is declared by the owner's
plan, this module counts what WE spent from our own ledger, and the header reading is recorded in the register
beside the declaration with its own date - so a later reader can see both numbers and know which one is the budget
(D-3273: nothing may claim more than its instrument measures).

WHAT THIS IS NOT. It is not a rate limiter for wall-clock: `search` asks one query per door per run, and the measured
per-second allowance is 50, which is why no pacing is declared (a sleep between two calls per sitting would be
theatre). It never logs, prints or stores a key, and `key_of` returns "" so the CALLER's fail-closed message is in
charge (D-2646). It never reads `.env` itself: `scripts/lib/operator_env.py` is the ONE resolution order (flag,
environment, repo file) and this module calls it.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
#: The door (`scripts/research_ref.py`) puts the REPO on the path and imports this module as `scripts.lib.*`. A
#: `--selftest` run is its own entry point and needs the same root, so the bootstrap is here rather than in a caller:
#: a module whose controls only run under one importer is a module whose controls nobody runs (BUG-492).
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib import (  # noqa: E402 - the path bootstrap above is the one home
    operator_env,
    write_guard,
)

WRITER = "scripts/lib/research_access.py"
ACQ_CONFIG = ROOT / "config" / "acquisition.yaml"

#: The closed vocabulary of an `auth:` cell. `none` is a door anyone may ask; `env:NAME` is a key the operator
#: supplies (C22: local-first, API opt-in EXPLICIT). A scheme not listed here is refused by name.
AUTH_SCHEMES = ("none", "env")
#: How the key is presented. `raw` = the token verbatim in the declared header; `bearer` = `Bearer <token>`.
AUTH_FORMATS = ("raw", "bearer")
#: The quota windows this module can open. A period must be one of these or the declaration is refused.
PERIODS = ("hour", "day", "month")


def declared_auth(block: dict[str, Any]) -> tuple[str, str]:
    """The `(scheme, name)` a door's `auth:` cell declares - refused, never defaulted (C12/C16).

    An ABSENT `auth:` cell means `none`, because the register has always spelled a keyless door by leaving the cell
    out and inventing a required cell now would refuse every door that already works. A PRESENT cell that this module
    cannot parse is a different matter and stops the run: guessing what `auth: apikey` meant is how a door ends up
    quoting a vendor's scheme the register never agreed to.
    """
    if "auth" not in block:
        return "none", ""
    raw = block.get("auth")
    if raw is None:
        return "none", ""
    text = str(raw).strip()
    if not text:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): a door declares an EMPTY `auth:` cell - absent means keyless, "
                         "so an empty string can only be a half-written declaration (C16)")
    scheme, sep, name = text.partition(":")
    if scheme not in AUTH_SCHEMES:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): `auth: " + text + "` names a scheme outside "
                         + str(list(AUTH_SCHEMES)) + " - a door must say `none` or `env:NAME`, and an unlisted scheme "
                         "is a second spelling of the same fact (C12)")
    if scheme == "none":
        if sep:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): `auth: " + text + "` attaches a name to the keyless "
                             "scheme - `none` carries nothing (C12)")
        return "none", ""
    if not name or not name.replace("_", "").isalnum() or name.upper() != name:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): `auth: " + text + "` does not name an UPPER_SNAKE environment "
                         "variable - the key's home is a variable name, and `env:` with a loose name is a lookup that "
                         "cannot fail loudly (C16)")
    return "env", name


def headers_for(block: dict[str, Any], key: str) -> dict[str, str]:
    """The request headers a door's declaration requires, or {} for a keyless door (never a silent empty token).

    THE HEADER NAME IS DECLARED, AND ITS ABSENCE IS A REFUSAL (not a default): a keyed door with no `auth_header`
    cannot be asked, because this module will not choose a vendor's header on the vendor's behalf. The measured shape
    of that mistake is a 401 that reads like a bad key when the real fault is a header nobody declared.
    """
    scheme, name = declared_auth(block)
    if scheme == "none":
        return {}
    if not key:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the door declares `auth: env:" + name + "` and that variable "
                         "resolved to NOTHING (neither the environment nor `.env`) - a keyed door is ASKED only when "
                         "the operator opted in, so nothing was spent (C22). Set " + name + " in .env.")
    header = str(block.get("auth_header") or "").strip()
    if not header:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the door declares `auth: env:" + name + "` but NO "
                         "`auth_header` - which header carries a vendor's token is the vendor's fact and must be "
                         "declared beside the key, never guessed by a transport (C12)")
    fmt = str(block.get("auth_format") or "raw").strip()
    if fmt not in AUTH_FORMATS:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the door declares `auth_format: " + fmt + "` and the declared "
                         "formats are " + str(list(AUTH_FORMATS)) + " - a token's presentation is declared (C12)")
    return {header: ("Bearer " + key) if fmt == "bearer" else key}


def key_of(block: dict[str, Any]) -> str:
    """The key a door's declaration asks for, resolved by the ONE home for operator secrets, or "" (D-2646).

    An environment hit wins over `.env` - that is `operator_env.read_key`'s order and this module does not restate
    it. The value is never printed, logged or put in an error.
    """
    scheme, name = declared_auth(block)
    if scheme == "none":
        return ""
    return operator_env.read_key(name)


def quota_of(block: dict[str, Any]) -> dict[str, Any] | None:
    """The door's declared budget as `{limit, period, unit}`, or None for an unmetered door - refused when malformed.

    A DOOR IS METERED WHEN IT DECLARES A `quota`, and that is the only trigger: a keyless courtesy door has no
    counter, and metering one would grow the ledger with rows nobody reads.
    """
    raw = block.get("quota")
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): `quota` is not an object - a budget is declared as "
                         "{limit, period, unit} (C12)")
    for field in ("limit", "period", "unit"):
        if field not in raw:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): `quota` declares no `" + field + "` - a budget missing a "
                             "term is not a budget (C12/C16)")
    try:
        limit = int(raw["limit"])
    except (TypeError, ValueError) as error:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): `quota.limit` is " + repr(raw["limit"]) + " and must be a "
                         "whole number (" + str(error) + ")") from error
    if limit < 1:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): `quota.limit` is " + str(limit) + " - a door allowed zero "
                         "questions per " + str(raw["period"]) + " is a door switched off, which must be spelled "
                         "`usable: false` so the refusal appears in the door's own reading (C16)")
    period = str(raw["period"]).strip()
    if period not in PERIODS:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): `quota.period` is " + repr(period) + " and the declared "
                         "windows are " + str(list(PERIODS)) + " - `30d` is a different window from a month")
    if not str(raw["unit"]).strip():
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): `quota.unit` is empty - what one call COSTS is part of the "
                         "budget (C12)")
    return {"limit": limit, "period": period, "unit": str(raw["unit"]).strip()}


def bucket_of(moment: datetime, period: str) -> str:
    """The window a moment falls in, as a sortable label: `2026-11` / `2026-11-05` / `2026-11-05T21`."""
    stamp = moment.astimezone(UTC)
    if period == "month":
        return stamp.strftime("%Y-%m")
    if period == "day":
        return stamp.strftime("%Y-%m-%d")
    if period == "hour":
        return stamp.strftime("%Y-%m-%dT%H")
    raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + repr(period) + " is not a declared window " + str(list(PERIODS)))


def ledger_path() -> Path:
    """The declared home of the metered-call ledger, refused when absent (a quota nobody counts is not a quota)."""
    import yaml
    document = yaml.safe_load(ACQ_CONFIG.read_text(encoding="utf-8")) or {}
    declared = ((document.get("research_ref") or {}).get("door_calls"))
    if not isinstance(declared, str) or not declared.strip():
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.door_calls is absent - a "
                         "METERED door cannot be asked while the register has no home to count the calls in (C12)")
    return (ROOT / declared).resolve()


def ensure_ledger(path: Path | None = None) -> Path:
    """Create the metered-call ledger as an EMPTY file if this is its first spend, and return its path.

    WHY THIS IS NOT A WRITE UNDER THE GUARD'S ARBITRATION. `write_guard.append_lines` reads a PRE-IMAGE and proves
    the append is a SUFFIX of it (that is what stops an append destroying a foreign cell). A ledger that does not
    exist yet has no pre-image, so the guard refuses rather than inventing one - MEASURED 2026-11-05, the first live
    canary of the keyed door crashed on exactly this. Creating an EMPTY file destroys nothing (there are no bytes to
    overwrite, no cell to lose), and the very next line is written through the guard, whose suffix proof then applies
    to the bytes it composed. Called BEFORE the call as well as inside `record`, so a metered query can never be
    spent into a register that has nowhere to count it.
    """
    target = path or ledger_path()
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
    return target


def rows(path: Path | None = None) -> list[dict[str, Any]]:
    """Every recorded call, in file order. A malformed row is a FAULT, never a row to skip (C16)."""
    target = path or ledger_path()
    if not target.exists():
        return []
    out: list[dict[str, Any]] = []
    for number, line in enumerate(target.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + target.name + " line " + str(number) + " is not JSON ("
                             + str(error)[:60] + ") - a ledger that skips a row cannot say how much of the month is "
                             "spent (C16)") from error
        if not isinstance(row, dict):
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + target.name + " line " + str(number) + " is not a "
                             "mapping (C16)")
        out.append(row)
    return out


def spent(door: str, period: str, moment: datetime, path: Path | None = None) -> int:
    """How many calls THIS door has cost in the window `moment` falls in - counted from the ledger it OWNS.

    The window is derived from each row's own `at`, not from a `bucket` column, so a re-declared period re-reads the
    history instead of inheriting a label written under a different rule (the BUG-1243 shape: a fact with two homes).
    """
    window = bucket_of(moment, period)
    count = 0
    for row in rows(path):
        if str(row.get("door")) != door:
            continue
        try:
            at = datetime.fromisoformat(str(row.get("at")))
        except ValueError as error:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): a ledger row for " + door + " carries `at` = "
                             + repr(row.get("at")) + " which is not an ISO timestamp - a spend that cannot be "
                             "bucketed is a spend nobody can count (C16)") from error
        if at.tzinfo is None:
            at = at.replace(tzinfo=UTC)
        if bucket_of(at, period) == window:
            count += 1
    return count


def allowance(door: str, block: dict[str, Any], moment: datetime,
              path: Path | None = None) -> tuple[bool, int, int, str]:
    """`(allowed, used, limit, why_not)` for ONE call - and an unmetered door is always allowed (limit 0).

    FAIL-CLOSED ON EXHAUSTION, LOUD BUT NOT FATAL: a spent month is a reading, not a fault (the canary prints the
    lane as silent and exits 2 = OWNER-OWED, exactly as it does for a lane whose doors all failed). What is forbidden
    is pretending: the refusal says how many were spent, of what, and what would renew it.
    """
    quota = quota_of(block)
    if quota is None:
        return True, 0, 0, ""
    used = spent(door, quota["period"], moment, path)
    if used >= quota["limit"]:
        return False, used, quota["limit"], (door + ": REFUSED - " + str(used) + " of " + str(quota["limit"]) + " "
                                            + quota["unit"] + " already spent this " + quota["period"]
                                            + " (the window renews with the next one; the budget is DECLARED, never "
                                              "read from the vendor's header - D-3341)")
    return True, used, quota["limit"], ""


def record(door: str, block: dict[str, Any], moment: datetime, outcome: str, *,
           query: str = "", path: Path | None = None, journal: bool = True) -> None:
    """Append ONE metered call, or do nothing for an unmetered door (the count is the door's own ledger).

    RECORDED AFTER THE CALL, WITH ITS OUTCOME, and the residual is declared rather than hidden: a process that dies
    mid-fetch spends a query this ledger never sees. The ceiling is the owner's plan (thousands per month) and the
    drift is at most one per crash, which is smaller than the drift of counting ATTEMPTS as spends - that version
    over-charges every 5xx and would end the month early for a reason nobody could point at.
    """
    if quota_of(block) is None:
        return
    target = ensure_ledger(path)
    row = {"at": moment.astimezone(UTC).isoformat(timespec="seconds"), "door": door,
           "outcome": outcome[:160], "schema_version": "1.0"}
    if query:
        row["query_slug"] = " ".join(query.split())[:80]
    write_guard.append_lines(target, [json.dumps(row, sort_keys=True)], writer=WRITER, journal=journal)


def controls() -> list[tuple[str, object]]:
    """Known-answer controls (BUG-492): the refusals must be SEEN to fire, never asserted in prose."""
    import os
    import tempfile

    def raises(fn) -> bool:
        try:
            fn()
            return False
        except SystemExit:
            return True

    def absent_auth_is_keyless() -> bool:
        return declared_auth({"access": "api"}) == ("none", "")

    def env_scheme_parses() -> bool:
        return declared_auth({"auth": "env:BRAVE_API_KEY"}) == ("env", "BRAVE_API_KEY")

    def unknown_scheme_refused() -> bool:
        return raises(lambda: declared_auth({"auth": "apikey"}))

    def lowercase_name_refused() -> bool:
        return raises(lambda: declared_auth({"auth": "env:brave_key"}))

    def none_with_name_refused() -> bool:
        return raises(lambda: declared_auth({"auth": "none:x"}))

    def raw_header() -> bool:
        return headers_for({"auth": "env:K", "auth_header": "X-Subscription-Token"}, "abc") == {
            "X-Subscription-Token": "abc"}

    def bearer_header() -> bool:
        return headers_for({"auth": "env:K", "auth_header": "Authorization", "auth_format": "bearer"},
                           "abc") == {"Authorization": "Bearer abc"}

    def missing_key_refused() -> bool:
        return raises(lambda: headers_for({"auth": "env:K", "auth_header": "X"}, ""))

    def missing_header_refused() -> bool:
        return raises(lambda: headers_for({"auth": "env:K"}, "abc"))

    def bad_format_refused() -> bool:
        return raises(lambda: headers_for({"auth": "env:K", "auth_header": "X", "auth_format": "basic"}, "abc"))

    def keyless_headers_empty() -> bool:
        return headers_for({"access": "api"}, "") == {}

    def quota_parses() -> bool:
        return quota_of({"quota": {"limit": 2000, "period": "month", "unit": "query"}}) == {
            "limit": 2000, "period": "month", "unit": "query"}

    def unmetered_has_no_quota() -> bool:
        return quota_of({"access": "api"}) is None

    def quota_missing_term_refused() -> bool:
        return raises(lambda: quota_of({"quota": {"limit": 5, "period": "month"}}))

    def quota_zero_refused() -> bool:
        return raises(lambda: quota_of({"quota": {"limit": 0, "period": "month", "unit": "query"}}))

    def quota_bad_period_refused() -> bool:
        return raises(lambda: quota_of({"quota": {"limit": 5, "period": "30d", "unit": "query"}}))

    def buckets() -> bool:
        moment = datetime(2026, 11, 5, 21, 30, tzinfo=UTC)
        return (bucket_of(moment, "month"), bucket_of(moment, "day"), bucket_of(moment, "hour")) == (
            "2026-11", "2026-11-05", "2026-11-05T21")

    def spend_counts_this_window_only() -> bool:
        root = Path(tempfile.mkdtemp(prefix="research_access_"))
        target = root / "calls.jsonl"
        target.write_text("", encoding="utf-8")
        november = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
        september = datetime(2026, 9, 5, 12, 0, tzinfo=UTC)
        for moment in (november, november, september):
            record("brave_api", {"quota": {"limit": 2, "period": "month", "unit": "query"}}, moment, "answered:5",
                   path=target, journal=False)
        return spent("brave_api", "month", november, target) == 2

    def a_spent_quota_refuses_and_names_the_budget() -> bool:
        root = Path(tempfile.mkdtemp(prefix="research_access_"))
        target = root / "calls.jsonl"
        target.write_text("", encoding="utf-8")
        block = {"quota": {"limit": 1, "period": "month", "unit": "query"}}
        moment = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
        record("brave_api", block, moment, "answered:5", path=target, journal=False)
        allowed, used, limit, why = allowance("brave_api", block, moment, target)
        return (not allowed) and used == 1 and limit == 1 and "already spent" in why

    def another_doors_calls_do_not_count() -> bool:
        root = Path(tempfile.mkdtemp(prefix="research_access_"))
        target = root / "calls.jsonl"
        target.write_text("", encoding="utf-8")
        block = {"quota": {"limit": 1, "period": "month", "unit": "query"}}
        moment = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
        record("other_door", block, moment, "answered:1", path=target, journal=False)
        return allowance("brave_api", block, moment, target)[0]

    def an_absent_ledger_is_created_empty_then_appended() -> bool:
        root = Path(tempfile.mkdtemp(prefix="research_access_"))
        target = root / "nested" / "calls.jsonl"
        block = {"quota": {"limit": 5, "period": "month", "unit": "query"}}
        moment = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
        record("brave_api", block, moment, "answered:5", path=target, journal=False)
        return target.exists() and spent("brave_api", "month", moment, target) == 1

    def a_corrupt_row_is_a_fault_not_a_skip() -> bool:
        root = Path(tempfile.mkdtemp(prefix="research_access_"))
        target = root / "calls.jsonl"
        target.write_text("{not json}\n", encoding="utf-8")
        return raises(lambda: spent("brave_api", "month", datetime(2026, 11, 5, tzinfo=UTC), target))

    def key_never_printed_but_resolved() -> bool:
        os.environ["RESEARCH_ACCESS_CONTROL_KEY"] = "opaque-value"
        try:
            return key_of({"auth": "env:RESEARCH_ACCESS_CONTROL_KEY"}) == "opaque-value"
        finally:
            os.environ.pop("RESEARCH_ACCESS_CONTROL_KEY", None)

    def key_of_keyless_door_is_empty() -> bool:
        return key_of({"access": "api"}) == ""

    return [
        ("an absent `auth:` cell means the door is keyless", absent_auth_is_keyless),
        ("`auth: env:NAME` parses to the keyed scheme and the variable name", env_scheme_parses),
        ("a scheme outside {none, env} is REFUSED by name", unknown_scheme_refused),
        ("a lowercase variable name is refused (an env home is UPPER_SNAKE)", lowercase_name_refused),
        ("`none:` with a name attached is refused", none_with_name_refused),
        ("a raw token lands in the DECLARED header", raw_header),
        ("a bearer token is prefixed with `Bearer `", bearer_header),
        ("a keyed door with NO key is refused (nothing is spent, C22)", missing_key_refused),
        ("a keyed door with NO declared header is refused (a header is a vendor fact)", missing_header_refused),
        ("an undeclared auth FORMAT is refused", bad_format_refused),
        ("a keyless door sends no auth header at all", keyless_headers_empty),
        ("a declared quota parses to {limit, period, unit}", quota_parses),
        ("a door with no quota is UNMETERED (no counter, no ledger row)", unmetered_has_no_quota),
        ("a quota missing a term is refused", quota_missing_term_refused),
        ("a quota of zero is refused - that is `usable: false`, not a budget", quota_zero_refused),
        ("a period outside {hour, day, month} is refused", quota_bad_period_refused),
        ("the three declared windows bucket one moment", buckets),
        ("spend counts THIS window only (a September call is not a November one)", spend_counts_this_window_only),
        ("a spent quota refuses the call and names the budget", a_spent_quota_refuses_and_names_the_budget),
        ("another door's calls never count against this one", another_doors_calls_do_not_count),
        ("an ABSENT ledger is created once, then appended through the guard", an_absent_ledger_is_created_empty_then_appended),
        ("a corrupt ledger row is a FAULT, never a row to skip", a_corrupt_row_is_a_fault_not_a_skip),
        ("the key resolves from the environment and is never restated", key_never_printed_but_resolved),
        ("a keyless door asks for no key", key_of_keyless_door_is_empty),
    ]


def main(argv: list[str] | None = None) -> int:
    """`--selftest` only: this module has no verb of its own (it answers questions about a declaration)."""
    import argparse
    parser = argparse.ArgumentParser(description="A door's ACCESS declaration: its key header and its declared quota.")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        failed = 0
        for name, thunk in controls():
            try:
                good = bool(thunk())
            except SystemExit:
                good = False
            print(("ok   " if good else "FAIL ") + name)
            failed += 0 if good else 1
        print(("ok " if not failed else "FAIL ") + "research_access --selftest: "
              + str(len(controls()) - failed) + "/" + str(len(controls())) + " control(s) passed")
        return 1 if failed else 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
