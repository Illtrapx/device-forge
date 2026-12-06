"""design.py template for device-forge: an L-bracket with a gusset (rib) and two bolt holes.

Copy to <project>/mech/design.py, then edit build() and cases() for the real part.

Contract with the toolchain (forge.py eval / optimize):
  PARAMS      dict of every dimension you may want to change: name -> default value (mm)
  MATERIAL    default material name (see scripts/forgelib/data/materials.json) or a dict
  build(p)    returns ONE connected solid: CadQuery Workplane / Assembly / Shape
  cases(p)    returns {"case_name": {...}}; simulation cases, regions may depend on p
  build_sim(p)  OPTIONAL. A simplified / symmetric / sub-section solid used for meshing instead of build(p).
              Needed for thin-walled housings (see references/simulation-playbook.md).

Rules that keep simulations meaningful:
  * Units: mm, N, MPa (= N/mm2), torque N*mm, pressure MPa.
  * Model what carries load. Leave out logos, tiny chamfers, thread detail.
  * Put fillets on inside corners that carry load, the solver shows a stress spike there otherwise.
  * Read stress with probes away from supports and load patches; their FEM peaks are numerical artefacts.
"""
import cadquery as cq

MATERIAL = "PETG"
PARAMS = {
    "t": 4.0,             # plate thickness
    "base_l": 60.0,       # base flange length (x)
    "base_w": 30.0,       # bracket width (y)
    "vert_h": 45.0,       # height of the vertical plate (z)
    "fillet_r": 3.0,      # inside corner radius where the plates meet
    "gusset_len": 20.0,   # rib size along the base and up the plate (0 = no rib)
    "gusset_t": 3.0,      # rib thickness
    "hole_d": 4.4,        # bolt clearance hole (M4)
    "hole_off": 10.0,     # hole centre distance from the free end of the base
}


def _holes(p):
    x = p["base_l"] - p["hole_off"]
    y = p["base_w"] / 2 - 7.0
    return [(x, -y), (x, y)]


def build(p):
    t, bl, bw, vh = p["t"], p["base_l"], p["base_w"], p["vert_h"]
    base = cq.Workplane("XY").box(bl, bw, t, centered=(False, True, False))
    vert = cq.Workplane("XY").box(t, bw, vh, centered=(False, True, False))
    body = base.union(vert)
    if p["fillet_r"] > 0.1:
        inner = cq.selectors.BoxSelector((t - 0.01, -bw, t - 0.01), (t + 0.01, bw, t + 0.01))
        body = body.edges(inner).fillet(p["fillet_r"])
    g = p["gusset_len"]
    if g >= 1.0:
        rib = (cq.Workplane("XZ").polyline([(t, t), (t + g, t), (t, t + g)]).close()
               .extrude(p["gusset_t"] / 2.0, both=True))
        body = body.union(rib)
    for (x, y) in _holes(p):
        body = body.cut(cq.Workplane("XY").circle(p["hole_d"] / 2).extrude(t + 2).translate((x, y, -1)))
    return body


def cases(p):
    t, bw, vh = p["t"], p["base_w"], p["vert_h"]
    fixed = [{"region": {"cyl": {"axis": "z", "center": [x, y], "r": p["hole_d"] / 2 + 0.05, "range": [0, t]}}}
             for (x, y) in _holes(p)]            # bolts hold the hole walls (slightly stiffer than reality)
    return {
        "pull": {
            "type": "static",
            "fixed": fixed,
            # 20 N outward + 10 N down on a 20 x 20 mm patch near the top of the plate (a cable pull + weight)
            "loads": [{"region": {"box": [[t - 0.01, -10, vh - 30], [t + 0.01, 10, vh - 10]]}, "force": [20, 0, -10]}],
            "probes": [{"name": "corner", "region": {"box": [[0, -bw, 0], [t + p["fillet_r"] + 1, bw, t + p["fillet_r"] + 1]]},
                        "quantity": "vm_max"}],
        },
    }
