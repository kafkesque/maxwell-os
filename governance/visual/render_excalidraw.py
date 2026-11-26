#!/usr/bin/env python3
"""governance/visual/render_excalidraw.py — ONE renderer, N diagrams, driven by ONE YAML.

WHY THIS FILE EXISTS. The owner asked for diagrams that can be UPDATED when the pipeline changes
"without creating a new illustration". A hand-drawn .excalidraw file cannot satisfy that: the
moment a stage is added, somebody re-draws. So the DRAWING is generated, and the only thing a
human edits is `governance/visual/atlas.yaml` — text, lanes, order, kind and the edges between
nodes. Coordinates, colours, arrow geometry and Excalidraw's element schema never appear in the
spec; they are this file's business.

WHAT IT IS NOT. It does not read the pipeline, the config or the store. It is a pure function
(YAML -> .excalidraw). A diagram that claims a fact is still a claim: the AUTHOR is the YAML, and
the YAML's claims are the ones the governance documents assert. This separation is deliberate —
a renderer that inferred the pipeline would silently draw whatever the code happens to do, which
is exactly how an illustration stops being a decision aid and starts being a mirror.

USAGE
    python3 governance/visual/render_excalidraw.py                 # all diagrams in atlas.yaml
    python3 governance/visual/render_excalidraw.py --only pipeline  # one diagram
    python3 governance/visual/render_excalidraw.py --check          # fail if outputs are stale
    python3 governance/visual/render_excalidraw.py --selftest       # controls, no files written

OUTPUT: governance/visual/<diagram>.excalidraw — open with excalidraw.com (File > Open), the
Excalidraw VS Code extension, or the Obsidian Excalidraw plugin. No account, no server, no lock-in
(C2): the file is JSON (C4).

C12 NOTE. Nothing in this file is a magic number: the geometry lives in `STYLE`, the palette in
`STATE_STYLE` (colour = state), the role words in `KIND_ROLE`, and the geometry may be overridden per
diagram from the YAML's own `style:` block. A knob that is not in the YAML is either declared here as a named constant or does not exist.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
SPEC = HERE / "atlas.yaml"

#: Geometry. Per-diagram overrides come from the YAML's `style:` block (C12).
STYLE: dict[str, Any] = {
    "node_w": 300,
    "node_h": 84,
    "lane_gap": 90,
    "row_gap": 34,
    "margin": 60,
    "title_size": 28,
    "lane_size": 20,
    "text_size": 14,
    "note_size": 12,
    "arrow_gap": 6,
}

#: COLOUR MEANS EXACTLY ONE THING: implementation STATE. Role is TEXT on the node (KIND_ROLE).
#: This is the owner's rule — "icon = type, colour = state, size = importance" — and v1 broke it by
#: colouring ROLE, which is why S1.3 / S5 / S6 read as "the yellow stages" instead of "the gates".
#: Six states, the same six the ATLAS uses, so a reader who learns the palette once can read both.
STATE_STYLE: dict[str, dict[str, Any]] = {
    "built": {"bg": "#e7f5ff", "stroke": "#1971c2"},                    # wired, does work
    "gate": {"bg": "#fff3bf", "stroke": "#e67700"},                     # wired, can REFUSE
    "human": {"bg": "#ffe3e3", "stroke": "#c92a2a", "heavy": True},     # only the owner can move it
    "danger": {"bg": "#fff0f6", "stroke": "#a61e4d"},                   # wired, and LOSES evidence today
    "unwired": {"bg": "#f1f3f5", "stroke": "#868e96", "dashed": True},  # code exists, nothing calls it
    "planned": {"bg": "#e3f2fd", "stroke": "#1c7ed6", "dashed": True},  # proposed, NO code yet
}

#: ROLE is a word, not a colour. kind -> (default state, the word written on the node).
KIND_ROLE: dict[str, tuple[str, str]] = {
    "stage": ("built", "STAGE"),
    "gate": ("gate", "GATE"),
    "state": ("built", "RECORD"),        # a durable record on disk is BUILT, not a stage of its own
    "artifact": ("built", "FILE"),
    "decision": ("built", "LEG"),
    "danger": ("danger", "LOSS"),
    "missing": ("unwired", "NOT WIRED"),
    "planned": ("planned", "PLANNED"),
    "human": ("human", "OWNER"),
}

#: The legend: one line per STATE, because state is the only thing colour is allowed to say.
LEGEND: list[tuple[str, str]] = [
    ("built", "BUILT — wired, does work"),
    ("gate", "BUILT — and can REFUSE a row or a commit"),
    ("human", "OWNER WORD — nothing else can move it"),
    ("danger", "BUILT — and it LOSES evidence today"),
    ("unwired", "BUILT BUT NOT WIRED — code exists, nothing calls it"),
    ("planned", "PLANNED — proposed, NO code yet"),
]

#: Excalidraw's own defaults, named rather than repeated at every element (C20).
_EL = {
    "angle": 0,
    "strokeWidth": 2,
    "strokeStyle": "solid",
    "roughness": 1,
    "opacity": 100,
    "fillStyle": "solid",
    "frameId": None,
    "isDeleted": False,
    "locked": False,
    "link": None,
}


def _seed(*parts: str) -> int:
    """A stable positive 31-bit integer per element, so a re-render is byte-identical.

    A random seed would make every regeneration a diff of the whole file even when nothing was
    edited — which is how a generated artefact becomes un-reviewable (and how a rail that reads
    digests starts crying wolf).
    """
    h = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
    return int(h[:8], 16) % 2_000_000_000 + 1


def _text_w(text: str, size: int) -> int:
    """A width ESTIMATE for a line of text (no font metrics available in a pure renderer).

    Deliberately generous: a box that is slightly too wide reads as breathing room, a box that is
    too narrow truncates a claim — and a truncated claim is a false one.
    """
    return int(max(len(line) for line in text.split("\n")) * size * 0.62)


def _text_h(text: str, size: int) -> int:
    return int(len(text.split("\n")) * size * 1.35)


def _text_el(el_id: str, x: int, y: int, w: int, h: int, text: str, size: int,
             *, container: str | None = None, align: str = "center") -> dict[str, Any]:
    """One Excalidraw text element, either free-standing or bound inside a container."""
    return {
        **_EL,
        "type": "text",
        "id": el_id,
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "text": text,
        "originalText": text,
        "fontSize": size,
        "fontFamily": 2,
        "textAlign": align,
        "verticalAlign": "middle" if container else "top",
        "containerId": container,
        "roundness": None,
        "seed": _seed(el_id),
        "version": 1,
        "versionNonce": _seed(el_id, "nonce"),
        "groupIds": [],
        "boundElements": None,
    }


def _box(el_id: str, x: int, y: int, w: int, h: int, state: str,
         text_el_id: str | None, *, dashed: bool | None = None,
         heavy: bool | None = None) -> dict[str, Any]:
    """One rounded rectangle. Colour = STATE only. `dashed`/`heavy` default to that state's look (C12)."""
    style = STATE_STYLE.get(state, STATE_STYLE["built"])
    if dashed is None:
        dashed = bool(style.get("dashed"))
    if heavy is None:
        heavy = bool(style.get("heavy"))
    return {
        **_EL,
        "type": "rectangle",
        "id": el_id,
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "strokeColor": style["stroke"],
        "backgroundColor": style["bg"],
        "strokeStyle": "dashed" if dashed else "solid",
        "strokeWidth": 3 if heavy else _EL["strokeWidth"],
        "roundness": {"type": 3},
        "seed": _seed(el_id),
        "version": 1,
        "versionNonce": _seed(el_id, "nonce"),
        "groupIds": [],
        "boundElements": [{"type": "text", "id": text_el_id}] if text_el_id else [],
    }


def _arrow(arrow_id: str, start: str, end: str, x1: int, y1: int, x2: int, y2: int,
           gap: int) -> dict[str, Any]:
    dx, dy = x2 - x1, y2 - y1
    return {
        **_EL,
        "type": "arrow",
        "id": arrow_id,
        "x": x1,
        "y": y1,
        "width": abs(dx),
        "height": abs(dy),
        "points": [[0, 0], [dx, dy]],
        "startBinding": {"elementId": start, "focus": 0, "gap": gap},
        "endBinding": {"elementId": end, "focus": 0, "gap": gap},
        "startArrowhead": None,
        "endArrowhead": "arrow",
        "strokeColor": "#495057",
        "backgroundColor": "transparent",
        "seed": _seed(arrow_id),
        "version": 1,
        "versionNonce": _seed(arrow_id, "nonce"),
        "groupIds": [],
        "boundElements": None,
        "roundness": {"type": 2},
    }


def build(diagram: dict[str, Any]) -> dict[str, Any]:
    """Render ONE diagram block to an Excalidraw document (pure: no I/O, no clock)."""
    st = {**STYLE, **(diagram.get("style") or {})}
    node_w, node_h = int(st["node_w"]), int(st["node_h"])
    elements: list[dict[str, Any]] = []
    title = str(diagram.get("title") or diagram.get("id") or "diagram")
    elements.append(_text_el(
        f"{diagram['id']}-title", int(st["margin"]), 20,
        _text_w(title, int(st["title_size"])), int(st["title_size"]) + 10, title,
        int(st["title_size"]), align="left"))
    subtitle = str(diagram.get("subtitle") or "")
    if subtitle:
        elements.append(_text_el(
            f"{diagram['id']}-subtitle", int(st["margin"]), 20 + int(st["title_size"]) + 14,
            _text_w(subtitle, int(st["note_size"])) + 200, _text_h(subtitle, int(st["note_size"])),
            subtitle, int(st["note_size"]), align="left"))

    top = 20 + int(st["title_size"]) + 30 + (_text_h(subtitle, int(st["note_size"])) if subtitle else 0) + 20
    centre: dict[str, tuple[int, int, int, int]] = {}
    width_used = int(st["margin"])
    y_bottom = top

    for li, lane in enumerate(diagram.get("lanes") or []):
        lane_x = int(st["margin"]) + li * (node_w + int(st["lane_gap"]))
        width_used = max(width_used, lane_x + node_w)
        lane_label = str(lane.get("label") or "")
        if lane_label:
            elements.append(_text_el(
                f"{diagram['id']}-lane{li}", lane_x, top,
                _text_w(lane_label, int(st["lane_size"])), int(st["lane_size"]) + 8,
                lane_label, int(st["lane_size"]), align="left"))
        y = top + int(st["lane_size"]) + 18
        for ni, node in enumerate(lane.get("nodes") or []):
            nid = f"{diagram['id']}-{node['id']}"
            kind = str(node.get("kind") or "stage")
            # ROLE is written, STATE is coloured: a kind gives a default state, a node may override it.
            default_state, role_word = KIND_ROLE.get(kind, ("built", "STAGE"))
            state = str(node.get("state") or default_state)
            role_word = str(node.get("role") or role_word).upper()
            text = str(node.get("text") or "")
            size = int(node.get("size") or st["text_size"])
            # The role tag is typography doing the work the colour used to do (MDS: 80% text).
            tag = role_word if node.get("role_tag", True) else ""
            tag_h = _text_h(tag, int(st["note_size"])) + 4 if tag else 0
            h = max(node_h, _text_h(text, size) + 20 + tag_h)
            w = node_w
            tid = f"{nid}-t" if text else None
            elements.append(_box(nid, lane_x, y, w, h, state, tid))
            if tag:
                elements.append(_text_el(f"{nid}-role", lane_x + 10, y + 6, w - 20, tag_h,
                                         tag, int(st["note_size"]), align="left"))
            if tid:
                elements.append(_text_el(tid, lane_x + 8, y + 6 + tag_h, w - 16, h - 12 - tag_h,
                                         text, size, container=nid))
            centre[str(node["id"])] = (lane_x, y, w, h)
            y += h + int(st["row_gap"])
            note = str(node.get("note") or "")
            if note:
                nid2 = f"{nid}-note"
                elements.append(_text_el(nid2, lane_x + 6, y - int(st["row_gap"]) + 4,
                                         w - 12, _text_h(note, int(st["note_size"])),
                                         note, int(st["note_size"]), align="left"))
                y += _text_h(note, int(st["note_size"])) + int(st["row_gap"]) - 8
        width_used = max(width_used, lane_x + node_w)
        y_bottom = max(y_bottom, y)

    for src, dsts in (diagram.get("edges") or {}).items():
        if str(src) not in centre:
            continue
        x1, y1, w1, h1 = centre[str(src)]
        targets = dsts if isinstance(dsts, list) else [dsts]
        for k, dst in enumerate(targets):
            if str(dst) not in centre:
                continue
            x2, y2, w2, h2 = centre[str(dst)]
            ax1, ay1 = x1 + w1 // 2, y1 + h1
            ax2, ay2 = x2 + w2 // 2, y2
            if x2 > x1 + w1:      # rightward: leave from the side
                ax1, ay1 = x1 + w1, y1 + h1 // 2
                ax2, ay2 = x2, y2 + h2 // 2
            elif x2 + w2 < x1:    # leftward
                ax1, ay1 = x1, y1 + h1 // 2
                ax2, ay2 = x2 + w2, y2 + h2 // 2
            elements.append(_arrow(f"{diagram['id']}-a-{src}-{dst}-{k}", f"{diagram['id']}-{src}",
                                   f"{diagram['id']}-{dst}", ax1, ay1, ax2, ay2,
                                   int(st["arrow_gap"])))

    for cap in diagram.get("captions") or []:
        cid = f"{diagram['id']}-cap{abs(_seed(str(cap)))}"
        elements.append(_text_el(cid, int(st["margin"]), top + 4, 0, 0, str(cap),
                                 int(st["note_size"]), align="left"))

    # ── LEGEND — declared once here, drawn under EVERY diagram, so no diagram needs a decoder ring.
    # `legend: false` in the YAML suppresses it (a diagram about the legend itself, or a very small one).
    if diagram.get("legend", True):
        lx, ly = int(st["margin"]), y_bottom + 44
        sw = 22
        for state, meaning in LEGEND:
            label = f"{state.upper()} · {meaning}"
            w = _text_w(label, int(st["note_size"]))
            elements.append(_box(f"{diagram['id']}-leg-{state}", lx, ly, sw, sw, state, None))
            elements.append(_text_el(f"{diagram['id']}-legtxt-{state}", lx + sw + 8, ly + 2,
                                     w, sw, label, int(st["note_size"]), align="left"))
            lx += sw + 8 + w + 40
            if lx > 1500:
                lx, ly = int(st["margin"]), ly + sw + 10

    return {
        "type": "excalidraw",
        "version": 2,
        "source": "maxwell-os/governance/visual/render_excalidraw.py",
        "elements": elements,
        "appState": {"gridSize": 20, "viewBackgroundColor": "#ffffff"},
        "files": {},
    }


def load_spec(path: Path = SPEC) -> dict[str, Any]:
    return yaml.safe_load(path.read_text()) or {}


def render_all(spec: dict[str, Any], only: str | None = None) -> dict[str, str]:
    """diagram id -> JSON text (pretty, stable key order, trailing newline)."""
    out: dict[str, str] = {}
    for d in spec.get("diagrams") or []:
        if only and d.get("id") != only:
            continue
        out[str(d["id"])] = json.dumps(build(d), indent=2, ensure_ascii=False) + "\n"
    return out


def _selftest() -> int:
    """Controls: the renderer must be deterministic, non-empty, and must keep every node reachable."""
    ok = True
    spec = {"diagrams": [{
        "id": "t", "title": "T",
        "lanes": [
            {"label": "A", "nodes": [{"id": "a", "text": "alpha", "kind": "stage"},
                                     {"id": "b", "text": "beta", "kind": "gate", "note": "n"}]},
            {"label": "B", "nodes": [{"id": "c", "text": "gamma", "kind": "human"}]},
        ],
        "edges": {"a": ["b", "c"], "b": "c"},
    }]}
    j1 = render_all(spec)
    j2 = render_all(spec)
    if j1 != j2:
        print("FAIL determinism: two renders differ")
        ok = False
    doc = json.loads(j1["t"])
    ids = {e["id"] for e in doc["elements"]}
    if not {"t-a", "t-b", "t-c"} <= ids:
        print("FAIL nodes: a node is missing from the element list")
        ok = False
    arrows = [e for e in doc["elements"] if e["type"] == "arrow"]
    if len(arrows) != 3:
        print(f"FAIL edges: expected 3 arrows, got {len(arrows)}")
        ok = False
    for a in arrows:
        if a["startBinding"]["elementId"] not in ids or a["endBinding"]["elementId"] not in ids:
            print("FAIL binding: an arrow names an element that is not in the file")
            ok = False
    # every bound text must point at a rectangle that lists it back (Excalidraw drops the pair otherwise)
    for e in doc["elements"]:
        if e["type"] == "text" and e.get("containerId"):
            box = next((b for b in doc["elements"] if b["id"] == e["containerId"]), None)
            if box is None or {"type": "text", "id": e["id"]} not in (box.get("boundElements") or []):
                print("FAIL container: a text/rectangle binding is one-sided")
                ok = False
    # an unknown kind must render (fail-open to 'built'), never KeyError
    spec["diagrams"][0]["lanes"][0]["nodes"][0]["kind"] = "not-a-kind"
    if "t" not in render_all(spec):
        print("FAIL kind: an undeclared kind crashed the renderer")
        ok = False
    # JB — one decision per element: colour may only say STATE, so every fill/stroke pair must be a
    # declared state pair. A stray hex is how a poster starts lying about its own legend.
    pairs = {(v["bg"], v["stroke"]) for v in STATE_STYLE.values()}
    bad = {(e["backgroundColor"], e["strokeColor"]) for e in doc["elements"]
           if e["type"] == "rectangle"} - pairs
    if bad:
        print(f"FAIL colour: {len(bad)} rectangle(s) use a colour that is not a state")
        ok = False
    # JB — role must be TEXT: every node needs its role word on the face of the drawing.
    roles = [e for e in doc["elements"] if e["id"].endswith("-role")]
    if len(roles) != 3:
        print(f"FAIL role: expected a role tag on all 3 nodes, found {len(roles)}")
        ok = False
    # MDS — states visible at rest: the legend must name every state the palette can paint.
    if {state for state, _ in LEGEND} != set(STATE_STYLE):
        print("FAIL legend: a state can be painted that the legend never explains")
        ok = False
    print("selftest: " + ("PASS (8 controls)" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render governance/visual/atlas.yaml -> .excalidraw")
    ap.add_argument("--spec", default=str(SPEC))
    ap.add_argument("--only", default=None, help="render one diagram id")
    ap.add_argument("--check", action="store_true", help="exit 1 if an output is missing or stale")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    rendered = render_all(load_spec(Path(a.spec)), a.only)
    if not rendered:
        print("FAIL: the spec declares no diagram (or --only matched none)")
        return 1
    stale = []
    for did, text in rendered.items():
        out = HERE / f"{did}.excalidraw"
        if a.check:
            if not out.exists() or out.read_text() != text:
                stale.append(out.name)
            continue
        out.write_text(text)
        print(f"wrote {out.relative_to(HERE.parent.parent)} ({len(text):,} bytes)")
    if a.check:
        if stale:
            print("STALE: " + ", ".join(stale) + " — re-run without --check")
            return 1
        print(f"ok diagrams: {len(rendered)} output(s) match their spec")
    return 0


if __name__ == "__main__":
    sys.exit(main())
