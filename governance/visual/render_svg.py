#!/usr/bin/env python3
"""governance/visual/render_svg.py — the SAME atlas.yaml, drawn as SVG (and PNG), so it can be LOOKED AT.

WHY THIS FILE EXISTS. A .excalidraw file is editable but not viewable: it needs an app, and the MCP canvas
was not available when the owner asked to see the diagrams. A drawing that cannot be opened is not a
communication artefact. So: ONE spec (atlas.yaml), THREE renderers — .excalidraw for editing, .svg for
looking, .png for pasting into a message. Nothing is authored twice.

DESIGN BRIEF (governance/DESIGN_PRINCIPLES.md, binding):
  · colour = IMPLEMENTATION STATE only; role is a WORD printed on the shape (JB: one decision per element)
  · the legend is generated from the palette, so a colour that can be painted is always explained
  · no icons, no shadows, no gradients; typography carries the labels (MDS: text does 80%)
  · density is a feature — a node's `note` is rendered, because the explanation is the content (RA)

USAGE
    python3 governance/visual/render_svg.py             # all diagrams -> .svg
    python3 governance/visual/render_svg.py --png       # also .png (macOS qlmanage)
    python3 governance/visual/render_svg.py --check     # exit 1 if an .svg is stale
    python3 governance/visual/render_svg.py --selftest  # controls; writes nothing
"""
from __future__ import annotations

import argparse
import html
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
SPEC = HERE / "atlas.yaml"

#: colour = state. The SAME six states as render_excalidraw.STATE_STYLE and render_atlas_html.STATE.
STATE: dict[str, tuple[str, str]] = {
    "built": ("#a5d8ff", "#1971c2"),
    "gate": ("#fff3bf", "#e67700"),
    "human": ("#eebefa", "#a61e4d"),
    "danger": ("#ffc9c9", "#c92a2a"),
    "unwired": ("#e9ecef", "#868e96"),
    "planned": ("#d0bfff", "#6741d9"),
}

#: kind supplies the ROLE word and a default state (mirrors render_excalidraw.KIND_ROLE).
KIND_ROLE: dict[str, tuple[str, str]] = {
    "stage": ("built", "STAGE"),
    "gate": ("gate", "GATE"),
    "state": ("built", "RECORD"),
    "artifact": ("built", "FILE"),
    "decision": ("built", "LEG"),
    "danger": ("danger", "LOSS"),
    "missing": ("unwired", "NOT WIRED"),
    "planned": ("planned", "PLANNED"),
    "human": ("human", "OWNER"),
}

LEGEND: list[tuple[str, str]] = [
    ("built", "WIRED — does work"),
    ("gate", "WIRED — can REFUSE"),
    ("human", "OWNER WORD — only the owner"),
    ("danger", "WIRED — LOSES evidence today"),
    ("unwired", "BUILT · NOT CALLED"),
    ("planned", "PLANNED · NO CODE"),
]

MONO = "ui-monospace, SFMono-Regular, Menlo, monospace"
SANS = "-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif"


def _wrap(text: str, width_px: int, size: int) -> list[str]:
    """Greedy word wrap using a conservative per-character width estimate (no font metrics here)."""
    per = size * 0.56
    limit = max(8, int(width_px / per))
    out: list[str] = []
    for hard in str(text).split("\n"):
        line = ""
        for word in hard.split():
            cand = f"{line} {word}".strip()
            if len(cand) <= limit:
                line = cand
            else:
                if line:
                    out.append(line)
                line = word
        out.append(line)
    return out


def _esc(t: str) -> str:
    return html.escape(str(t), quote=True)


def build(diagram: dict[str, Any]) -> str:
    """Pure function: one diagram block -> an SVG document. No clock, no randomness, stable order."""
    st = {"node_w": 360, "node_h": 88, "lane_gap": 96, "row_gap": 28, "margin": 64,
          "title_size": 30, "lane_size": 19, "text_size": 15, "note_size": 13}
    st.update(diagram.get("style") or {})
    node_w = int(st["node_w"])
    margin = int(st["margin"])
    parts: list[str] = []
    y_title = 56
    parts.append(f'<text x="{margin}" y="{y_title}" font-family="{SANS}" font-size="{st["title_size"]}" '
                 f'font-weight="700" fill="#16191d">{_esc(diagram.get("title") or diagram.get("id"))}</text>')
    y = y_title + 32
    subtitle = str(diagram.get("subtitle") or "")
    if subtitle:
        for line in _wrap(subtitle, 1500, int(st["note_size"])):
            parts.append(f'<text x="{margin}" y="{y}" font-family="{SANS}" '
                         f'font-size="{st["note_size"]}" fill="#5c6672">{_esc(line)}</text>')
            y += 18
        y += 8

    # lanes = columns; nodes = stacked cards inside a column
    centre: dict[str, tuple[int, int, int, int]] = {}
    x = margin
    lanes = diagram.get("lanes") or []
    lane_bottoms: list[int] = []
    lefts: list[int] = []
    right_edges: list[int] = []
    for lane in lanes:
        lefts.append(x)
        label = str(lane.get("label") or "")
        label_w = int(len(label) * 0.64 * int(st["lane_size"]))
        ly = y
        if label:
            parts.append(f'<text x="{x}" y="{ly}" font-family="{MONO}" font-size="{st["lane_size"]}" '
                         f'font-weight="700" letter-spacing="0.06em" fill="#16191d">{_esc(label)}</text>')
            ly += int(st["lane_size"]) + 14
        cy = ly
        for node in lane.get("nodes") or []:
            nid = str(node["id"])
            kind = str(node.get("kind") or "stage")
            default_state, role = KIND_ROLE.get(kind, ("built", "STAGE"))
            state = str(node.get("state") or default_state)
            role = str(node.get("role") or role).upper()
            bg, fg = STATE.get(state, STATE["built"])
            text_lines = _wrap(str(node.get("text") or ""), node_w - 28, int(st["text_size"]))
            note = str(node.get("note") or "")
            note_lines = _wrap(note, node_w - 28, int(st["note_size"]))
            box_h = 24 + len(text_lines) * 19 + (10 + len(note_lines) * 16 if note_lines else 0) + 12
            dashed = ' stroke-dasharray="7 5"' if state in ("unwired", "planned") else ""
            sw = "3" if state in ("danger", "human") else "2"
            gid = f"g-{nid}"
            parts.append(f'<g id="{_esc(gid)}">')
            parts.append(f'<rect x="{x}" y="{cy}" width="{node_w}" height="{box_h}" rx="10" fill="{bg}" '
                         f'stroke="{fg}" stroke-width="{sw}"{dashed}/>')
            parts.append(f'<text x="{x + 14}" y="{cy + 18}" font-family="{MONO}" font-size="11" '
                         f'letter-spacing="0.08em" fill="{fg}">{_esc(role)}</text>')
            ty = cy + 38
            for line in text_lines:
                parts.append(f'<text x="{x + 14}" y="{ty}" font-family="{SANS}" font-size="{st["text_size"]}" '
                             f'font-weight="600" fill="#16191d">{_esc(line)}</text>')
                ty += 19
            if note_lines:
                ty += 6
                for line in note_lines:
                    parts.append(f'<text x="{x + 14}" y="{ty}" font-family="{SANS}" '
                                 f'font-size="{st["note_size"]}" fill="#3d4652">{_esc(line)}</text>')
                    ty += 16
            parts.append("</g>")
            centre[nid] = (x, cy, node_w, box_h)
            cy += box_h + int(st["row_gap"])
        lane_bottoms.append(cy)
        right_edges.append(x + max(node_w, label_w))
        x += max(node_w + int(st["lane_gap"]), label_w + 56)

    bottom = max(lane_bottoms) if lane_bottoms else y
    width = (max(right_edges) + margin) if right_edges else 2 * margin
    page_w = max(width, int(st.get("min_width", 0)))

    # edges: elbow from the bottom of source to the top of target (or side-to-side when same row)
    for src, dsts in (diagram.get("edges") or {}).items():
        if str(src) not in centre:
            continue
        sx, sy, sw, sh = centre[str(src)]
        for dst in (dsts if isinstance(dsts, list) else [dsts]):
            if str(dst) not in centre:
                continue
            tx, ty_, tw, _th = centre[str(dst)]
            if abs(tx - sx) < 4:                      # same column: straight down
                x1, y1 = sx + sw / 2, sy + sh
                x2, y2 = tx + tw / 2, ty_
                d = f"M{x1:.0f},{y1:.0f} L{x2:.0f},{y2:.0f}"
            else:                                     # next column: elbow
                x1, y1 = sx + sw, sy + sh / 2
                x2, y2 = tx, ty_ + 8
                mid = (x1 + x2) / 2
                d = f"M{x1:.0f},{y1:.0f} H{mid:.0f} V{y2:.0f} H{x2:.0f}"
            parts.append(f'<path d="{d}" fill="none" stroke="#868e96" stroke-width="1.5" marker-end="url(#arw)"/>')

    # legend under the drawing
    ly = bottom + 36
    lx = margin
    for state, meaning in LEGEND:
        bg, fg = STATE[state]
        dashed = ' stroke-dasharray="7 5"' if state in ("unwired", "planned") else ""
        parts.append(f'<rect x="{lx}" y="{ly}" width="20" height="20" rx="4" fill="{bg}" stroke="{fg}"{dashed}/>')
        parts.append(f'<text x="{lx + 28}" y="{ly + 15}" font-family="{MONO}" font-size="12" '
                     f'fill="#3d4652">{_esc(state.upper())} · {_esc(meaning)}</text>')
        lx += 28 + len(state.upper() + meaning) * 7 + 36
    parts.append(f'<text x="{margin}" y="{ly + 46}" font-family="{MONO}" font-size="11" fill="#868e96">'
                 f'role is the WORD on each box: STAGE · GATE · RECORD · FILE · LEG · LOSS · NOT WIRED · '
                 f'PLANNED · OWNER — generated from governance/visual/atlas.yaml, never hand-drawn</text>')
    height = ly + 70

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{page_w:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {page_w:.0f} {height:.0f}">'
        '<defs><marker id="arw" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#868e96"/></marker></defs>'
        f'<rect width="100%" height="100%" fill="#ffffff"/>' + "".join(parts) + "</svg>\n"
    )


def _selftest() -> int:
    ok = True
    spec = {"diagrams": [{"id": "t", "title": "T", "subtitle": "s", "style": {"node_w": 300},
                          "lanes": [{"label": "A", "nodes": [
                              {"id": "a", "text": "alpha claim", "kind": "stage"},
                              {"id": "b", "text": "beta gate", "kind": "gate", "note": "why it matters"}]},
                                    {"label": "B", "nodes": [{"id": "c", "text": "gamma", "kind": "human"}]}],
                          "edges": {"a": ["b", "c"], "b": "c"}}]}
    d1 = build(spec["diagrams"][0])
    d2 = build(spec["diagrams"][0])
    checks = [
        ("deterministic", d1 == d2),
        ("well formed", d1.startswith("<svg") and d1.rstrip().endswith("</svg>")),
        ("one group per node", d1.count('<g id="g-') == 3),
        ("box fills drawn from the state palette only",
         {c.lower() for c in re.findall(r'<rect[^>]*fill="(#[0-9a-fA-F]{6})"', d1)}
         <= {v[0].lower() for v in STATE.values()} | {"#ffffff"}),
        ("role is a word on every box", all(f">{w}<" in d1 for w in ("STAGE", "GATE", "OWNER"))),
        ("legend explains every state", all(s.upper() in d1 for s, _ in LEGEND)),
        ("notes are rendered (the explanation is content)", "why it matters" in d1),
        ("edges drawn", d1.count("marker-end") == 3),
    ]
    for name, good in checks:
        print(f"  {'ok  ' if good else 'FAIL'} {name}")
        ok = ok and good
    print(f"selftest: " + (f"PASS ({len(checks)} controls)" if ok else "FAIL"))
    return 0 if ok else 1


def _to_png(svg: Path) -> None:
    """Rasterise with headless Chrome. qlmanage CACHES by path+mtime and will happily hand back a stale
    thumbnail for a regenerated SVG — a preview that can be stale is a second source of truth (the exact
    defect the renderers exist to prevent), so the rasteriser is one that renders what is on disk."""
    exe = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    m = re.search(r'width="(\d+)" height="(\d+)"', svg.read_text()[:600])
    w, h = (m.group(1), m.group(2)) if m else ("2000", "1400")
    if exe.exists():
        subprocess.run([str(exe), "--headless", "--disable-gpu", "--hide-scrollbars",
                        "--default-background-color=ffffff", f"--window-size={w},{h}",
                        f"--screenshot={svg.with_suffix('.png')}", svg.resolve().as_uri()],
                       check=False, capture_output=True, timeout=120)
        return
    subprocess.run(["qlmanage", "-t", f"-s={max(int(w), int(h))}", "-o", str(svg.parent), str(svg)],
                   check=False, capture_output=True)
    produced = svg.parent / (svg.name + ".png")
    if produced.exists():
        produced.rename(svg.with_suffix(".png"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=str(SPEC))
    ap.add_argument("--png", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    spec = yaml.safe_load(Path(a.spec).read_text()) or {}
    stale = []
    for d in spec.get("diagrams") or []:
        doc = build(d)
        out = HERE / f"{d['id']}.svg"
        if a.check:
            if not out.exists() or out.read_text() != doc:
                stale.append(out.name)
            continue
        out.write_text(doc)
        print(f"wrote {out.relative_to(HERE.parent.parent)} ({len(doc):,} bytes)")
        if a.png:
            _to_png(out)
    if a.check:
        if stale:
            print("STALE: " + ", ".join(stale) + " — re-run without --check")
            return 1
        print(f"ok svg: {len(spec.get('diagrams') or [])} output(s) match the spec")
    return 0


if __name__ == "__main__":
    sys.exit(main())
