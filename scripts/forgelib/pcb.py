"""Board model for the PCB tools. One JSON file (board.json) holds everything: rules, outline, mounting holes, the netlist,
placement, tracks, vias. Units are millimetres, Y points UP, origin is the lower-left corner of the board. All parts are on
the top side; copper layers are "top" and "bottom".

    board.json = {name, rules, outline{w,h,r}, holes[{x,y,d,keepout}], netlist, net_classes, pour, place{ref:{x,y,rot,locked}},
                  hints{ref:{edge}}, custom_footprints, tracks[{net,layer,w,pts}], vias[{net,x,y,drill,pad}]}
"""
import copy
import json
import math

from . import footprints
from . import netlist as nlmod

RULES = {
    "default": {"track": 0.25, "power_track": 0.4, "clearance": 0.2, "via_drill": 0.3, "via_pad": 0.6, "min_track": 0.15,
                "min_drill": 0.3, "min_ring": 0.13, "hole_to_hole": 0.4, "edge_clearance": 0.3, "mask_margin": 0.05,
                "part_gap": 0.6, "silk_width": 0.15, "silk_height": 1.0, "silk_clearance": 0.15, "thickness": 1.6, "copper_oz": 1},
    "tight": {"track": 0.2, "power_track": 0.3, "clearance": 0.15, "via_drill": 0.3, "via_pad": 0.6, "min_track": 0.127,
              "min_drill": 0.3, "min_ring": 0.13, "hole_to_hole": 0.3, "edge_clearance": 0.25, "mask_margin": 0.05,
              "part_gap": 0.4, "silk_width": 0.15, "silk_height": 0.9, "silk_clearance": 0.15, "thickness": 1.6, "copper_oz": 1},
}
LAYERS = ("top", "bottom")


def new_board(nl, w, h, corner_r=1.0, holes=None, rules="default", rule_overrides=None, pour=True, name=None):
    """Start a board from a netlist dict. holes: list of (x, y, drill[, keepout_diameter])."""
    rl = dict(RULES[rules])
    rl.update(rule_overrides or {})
    classes = {}
    ground = [n for n, r in nl.get("rails", {}).items() if r.get("ground")] or [n for n in nl["nets"] if n.upper() in ("GND", "VSS", "0")]
    for n in nl["nets"]:
        if n in ground:
            continue
        if nl.get("rails", {}).get(n) is not None:
            classes[n] = {"width": rl["power_track"]}
    hl = []
    for hspec in holes or []:
        x, y, d = hspec[0], hspec[1], hspec[2]
        ko = hspec[3] if len(hspec) > 3 else d + 2.0
        hl.append({"x": float(x), "y": float(y), "d": float(d), "keepout": float(ko)})
    d = {"name": name or nl.get("name", "board"), "units": "mm", "rules": rl, "outline": {"w": float(w), "h": float(h), "r": float(corner_r)},
         "holes": hl, "netlist": copy.deepcopy(nl), "net_classes": classes,
         "pour": ({"enabled": True, "layer": "bottom", "net": ground[0], "relief_gap": 0.3, "relief_spoke": 0.3} if (pour and ground) else {"enabled": False}),
         "place": {}, "hints": {}, "custom_footprints": {}, "tracks": [], "vias": [], "log": []}
    return Board(d)


def load(path):
    with open(path) as f:
        return Board(json.load(f))


class Board:
    def __init__(self, d):
        self.d = d
        self.d.setdefault("place", {})
        self.d.setdefault("hints", {})
        self.d.setdefault("tracks", [])
        self.d.setdefault("vias", [])
        self.d.setdefault("holes", [])
        self.d.setdefault("net_classes", {})
        self.d.setdefault("custom_footprints", {})
        self.d.setdefault("pour", {"enabled": False})
        self.d.setdefault("log", [])
        self.rules = dict(RULES["default"])
        self.rules.update(d.get("rules", {}))
        self.nl = d["netlist"]
        self._pin_net = nlmod.pin_net_map(self.nl)
        self._fp = {}

    # ---- io -----------------------------------------------------------------------------
    def save(self, path):
        self.d["rules"] = self.rules
        with open(path, "w") as f:
            json.dump(self.d, f, indent=1)
        return path

    # ---- outline ----------------------------------------------------------------------------
    @property
    def width(self):
        return self.d["outline"]["w"]

    @property
    def height(self):
        return self.d["outline"]["h"]

    def outline_poly(self):
        from shapely.geometry import Polygon, box

        o = self.d["outline"]
        if o.get("pts"):
            return Polygon(o["pts"])
        w, h, r = o["w"], o["h"], o.get("r", 0.0)
        if r <= 0:
            return box(0, 0, w, h)
        return box(r, r, w - r, h - r).buffer(r, quad_segs=16)

    def hole_keepout_polys(self, extra=0.0):
        from shapely.geometry import Point

        return [Point(h["x"], h["y"]).buffer(h["keepout"] / 2.0 + extra, quad_segs=16) for h in self.d["holes"]]

    # ---- parts / pads ------------------------------------------------------------------------
    def fp(self, ref):
        if ref not in self._fp:
            self._fp[ref] = footprints.get(self.nl["parts"][ref]["footprint"], self.d.get("custom_footprints"))
        return self._fp[ref]

    def refs(self):
        return sorted(self.nl["parts"], key=_natural)

    def placement(self, ref):
        p = self.d["place"].get(ref)
        if not p or p.get("x") is None:
            return None
        return float(p["x"]), float(p["y"]), int(p.get("rot", 0)) % 360

    def set_place(self, ref, x, y, rot, locked=None):
        e = self.d["place"].setdefault(ref, {})
        e["x"], e["y"], e["rot"] = round(float(x), 4), round(float(y), 4), int(rot) % 360
        if locked is not None:
            e["locked"] = bool(locked)

    def net_of(self, ref, num):
        return self._pin_net.get("%s.%s" % (ref, num))

    def pads(self, refs=None):
        out = []
        for ref in (refs or self.refs()):
            pl = self.placement(ref)
            if pl is None:
                continue
            for p in self.fp(ref).pads_at(*pl):
                p["ref"] = ref
                p["net"] = self.net_of(ref, p["num"])
                out.append(p)
        return out

    def court(self, ref):
        pl = self.placement(ref)
        return None if pl is None else self.fp(ref).court_at(*pl)

    # ---- nets / widths ----------------------------------------------------------------------
    def ground_nets(self):
        g = [n for n, r in self.nl.get("rails", {}).items() if r.get("ground")]
        return g or [n for n in self.nl["nets"] if n.upper() in ("GND", "VSS", "0")]

    def track_width(self, net):
        cl = self.d["net_classes"].get(net, {})
        return float(cl.get("width", self.rules["track"]))

    def pour_net(self):
        p = self.d.get("pour", {})
        return p.get("net") if p.get("enabled") else None

    # ---- geometry --------------------------------------------------------------------------------
    def copper(self, layer):
        """All copper on one layer as dicts {poly, net, kind, ref, num}; net None = copper not on any net."""
        items = []
        for p in self.pads():
            if layer == "top" or p["thru"]:
                items.append({"poly": pad_poly(p), "net": p["net"], "kind": "pad", "ref": p["ref"], "num": p["num"]})
        for i, t in enumerate(self.d["tracks"]):
            if t["layer"] == layer:
                items.append({"poly": track_poly(t), "net": t["net"], "kind": "track", "idx": i})
        for i, v in enumerate(self.d["vias"]):
            items.append({"poly": via_poly(v), "net": v["net"], "kind": "via", "idx": i})
        return items

    def hole_list(self):
        """Every drilled hole as dicts {x, y, d, plated, what}."""
        out = []
        for p in self.pads():
            if p["drill"] > 0:
                out.append({"x": p["x"], "y": p["y"], "d": p["drill"], "plated": True, "what": "%s.%s" % (p["ref"], p["num"])})
        for v in self.d["vias"]:
            out.append({"x": v["x"], "y": v["y"], "d": v["drill"], "plated": True, "what": "via %s" % v["net"]})
        for i, h in enumerate(self.d["holes"]):
            out.append({"x": h["x"], "y": h["y"], "d": h["d"], "plated": False, "what": "mounting hole %d" % (i + 1)})
        return out

    def pour_polys(self):
        return compute_pour(self)

    # ---- helpers for the tools -----------------------------------------------------------------------
    def log(self, msg):
        self.d["log"].append(msg)


def _natural(ref):
    import re
    m = re.match(r"([A-Za-z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def pad_poly(p):
    from shapely.geometry import LineString, Point, box

    x, y, w, h = p["x"], p["y"], p["w"], p["h"]
    if p["shape"] == "circle":
        return Point(x, y).buffer(w / 2.0, quad_segs=16)
    if p["shape"] == "oval":
        if abs(w - h) < 1e-9:
            return Point(x, y).buffer(w / 2.0, quad_segs=16)
        if w > h:
            d = (w - h) / 2.0
            return LineString([(x - d, y), (x + d, y)]).buffer(h / 2.0, quad_segs=16)
        d = (h - w) / 2.0
        return LineString([(x, y - d), (x, y + d)]).buffer(w / 2.0, quad_segs=16)
    return box(x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)


def track_poly(t):
    from shapely.geometry import LineString, Point

    pts = [tuple(q) for q in t["pts"]]
    if len(pts) == 1:
        return Point(pts[0]).buffer(t["w"] / 2.0, quad_segs=8)
    return LineString(pts).buffer(t["w"] / 2.0, quad_segs=8, cap_style="round", join_style="round")


def via_poly(v):
    from shapely.geometry import Point

    return Point(v["x"], v["y"]).buffer(v["pad"] / 2.0, quad_segs=16)


def compute_pour(b, layer=None):
    """Copper pour for the configured net: board area minus (other copper + clearance), thermal reliefs on through-hole pins of
    the pour net, thin necks removed, islands that touch no pour-net copper dropped. Returns a shapely geometry or None."""
    from shapely.geometry import MultiPolygon, Point, Polygon, box
    from shapely.ops import unary_union

    P = b.d.get("pour", {})
    if not P.get("enabled"):
        return None
    layer = layer or P.get("layer", "bottom")
    net = P["net"]
    r = b.rules
    clr = r["clearance"] + 0.01
    inner = b.outline_poly().buffer(-r["edge_clearance"])
    for h in b.d["holes"]:
        inner = inner.difference(Point(h["x"], h["y"]).buffer(h["d"] / 2.0 + r["edge_clearance"] + 0.2, quad_segs=16))
    items = b.copper(layer)
    others = unary_union([it["poly"].buffer(clr, quad_segs=8) for it in items if it["net"] != net or it["net"] is None]) if items else Polygon()
    same_items = [it for it in items if it["net"] == net and it["net"] is not None]
    same = unary_union([it["poly"] for it in same_items]) if same_items else Polygon()
    area = inner.difference(others)
    gap, spoke = P.get("relief_gap", 0.3), P.get("relief_spoke", 0.3)
    for it in same_items:
        if it["kind"] != "pad":
            continue
        pad = next((q for q in b.pads([it["ref"]]) if q["num"] == it["num"]), None)
        if pad is None or not pad["thru"]:
            continue
        pp = it["poly"]
        ring = pp.buffer(gap, quad_segs=8).difference(pp)
        x, y = pad["x"], pad["y"]
        ext = max(pad["w"], pad["h"]) / 2.0 + gap + 0.2
        spokes = unary_union([box(x - ext, y - spoke / 2, x + ext, y + spoke / 2), box(x - spoke / 2, y - ext, x + spoke / 2, y + ext)])
        area = area.difference(ring.difference(spokes))
    eps = max(0.02, r["min_track"] * 0.45)
    area = area.buffer(-eps, quad_segs=4).buffer(eps, quad_segs=4)
    area = area.union(same) if not same.is_empty else area
    polys = list(area.geoms) if isinstance(area, MultiPolygon) else ([area] if not area.is_empty else [])
    keep = [p for p in polys if not same.is_empty and p.intersects(same)]
    if not keep:
        return None
    return unary_union(keep)
