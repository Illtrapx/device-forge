"""KiCad footprint files (.kicad_mod) -> this skill's land patterns, and the bundled subset of KiCad's official library.

Why: a generated land pattern is only as good as the numbers it was written from. The pads in
assets/footprints/kicad_subset.json were read from KiCad's own library files, so they are the pads KiCad would put on the board.
That checks the package family and the pin-1 corner. It does NOT check your particular part: the part's datasheet decides.

Reads the old '(module ...)' files (KiCad 5) and the newer '(footprint ...)' files (KiCad 6 and later). Y is flipped on import:
KiCad's library files have Y pointing down, this skill uses Y up. Only what the router, the checker and the exporters use is read:
pad number, position, size, shape, drill, and the courtyard box.

What is not supported is refused with a reason instead of guessed at: slotted drills, non-plated holes, custom-shaped pads and
back-side pads. Rounded pad corners are treated as square corners (a little more copper than KiCad would draw).
"""
import json
import math
import os
import re


class Unsupported(ValueError):
    """The footprint uses something this tool cannot represent (the message says what)."""


# ---- a small S-expression reader (the library files are plain parenthesised text) --------------------------------------

def _tokens(text):
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n":
            i += 1
        elif c == "(":
            yield "open", None
            i += 1
        elif c == ")":
            yield "close", None
            i += 1
        elif c == '"':
            j, buf = i + 1, []
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n:
                    j += 1
                buf.append(text[j])
                j += 1
            yield "atom", "".join(buf)
            i = j + 1
        else:
            j = i
            while j < n and text[j] not in " \t\r\n()":
                j += 1
            yield "atom", text[i:j]
            i = j


def parse_sexp(text):
    """Nested lists of strings. '(a (b c) d)' -> [['a', ['b', 'c'], 'd']]."""
    stack = [[]]
    for kind, val in _tokens(text):
        if kind == "open":
            stack.append([])
        elif kind == "close":
            if len(stack) < 2:
                raise ValueError("unbalanced ')' in footprint file")
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(val)
    if len(stack) != 1:
        raise ValueError("unbalanced '(' in footprint file")
    return stack[0]


def _kids(node, key):
    return [k for k in node if isinstance(k, list) and k and k[0] == key]


def _first(node, key):
    k = _kids(node, key)
    return k[0] if k else None


def _f(v):
    return float(v)


_SHAPES = {"rect": "rect", "roundrect": "rect", "trapezoid": "rect", "circle": "circle", "oval": "oval"}


def _pad(item, notes):
    # ['pad', number, type, shape, ['at', x, y, rot?], ['size', w, h], ['drill', ...], ['layers', ...], ...]
    if len(item) < 4:
        raise Unsupported("pad record too short")
    num, ptype, shape = item[1], item[2], item[3]
    if ptype == "np_thru_hole":
        raise Unsupported("non-plated hole (mounting peg)")
    layers = (_first(item, "layers") or ["layers"])[1:]
    copper = [l for l in layers if l.endswith(".Cu")]
    if not copper:
        return None                                   # paste / mask only aperture: no copper, not a pad
    if copper == ["B.Cu"]:
        raise Unsupported("back-side pad")
    if shape == "custom":
        raise Unsupported("custom-shaped pad")
    if shape not in _SHAPES:
        raise Unsupported("pad shape %r" % shape)
    if shape in ("roundrect", "trapezoid") and "rounded or trapezoid pad corners treated as square" not in notes:
        notes.append("rounded or trapezoid pad corners treated as square")
    at, size = _first(item, "at"), _first(item, "size")
    if at is None or size is None:
        raise Unsupported("pad without position or size")
    x, y = _f(at[1]), _f(at[2])
    rot = _f(at[3]) if len(at) > 3 else 0.0
    w, h = _f(size[1]), _f(size[2])
    r = rot % 180.0
    if abs(r - 90.0) < 1e-6:
        w, h = h, w
    elif min(r, 180.0 - r) > 1e-6:                    # an odd angle: use the box around the rotated pad
        c, s = abs(math.cos(math.radians(rot))), abs(math.sin(math.radians(rot)))
        w, h = w * c + h * s, w * s + h * c
        notes.append("pad rotated by %g degrees replaced by its bounding box" % rot)
    drill = 0.0
    d = _first(item, "drill")
    if d is not None:
        atoms = [v for v in d[1:] if isinstance(v, str)]
        if atoms and atoms[0] == "oval":
            raise Unsupported("slotted drill")
        drill = _f(atoms[0]) if atoms else 0.0
    return {"num": str(num), "x": round(x, 4), "y": round(-y, 4), "w": round(w, 4), "h": round(h, 4),
            "shape": _SHAPES[shape], "drill": round(drill, 4)}


def _courtyard(root):
    xs, ys = [], []
    for item in root:
        if not (isinstance(item, list) and item and item[0] in ("fp_line", "fp_rect", "fp_poly", "fp_circle", "fp_arc")):
            continue
        layer = _first(item, "layer")
        if not layer or layer[1] != "F.CrtYd":
            continue
        pts = []
        for key in ("start", "end", "center", "mid"):
            k = _first(item, key)
            if k:
                pts.append((_f(k[1]), _f(k[2])))
        pk = _first(item, "pts")
        if pk:
            pts += [(_f(p[1]), _f(p[2])) for p in _kids(pk, "xy")]
        if item[0] == "fp_circle" and len(pts) >= 2:  # centre + a point on the circle
            (cx, cy), (ex, ey) = pts[0], pts[1]
            r = math.hypot(ex - cx, ey - cy)
            pts = [(cx - r, cy - r), (cx + r, cy + r)]
        for px, py in pts:
            xs.append(px)
            ys.append(py)
    if not xs:
        return None
    return [round(min(xs), 4), round(-max(ys), 4), round(max(xs), 4), round(-min(ys), 4)]


def parse_kicad_mod(text):
    """-> {"name", "attr", "pads": [...], "court": [x0, y0, x1, y1], "notes": [...]}. Raises Unsupported with the reason."""
    tree = parse_sexp(text)
    if not tree or not isinstance(tree[0], list) or not tree[0] or tree[0][0] not in ("module", "footprint"):
        raise ValueError("not a KiCad footprint file")
    root = tree[0]
    notes = []
    pads = []
    for item in root:
        if isinstance(item, list) and item and item[0] == "pad":
            p = _pad(item, notes)
            if p is not None:
                pads.append(p)
    if not pads:
        raise Unsupported("no copper pads")
    attr = "smd"
    a = _first(root, "attr")
    if a and "through_hole" in a[1:]:
        attr = "through_hole"
    court = _courtyard(root)
    if court is None:
        m = 0.25
        court = [round(min(p["x"] - p["w"] / 2 for p in pads) - m, 4), round(min(p["y"] - p["h"] / 2 for p in pads) - m, 4),
                 round(max(p["x"] + p["w"] / 2 for p in pads) + m, 4), round(max(p["y"] + p["h"] / 2 for p in pads) + m, 4)]
        notes.append("no courtyard in the file: pad box plus 0.25 mm")
    return {"name": str(root[1]), "attr": attr, "pads": pads, "court": court, "notes": notes}


# ---- the bundled subset ------------------------------------------------------------------------------------------------

_BUNDLE = {}


def bundle_path():
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(here, "..", "..", "assets", "footprints", "kicad_subset.json"))


def load_bundle(path=None):
    """The bundled subset as a dict (empty if the file is missing). Cached per path."""
    path = path or bundle_path()
    if path not in _BUNDLE:
        data = {"_meta": {}, "footprints": {}}
        try:
            with open(path) as f:
                data = json.load(f)
        except (OSError, ValueError):
            pass
        fps = data.get("footprints", {})
        by_bare, alias = {}, {}
        for full, e in fps.items():
            by_bare.setdefault(full.split(":")[-1], full)
            if e.get("default"):
                for a in e.get("aliases", []):
                    alias.setdefault(a, full)
        _BUNDLE[path] = {"meta": data.get("_meta", {}), "fps": fps, "by_bare": by_bare, "alias": alias}
    return _BUNDLE[path]


def source_text():
    meta = load_bundle()["meta"]
    return "KiCad official library, snapshot %s (%s): pads read from KiCad's own file; the part's datasheet still decides" % (
        meta.get("snapshot_date", "?"), meta.get("kicad_generation", "older KiCad"))


def snapshot_date():
    return load_bundle()["meta"].get("snapshot_date", "?")


def _entry_to_footprint(full, e):
    from .footprints import Footprint
    return Footprint(e["name"], [dict(p) for p in e["pads"]], height=e.get("height", 1.0), kicad=full, polar=e.get("polar", False),
                     court=e["court"], source=source_text(), kind=e.get("kind", "ic"), origin="library")


def lookup_exact(name):
    """Footprint for 'Library:Name' or a bare library name, or None."""
    b = load_bundle()
    full = name if name in b["fps"] else b["by_bare"].get(name.split(":")[-1])
    if full and (":" not in name or name == full):
        return _entry_to_footprint(full, b["fps"][full])
    return None


def lookup_alias(short):
    """Footprint for a short name this skill uses ('R_0603', 'SOIC-14', 'PinHeader_1x02_P2.54mm'), or None."""
    b = load_bundle()
    full = b["alias"].get(short)
    return _entry_to_footprint(full, b["fps"][full]) if full else None


def names():
    return sorted(load_bundle()["fps"])


def deviation(a_pads, b_pads):
    """Largest difference (mm) in pad position, pad size or drill between two pad lists, after moving both so their pad centres
    average to the origin (a footprint's origin is a convention, e.g. KiCad puts pin 1 at the origin for through-hole parts).
    99.0 when the pad numbers or counts differ."""
    if len(a_pads) != len(b_pads):
        return 99.0
    def centred(pads):
        cx = sum(p["x"] for p in pads) / len(pads)
        cy = sum(p["y"] for p in pads) / len(pads)
        return sorted(({**p, "x": p["x"] - cx, "y": p["y"] - cy} for p in pads),
                      key=lambda p: (p["num"], round(p["x"], 3), round(p["y"], 3)))
    worst = 0.0
    for a, b in zip(centred(a_pads), centred(b_pads)):
        if a["num"] != b["num"]:
            return 99.0
        worst = max(worst, abs(a["x"] - b["x"]), abs(a["y"] - b["y"]), abs(a["w"] - b["w"]), abs(a["h"] - b["h"]), abs(a["drill"] - b["drill"]))
    return round(worst, 4)
