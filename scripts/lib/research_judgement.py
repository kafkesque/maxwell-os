"""The research JUDGEMENT's pure rules: what a verdict is, what makes one INADMISSIBLE, and which one STANDS.

WHY THIS MODULE EXISTS (T-221 / BUG-746). `scripts/research_ref.py` crossed the deep-tier R5 source cap (104,975 B
against a declared 100,000) when the judgement's rules landed, and a file that cannot be whole-file reviewed cannot be
committed - the same wall `scripts/lib/decisions/` was split for. What moved is the part with NO socket and NO write:
the declared knobs, the sequence reading, the standing-order rule and the admissibility test. What did NOT move is the
only function that APPENDS, which stays beside the entry point's own writer identity.

THE CONTRACT, and it is the one the decisions package states: a module here may READ the world and return a PLAN or a
PROBLEM LIST; it may not write, and it may not print a claim as if it had measured something. Every function below is
pure over rows the caller hands it, which is also why the controls can drive them from fixtures with no ledger on disk.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, Protocol

from scripts.lib.research_refs import REF_PREFIX, cited_refs, settings

WRITER = "scripts/lib/research_judgement.py"


class CandidateLike(Protocol):
    """What the matching rules may read of a candidate: three strings, and nothing else.

    Declared as a protocol so these PURE rules never import the transport that builds a Candidate - the same
    reason `scripts/lib/research_refs.py` exists (BUG-589: a module the mint reads may not drag a socket in).
    """

    title: str
    note: str
    url: str


def brief_knobs() -> dict[str, Any]:
    """The brief's declared knobs - refused rather than invented when the block is absent or incomplete (C12)."""
    block = settings().get("brief")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief is not declared - "
                         "a brief whose ledgers, top-N and verdict vocabulary are code defaults is a brief every "
                         "caller invents for itself (C12)")
    missing = [key for key in ("candidates", "verdicts", "runs", "lanes", "per_door", "resolve_top",
                               "verdict_vocabulary", "min_term_chars", "stopwords", "resolve_attempts")
               if block.get(key) in (None, "", [])]
    if missing:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief is missing "
                         + ", ".join(missing) + " - a knob nobody declared is a knob no reader can check (C12)")
    return block




# ── THE JUDGEMENT: the third role, written as an APPEND with a judge on it (D-3331) ──────────────────────────
#: A verdict row's shape. It is DELIBERATELY not a candidate column (D-3330): the candidate ledger records what was
#: FOUND, this ledger records what somebody DECIDED, and the two are separate appends so the hand that grades can
#: never rewrite the evidence it grades.
def verdict_knobs() -> dict[str, Any]:
    """The brief's block plus the judgement's declared rules, refused rather than invented (C12).

    FOUR rules, not three: D-3334's second axis (`verdict_stance_vocabulary`) is required here because
    `verdict_problems` indexes it directly, and a config that predates the key would have raised a bare KeyError from
    inside the writer - a failure that LOOKS like a bug in the judge rather than what it is, a declaration that was
    never made. Named here so the message says which key and where (C16: fail closed, and fail by name).
    """
    block = brief_knobs()
    missing = [key for key in ("verdict_requires_ref", "verdict_why_min_chars", "verdict_supersession",
                              "verdict_stance_vocabulary", "verdict_judge_vocabulary")
               if block.get(key) in (None, "", [])]
    if missing:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief is missing "
                         + ", ".join(missing) + " - a judgement whose admissibility rules are code defaults is a "
                         "judgement every caller makes up (C12)")
    judge_vocab = block["verdict_judge_vocabulary"]
    if not isinstance(judge_vocab, dict):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief."
                         "verdict_judge_vocabulary is not a block - a judge vocabulary nobody can index is a "
                         "sovereignty rule with no spelling (C12)")
    for inner in ("kinds", "modes", "local_models"):
        if not judge_vocab.get(inner):
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief."
                             "verdict_judge_vocabulary is missing " + inner + " - a judge vocabulary without "
                             "its kinds, modes or local allowlist is a hand nobody can grade (C12)")
    if str(block["verdict_supersession"]) != "latest_wins":
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): verdict_supersession is declared "
                         + repr(block["verdict_supersession"]) + " and this reader implements exactly one rule, "
                         "`latest_wins` - an unimplemented supersession policy is a ledger nobody can order")
    return block


def judge_parts(judge: str, knobs: dict[str, Any]) -> tuple[str, str, str]:
    """The judge string's (kind, grade, mode) - the whole of D-3336's grammar in one pure split.

    kind is one of the declared kinds: `none-deterministic` for the reserved prefix `none-deterministic:<rule>` (a
    rule in code; no model ran), `human` for `human:<name>` (the owner's own hand), and `model` for everything else,
    which is a served model named `<model>:<mode>`. grade is `decision` for the two reserved prefixes and for a
    served model whose name is in the declared `local_models` allowlist, `evidence` for any other model - a CLOUD
    model is NOT refused here: its reading is recorded with provenance intact, and the refusal lives where a DECISION
    cites it (D-3336). mode is the declared reading for a model judge, the rule/name suffix for the reserved kinds,
    and "" when a model judge carries no `:` delimiter (illegal; verdict_problems refuses it).
    """
    name = judge.strip()
    vocab = knobs["verdict_judge_vocabulary"]
    for prefix in ("none-deterministic", "human"):
        if name.startswith(prefix + ":"):
            return prefix, "decision", name[len(prefix) + 1:]
    model, sep, mode = name.partition(":")
    local = [str(m) for m in vocab["local_models"]]
    grade = "decision" if (sep and model in local) else "evidence"
    return "model", grade, mode


def _seq_of(row: dict[str, Any]) -> int:
    """A judgement's sequence number, or 0 when the cell cannot be read as one.

    WHY 0 AND NOT A REFUSAL. A reader that raised on one corrupt cell would make the whole ledger unreadable, and the
    ledger is the audit trail. 0 is the only value that is SAFE in this direction: it sorts BELOW every readable
    judgement, so a corrupt sequence can never depose a good one - it can only fail to depose (and the audit's own
    count of unreadable lines is what surfaces it).
    """
    try:
        return int(row.get("verdict_seq") or 0)
    except (TypeError, ValueError):
        return 0


def standing_verdicts(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The STANDING judgement per candidate: the row with the highest `verdict_seq` (declared: latest wins).

    WHY A SEQUENCE AND NOT A CLOCK. Two judgements recorded inside one second tie on `verdict_at`, and a tie broken
    by file order is a tie nobody declared. `verdict_seq` is assigned by the writer as "one more than the HIGHEST
    sequence this candidate already has", so the standing row is decidable from the ledger alone and a reader never
    needs the writer's clock - the same reason the store is content-addressed instead of time-named. The comparison
    here is STRICT: equal sequences never displace one another, so a torn or hand-edited ledger cannot make the
    later-written line win a tie it never earned.
    """
    standing: dict[str, dict[str, Any]] = {}
    for row in rows:
        candidate = str(row.get("candidate_id") or "")
        if not candidate:
            continue
        prior = standing.get(candidate)
        if prior is None or _seq_of(row) > _seq_of(prior):
            standing[candidate] = row
    return standing


#: THE THREE LEGS THAT MAY HOLD A CANDIDATE'S BYTES, in the order a reader must try them (D-3344 / T-333). The list is
#: DECLARED in `config/acquisition.yaml#research_ref.brief.candidate_cells.body_legs`; this tuple is the only
#: implementation of it. `candidate_cells()` refuses a declaration that names a different list, because a leg kept only
#: in prose is a leg nobody reads, and a leg silently dropped turns a stored body into "unread" (D-2957).
#:   row_ref              - `ref` on the candidate row: what the BRIEF's own resolve step stored (a brief-time claim)
#:   standing_verdict_ref - `refs[0]` of the STANDING judgement: the body the evaluator resolved when it judged
#:   store_index_url      - the store's own index, matched on the candidate's canonical url: the act that resolved a
#:                          body and wrote no judgement, which is the one case the first two legs cannot answer
BODY_LEGS = ("row_ref", "standing_verdict_ref", "store_index_url")


def candidate_cells() -> dict[str, Any]:
    """The declared meaning of a candidate row's cells, with its leg list CHECKED against `BODY_LEGS` (C12, D-3344).

    FAIL-CLOSED ON A MISSING BLOCK. A reader that has to guess whether `resolve_state` is a claim or a live state
    answers a question the ledger never asked - which is exactly the defect BUG-1295 registered, measured as 42 of 75
    rows saying `not_attempted` while their bytes were stored and judged. Guessing again, silently, is worse than
    refusing.
    """
    block = brief_knobs().get("candidate_cells")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief.candidate_cells is "
                         "not declared - a reader must not infer whether a candidate cell is a claim or a state "
                         "(BUG-1295/D-3344)")
    declared_cells = (str(block.get("resolve_state") or ""), str(block.get("ref") or ""))
    if declared_cells != ("brief_time_claim", "brief_time_claim"):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the candidate cells are declared " + repr(declared_cells)
                         + " - this reader implements BRIEF-TIME claims only; changing what a cell MEANS needs a "
                           "change of reader, not a change of word")
    legs = tuple(str(leg) for leg in block.get("body_legs") or ())
    if legs != BODY_LEGS:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): body_legs is declared " + repr(legs) + " against the "
                         "implemented " + repr(BODY_LEGS) + " - a declared leg with no reader is a leg nobody reads, "
                         "and an implemented leg with no declaration is one no reviewer can re-judge")
    return block


def body_ref(candidate: dict[str, Any], verdict: dict[str, Any] | None, index_by_url: dict[str, str],
             *, exists: Callable[[str], bool] | None = None) -> str:
    """Where THIS candidate's bytes are, if anywhere: `ref:<digest>` from the first leg that answers, else "".

    WHY THREE LEGS AND NOT ONE (D-3344). MEASURED 2026-11-05 over all 167 candidate rows: leg `row_ref` answers 7,
    `standing_verdict_ref` 50, `store_index_url` 54 - and 4 rows are answered ONLY by the index, because a body was
    resolved for them and no judgement was ever written. A reader with one leg is wrong on almost every row, and a
    reader with two legs is wrong on the rows nobody has judged yet. `exists` is an optional predicate applied to each
    digest in leg order, so a caller can insist on a body that is actually ON DISK without this module doing IO.
    """
    digest_of = {
        "row_ref": str(candidate.get("ref") or ""),
        "standing_verdict_ref": str(((verdict or {}).get("refs") or [""])[0]),
        "store_index_url": index_by_url.get(str(candidate.get("url") or "").rstrip("/"), ""),
    }
    for leg in candidate_cells()["body_legs"]:
        digest = digest_of[str(leg)].removeprefix(REF_PREFIX)
        if digest and (exists is None or exists(digest)):
            return REF_PREFIX + digest
    return ""


def brief_time_gap(candidates: list[dict[str, Any]], verdicts: list[dict[str, Any]],
                   index_by_url: dict[str, str], *, exists: Callable[[str], bool] | None = None) -> list[dict[str, Any]]:
    """Rows whose BRIEF recorded no body while bytes exist now: a COUNT of LATER ACTS, never a contradiction (D-3344).

    This is the "reader with teeth" T-333 asked for, and it is a MEASUREMENT rather than a fault: with the cells
    declared brief-time, a row reading `not_attempted` next to a stored body is two true statements about two
    different moments. What it catches is the OTHER class - a row whose `resolve_state` says `stored` with no `ref`
    to point at, which is a brief that lost its own act - and any future reader that starts treating the cell as live
    again can be measured against this count instead of argued with.
    """
    standing = standing_verdicts(verdicts)
    gap: list[dict[str, Any]] = []
    for row in candidates:
        if str(row.get("ref") or ""):
            continue
        ref = body_ref(row, standing.get(str(row.get("candidate_id") or "")), index_by_url, exists=exists)
        if ref:
            gap.append({"candidate_id": str(row.get("candidate_id") or ""),
                        "question": str(row.get("question") or ""),
                        "resolve_state": str(row.get("resolve_state") or ""),
                        "ref": ref})
    return gap


def protected_refs(verdict_rows: list[dict[str, Any]], *, cited: set[str] | None = None) -> set[str]:
    """Every ref a prune may NOT touch: cited by a DECISION or by a STANDING VERDICT (D-3324, D-3342 clause 7).

    WHY BOTH CITERS, AND WHY THIS IS NOT A SECOND RULE. `config/acquisition.yaml#research_ref.prune_order` declares that
    a ref cited by a decision OR by a standing verdict is never a prune candidate, and until D-3344 only the decision
    half was implemented: `research_refs.retention_state` read `cited_refs()` and nothing else. MEASURED 2026-11-05 -
    50 distinct refs are cited by standing verdicts and 13 of them are cited by NO decision, so the prune plan that
    existed was 13 bodies away from deleting the evidence under the lane's own judgements. The standing order is
    `standing_verdicts` above (declared `latest_wins`), so a SUPERSEDED judgement does not protect its ref: its body
    may go, its row and its extract stay.
    """
    protected = set(cited_refs() if cited is None else cited)
    for row in standing_verdicts(verdict_rows).values():
        for value in row.get("refs") or []:
            digest = str(value).strip().removeprefix(REF_PREFIX)
            if digest:
                protected.add(digest)
    return protected


def verdict_problems(*, candidate_id: str, verdict: str, why: str, refs: list[str], judge: str, known: set[str],
                     standing: dict[str, dict[str, Any]], knobs: dict[str, Any], stance: str = "") -> list[str]:
    """Everything that makes this judgement INADMISSIBLE, empty when it may be appended (pure: controls drive it).

    TWO ORTHOGONAL AXES, and keeping them apart is the whole of D-3334. `stance` says what the source IS relative to
    the question; `verdict` says what WE will do about it. Collapsed into one word, `reference` meant both "this is
    worth citing" and "do nothing" - two unrelated facts carried by one cell - and the analyzer that must build a
    reading out of these rows would have had to guess which was meant. Both are required, and the pair is REFUSED
    when it contradicts itself (a source that is OFF-SUBJECT may not be one we propose to adapt).

    FOUR ADMISSIBILITY REFUSALS, each with the reason it exists: the candidate must be one this lane actually found
    (a verdict on a URL nobody enumerated is an opinion with no evidence base), the word must be one of the declared
    five (a sixth word is a vocabulary nobody proved), the why must clear the floor (a shrug with a label is not a
    judgement), and a verdict that PROPOSES WORK must cite a resolvable ref (that is the provenance spine). The
    stance adds a fifth and a sixth: it must be declared at all, and it must not contradict the action.

    AND A RULE THAT IS NOT ADMISSIBILITY: an IDEMPOTENCE guard. The SAME judge re-appending the SAME word, why and
    refs on the same candidate is refused as ledger inflation - pressing the key twice is not a second opinion.
    It is deliberately scoped to the same judge: a DIFFERENT judge recording the same verdict is CORROBORATION and is
    allowed (R5 - the generator and the verifier are different hands, and two independent hands agreeing is a fact
    worth having on the record).

    A SEVENTH REFUSAL, the hand itself (D-3336 / BUG-1288): a judge must NAME itself in the declared grammar. The two
    reserved prefixes (`none-deterministic:<rule>`, `human:<name>`) pass; a model judge must be `<model>:<mode>` with
    a mode from the declared list (read / classify), so `deepseek-v4-flash:agent-read` - the free suffix that was the
    whole defect - is refused. Sovereignty is a GRADE, not a refusal, and it is read off the SAME split: a model
    outside the local allowlist is `evidence`, not `decision`, and the refusal for citing it lives in the decision
    layer, never here - recording a cloud reading is honest, and append-only means it must stay on the record.
    """
    problems: list[str] = []
    if candidate_id not in known:
        problems.append("no candidate " + repr(candidate_id) + " in " + str(knobs["candidates"])
                        + " - a judgement on something the lane never enumerated is a judgement about nothing")
    judge_kind, _, judge_mode = judge_parts(judge, knobs)
    judge_modes = [str(m) for m in knobs["verdict_judge_vocabulary"]["modes"]]
    if judge_kind == "model" and judge_mode == "":
        problems.append("judge " + repr(judge) + " names a served model with no declared mode - a model judge is "
                        "<model>:<mode> and the mode is a declared reading (read / classify), never a free suffix "
                        "(D-3336 / BUG-1288)")
    elif judge_kind == "model" and judge_mode not in judge_modes:
        problems.append("judge " + repr(judge) + " names the mode " + repr(judge_mode) + " outside the declared "
                        "judge modes " + str(judge_modes) + " - a free suffix is the exact shape of BUG-1288: "
                        "`deepseek-v4-flash:agent-read` let a cloud hand name its own grade")
    stances = [str(word) for word in knobs["verdict_stance_vocabulary"]]
    if stance not in stances:
        problems.append("stance " + repr(stance) + " is outside the declared stance vocabulary " + str(stances)
                        + " - a judgement must say what the SOURCE IS before it says what we will DO (D-3334);"
                        + " the two axes were one field until the ledger had zero rows, which was the only free"
                        + " moment to split them")
    elif stance == "off_subject" and verdict in [str(word) for word in knobs["verdict_requires_ref"]]:
        problems.append("stance off_subject with action " + repr(verdict) + " contradicts itself - a source that"
                        + " does not address the question cannot be one we propose to adapt, reference or"
                        + " reverse-engineer; the honest action for an off-subject source is reject or defer")
    elif stance == "unreadable" and verdict != "defer":
        problems.append("stance unreadable with action " + repr(verdict) + " contradicts itself - a source whose"
                        + " body could not be read cannot be one we propose to adapt, reference or reverse-engineer"
                        + " (there is nothing to act on) nor one we reject (we could not read it, so we cannot know"
                        + " it is wrong); the only honest action for an unreadable source is defer")
    if verdict not in [str(word) for word in knobs["verdict_vocabulary"]]:
        problems.append("verdict " + repr(verdict) + " is outside the declared vocabulary "
                        + str(list(knobs["verdict_vocabulary"])))
    if len(why.strip()) < int(knobs["verdict_why_min_chars"]):
        problems.append("the why is " + str(len(why.strip())) + " char(s) and the declared floor is "
                        + str(knobs["verdict_why_min_chars"]) + " - a judgement nobody explained cannot be re-judged")
    if verdict in [str(word) for word in knobs["verdict_requires_ref"]] and not refs:
        problems.append("verdict " + repr(verdict) + " PROPOSES WORK and carries no ref - the three proposals in "
                        "the vocabulary (adapt / reference / reverse_engineer) may rest only on evidence that "
                        "resolves, while reject and defer may rest on nothing (D-3331)")
    prior = standing.get(candidate_id)
    if prior is not None and str(prior.get("verdict_by")) == judge and str(prior.get("verdict")) == verdict \
            and list(prior.get("refs") or []) == list(refs) and str(prior.get("why")) == why.strip():
        problems.append("this exact judgement by this same judge is already the standing one (verdict_seq "
                        + str(prior.get("verdict_seq")) + ", " + str(prior.get("verdict_at")) + ") - pressing the "
                        "key twice is not a second opinion, and a second judge agreeing is (so name them)")
    return problems


# ── THE MATCHING RULES (moved here 2026-11-05 to keep the entry point under the R5 100 KB cap; they are PURE
# text rules that read the SAME declared knobs this module already owns - stopwords and min_term_chars - and
# they have no socket and no writer, which is this module's whole charter) ──
#: What a WORD is, in one home (C12). It exists because the two verbs below need the same answer to "does this text
#: say that word" and they must not answer it differently: a search for the substring `rag` inside `storage` is how a
#: relevance gate passes a page about databases, so the GATE compares TOKENS (`subject_hits`) while the RANK counts
#: substrings (`lexical_hits`, where a false positive costs a rank and never a verdict). Two semantics, on purpose,
#: each declared where it is used.
TOKEN = re.compile(r"[a-z0-9]+")

def lexical_hits(candidate: CandidateLike, terms: list[str]) -> int:
    """How many of the question's terms appear in what the door SAID this candidate is (its title and note).

    A COUNT, NOT A SCORE, and it exists because of a MEASURED failure. The first brief this verb ever cut
    (2026-11-05, question "agent harness that researches a question end to end") resolved three arXiv papers on the
    ATLAS detector, B_s -> mu mu and binary-neutron-star neutrinos: the arXiv door answered, the round-robin gave the
    papers lane the first slots, and NOTHING in the ranking knew what the question had asked. A rank that cannot see
    relevance is a rank that lends lane order the authority of a judgement.

    So the count is computed from the door's own words (no model, no paraphrase, reproducible) and it is recorded on
    every row: a candidate with 0 is VISIBLE as off-topic instead of being silently first.
    """
    text = (candidate.title + " " + candidate.note).lower()
    return sum(1 for term in terms if term in text)


def subject_hits(candidate: CandidateLike, terms: list[str]) -> list[str]:
    """WHICH of the question's terms this candidate's own words NAME - as TOKENS, and empty when it names none.

    THIS IS A GATE, NOT A RANK, and the difference from `lexical_hits` is deliberate (BUG-1275, T-327 remedy a).
    A rank may be lenient - a substring hit that is wrong costs one position and the row stays visible with its
    count. A gate may not: it decides whether a lane may say "ok", so `rag` inside `storage` would let a database
    page certify a retrieval question. Tokens only, therefore, and the tokens are read from title, note AND url:
    MEASURED 2026-11-05, the code lane's honest answers (`LightRAG`, `microsoft/graphrag`, `infiniflow/ragflow`)
    carry no query term in their NAME - they carry it in their description - so a title+url gate would have called
    the healthiest lane silent, which is a false red and just as poisonous as the false green it replaces. (The audit
    of this verb then MEASURED that ONE row per door already passes, because `LightRAG`'s own note names all three
    terms: the note field is what makes this gate correct, and `canary_rows` is headroom, not a necessity.)

    The URL is read as text, not as a host list, because a host can lie about its subject while a slug cannot
    (`.../learn-retrieval-augmented-generation`).
    """
    tokens = set(TOKEN.findall((candidate.title + " " + candidate.note + " " + candidate.url).lower()))
    return [term for term in terms if term in tokens]


def body_mentions_query(body: str, query: str) -> bool:
    """Does the RESPONSE name any word of the query? FALSE is a reading: the page is not a result page FOR it.

    WHY THE DOOR ASKS THIS (BUG-1277, MEASURED 2026-11-05). `bing_html` answered HTTP 200 with ten `b_algo` blocks
    and not one of them was about the canary question: the first reading was German telecom forums, the second was
    Hungarian sports news, and the canary printed both as `ok` because its only question was "did a row come back".
    A result page ECHOES the query - in its title, its input value, its "results for" line - so the absence of every
    query term is the response declaring that it is not an answer to this question (a consent wall, a regional
    portal, a redirect). Dropping the rows and SAYING SO is the difference between a door that is silent and a door
    that fabricates.

    LENIENT IN ONE DIRECTION ONLY: a query whose terms are all below the declared floor (or all stopwords) cannot be
    judged, and then the answer is True - this function may refuse to certify a page, never a query.

    The vocabulary it uses is the BRIEF's own (`config/acquisition.yaml#research_ref.brief.stopwords` and
    `min_term_chars`), because "what counts as a word of the question" with a second home is the drift C12 forbids -
    and the cost of that coupling is declared here rather than discovered by a caller: the search verb now refuses
    to run when the brief's vocabulary is absent, which is the same refusal the brief itself makes.
    """
    terms = query_terms(query)
    if not terms:
        return True
    tokens = set(TOKEN.findall(body.lower()))
    return any(term in tokens for term in terms)


def query_terms(question: str) -> list[str]:
    """The question's SEARCHABLE terms: lowercased tokens at or above the declared length floor and outside the
    declared stopword list. Declared and not inferred (C12) - a relevance count whose vocabulary is a code default is
    a count every caller reads differently."""
    knobs = brief_knobs()
    stop = {str(word).lower() for word in knobs["stopwords"]}
    return [token for token in TOKEN.findall(question.lower())
            if len(token) >= int(knobs["min_term_chars"]) and token not in stop]
