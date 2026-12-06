"""Example design: L-bracket carrying a 30 N sensor load on its horizontal flange.

The vertical flange (x = 0 face) is bolted to a wall. The bend fillet radius `r` is the classic
stress-concentration lever: the optimiser and the stress plot both show why.

The 2 mm walls are at the limit of what the solid-tetrahedral mesh resolves on a part this size, so `eval` warns that
results may be under-resolved. That is the tool being honest: see references/simulation-playbook.md (mesh budget,
build_sim) before trusting stress numbers from a thin-walled part.
"""
import cadquery as cq

MATERIAL = "Al6061-T6"
PARAMS = {"t": 2.0, "w": 30.0, "L1": 60.0, "L2": 40.0, "r": 1.0, "hole": 5.0}


def build(p):
    t, w, L1, L2, r, hole = p["t"], p["w"], p["L1"], p["L2"], p["r"], p["hole"]
    base = cq.Workplane("XY").box(L1, w, t, centered=(False, True, False))      # horizontal flange z=0..t
    wall = cq.Workplane("XY").box(t, w, L2, centered=(False, True, False))      # vertical flange   x=0..t
    body = base.union(wall)
    if r > 0.05:                                                                 # inner bend fillet
        body = body.edges(cq.selectors.BoxSelector((t - 0.01, -w, t - 0.01), (t + 0.01, w, t + 0.01))).fillet(r)
    # sensor mounting hole near the free end of the horizontal flange
    body = body.faces(">Z").workplane(centerOption="CenterOfBoundBox").center(L1 / 2 - 10, 0).hole(hole)
    return body


def cases(p):
    t, w, L1 = p["t"], p["w"], p["L1"]
    wall_face = {"plane": {"axis": "x", "at": 0.0}}
    return {
        "static": {
            "type": "static",
            "fixed": [{"name": "wall", "region": wall_face}],
            "loads": [{"name": "sensor", "force": [0, 0, -30.0],
                       "region": {"box": [[L1 - 12, -w, t], [L1, w, t]], "normal": "+z"}}],
            # stress a few mm away from the fixed wall and its singular edge: the number you can trust
            "probes": [{"name": "bend", "region": {"box": [[t, -w, 0], [t + 12, w, t + 12]]}, "quantity": "vm_max"}],
        },
        "modal": {"type": "modal", "fixed": [{"region": wall_face}], "n_modes": 3,
                  "mesh": {"max_tets": 5000}},  # frequencies converge on a coarse P2 mesh: keep this case cheap
    }
