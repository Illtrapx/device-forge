"""Bench sensor arm with two mounting positions. Dimensions in mm, end load in N."""
import cadquery as cq

MATERIAL = "Al6061-T6"
PARAMS = {"length": 72, "width": 21, "thickness": 5, "hole": 5, "radius": 4}


def build(p):
    part = cq.Workplane("XY").box(p["length"], p["width"], p["thickness"], centered=(False, True, True))
    part = part.edges("|Z and >X").fillet(p["radius"])
    mounts = [(p["length"] - offset, 0) for offset in (15, 6)]
    return part.faces(">Z").workplane().pushPoints(mounts).hole(p["hole"])


def cases(p):
    return {"Sensor load": {
        "type": "static",
        "fixed": [{"region": {"plane": {"axis": "x", "at": 0}}}],
        "loads": [{"region": {"plane": {"axis": "x", "at": p["length"]}}, "force": [0, 0, -10]}]
    }}
