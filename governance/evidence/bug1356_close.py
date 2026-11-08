
import sys
from pathlib import Path
sys.path.insert(0, ".")
from scripts.lib.write_guard import append_lines

BT = chr(96)
BUGLOG = Path("governance/buglog.md")
text = """## BUG-1356 (MED, FIXED 2026-11-08) — REMEDY 1 LANDED: THE DOOR NOW PUBLISHES EACH EDGE CLASS'S STATUS BESIDE ITS DATA, SO AN EMPTY {BT}contradicts{BT} LIST CANNOT MEAN TWO THINGS

**THE OWNER'S WORD WAS "GIVE YOUR MOST FUTUREPROOF AND RELIABLE RECOMMENDATION AND IMPLEMENT".** The recommendation
was remedy 1, DECLARE the absent classes, and the reason is a cost/accuracy asymmetry rather than caution: a
declaration is honest the day it lands and calls no model, while populating {BT}contradicts_fbs{BT} needs an S4/S5
judgement layer plus its own floor and measurement (R5 forbids the generator supplying its own verdict), i.e. an
accuracy nobody could state on the day it shipped. Populating the class remains a legitimate FUTURE capability; it
is not the fix for this defect, and the defect is what closes here.

**WHAT LANDED.**
1. {BT}config/pipeline_config.yaml#retrieval.graph.edge_classes{BT} — ONE home (C12) for which edge classes exist, which
   are populated, and why the others are not — with {BT}edge_class_statuses{BT} declaring the closed vocabulary
   (D-2987 pattern: a vocabulary that exists only inside its reader is a vocabulary the writer guesses at).
2. {BT}pipeline/pipeline_paths.py{BT} reads both FAIL-CLOSED ({BT}required_mapping{BT} / {BT}required_sequence{BT}) and
   validates every class carries payload_key, column, status, reason, and a status drawn from the declared tokens. A
   class published without a reason is the exact defect this bug is about, so it is an import-time error.
3. {BT}pipeline/retrieve.py::graph_aware_search{BT} attaches {BT}_graph_status{BT} to EVERY served row — {status,
   column, reason} per class, copied per row so one consumer cannot mutate another's — and the docstring says what
   closes the old reading and why the tokens are three rather than two.
4. {BT}scripts/check_graph_edge_classes.py{BT} is the control, and it reds in BOTH directions.

**THREE STATUS TOKENS, NOT TWO — THE ONE PLACE THIS GOES BEYOND THE BUG BLOCK'S OWN FRAMING.** The block named two
remedies and treated both empty classes as one phenomenon. Measured, they are two different facts and only one is
actionable: {BT}contradicts_fbs{BT} is {BT}absent_no_producer{BT} (nothing in this repo can ever write it, by design)
while {BT}prerequisite_fbs{BT} is {BT}absent_producer_disabled{BT} (stage4_5 edge enrichment exists and
{BT}stage4_5.enabled{BT} is false). The second is ONE RUN away from having data and the first needs a new layer, so an
agent asking "should I wait?" gets a different answer depending on which. Collapsing them into "absent" would discard
the only actionable half.

**THE CONTROL, SEEN TO FAIL (BUG-492).** Measured on the live store 2026-11-08: related 6,585/7,649; contradicts
0/7,649; prerequisites 0/7,649; payload {BT}_graph{BT} keys and {BT}_graph_status{BT} keys both exactly {related,
contradicts, prerequisites} → VERDICT OK, exit 0. It checks the DOOR and not the source: it runs one real
graph-aware answer and compares the keys the payload publishes against the keys the declaration names, so a fourth
class added in code without being declared reds as well — grepping retrieve.py for literals would have been a
control on formatting, not on behaviour. Then {BT}contradicts.status{BT} was mutated to {BT}populated{BT} in config:
RED, exit 1, "declared POPULATED but contradicts_fbs is empty on all 7649 canonical rows — the door tells every
caller this data is here while serving none of it". Config restored byte-identically; the check returned to OK. Both
directions are therefore exercised: a class declared absent that is later populated reds as a STALE declaration
(D-3034: a reason may not outlive the defect).

**WHAT THIS DOES NOT DO.** It does not populate anything, does not call a model, and does not write to the store. It
does not claim the similarity mesh is a knowledge graph — the four populated {BT}related_fbs{BT} types remain
co-location/nearness, and {BT}_graph_status.related.reason{BT} now says so in the payload itself, which is the
sentence a consumer needed and did not have. The two-line docstring claim that used to overstate it stays removed
(D-3273).

**WITNESS.** {BT}scripts/check_graph_edge_classes.py{BT} (the control) · {BT}pipeline/retrieve.py::graph_aware_search{BT}
({BT}_GRAPH_STATUS{BT}, {BT}fb["_graph_status"]{BT}) · {BT}config/pipeline_config.yaml#retrieval.graph{BT} · **D-3393**.
"""
lines = [l.replace("{BT}", BT) for l in text.splitlines()]
rep = append_lines(BUGLOG, lines, writer="governance/evidence/bug1356_close.py")
print(rep)
