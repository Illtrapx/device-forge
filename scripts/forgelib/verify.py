"""Independent check of the exported fabrication files: read them back with gerbonara (a separate Gerber / Excellon
implementation) and compare with the board model. This catches scaling, polarity, orientation and format mistakes in the writers.

Checks: copper layers (shapes rebuilt from the files, compared by area difference), pad / via / drill positions and sizes, the
board outline, solder-mask openings, and silkscreen clearance to pads."""
import math
import os
import warnings

from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from .pcb import compute_pour, pad_poly, track_poly, via_poly


def _prim_geom(p):
    n = type(p).__name__
    if n == "Circle":
        return Point(p.x, p.y).buffer(p.r, quad_segs=16)
    if n == "Rectangle":
        g = box(p.x - p.w / 2, p.y - p.h / 2, p.x + p.w / 2, p.y + p.h / 2)
        if abs(p.rotation) > 1e-9:
            g = affinity.rotate(g, p.rotation, origin=(p.x, p.y), use_radians=True)
        return g
    if n == "Line":
        if abs(p.x1 - p.x2) < 1e-12 and abs(p.y1 - p.y2) < 1e-12:
            return Point(p.x1, p.y1).buffer(p.width / 2, quad_segs=8)
        return LineString([(p.x1, p.y1), (p.x2, p.y2)]).buffer(p.width / 2, quad_segs=8)
    if n == "ArcPoly":
        pts = [(q[0], q[1]) for q in p.outline]
        return Polygon(pts).buffer(0) if len(pts) >= 3 else None
    raise ValueError("unexpected gerbonara primitive %s" % n)


def gerber_geometry(path):
    """Shapely geometry of everything a Gerber file draws, honouring dark / clear polarity in drawing order."""
    from gerbonara import GerberFile
    g = GerberFile.open(path)
    acc = Polygon()
    for obj in g.objects:
        for p in obj.to_primitives():
            geom = _prim_geom(p)
            if geom is None or geom.is_empty:
                continue
            acc = acc.union(geom) if p.polarity_dark else acc.difference(geom)
    return acc, g


def _check(res, name, ok, detail):
    res.append({"check": name, "ok": bool(ok), "detail": detail})


def verify(b, files):
    """Returns a list of {check, ok, detail}. All ok means the files agree with the model."""
    res = []
    try:
        import gerbonara  # noqa: F401
    except Exception:
        return [{"check": "gerbonara available", "ok": False, "detail": "gerbonara is not installed: run forge.py doctor --install"}]
    from gerbonara import ExcellonFile
    pour = compute_pour(b)
    P = b.d.get("pour", {})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for layer, key in (("top", "copper_top"), ("bottom", "copper_bottom")):
            model = unary_union([it["poly"] for it in b.copper(layer)] + ([pour] if (pour is not None and P.get("layer", "bottom") == layer) else []))
            got, _ = gerber_geometry(files[key])
            diff = model.symmetric_difference(got).area
            tot = max(model.area, 1e-9)
            _check(res, "%s copper file matches the model" % layer, diff / tot < 0.01,
                   "area model %.2f mm2, from file %.2f mm2, difference %.3f mm2 (%.2f%%)" % (model.area, got.area, diff, 100 * diff / tot))
        for layer, key in (("top", "mask_top"), ("bottom", "mask_bottom")):
            if key not in files:
                continue
            got, g = gerber_geometry(files[key])
            n_expect = sum(1 for p in b.pads() if layer == "top" or p["thru"])
            n_got = len(g.objects)
            _check(res, "%s solder-mask openings" % layer, n_got == n_expect, "%d openings in file, %d pads in model" % (n_got, n_expect))
            allpads = unary_union([pad_poly(p) for p in b.pads() if layer == "top" or p["thru"]]) if n_expect else Polygon()
            _check(res, "%s mask covers every pad" % layer, allpads.is_empty or got.buffer(1e-6).contains(allpads),
                   "every pad lies inside a mask opening" if True else "")
        # outline
        edge, g = gerber_geometry(files["outline"])
        ol = b.outline_poly()
        minx, miny, maxx, maxy = ol.bounds
        (bx0, by0), (bx1, by1) = g.bounding_box()
        _check(res, "board outline size", abs(bx0 + 0.05 - minx) < 1e-3 and abs(by0 + 0.05 - miny) < 1e-3 and abs(bx1 - 0.05 - maxx) < 1e-3 and abs(by1 - 0.05 - maxy) < 1e-3,
               "file bounds %.3f..%.3f x %.3f..%.3f (line width included) vs board %.3f x %.3f" % (bx0, bx1, by0, by1, b.width, b.height))
        # the outline strokes must form a closed ring: union of strokes has exactly one hole
        ring = edge
        closed = (ring.geom_type == "Polygon" and len(ring.interiors) == 1) or (ring.geom_type == "MultiPolygon" and sum(len(q.interiors) for q in ring.geoms) == 1)
        _check(res, "board outline is closed", closed, "outline strokes enclose exactly one area" if closed else "outline has a gap or extra loops")
        # drills
        for kind, plated in (("drill_pth", True), ("drill_npth", False)):
            want = sorted((round(h["x"], 3), round(h["y"], 3), round(h["d"], 3)) for h in b.hole_list() if h["plated"] == plated)
            if kind not in files:
                _check(res, "%s file" % kind, not want, "no file written, %d holes expected" % len(want))
                continue
            x = ExcellonFile.open(files[kind])
            have = sorted((round(o.x, 3), round(o.y, 3), round(o.tool.diameter, 3)) for o in x.objects)
            _check(res, "%s holes match" % ("plated" if plated else "non-plated"), want == have, "%d holes in file, %d in model" % (len(have), len(want)))
        # silkscreen
        sk, g = gerber_geometry(files["silk_top"])
        pads = unary_union([pad_poly(p) for p in b.pads()])
        d = sk.distance(pads) if not sk.is_empty else 99.0
        _check(res, "silkscreen clear of pads", d >= b.rules["silk_clearance"] - 1e-3, "closest silkscreen to a pad: %.3f mm (rule %.2f)" % (d, b.rules["silk_clearance"]))
        inside = b.outline_poly().buffer(-b.rules["edge_clearance"] + 0.1)
        _check(res, "silkscreen inside the board", sk.is_empty or inside.buffer(1e-6).contains(sk), "silkscreen stays on the board")
    return res


def format_results(res):
    L = []
    for r in res:
        L.append("%-4s %-38s %s" % ("PASS" if r["ok"] else "FAIL", r["check"], r["detail"]))
    return "\n".join(L)
