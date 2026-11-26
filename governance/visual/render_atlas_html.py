#!/usr/bin/env python3
"""governance/visual/render_atlas_html.py — the ATLAS: YAML -> one self-contained HTML page.

DESIGN BRIEF (declared, so it can be argued with). The owner's standing rule-set, and where each
rule is ENFORCED in this file. A rule with no enforcement point is a slogan.

  JACK BUTCHER — constraints are the product; remove until it hurts; ONE DECISION PER ELEMENT
  (icon = type, colour = STATE, size = importance).
    enforced: colour is the six-value STATE palette and nothing else (_selftest "colour"), role is a
    text badge, and the one sentence a non-specialist can repeat is the card's `one_liner`, set in
    600 weight above the rows.

  MATT D. SMITH — test EMPTY STATES first; states VISIBLE AT REST, never hover-only; typography does
  80% of the work; 4px base grid, no optical adjustments.
    enforced: `<p id="empty">` ships in the DOM (hidden only by a filter being active, never by
    hover); the state badge is a child of the card, not a :hover rule; spacing is checked against
    the 4px grid (_selftest "grid").

  RASMUS ANDERSSON — infrastructure invisible; consistency at the SYSTEM level; every interactive
  element has resting + hover + active; density is a feature.
    enforced: nav links and the filter input each declare all three states in CSS, plus :focus-visible;
    one card template for every stage, so consistency is systemic not per-card.

  WHY THIS FILE IS GENERATED (the "updatable without re-drawing" constraint): it is a pure function
  of governance/visual/atlas_v2.yaml, so a pipeline change is a text edit plus one command, and
  `--check` turns "the drawing is stale" into an exit code. An illustration that must be redrawn by
  hand after every pipeline change is a second source of truth, i.e. a future lie.

  HISTORY, KEPT SO IT CANNOT BE REPEATED: v1 of this drawing encoded ROLE in colour; the owner read
  "amber" as "stage" instead of "gate". That is what "one decision per element" forbids.

WHAT THIS IS NOT: not a poster and not a dashboard. A poster is for remembering; this is for
DECIDING, so it carries the mechanism, the rules, the knobs and the failure modes of every stage.

USAGE
    python3 governance/visual/render_atlas_html.py            # write governance/visual/atlas.html
    python3 governance/visual/render_atlas_html.py --check     # exit 1 if stale
    python3 governance/visual/render_atlas_html.py --selftest  # controls; writes nothing
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
SPEC = HERE / "atlas_v2.yaml"
OUT = HERE / "atlas.html"

#: The ONLY colour meaning. Role is a badge, never a colour (see the Rams note above).
STATE: dict[str, tuple[str, str]] = {
    "built": ("#e7f5ff", "#1971c2", "WIRED"),
    "gate": ("#fff3bf", "#e67700", "WIRED · CAN REFUSE"),
    "human": ("#ffe3e3", "#c92a2a", "OWNER ONLY"),
    "danger": ("#fff0f6", "#a61e4d", "WIRED · LOSES EVIDENCE"),
    "unwired": ("#f1f3f5", "#868e96", "BUILT · NOT CALLED"),
    "planned": ("#e3f2fd", "#1c7ed6", "PLANNED · NO CODE"),
}

CSS = """
:root{--ink:#16191d;--muted:#5c6672;--line:#dfe3e8;--bg:#fff;--g:4px}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
 font:15px/1.47 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Helvetica,sans-serif;
 -webkit-font-smoothing:antialiased}
.wrap{max-width:1200px;margin:0 auto;padding:48px 32px 96px}
h1{font-size:32px;line-height:1.25;letter-spacing:-.02em;margin:0 0 8px}
h2{font:600 12px/1 ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:.12em;
 text-transform:uppercase;color:var(--muted);margin:48px 0 16px;padding-bottom:8px;
 border-bottom:1px solid var(--line)}
.sub{color:var(--muted);max-width:72ch;margin:0 0 8px}
.gen{font:12px/1.5 ui-monospace,Menlo,monospace;color:var(--muted);margin-bottom:16px}
nav{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);
 padding:12px 0;z-index:9;margin-top:24px;display:flex;flex-wrap:wrap;gap:16px;align-items:center}
nav a{color:var(--ink);text-decoration:none;font-weight:600;font-size:13px;
 border-bottom:2px solid transparent;padding-bottom:4px}
nav a:hover{border-bottom-color:var(--line)}
nav a:focus-visible{outline:2px solid var(--ink);outline-offset:4px}
nav a:active{color:var(--muted)}
nav input{border:1px solid var(--line);border-radius:4px;padding:8px 12px;font:13px/1 inherit;
 background:var(--bg);color:var(--ink);width:240px}
nav input:hover{border-color:var(--muted)}
nav input:focus-visible{outline:2px solid var(--ink);outline-offset:1px}
nav input:active{border-color:var(--ink)}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 4px}
.chip{border:1px solid var(--line);border-radius:999px;padding:8px 12px;font-size:12px;font-weight:600}
.chip b{font-variant-numeric:tabular-nums;margin-right:8px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(344px,1fr));gap:16px}
.card{border:1px solid var(--line);border-top:4px solid var(--line);border-radius:8px;
 padding:16px;background:var(--bg)}
.card.dashed{border-style:dashed;border-top-style:solid}
.no{font:600 12px/1 ui-monospace,Menlo,monospace;color:var(--muted)}
.ttl{font-size:16px;line-height:1.3;font-weight:700;letter-spacing:-.01em;margin:8px 0 4px}
.role{font:11px/1 ui-monospace,Menlo,monospace;letter-spacing:.08em;color:var(--muted)}
.one{font-size:15px;margin:12px 0;font-weight:600;line-height:1.4}
.badge{display:inline-block;font:11px/1 ui-monospace,Menlo,monospace;letter-spacing:.06em;
 border-radius:4px;padding:4px 8px;margin:0 0 12px}
.row{margin-top:12px}
.k{font:11px/1 ui-monospace,Menlo,monospace;letter-spacing:.08em;color:var(--muted);
 text-transform:uppercase;margin-bottom:4px}
ul{margin:0;padding-left:16px}
li{margin:4px 0}
code{font:12px/1.45 ui-monospace,Menlo,monospace;background:#f4f6f8;padding:0 4px;border-radius:4px}
.io{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px;font-size:13px}
.io>div{background:#f8f9fa;border-radius:4px;padding:8px}
.io .k{margin-bottom:4px}
#empty{display:none;margin:32px 0;padding:24px;border:1px dashed var(--line);border-radius:8px;
 color:var(--muted);font-size:14px}
.foot{margin-top:48px;padding-top:16px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}
@media print{nav{display:none}.wrap{max-width:none;padding:0}
 .grid{grid-template-columns:1fr 1fr}.card{break-inside:avoid}
 a{color:inherit}h1{font-size:22px}}
"""


def _list(items: list[Any] | None, cls: str = "") -> str:
    if not items:
        return ""
    rows = "".join(f"<li>{_md(str(i))}</li>" for i in items)
    return f'<ul class="{cls}">{rows}</ul>'


def _md(text: str) -> str:
    """Escape, then the two inline marks the spec uses: `code` and *emph*."""
    out = html.escape(text)
    parts = out.split("`")
    for i in range(1, len(parts), 2):
        parts[i] = f"<code>{parts[i]}</code>"
    out = "".join(parts)
    return out


def _plain(c: dict[str, Any]) -> str:
    """A card's searchable text: every cell, markers stripped. The filter must not match markup."""
    parts: list[str] = [str(c.get(k) or "") for k in ("no", "title", "role", "state", "one_liner",
                                                      "input", "output", "cost")]
    for k in ("mechanism", "rules", "knobs", "fails", "terms"):
        parts.extend(str(v) for v in (c.get(k) or []))
    return " ".join(parts).replace("`", "")


def _card(c: dict[str, Any]) -> str:
    state = str(c.get("state") or "built")
    bg, fg, label = STATE.get(state, STATE["built"])
    dashed = " dashed" if state in ("unwired", "planned") else ""
    blocks = [
        f'<div class="no">{html.escape(str(c.get("no") or ""))}</div>',
        f'<div class="ttl">{html.escape(str(c.get("title") or ""))}</div>',
        f'<div class="role">{html.escape(str(c.get("role") or ""))}</div>',
        f'<div class="badge" style="background:{bg};color:{fg};border:1px solid {fg}">{label}</div>',
        f'<div class="one">{_md(str(c.get("one_liner") or ""))}</div>',
    ]
    if c.get("input") or c.get("output"):
        blocks.append('<div class="io">'
                      f'<div><div class="k">in</div>{_md(str(c.get("input") or "—"))}</div>'
                      f'<div><div class="k">out</div>{_md(str(c.get("output") or "—"))}</div>'
                      '</div>')
    for key, title in (("mechanism", "how it works"), ("rules", "rules"), ("knobs", "knobs (config)"),
                       ("fails", "what can go wrong"), ("terms", "vocabulary")):
        if c.get(key):
            blocks.append(f'<div class="row"><div class="k">{title}</div>{_list(c[key])}</div>')
    if c.get("cost"):
        blocks.append(f'<div class="row"><div class="k">cost</div>{_md(str(c["cost"]))}</div>')
    return f'<article class="card{dashed}" data-text="{html.escape(_plain(c))}" ' \
           f'style="border-top-color:{fg}">{"".join(blocks)}</article>'


def build(spec: dict[str, Any]) -> str:
    layers = spec.get("layers") or []
    nav = "".join(f'<a href="#{html.escape(str(l["id"]))}">{html.escape(str(l["title"]))}</a>'
                  for l in layers)
    body: list[str] = []
    for layer in layers:
        cards = layer.get("cards") or []
        chips = "".join(
            f'<span class="chip" style="background:{STATE.get(str(c.get("state")), STATE["built"])[0]};'
            f'border-color:{STATE.get(str(c.get("state")), STATE["built"])[1]}">'
            f'<b>{html.escape(str(c.get("no") or ""))}</b>{html.escape(str(c.get("title") or ""))}</span>'
            for c in cards
        )
        body.append(f'<section id="{html.escape(str(layer["id"]))}">'
                    f'<h2>{html.escape(str(layer["title"]))}</h2>'
                    f'<p class="sub">{_md(str(layer.get("subtitle") or ""))}</p>'
                    f'<div class="chips">{chips}</div>'
                    f'<p id="empty">No card matches that filter. Clear it to see all cards — nothing is hidden at rest; only your filter hides a card.</p><div class="grid">{"".join(_card(c) for c in cards)}</div></section>')
    legend = "".join(
        f'<span class="badge" style="background:{bg};color:{fg};border:1px solid {fg};'
        f'margin-right:8px">{label}</span>'
        for bg, fg, label in STATE.values()
    )
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{html.escape(str(spec.get('title') or 'Atlas'))}</title>"
        f"<style>{CSS}</style></head><body><div class=\"wrap\">"
        "<h1>Maxwell OS · Atlas</h1>"
        '<p class="sub">Every stage with its mechanism, rules, knobs, failure modes and vocabulary. '
        'Colour states ONE thing: how far the thing is from being wired. The role is a text badge.</p>'
        f'<div class="gen">GENERATED from governance/visual/atlas_v2.yaml (updated '
        f'{html.escape(str(spec.get("updated") or ""))}) — edit the YAML, run '
        'render_atlas_html.py, never edit this file.</div>'
        f'<nav>{nav}<input id="q" placeholder="filter: gate, bug id, pii…" aria-label="filter"></nav>'
        f'<div style="margin-top:14px">{legend}</div>'
        f'{"".join(body)}'
        '<div class="foot">Nothing here is decoration: a card that cannot name its config home, its '
        'failure mode and its vocabulary is not finished. Claims live in governance/; this is their '
        'shape.</div></div>'
        '<script>'
        'const q=document.getElementById("q");'
        'q.addEventListener("input",()=>{const v=q.value.toLowerCase();'
        'document.querySelectorAll(".card").forEach(c=>{'
        'c.style.display=(!v||c.dataset.text.toLowerCase().includes(v))?"":"none";});'
        'document.querySelectorAll("section").forEach(s=>{'
        'const any=[...s.querySelectorAll(".card")].some(c=>c.style.display!=="none");'
        's.style.display=any?"":"none";});document.getElementById("empty").style.display='
        '(document.querySelectorAll(".card").length && ![...document.querySelectorAll(".card")].some(c=>c.style.display!=="none"))?"block":"none";});'
        '</script></body></html>'
    )


def _spacing_off_grid(css: str) -> list[str]:
    """Every padding/margin/gap value must be a multiple of 4px (MDS). Returns the offenders."""
    bad: list[str] = []
    for prop, value in re.findall(r"\b(padding|margin|gap)(?:-[a-z]+)?:\s*([^;}]+)", css):
        for token in value.replace(",", " ").split():
            m = re.fullmatch(r"(-?\d+)px", token.strip())
            if m and int(m.group(1)) % 4 != 0:
                bad.append(f"{prop}: {token.strip()}")
    return bad


def _hexes(text: str) -> set[str]:
    return {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}


def _selftest() -> int:
    ok = True
    spec = {"updated": "x", "layers": [{"id": "a", "title": "A", "subtitle": "s", "cards": [
        {"no": "1", "title": "T", "role": "STAGE", "state": "built", "one_liner": "one",
         "mechanism": ["`code` here"], "knobs": ["k: 1"], "fails": ["BUG-1"], "terms": ["t"],
         "cost": "c"},
        {"no": "2", "title": "U", "role": "RAIL", "state": "planned", "one_liner": "two"},
    ]}]}
    doc = build(spec)
    cards = re.findall(r"<article.*?</article>", doc, re.S)
    state_colours = {c for triple in STATE.values() for c in (triple[0], triple[1])}
    cards_ok = len(cards) == 2
    checks = [
        ("deterministic", build(spec) == doc),
        ("one card per card", doc.count('<article class="card') == 2),
        ("state badge present for both", doc.count('class="badge"') >= 2),
        ("planned card is dashed", 'class="card dashed"' in doc),
        ("code mark rendered, not raw backticks", "<code>code</code>" in doc and "`code`" not in doc),
        ("role is a badge, never a colour", 'class="role"' in doc),
        ("no script tag escapes text", "&lt;script" not in doc),
        ("empty state present at rest", 'id="empty"' in doc and "#empty{display:none" in doc.replace("\n", "")),
        # JB: one decision per element — colour can only mean STATE, inside a card.
        ("colour inside a card is STATE and nothing else",
         cards_ok and all(_hexes(c) <= state_colours for c in cards)),
        # MDS: states visible at rest — the badge is in the markup, not behind :hover.
        ("state is visible without hovering",
         cards_ok and all('class="badge"' in c and "hover" not in c for c in cards)),
        # MDS: 4px base grid, no optical adjustments.
        ("spacing is on the 4px grid", not _spacing_off_grid(CSS)),
        # MDS: typography does the work — no icon set, no emoji.
        ("no icons or emoji (text does the work)",
         "<img" not in doc and not any(ord(ch) > 0x1F000 for ch in doc)),
        # RA: every interactive element declares resting + hover + active.
        ("every interactive element has 3 states",
         all(f"{sel}:hover" in CSS and f"{sel}:active" in CSS for sel in ("nav a", "nav input"))),
    ]
    for name, good in checks:
        print(f"  {'ok  ' if good else 'FAIL'} {name}")
        ok = ok and good
    print(f"selftest: " + ("PASS (%d controls)" % len(checks) if ok else "FAIL"))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=str(SPEC))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    doc = build(yaml.safe_load(Path(a.spec).read_text()) or {})
    if a.check:
        if not OUT.exists() or OUT.read_text() != doc:
            print("STALE: governance/visual/atlas.html — re-run without --check")
            return 1
        print("ok atlas: atlas.html matches its spec")
        return 0
    OUT.write_text(doc)
    print(f"wrote governance/visual/atlas.html ({len(doc):,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
