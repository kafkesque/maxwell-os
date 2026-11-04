#!/usr/bin/env python3
"""session_turns.py — read HOW A CHILD'S TURN ENDED, structurally, from the harness's own session store.

WHY THIS EXISTS (BUG-1228, MEASURED 2026-11-03). The free-delegate door filed a child that answered NOTHING as a
clean row: `rc: ALLOW`, `problem: ""`. The child had asked for a tool the scrub-home stage cannot provide, been told
`Tool 'execute' is not available.`, and replied `I've reached the maximum number of actions I can do without user
input.` — 219 characters that are not an answer to the brief. The door could not see it because it derived `problem`
from the EXIT CODE alone, and the process had exited 0.

WHY NOT MATCH THE PROSE. Matching goose's wording would classify THAT instance and nothing else: a text dependency on
a CLI's phrasing, in a second home, with no control that reddens when the wording changes. The honest definition is
STRUCTURAL — the transcript itself records which role spoke last and whether a tool call was ever served:

  * a `toolRequest` block whose `id` has no `toolResponse`            -> the turn ended ON the call
  * a `toolResponse` carrying `metadata["goose.unclaimed_tool"]=true` -> no extension claimed the call
  * a `toolResponse` whose `toolResult.value.isError` is true         -> the call came back an ERROR
                                                                        (the OUTER `status` still says "success",
                                                                         which is exactly how a false-clean is born)

None of those three facts is a sentence, so none of them can drift when goose changes a sentence.

THE ENUM IS DELIBERATELY ITS OWN. `ALLOW`/`REFUSE`/`UNKNOWN` are the GATE's words about a ROUTE. A run's outcome is a
different subject and gets different words, because one word meaning two things in one file is how BUG-1228 was
possible in the first place.
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
from typing import Any

#: The run's outcome vocabulary. ANSWERED is the only state in which the door may return success.
ANSWERED = "ANSWERED"
NO_ANSWER_TOOL = "NO_ANSWER_TOOL"
NO_ANSWER_EMPTY = "NO_ANSWER_EMPTY"
NO_SESSION = "NO_SESSION"
UNMEASURED = "UNMEASURED"
ANSWER_STATES = (ANSWERED, NO_ANSWER_TOOL, NO_ANSWER_EMPTY, NO_SESSION, UNMEASURED)

#: The block/field names this reader depends on. Named once so a schema change is one edit, not a hunt.
BLOCK_TEXT = "text"
BLOCK_REQUEST = "toolRequest"
BLOCK_RESPONSE = "toolResponse"
ROLE_ASSISTANT = "assistant"
UNCLAIMED_KEY = "goose.unclaimed_tool"


def _blocks(content_json: str | None) -> list[dict[str, Any]]:
    """Parse one message's content into blocks. Unparseable content is an EMPTY list, never an exception.

    A malformed row must not stop a reading of the other rows: the classifier treats "no text" as NO_ANSWER_EMPTY,
    which is the safe direction (the door refuses). Raising here would turn a bad row into a crashed run.
    """
    try:
        parsed = json.loads(content_json or "[]")
    except (json.JSONDecodeError, TypeError):
        return []
    if isinstance(parsed, dict):
        return [parsed]
    return [block for block in parsed if isinstance(block, dict)] if isinstance(parsed, list) else []


def _text_of(blocks: list[dict[str, Any]]) -> str:
    """Concatenate the text blocks of one message — the only content a reader can call 'an answer'."""
    return "".join(str(block.get("text") or "") for block in blocks if block.get("type") == BLOCK_TEXT)


def _is_unserved_response(block: dict[str, Any]) -> bool:
    """True when a tool response records that no extension claimed the call, or that it failed."""
    if block.get("type") != BLOCK_RESPONSE:
        return False
    metadata = block.get("metadata") or {}
    if isinstance(metadata, dict) and metadata.get(UNCLAIMED_KEY) is True:
        return True
    result = block.get("toolResult") or {}
    if not isinstance(result, dict):
        return False
    if result.get("isError") is True:
        return True
    value = result.get("value") or {}
    return isinstance(value, dict) and value.get("isError") is True


def classify(messages: list[tuple[str, list[dict[str, Any]]]]) -> tuple[str, str]:
    """Decide one session's run outcome from its message sequence, with a human-readable detail.

    Args:
        messages: (role, blocks) per message, in transcript order.

    Returns:
        (state, detail) where state is one of ANSWER_STATES. The detail names the STRUCTURAL fact, not a quote —
        a detail that quotes the answer would put free-tier content into this repo's receipts.
    """
    if not messages:
        return UNMEASURED, "the session store holds no messages for this id"
    requested: list[str] = []
    served: list[str] = []
    unserved_responses = 0
    assistant_texts: list[str] = []
    for role, blocks in messages:
        for block in blocks:
            kind = block.get("type")
            if kind == BLOCK_REQUEST:
                requested.append(str(block.get("id") or ""))
            elif kind == BLOCK_RESPONSE:
                served.append(str(block.get("id") or ""))
                if _is_unserved_response(block):
                    unserved_responses += 1
        if role == ROLE_ASSISTANT:
            text = _text_of(blocks).strip()
            if text:
                assistant_texts.append(text)
    dangling = [call for call in requested if call not in served]
    if unserved_responses or dangling:
        return NO_ANSWER_TOOL, (
            f"{unserved_responses} tool call(s) came back UNSERVED or failed and {len(dangling)} request(s) were "
            f"never answered; the turn was spent on a capability this stage does not provide"
            + ("" if assistant_texts else ", and no assistant text followed"))
    if not assistant_texts:
        return NO_ANSWER_EMPTY, "no assistant text block carries any content"
    return ANSWERED, f"the last assistant text carries {len(assistant_texts[-1])} char(s)"


def tool_calls(db: pathlib.Path, session_id: str) -> list[str]:
    """The NAMES of the tool calls one session issued, in transcript order (BUG-1244, MEASURED 2026-11-04).

    WHY THIS IS A SEPARATE READING AND NOT A NEW STATE IN classify(). classify() answers ONE question: how the
    TURN ended. That question is not "did the text answer the TASK", and folding the second into the first would
    change the meaning of every receipt that already carries an ANSWERED row (cloud_route_health's tool probe is
    ANSWERED *because* it called get_weather). So the vocabulary keeps its own question, and a caller that needs
    the second one COMPOSES: scripts/check_free_tier_delegate.py reads the state, reads this, and refuses the pair.

    MEASURED WHY IT IS NEEDED: a free child (zai, glm-4.5-flash) issued ONE call - load_skill - and its
    2,303-char "answer" was the skill body the call returned, filed as ANSWERED. The turn DID end in text and the
    call WAS served, so classify() is right; what was wrong is that a fan-out door reads ANSWERED as "the child
    answered the brief". A door may only say that when the turn spent itself on the brief.

    Args:
        db: the session store (scripts/goose_profile.py#sessions_db is the ONE resolver of this path).
        session_id: the child's session id, or "" when the birth row could not name it.

    Returns:
        Tool names in call order; [] for a session that issued none OR could not be read. An empty list is
        therefore "no evidence of a tool call", never "proved clean" - and the door treats it exactly that way.
    """
    if not str(session_id).strip() or not db.exists():
        return []
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "select role, content_json from messages where session_id = ? order by timestamp, id",
            (str(session_id),),
        ).fetchall()
    finally:
        conn.close()
    names: list[str] = []
    for _role, blob in rows:
        for block in _blocks(blob):
            if block.get("type") != BLOCK_REQUEST:
                continue
            call = block.get("toolCall") or {}
            value = call.get("value") if isinstance(call, dict) else None
            name = (value or {}).get("name") if isinstance(value, dict) else None
            names.append(str(name or "(unnamed)"))
    return names


def answer_state(db: pathlib.Path, session_id: str) -> tuple[str, str]:
    """Read one session's outcome from the harness session store.

    Args:
        db: the session store (scripts/goose_profile.py#sessions_db is the ONE resolver of this path).
        session_id: the child's session id, or "" when the birth row could not name it.

    Returns:
        (state, detail). An absent session id is NO_SESSION — never ANSWERED, because a reading of nothing is not a
        reading (D-2957). The door treats every non-ANSWERED state as unmetered rather than as a pass.
    """
    if not str(session_id).strip():
        return NO_SESSION, "the receipt could not name the child's session, so its turn cannot be read"
    if not db.exists():
        return UNMEASURED, f"the session store {db} does not exist"
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "select role, content_json from messages where session_id = ? order by timestamp, id",
            (str(session_id),),
        ).fetchall()
    finally:
        conn.close()
    return classify([(str(role or ""), _blocks(blob)) for role, blob in rows])
