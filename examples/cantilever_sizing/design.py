"""Worked example: size a cantilever arm (aluminium) for minimum mass.

Load 20 N at the free end, arm length 100 mm, deflection <= 1.5 mm, stress at mid-span <= 45 MPa.
Hand calculation: stress is the binding limit, b*h^2 >= 6*P*(L-49)/45 = 136 mm^3, so with the width
at its lower bound b = 3 mm the thickness is h = 6.73 mm and the arm weighs 5.45 g.
(Deflection 4PL^3/(E b h^3) is then 1.26 mm, inside its 1.5 mm limit.)
"""
import cadquery as cq

L = 100.0
P = 20.0
MATERIAL = "Al6061-T6"
PARAMS = {"b": 6.0, "h": 6.0}          # width and thickness of the arm, mm


def build(p):
    return cq.Workplane("XY").box(L, p["b"], p["h"], centered=(False, True, True))


def cases(p):
    b, h = p["b"], p["h"]
    return {"static": {
        "type": "static",
        "fixed": [{"region": {"plane": {"axis": "x", "at": 0}}}],
        "loads": [{"region": {"plane": {"axis": "x", "at": L}}, "force": [0, 0, -P]}],
        # read stress mid-span, away from the support where FEM stress is a numerical singularity
        "probes": [{"name": "mid", "region": {"box": [[49, -b, -h], [51, b, h]]}, "quantity": "vm_max"}],
    }}
