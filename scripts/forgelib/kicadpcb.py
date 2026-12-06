"""KiCad board file (.kicad_pcb, format of KiCad 6, which KiCad 7 and 8 open and upgrade) written with kiutils.

Contents: nets, every part as a footprint (library id of the REAL KiCad footprint, pads from the generated land pattern, nets
on the pads), tracks, vias, board outline on Edge.Cuts, mounting holes, and the bottom ground pour as a zone (KiCad refills it:
open the board and press B).

KiCad uses Y DOWN, this tool uses Y up: file Y = -Y. The footprint angle is counter-clockwise on screen in both, and KiCad stores
each pad's angle including the footprint angle.

Verified here only by reading the file back (kiutils) and comparing every pad position and net with the model. It was NOT opened
in KiCad itself (not available in this environment): open it, run Tools > Update Footprints from Library to replace the generated
pad geometry with KiCad's own, then run KiCad's DRC."""
import math
import uuid

from kiutils.board import Board as KBoard
from kiutils.footprint import Attributes, DrillDefinition
from kiutils.footprint import Footprint as KFootprint
from kiutils.footprint import Pad as KPad
from kiutils.items.brditems import Segment, Via
from kiutils.items.common import Effects, Font, Net, Position
from kiutils.items.fpitems import FpText
from kiutils.items.gritems import GrLine
from kiutils.items.zones import FillSettings, Hatch, Zone, ZonePolygon

LAYER = {"top": "F.Cu", "bottom": "B.Cu"}


def _uid():
    return str(uuid.uuid4())


def _text(kind, text, x, y, layer, size=1.0):
    return FpText(type=kind, text=text, position=Position(x, y), layer=layer,
                  effects=Effects(font=Font(height=size, width=size, thickness=0.15)), tstamp=_uid())


def export(b, path):
    kb = KBoard.create_new()
    names = list(b.nl["nets"])
    num = {n: i + 1 for i, n in enumerate(names)}
    kb.nets = [Net(0, "")] + [Net(num[n], n) for n in names]
    r = b.rules
    for ref in b.refs():
        pl = b.placement(ref)
        if pl is None:
            continue
        x, y, rot = pl
        fp = b.fp(ref)
        part = b.nl["parts"][ref]
        lib, _, entry = fp.kicad.partition(":")
        if not entry:
            lib, entry = "device-forge", fp.kicad
        thru = any(p["drill"] > 0 for p in fp.pads)
        kf = KFootprint(libraryNickname=lib, entryName=entry, layer="F.Cu", position=Position(x, -y, rot), tstamp=_uid(),
                        attributes=Attributes(type="through_hole" if thru else "smd"))
        kf.graphicItems = [_text("reference", ref, 0, -2.0, "F.SilkS"), _text("value", part["value"], 0, 2.0, "F.Fab")]
        for p in fp.pads:
            net = b.net_of(ref, p["num"])
            if p["drill"] > 0:
                ptype, layers = "thru_hole", ["*.Cu", "*.Mask"]
            else:
                ptype, layers = "smd", ["F.Cu", "F.Paste", "F.Mask"]
            shape = {"rect": "rect", "oval": "oval", "circle": "circle"}[p["shape"]]
            pad = KPad(number=p["num"], type=ptype, shape=shape, position=Position(p["x"], -p["y"], rot),
                       size=Position(p["w"], p["h"]), layers=layers, tstamp=_uid())
            if p["drill"] > 0:
                pad.drill = DrillDefinition(diameter=p["drill"])
            if net is not None:
                pad.net = Net(num[net], net)
            pad.pinFunction = part["pins"].get(p["num"], {}).get("name")
            kf.pads.append(pad)
        kb.footprints.append(kf)
    for i, h in enumerate(b.d["holes"]):
        kf = KFootprint(libraryNickname="MountingHole", entryName="MountingHole_%.1fmm" % h["d"], layer="F.Cu",
                        position=Position(h["x"], -h["y"]), tstamp=_uid(), attributes=Attributes(type="exclude_from_bom"))
        kf.graphicItems = [_text("reference", "H%d" % (i + 1), 0, -h["d"], "F.SilkS")]
        kf.pads.append(KPad(number="", type="np_thru_hole", shape="circle", position=Position(0, 0), size=Position(h["d"], h["d"]),
                            drill=DrillDefinition(diameter=h["d"]), layers=["*.Cu", "*.Mask"], tstamp=_uid()))
        kb.footprints.append(kf)
    for t in b.d["tracks"]:
        pts = t["pts"]
        for a, c in zip(pts[:-1], pts[1:]):
            kb.traceItems.append(Segment(start=Position(a[0], -a[1]), end=Position(c[0], -c[1]), width=t["w"], layer=LAYER[t["layer"]],
                                         net=num[t["net"]], tstamp=_uid()))
    for v in b.d["vias"]:
        kb.traceItems.append(Via(position=Position(v["x"], -v["y"]), size=v["pad"], drill=v["drill"], layers=["F.Cu", "B.Cu"],
                                 net=num[v["net"]], tstamp=_uid()))
    pts = list(b.outline_poly().exterior.coords)
    for a, c in zip(pts[:-1], pts[1:]):
        kb.graphicItems.append(GrLine(start=Position(a[0], -a[1]), end=Position(c[0], -c[1]), layer="Edge.Cuts", width=0.1, tstamp=_uid()))
    P = b.d.get("pour", {})
    if P.get("enabled"):
        inner = b.outline_poly().buffer(-r["edge_clearance"])
        ring = [Position(x, -y) for x, y in list(inner.exterior.coords)[:-1]]
        kb.zones.append(Zone(net=num[P["net"]], netName=P["net"], layers=[LAYER[P.get("layer", "bottom")]], tstamp=_uid(),
                             hatch=Hatch("edge", 0.5), clearance=r["clearance"], minThickness=max(0.2, r["min_track"]),
                             fillSettings=FillSettings(yes=True, thermalGap=P.get("relief_gap", 0.3), thermalBridgeWidth=P.get("relief_spoke", 0.3)),
                             polygons=[ZonePolygon(coordinates=ring)]))
    kb.to_file(path)
    return path


def verify(b, path):
    """Read the file back and compare pad positions / nets / counts with the model. Returns a list of {check, ok, detail}."""
    res = []
    kb = KBoard.from_file(path)
    kn = {n.number: n.name for n in kb.nets}
    bad_pos, bad_net, n_pads = 0, 0, 0
    model = {(p["ref"], p["num"]): p for p in b.pads()}
    seen = 0
    for kf in kb.footprints:
        ref = next((g.text for g in kf.graphicItems if getattr(g, "type", "") == "reference"), None)
        if ref not in b.nl["parts"]:
            continue
        ang = math.radians(kf.position.angle or 0.0)
        for pad in kf.pads:
            u, v = pad.position.X, pad.position.Y
            # KiCad: y down, angle counter-clockwise on screen
            ax = kf.position.X + u * math.cos(ang) + v * math.sin(ang)
            ay = kf.position.Y - u * math.sin(ang) + v * math.cos(ang)
            m = model.get((ref, pad.number))
            n_pads += 1
            if m is None or abs(ax - m["x"]) > 1e-3 or abs(-ay - m["y"]) > 1e-3:
                bad_pos += 1
            want = m["net"] if m else None
            got = kn.get(pad.net.number) if pad.net else None
            if (got or None) != want:
                bad_net += 1
            seen += 1
    res.append({"check": "kicad: pad positions equal the model", "ok": bad_pos == 0 and n_pads == len(model), "detail": "%d pads read back, %d at the wrong place" % (n_pads, bad_pos)})
    res.append({"check": "kicad: pad nets equal the model", "ok": bad_net == 0, "detail": "%d pads with a different net" % bad_net})
    nseg = sum(len(t["pts"]) - 1 for t in b.d["tracks"])
    segs = [t for t in kb.traceItems if type(t).__name__ == "Segment"]
    vias = [t for t in kb.traceItems if type(t).__name__ == "Via"]
    res.append({"check": "kicad: tracks and vias", "ok": len(segs) == nseg and len(vias) == len(b.d["vias"]),
                "detail": "%d segments (model %d), %d vias (model %d)" % (len(segs), nseg, len(vias), len(b.d["vias"]))})
    return res
