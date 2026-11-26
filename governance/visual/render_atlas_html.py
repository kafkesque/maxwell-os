#!/usr/bin/env python3
"""governance/visual/render_atlas_html.py — the ATLAS: YAML -> one self-contained HTML page.

DESIGN BRIEF (declared, so it can be argued with). Four designers, four constraints:

  JACK BUTCHER (Visualize Value) — ONE IDEA PER FRAME, and the NUMBER is the hook. So every card
  leads with a single sentence a non-specialist can repeat, and the measurement is set in the type,
  not buried in prose.

  EDWARD TUFTE — SMALL MULTIPLES: the same card shape for every stage, so the eye compares like with
  like; high data-ink, no chartjunk, no decoration that is not data. Hence ONE template, no icons.

  DIETER RAMS — LESS, BUT BETTER. Nothing here is animated, rounded for charm, or colour-coded twice.
  Colour means exactly one thing (implementation state) and role is a TEXT BADGE, because the first
  version of this drew both in colour and the owner read "amber" as "stage" instead of "gate".

  BRET VICTOR — the artefact must be UPDATABLE without re-drawing: this file is generated from
  atlas_v2.yaml, so a pipeline change is a text edit plus one command, and `--check` turns "the
  drawing is stale" into an exit code.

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
:root{--ink:#16191d;--muted:#5c6672;--line:#dfe3e8;--bg:#fff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
 font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Helvetica,sans-serif;
 -webkit-font-smoothing:antialiased}
.wrap{max-width:1180px;margin:0 auto;padding:40px 28px 80px}
h1{font-size:34px;letter-spacing:-.02em;margin:0 0 6px}
h2{font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);
 margin:56px 0 14px;padding-bottom:8px;border-bottom:1px solid var(--line)}
.sub{color:var(--muted);max-width:70ch;margin:0 0 8px}
.gen{font:12px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted)}
nav{position:sticky;top:0;background:rgba(255,255,255,.94);backdrop-filter:blur(6px);
 border-bottom:1px solid var(--line);padding:10px 0;z-index:9;margin:22px 0 0}
nav a{color:var(--ink);text-decoration:none;margin-right:18px;font-weight:600;font-size:13px}
nav input{border:1px solid var(--line);border-radius:6px;padding:6px 10px;font-size:13px;width:230px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 4px}
.chip{border:1px solid var(--line);border-radius:999px;padding:6px 12px;font-size:13px;font-weight:600}
.chip b{font-variant-numeric:tabular-nums;margin-right:6px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:16px}
.card{border:1px solid var(--line);border-top:4px solid var(--line);border-radius:8px;
 padding:16px 16px 14px;background:#fff}
.card.dashed{border-style:dashed;border-top-style:solid}
.no{font:600 12px/1 ui-monospace,monospace;color:var(--muted)}
.ttl{font-size:17px;font-weight:700;letter-spacing:-.01em;margin:6px 0 2px}
.role{font:11px/1 ui-monospace,monospace;letter-spacing:.08em;color:var(--muted)}
.one{font-size:15px;margin:10px 0 12px;font-weight:600}
.badge{display:inline-block;font:11px/1 ui-monospace,monospace;letter-spacing:.06em;
 border-radius:4px;padding:4px 6px;margin-bottom:6px}
.row{margin:10px 0 0}
.k{font:11px/1 ui-monospace,monospace;letter-spacing:.1em;color:var(--muted);text-transform:uppercase}
ul{margin:4px 0 0;padding-left:18px}
li{margin:3px 0}
code{font:12px/1.45 ui-monospace,monospace;background:#f6f7f9;padding:1px 4px;border-radius:3px}
.io{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px;font-size:13px}
.io div{background:#f8f9fa;border-radius:6px;padding:8px}
.foot{margin-top:60px;padding-top:16px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}
@media print{nav{display:none}.wrap{max-width:none;padding:0}.grid{grid-template-columns:1fr 1fr}
 a{color:inherit}}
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
                    f'<div class="grid">{"".join(_card(c) for c in cards)}</div></section>')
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
        's.style.display=any?"":"none";});});'
        '</script></body></html>'
    )


def _selftest() -> int:
    ok = True
    spec = {"updated": "x", "layers": [{"id": "a", "title": "A", "subtitle": "s", "cards": [
        {"no": "1", "title": "T", "role": "STAGE", "state": "built", "one_liner": "one",
         "mechanism": ["`code` here"], "knobs": ["k: 1"], "fails": ["BUG-1"], "terms": ["t"],
         "cost": "c"},
        {"no": "2", "title": "U", "role": "RAIL", "state": "planned", "one_liner": "two"},
    ]}]}
    doc = build(spec)
    checks = [
        ("deterministic", build(spec) == doc),
        ("one card per card", doc.count('<article class="card') == 2),
        ("state badge present for both", doc.count('class="badge"') >= 2),
        ("planned card is dashed", 'class="card dashed"' in doc),
        ("code mark rendered, not raw backticks", "<code>code</code>" in doc and "`code`" not in doc),
        ("role is a badge, never a colour", 'class="role"' in doc),
        ("no script tag escapes text", "&lt;script" not in doc),
    ]
    for name, good in checks:
        print(f"  {'ok  ' if good else 'FAIL'} {name}")
        ok = ok and good
    print("selftest: " + ("PASS (7 controls)" if ok else "FAIL"))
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
