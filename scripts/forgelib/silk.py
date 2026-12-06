"""Silkscreen generation: part outlines, pin-1 / polarity marks, reference designators and a board label, drawn as strokes with a
built-in 14-segment font (no font files needed, so the Gerber output is plain lines and dots).
Everything is placed so that it stays clear of pads, vias, holes and the board edge; text that cannot be placed is reported."""
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from .pcb import pad_poly, via_poly

_SEG = {
    "a": ((0, 2), (1, 2)), "b": ((1, 2), (1, 1)), "c": ((1, 1), (1, 0)), "d": ((0, 0), (1, 0)), "e": ((0, 0), (0, 1)),
    "f": ((0, 1), (0, 2)), "g": ((0, 1), (0.5, 1)), "G": ((0.5, 1), (1, 1)), "h": ((0, 2), (0.5, 1)), "i": ((0.5, 2), (0.5, 1)),
    "j": ((1, 2), (0.5, 1)), "k": ((0, 0), (0.5, 1)), "l": ((0.5, 1), (0.5, 0)), "m": ((0.5, 1), (1, 0)),
}
_GLYPH = {
    "0": "abcdef", "1": "bc", "2": "abgGed", "3": "abcdgG", "4": "fgGbc", "5": "afgGcd", "6": "afgGcde", "7": "abc",
    "8": "abcdefgG", "9": "abcdfgG", "A": "abcefgG", "B": "abcdilG", "C": "adef", "D": "abcdil", "E": "adefgG", "F": "aefgG",
    "G": "adcefG", "H": "bcefgG", "I": "adil", "J": "bcde", "K": "efgjm", "L": "def", "M": "bcefhj", "N": "bcefhm", "O": "abcdef",
    "P": "abefgG", "Q": "abcdefm", "R": "abefgGm", "S": "afgGcd", "T": "ail", "U": "bcdef", "V": "efkj", "W": "bcefkm",
    "X": "hjkm", "Y": "hjl", "Z": "ajkd", "-": "gG", "+": "gGil", "/": "jk", "_": "d", " ": "", ".": "", "V": "efkj",
}


def text_size(s, h):
    cw = h / 2.0
    gap = 0.3 * h
    n = len(s)
    return n * cw + max(0, n - 1) * gap, h


def text_strokes(s, x, y, h, rot=0):
    """Line segments ((x1,y1),(x2,y2)) for text s whose lower-left corner is (x, y); rot 0 or 90 (counter-clockwise)."""
    cw, gap, sc = h / 2.0, 0.3 * h, h / 2.0
    segs = []
    for n, ch in enumerate(s.upper()):
        ox = n * (cw + gap)
        if ch == ".":
            segs.append(((ox + cw / 2, 0.0), (ox + cw / 2, 0.0)))
            continue
        for tok in _GLYPH.get(ch, "adefgG"):
            (x1, y1), (x2, y2) = _SEG[tok]
            segs.append(((ox + x1 * sc, y1 * sc), (ox + x2 * sc, y2 * sc)))
    out = []
    for (a, b) in segs:
        if rot % 180 == 90:
            a, b = (-a[1], a[0]), (-b[1], b[0])
        out.append(((x + a[0], y + a[1]), (x + b[0], y + b[1])))
    return out


def build(b):
    """Returns {"lines": [(x1,y1,x2,y2)], "dots": [(x,y,d)], "width": w, "skipped": [labels]}."""
    r = b.rules
    sw, sh = r["silk_width"], r["silk_height"]
    clear = r["silk_clearance"] + sw / 2.0
    pads = b.pads()
    forbid = [pad_poly(p).buffer(clear, quad_segs=4) for p in pads]
    forbid += [via_poly(v).buffer(clear, quad_segs=4) for v in b.d["vias"]]
    forbid += [Point(h["x"], h["y"]).buffer(h["d"] / 2.0 + 0.3 + sw / 2) for h in b.d["holes"]]
    inside = b.outline_poly().buffer(-(r["edge_clearance"] - 0.1 + sw / 2.0))
    off = r["silk_clearance"] + sw + 0.12
    lines, dots, skipped = [], [], []
    placed = []                                        # silk geometry so far (for text placement)
    obstacles = unary_union(forbid) if forbid else None

    def ok(poly):
        if not inside.contains(poly):
            return False
        if obstacles is not None and obstacles.intersects(poly):
            return False
        return not any(poly.intersects(q) for q in placed)

    outlines = {}
    for ref in b.refs():
        if b.placement(ref) is None:
            continue
        fp = b.fp(ref)
        ps = [p for p in pads if p["ref"] == ref]
        x0 = min(p["x"] - p["w"] / 2 for p in ps) - off
        y0 = min(p["y"] - p["h"] / 2 for p in ps) - off
        x1 = max(p["x"] + p["w"] / 2 for p in ps) + off
        y1 = max(p["y"] + p["h"] / 2 for p in ps) + off
        outlines[ref] = (x0, y0, x1, y1)
        rect = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
        for (a, c) in rect:
            seg = LineString([a, c]).buffer(sw / 2.0, quad_segs=2)
            # keep only the parts of the outline that stay clear of pads of OTHER parts, and of the board edge
            if inside.contains(seg) and not _hits_other(seg, pads, ref, r["silk_clearance"]):
                lines.append((a[0], a[1], c[0], c[1]))
                placed.append(seg)
        if fp.polar and ps:
            p1 = next((p for p in ps if p["num"] == "1"), ps[0])
            cx = x0 - 0.35 if abs(p1["x"] - x0) < abs(p1["x"] - x1) else x1 + 0.35
            cy = y1 + 0.35 if abs(p1["y"] - y1) < abs(p1["y"] - y0) else y0 - 0.35
            dot = Point(cx, cy).buffer(0.2)
            if ok(dot):
                dots.append((cx, cy, 0.4))
                placed.append(dot)
    for ref, (x0, y0, x1, y1) in sorted(outlines.items(), key=lambda kv: -((kv[1][2] - kv[1][0]) * (kv[1][3] - kv[1][1]))):
        tw, th = text_size(ref, sh)
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        cands = []
        for dist in (0.2, 0.7, 1.4):
            cands += [(cx - tw / 2, y1 + dist, 0), (cx - tw / 2, y0 - dist - th, 0), (x1 + dist, cy - th / 2, 0), (x0 - dist - tw, cy - th / 2, 0),
                      (x1 + dist + th, cy - tw / 2, 90), (x0 - dist, cy - tw / 2, 90)]
        for tx, ty, rot in cands:
            segs = text_strokes(ref, tx, ty, sh, rot)
            geom = unary_union([LineString(list(sg)) if sg[0] != sg[1] else Point(sg[0]) for sg in segs]).buffer(sw / 2.0, quad_segs=2)
            if ok(geom):
                for (a, c) in segs:
                    lines.append((a[0], a[1], c[0], c[1]))
                placed.append(geom.buffer(0.05))
                break
        else:
            skipped.append(ref)
    label = "%s" % b.d.get("name", "board")
    label = label.upper()[:18]
    tw, th = text_size(label, sh)
    W, H = b.width, b.height
    e = r["edge_clearance"] + 0.4
    for tx, ty in [(e, e), (W - e - tw, e), (e, H - e - th), (W - e - tw, H - e - th)]:
        segs = text_strokes(label, tx, ty, sh)
        geom = unary_union([LineString(list(s)) if s[0] != s[1] else Point(s[0]) for s in segs]).buffer(sw / 2.0, quad_segs=2)
        if ok(geom):
            for (a, c) in segs:
                lines.append((a[0], a[1], c[0], c[1]))
            placed.append(geom.buffer(0.05))
            break
    else:
        skipped.append("board label")
    return {"lines": lines, "dots": dots, "width": sw, "skipped": skipped}


def _hits_other(seg, pads, ref, clear):
    for p in pads:
        if seg.distance(pad_poly(p)) < clear:
            return True
    return False
