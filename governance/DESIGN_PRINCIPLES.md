# DESIGN PRINCIPLES — the standing brief for every visual artefact in this repository

**Status:** binding for any diagram, atlas, sheet or UI produced for or by Maxwell OS.
**Source:** the owner's brief, 2026-11-26 (Jack Butcher · Matt D. Smith · Rasmus Andersson) — design rules only.
**Scope exclusion, owner word 2026-11-26:** the object-model rules that came in the same message are NOT part of this
brief. This file governs how a claim is DRAWN; it says nothing about how an object is modelled.
**Doctrine file, not a decision** — it mints no D-number and overrides no rail; it binds HOW a claim is
shown, never WHICH claim is true.

## 1. The rules, as given

**Jack Butcher**
- Constraints are the product, not the problem.
- Remove until it hurts, then stop.
- One decision per element: **icon = type, colour = state, size = importance.**
- If you're adding, you haven't removed enough yet.

**Matt D. Smith**
- Test empty states first — the system is broken if they look wrong.
- States visible at rest — never hidden, never hover-only.
- Typography does 80% of the work — before adding a component, ask if text can do it.
- 4px base grid — no exceptions, no optical adjustments.

**Rasmus Andersson**
- Interface infrastructure should be invisible — the content is the UI.
- Consistency at the SYSTEM level, not the component level.
- Every interactive element must have resting, hover, and active states — all three, always.
- Density is a feature — information-rich interfaces respect the user's time.

**The two rules from the same brief that survive as design rules** (restated without the object model):
- The state badge answers "do I need to act?" before the reader reads the content.
- The system is honest about its own state — no aspirational badges.

## 2. How each rule binds THIS repo (the part that makes it enforceable)

| rule | what it forbids here | where it is checked |
|---|---|---|
| **One decision per element** | colour encoding TWO things at once. The first poster encoded ROLE in colour, so S1.3/S5/S6 read as "yellow stages". Colour now states implementation state ONLY; role is a text badge; size orders the card, not its importance. | `render_atlas_html.py` (`STATE` is the single palette; `role` is text) |
| **States visible at rest** | a state only on hover, or a filter that silently hides everything | control *state is visible without hovering* (badge in the markup, no `hover` inside a card); the filter paints an explicit **empty state** |
| **Typography does 80%** | icons, shadows, gradients, hero images, emoji as structure | control *no icons or emoji*; one type scale, tabular numbers |
| **4px grid** | 10px/13px/15px spacing, optical fudges | `--selftest` control *spacing is on the 4px grid*: every `padding`/`margin`/`gap` value must be `% 4 == 0` |
| **Remove until it hurts** | a legend that repeats the badge, a colour that repeats the label | the legend is generated FROM `STATE`, so it cannot drift |
| **Empty states first** | "no results" rendered as a blank page | `<p id="empty">` is in the DOM at rest and is shown only when nothing matches |
| **No aspirational badges** | STAGING a thing as wired because it is planned | the six states are derived from `atlas_v2.yaml#state`; `unwired` and `planned` are visually distinct from `built` |
| **Density is a feature** | one claim per screen with the rest collapsed | every stage carries mechanism · rules · knobs · failure modes · vocabulary |
| **Content is the UI** | chrome, borders-within-borders, containers around containers | one border per card; the page has no sidebar, no tabs, no drawer |

## 3. Two artefacts, two jobs, ONE encoding

- **POSTER** — `governance/visual/*.excalidraw` (spec: `atlas.yaml`). For *remembering*: one idea per frame,
  constrained to what a person can hold.
- **ATLAS** — `governance/visual/atlas.html` (spec: `atlas_v2.yaml`). For *deciding*: every stage with its
  mechanism, rules, knobs, failure modes and vocabulary.

Both use the **same six-colour state palette**, and in both artefacts **role is a word**, never a colour
(poster: an uppercase tag on the node; atlas: a text badge on the card). v1 of the poster coloured *role*, and the
owner read amber as "the yellow stages" instead of "the gates" — that misreading is the reason the rule exists, so
the poster was corrected rather than grandfathered. A reader who learns the palette once can read both artefacts,
which is what "consistency at the system level" means.

Each artefact still states its own encoding on its face, and the poster's legend is generated from the palette
itself, so it cannot drift from what the drawing paints.

## 4. The test to apply before publishing anything visual

1. Cover the colours: does it still read? (colour must be an accelerant, never the only channel)
2. Cover the notes: does the headline still answer "do I need to act?"
3. Delete every element you cannot name a decision for. If the page collapses, the element was load-bearing —
   put it back and name the decision it serves.
4. Print it in greyscale, and at 50%: both must still be legible.

## 5. A rule with no enforcement point is a slogan

`python3 governance/visual/render_atlas_html.py --selftest` runs **13 controls**; each one is a rule from §1 turned
into an exit code, so breaking the brief breaks the build instead of quietly shipping. The map:

| control | rule it enforces |
|---|---|
| `colour inside a card is STATE and nothing else` | JB one decision per element — the check is a set-inclusion test against the six-value palette, so a stray hex fails |
| `state is visible without hovering` | MDS visible at rest — badge must be in the card markup, `hover` must not appear inside a card |
| `spacing is on the 4px grid` | MDS 4px grid — every `padding`/`margin`/`gap` value must be `% 4 == 0` |
| `no icons or emoji (text does the work)` | MDS typography does 80% — no `<img`, no codepoint above U+1F000 |
| `every interactive element has 3 states` | RA resting + hover + active, asserted per selector (`nav a`, `nav input`) |
| `empty state present at rest` | MDS empty states first — `#empty` must exist in the DOM and default to `display:none` |
| `planned card is dashed` | JB no aspirational badges — `planned`/`unwired` are visually distinct from `built` |
| `role is a badge, never a colour` | JB one decision per element — role cannot be a second colour channel |
| `deterministic` · `one card per card` · `code mark rendered` · `no script tag escapes text` · `state badge present` | RA consistency at the system level — one template, one shape, no per-card drift |

`--check` then closes the loop on the other half of the brief: it exits 1 when `atlas.html` no longer matches
`atlas_v2.yaml`, so **stale drawing = failing build**, and the illustration can never become a second source of truth.
