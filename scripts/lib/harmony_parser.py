"""harmony_parser.py — the grammar-level repair of a harmony-contaminated tool name (BUG-951 symptom 1).

WHY THIS EXISTS (measured, not asserted). BUG-951 (HIGH, OPEN 2026-10-20) records gpt-oss-20b-MXFP4-Q8 emitting a
tool `name` with a harmony channel marker glued into it — verbatim `shell<|channel|>commentary`,
`shell<|channel|>json`, `tree<|channel|>analysis`, `read_index<|channel|>commentary`. mlx-lm's tool parser is a
PASS-THROUGH (`json.loads(text.strip())`, `mlx_lm/tool_parsers/json_tools.py`), so the contaminated name is valid
JSON and arrives at the harness as a call to a tool that does not exist (D-3201: PASS-THROUGH, REFUSE only on
JSONDecodeError, no repair — measured 8/30 on `--mode replay`). This module is the declared, COUNTING transformation
the T-218 gate demands in half 2: it must move `--mode replay` from 8 malformed to 0 with the repair count visible.

WHY THIS IS A PARSER AND NOT A STRIP (T-218 option A, not B). A strip-of-the-trailing-`<|channel|>` covers ONE of
the six harmony markers and treats the tail as noise. This module models the harmony GRAMMAR: each marker OPENS a
distinct element — `<|channel|>` opens a channel, `<|start|>`/`<|end|>` bound a message, `<|return|>` a return — and
a tool `name` is a DIFFERENT element (an identifier) that cannot contain a marker. A repair therefore names WHICH
element leaked into the identifier and records its content (the receipt is diagnostic, not a discard). This is the
name-repair layer of the token-granular StreamableParser that vLLM runs natively
(`rust/src/chat/src/output/harmony/mod.rs`, the openai-harmony parser) and that mlx-lm lacks — the T-218 half-1
market reading named vLLM's grammar parse as best-in-class and mlx-lm's json_tools as the measured pass-through.

WHAT THIS IS NOT. It is not a caller, not a verdict, and not a full StreamableParser: it never issues a request,
never reads the engine log, and does not incrementally reparse token streams (that is the upstream end-state, not a
local bridge). It answers one question: "does this tool name carry a leaked harmony element, and what is the clean
name" — and it COUNTS every repair with a receipt field per repair (the D-3201 decision-3 shape), because a silent
repair is the BUG-951 class again (a transform that cannot be seen to have run).

The marker vocabulary is declared here as module constants — the SAME six markers, byte-for-byte, that
`scripts/harmony_red_loop.py` declares (the harmony vocabulary seen in the bug's own log lines, not a general
tokenizer list). Centralising that tuple into `config/engine.yaml` so the fixture and this module share one source
is a named follow-up, not done here to avoid editing the R5-approved instrument mid-repair.
"""
from __future__ import annotations

from typing import Any

# The harmony output vocabulary (BUG-951's own log lines). Each marker OPENS a distinct grammar element.
HARMONY_MARKERS: tuple[str, ...] = (
    "<|channel|>",
    "<|start|>",
    "<|message|>",
    "<|constrain|>",
    "<|end|>",
    "<|return|>",
)

# Which grammar element each marker opens. A tool `name` is a DIFFERENT element, so a marker inside a name is a
# leaked element, and the receipt says WHICH one — this is what separates a grammar parse from a strip.
MARKER_ELEMENT: dict[str, str] = {
    "<|channel|>": "channel",
    "<|start|>": "start",
    "<|message|>": "message",
    "<|constrain|>": "constrain",
    "<|end|>": "end",
    "<|return|>": "return",
}


def _first_marker(name: str) -> tuple[int, str] | None:
    """The earliest harmony marker in `name` and its position, or None. One pass over the closed vocabulary."""
    best: tuple[int, str] | None = None
    for marker in HARMONY_MARKERS:
        idx = name.find(marker)
        if idx != -1 and (best is None or idx < best[0]):
            best = (idx, marker)
    return best


def repair_tool_name(name: Any) -> tuple[Any, dict[str, Any] | None]:
    """Repair one tool name at the grammar boundary. Returns (name, receipt|None).

    The receipt is the COUNT (a field per repair, D-3201 decision 3): `original`, `repaired` (None when no
    identifier precedes the marker), `marker`, `element` (which grammar element leaked), `tail` (its content), and
    `kind` (`repair` | `unrepairable_no_identifier`). `None` means "no marker, nothing to repair" — a clean name
    produces no receipt, so the repair count is exactly the number of receipts a caller collects.
    """
    if not isinstance(name, str):
        return name, None  # non-string names are the caller's problem; we refuse to guess (C16)
    found = _first_marker(name)
    if found is None:
        return name, None
    idx, marker = found
    clean = name[:idx]
    tail = name[idx + len(marker):]
    if not clean:
        return name, {
            "original": name,
            "repaired": None,
            "marker": marker,
            "element": MARKER_ELEMENT[marker],
            "tail": tail,
            "kind": "unrepairable_no_identifier",
        }
    return clean, {
        "original": name,
        "repaired": clean,
        "marker": marker,
        "element": MARKER_ELEMENT[marker],
        "tail": tail,
        "kind": "repair",
    }


def repair_tool_names(names: list[Any]) -> tuple[list[Any], list[dict[str, Any]]]:
    """Repair a batch and COUNT it. Returns (repaired_names, receipts) — `len(receipts)` is the repair count, and
    every repaired name is declared in a receipt, so a caller can show "N malformed -> 0, N repaired" from one list
    instead of inferring it (the D-3201 "a repair is not health" shape: the count is visible, never silent)."""
    repaired: list[Any] = []
    receipts: list[dict[str, Any]] = []
    for n in names:
        clean, receipt = repair_tool_name(n)
        repaired.append(clean)
        if receipt is not None:
            receipts.append(receipt)
    return repaired, receipts


def selftest() -> int:
    """Known-answer controls. NO model is called; each control asserts both directions of one rule."""
    controls = 0

    # 1. The bug's three VERBATIM tails repair to their real tool names, and the receipt names the leaked element.
    for original, clean in [
        ("read_index<|channel|>commentary", "read_index"),
        ("shell<|channel|>json", "shell"),
        ("tree<|channel|>analysis", "tree"),
    ]:
        got, receipt = repair_tool_name(original)
        assert got == clean, (original, got)
        assert receipt is not None and receipt["kind"] == "repair", (original, receipt)
        assert receipt["marker"] == "<|channel|>" and receipt["element"] == "channel", receipt
        controls += 1

    # 2. A clean name is untouched and produces NO receipt (a clean run must not fabricate a repair count).
    got, receipt = repair_tool_name("read_index")
    assert got == "read_index" and receipt is None
    controls += 1

    # 3. EVERY marker (not only <|channel|>) repairs — the grammar is the whole vocabulary, not one token.
    for marker in HARMONY_MARKERS:
        got, receipt = repair_tool_name(f"read_index{marker}x")
        assert got == "read_index" and receipt is not None and receipt["marker"] == marker, (marker, got, receipt)
        controls += 1

    # 4. A marker at position 0 (no identifier before it) is NOT a silent repair: it is flagged unrepairable.
    got, receipt = repair_tool_name("<|channel|>commentary")
    assert got == "<|channel|>commentary" and receipt is not None
    assert receipt["kind"] == "unrepairable_no_identifier", receipt
    controls += 1

    # 5. A non-string is passed through unchanged with no receipt (never guessed, C16).
    got, receipt = repair_tool_name(123)
    assert got == 123 and receipt is None
    controls += 1

    # 6. The gate's own scenario: 8 contaminated of 30 -> 0 contaminated remaining, 8 repaired (count visible).
    batch = ["read_index"] * 22 + [f"read_index<|channel|>{t}" for t in ("commentary", "json", "analysis")] * 2 + \
        ["read_index<|channel|>commentary"] * 2  # 22 clean + 8 contaminated = 30
    assert len(batch) == 30
    repaired, receipts = repair_tool_names(batch)
    assert len(receipts) == 8, len(receipts)
    assert all(r["kind"] == "repair" and r["repaired"] == "read_index" for r in receipts)
    assert all(n == "read_index" for n in repaired)  # 0 contaminated remain
    controls += 1

    return controls


def main(argv: list[str]) -> int:
    """CLI: --selftest runs the known-answer controls and prints the count. No other mode (this module is a
    library, not an instrument)."""
    if "--selftest" in argv:
        n = selftest()
        print(f"harmony_parser --selftest: {n}/{n} known-answer controls green")
        return 0
    print("usage: python3 scripts/lib/harmony_parser.py --selftest", file=__import__("sys").stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv))
