"""CadQuery helpers: load a design.py, build a single solid, export STEP/STL, report properties."""
import hashlib
import importlib.util
import os
import sys


def load_design(path):
    """Import design.py. It must define build(p); it may define PARAMS, MATERIAL and cases(p)."""
    path = os.path.abspath(path)
    name = "forge_design_" + hashlib.md5(path.encode()).hexdigest()[:8]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(path))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    if not hasattr(mod, "build"):
        raise AttributeError("%s must define build(p) returning a CadQuery Workplane/Assembly/Shape" % path)
    return mod


def default_params(mod):
    return dict(getattr(mod, "PARAMS", {}))


def to_solid(obj):
    """Return (cq.Shape, n_solids). Several touching solids are fused into one."""
    import cadquery as cq
    if isinstance(obj, cq.Assembly):
        obj = obj.toCompound()
    if isinstance(obj, cq.Workplane):
        vals = obj.vals()
        shape = vals[0] if len(vals) == 1 else cq.Compound.makeCompound(vals)
    elif isinstance(obj, cq.Shape):
        shape = obj
    else:
        raise TypeError("build() must return a cadquery Workplane, Assembly or Shape, got %r" % type(obj))
    solids = shape.Solids()
    if not solids:
        raise ValueError("build() produced no solid (empty result, or only faces/wires)")
    if len(solids) > 1:
        shape = solids[0].fuse(*solids[1:]).clean()
        solids = shape.Solids()
    return shape, len(solids)


def shape_info(shape, density_kgm3=None):
    bb = shape.BoundingBox()
    info = {
        "volume_mm3": float(shape.Volume()),
        "area_mm2": float(shape.Area()),
        "bbox_x": float(bb.xlen), "bbox_y": float(bb.ylen), "bbox_z": float(bb.zlen),
        "bbox_min": [float(bb.xmin), float(bb.ymin), float(bb.zmin)],
        "bbox_max": [float(bb.xmax), float(bb.ymax), float(bb.zmax)],
        "center_of_mass": [float(c) for c in shape.Center().toTuple()],
        "valid": bool(shape.isValid()),
        "n_solids": len(shape.Solids()),
    }
    if density_kgm3:
        info["mass_g"] = info["volume_mm3"] * float(density_kgm3) * 1e-6
    return info


def export(shape, out_dir, name="part", step=True, stl=True, tol=0.02, ang=0.2):
    """Write STEP (for CAD tools / manufacturing) and STL (for slicers / viewers)."""
    import cadquery as cq
    os.makedirs(out_dir, exist_ok=True)
    paths = {}
    wp = cq.Workplane(obj=shape)
    if step:
        paths["step"] = os.path.join(out_dir, name + ".step")
        cq.exporters.export(wp, paths["step"])
    if stl:
        paths["stl"] = os.path.join(out_dir, name + ".stl")
        try:
            shape.exportStl(paths["stl"], tol, ang)
        except Exception:
            cq.exporters.export(wp, paths["stl"], tolerance=tol, angularTolerance=ang)
    return paths
