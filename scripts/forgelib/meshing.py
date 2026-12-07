"""CAD shape -> tetrahedral mesh.

Primary backend is TetGen (keeps the CAD surface exactly, so supports and loads can be picked by
coordinates). fTetWild (pytetwild) is the fallback for messy / non-watertight geometry; it only
approximates the surface, so the reported geom_tol is larger and region selection gets looser.
TetGen is AGPL-licensed: fine for personal use, read its licence before hosting this as a service.
"""
import contextlib
from numbers import Integral
import os
import tempfile
import time

import numpy as np


class MeshError(RuntimeError):
    pass


def validate_tet_count(name, value):
    if isinstance(value, bool) or not isinstance(value, Integral) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")


def auto_h(volume, area, diag, max_tets=12000):
    """Pick an element size from the part's shape.

    t_est = 2V/A is the mean wall thickness for plate-like parts. Two P2 elements across the thinnest
    wall is enough for bending (validated in selftest). The element count is capped so one evaluation
    stays in the few-seconds range. Returns (h, status, est_tets) where status is
      "ok"                   mesh fits the budget
      "budget_limited"       element size was raised to fit; thin walls may be under-resolved
      "thin_wall_too_big"    walls are so thin that even one element across needs more than the budget:
                             simulate a symmetric slice / sub-model instead (build_sim in design.py)
    """
    t_est = 2.0 * volume / max(area, 1e-9)
    h = max(t_est / 2.0, diag / 60.0)

    def n_est(hh):
        return volume / (0.05 * min(hh, t_est) ** 3)
    status = "ok"
    while n_est(h) > max_tets and h < t_est:
        h *= 1.1
        status = "budget_limited"
    if n_est(h) > max_tets:
        status = "thin_wall_too_big"
    return float(h), status, float(n_est(h))


def tessellate(shape, h, ang=0.5):
    """CadQuery shape -> watertight trimesh surface (curved faces ~30 deg per facet at most)."""
    import trimesh
    tol = max(0.005, 0.03 * h)
    # OpenCascade keeps any earlier triangulation (e.g. from an STL export) on the shape and reuses it
    # when it is finer than requested, which silently inflates the mesh. Always start from a clean copy.
    try:
        shape = shape.copy(mesh=False)
    except Exception:  # noqa: BLE001
        from OCP.BRepTools import BRepTools
        BRepTools.Clean_s(shape.wrapped)
    verts, tris = shape.tessellate(tol, ang)
    V = np.array([[v.x, v.y, v.z] for v in verts], dtype=float)
    F = np.array(tris, dtype=np.int64)
    tm = trimesh.Trimesh(V, F, process=False)
    tm.merge_vertices()
    try:
        tm.update_faces(tm.nondegenerate_faces())
        tm.remove_unreferenced_vertices()
    except Exception:
        pass
    return tm


def _tetgen(V, F, h):
    import tetgen
    tg = tetgen.TetGen(V, F.astype(np.int32))
    maxvol = h ** 3 / (6.0 * np.sqrt(2.0))
    out = tg.tetrahedralize(order=1, mindihedral=10, minratio=1.5, maxvolume=maxvol,
                            quality=True, fixedvolume=True)
    return np.asarray(out[0], float), np.asarray(out[1], np.int64)


@contextlib.contextmanager
def _scratch_cwd():
    """fTetWild writes __tracked_surface.stl (hundreds of kB) into the current directory on every run.
    Run it in a throw-away folder so nothing is left in the user's project folder."""
    old = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="forge_tw_") as d:
        os.chdir(d)
        try:
            yield
        finally:
            os.chdir(old)


def _tetwild(V, F, h):
    try:
        import pytetwild
    except ModuleNotFoundError:           # pytetwild >= 0.3 imports pyvista for an optional accessor
        import sys
        import types
        sys.modules.setdefault("pyvista", types.ModuleType("pyvista"))
        import pytetwild
    with _scratch_cwd():
        nodes, tets = pytetwild.tetrahedralize(V, F.astype(np.int32), optimize=True,
                                               edge_length_abs=h, coarsen=False, epsilon=1e-3)
    nodes = np.asarray(nodes, float)
    tets = np.asarray(tets, np.int64)
    p = nodes[tets]
    vol = np.einsum("ij,ij->i", np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), p[:, 3] - p[:, 0])
    flip = vol < 0
    tets[flip] = tets[flip][:, [0, 2, 1, 3]]
    return nodes, tets


def quality(nodes, tets):
    """Shape quality q = 6*sqrt(2)*V / rms_edge^3 (1 = regular tetrahedron, ~0 = sliver)."""
    p = nodes[tets]
    vol = np.abs(np.einsum("ij,ij->i", np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), p[:, 3] - p[:, 0])) / 6.0
    pairs = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
    e2 = np.stack([((p[:, a] - p[:, b]) ** 2).sum(axis=1) for a, b in pairs], axis=1)
    rms = np.sqrt(e2.mean(axis=1))
    q = 6.0 * np.sqrt(2.0) * vol / np.maximum(rms ** 3, 1e-300)
    return {"min_quality": float(q.min()), "p01_quality": float(np.percentile(q, 1)),
            "mean_quality": float(q.mean()), "volume_mm3": float(vol.sum())}


def _mesh_loop(shape, h, backend, max_tets):
    attempts = 0
    while True:
        nodes, tets, info = _mesh_once(shape, h, backend)
        if max_tets is None or len(tets) <= max_tets or attempts >= 4:
            break
        h *= (len(tets) / float(max_tets)) ** (1.0 / 3.0) * 1.05
        attempts += 1
    info["retries"] = attempts
    return nodes, tets, info


def mesh_shape(shape, h, backend="auto", max_tets=None):
    """Mesh a CadQuery solid. Returns (nodes (n,3), tets (m,4), info dict).

    With max_tets set the element size is raised and the part re-meshed (up to 4 times) until the
    real element count fits, because curved faces and thin walls make the count hard to predict.
    TetGen is the primary mesher. Fillets on thin parts can make it over-refine (the element count stays far above
    the budget at any size) and produce sliver elements; then fTetWild is tried at the requested size and used if it
    fits the budget and either improves element quality or replaces an over-budget mesh with usable elements.
    """
    nodes, tets, info = _mesh_loop(shape, h, backend, max_tets)
    if backend == "auto" and info["backend"] == "tetgen" and (
            info["min_quality"] < 0.02 or (max_tets is not None and info["n_tets"] > max_tets)):
        try:
            n2, t2, i2 = _mesh_loop(shape, h, "tetwild", max_tets)
        except Exception:  # noqa: BLE001 - fTetWild missing or failed: keep the TetGen mesh, the quality warnings still apply
            return nodes, tets, info
        fits = max_tets is None or i2["n_tets"] <= max_tets
        better = i2["min_quality"] > info["min_quality"]
        fixes_budget = max_tets is not None and info["n_tets"] > max_tets and i2["min_quality"] >= 0.01
        if fits and (better or fixes_budget):
            i2["switched_from_tetgen"] = ("TetGen gave %d tets with minimum quality %.3f at %.2f mm (fine fillets make it over-refine); "
                                          "fTetWild used instead" % (info["n_tets"], info["min_quality"], info["h_mm"]))
            return n2, t2, i2
    return nodes, tets, info


def _mesh_once(shape, h, backend="auto"):
    t0 = time.time()
    tm = tessellate(shape, h)
    bb = tm.bounds
    diag = float(np.linalg.norm(bb[1] - bb[0]))
    V, F = np.asarray(tm.vertices, float), np.asarray(tm.faces, np.int64)
    errors = []
    order = ["tetgen", "tetwild"] if backend == "auto" else [backend]
    for name in order:
        if name == "tetgen" and not tm.is_watertight:
            errors.append("tetgen: surface is not watertight")
            continue
        try:
            nodes, tets = (_tetgen if name == "tetgen" else _tetwild)(V, F, h)
            if len(tets) == 0:
                raise MeshError("empty mesh")
            info = quality(nodes, tets)
            info.update({"backend": name, "h_mm": float(h), "n_tets": int(len(tets)),
                         "n_nodes": int(len(nodes)), "mesh_s": time.time() - t0,
                         "geom_tol": 1e-6 * diag if name == "tetgen" else 2e-3 * diag,
                         "surface_watertight": bool(tm.is_watertight)})
            if name == "tetwild":
                info["note"] = "fTetWild approximates the surface (~0.1% of bbox diagonal); supports/loads are matched with a looser tolerance"
            return nodes, tets, info
        except Exception as exc:  # noqa: BLE001 - try the next backend
            errors.append("%s: %s" % (name, str(exc)[:200]))
    raise MeshError("meshing failed (" + "; ".join(errors) + "). Check the solid is valid and watertight, "
                    "remove tiny features, or try a larger mesh size.")
