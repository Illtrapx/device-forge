"""Headless renders (matplotlib) so the design can be *looked at*: geometry, stress, deformation, temperature."""
import os

import numpy as np


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    return plt, Poly3DCollection


VIEWS = (("iso", 24, -58), ("front", 0, -90), ("top", 90, -90))


def _draw(tri_xyz, colors, out, title, cbar=None, views=VIEWS, size=(13.5, 4.6)):
    plt, Poly3DCollection = _plt()
    fig = plt.figure(figsize=size, dpi=120)
    lo = tri_xyz.reshape(-1, 3).min(axis=0)
    hi = tri_xyz.reshape(-1, 3).max(axis=0)
    span = np.maximum(hi - lo, 1e-9)
    for i, (name, elev, azim) in enumerate(views):
        ax = fig.add_subplot(1, len(views), i + 1, projection="3d")
        pc = Poly3DCollection(tri_xyz, facecolors=colors, edgecolors="none", linewidths=0)
        ax.add_collection3d(pc)
        ax.set_xlim(lo[0], hi[0])
        ax.set_ylim(lo[1], hi[1])
        ax.set_zlim(lo[2], hi[2])
        ax.set_box_aspect(span, zoom=0.88)
        ax.view_init(elev=elev, azim=azim)
        ax.set_title(name, fontsize=9)
        ax.set_axis_off()
    fig.suptitle(title + "   [x %.0f, y %.0f, z %.0f mm]" % tuple(span), fontsize=9)
    fig.subplots_adjust(left=0, right=0.9, wspace=0.0)
    if cbar is not None:
        fig.colorbar(cbar[0], ax=fig.axes, fraction=0.025, pad=0.02).set_label(cbar[1], fontsize=8)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def _scalar_colors(values, vmin, vmax, cmap="inferno"):
    plt, _ = _plt()
    from matplotlib import cm
    from matplotlib.colors import Normalize
    norm = Normalize(vmin=vmin, vmax=vmax)
    sm = cm.ScalarMappable(norm=norm, cmap=cmap)
    return sm.to_rgba(values), sm


def render_geometry(trimesh_obj, out, title="geometry"):
    """Lambert-shaded grey render of a (watertight) trimesh."""
    V, F = np.asarray(trimesh_obj.vertices), np.asarray(trimesh_obj.faces)
    tri = V[F]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    light = np.array([0.4, -0.6, 0.7])
    light /= np.linalg.norm(light)
    shade = 0.35 + 0.65 * np.abs(n @ light)
    colors = np.stack([0.55 * shade, 0.62 * shade, 0.72 * shade, np.ones_like(shade)], axis=1)
    return _draw(tri, colors, out, title)


def _surface(model, deform=None):
    P = model.mesh.p
    fv = model.mesh.facets[:, model.bfacets]            # (3, nb)
    pts = P[:, fv]                                      # (3coord, 3verts, nb)
    if deform is not None:
        pts = pts + deform[:, fv]
    return np.transpose(pts, (2, 1, 0)), model.mesh.f2t[0, model.bfacets]


def render_case(model, res, case, base_path):
    """Write <base_path>_*.png for one simulation case."""
    f = res.get("fields", {})
    outs = []
    if res["type"] == "static" and f:
        tri, owner = _surface(model)
        vm = f["vm_el_max"][owner]
        vmax = float(np.percentile(f["vm_el_max"], 99.7))
        colors, sm = _scalar_colors(vm, 0.0, max(vmax, 1e-9))
        m = res["metrics"]
        outs.append(_draw(tri, colors, base_path + "_stress.png",
                          "von Mises stress   peak %.1f MPa, p99 %.1f MPa   (colour scale clipped at p99.7 = %.1f MPa; "
                          "peaks at supports/load points are often numerical singularities)" % (m["max_vm_MPa"], m["vm_p99_MPa"], vmax),
                          cbar=(sm, "von Mises [MPa]")))
        diag = float(np.linalg.norm(model.bbox[1] - model.bbox[0]))
        umax = float(f["umag"].max())
        scale = 0.06 * diag / umax if umax > 0 else 1.0
        tri_d, _ = _surface(model, deform=f["U"] * scale)
        colors2, sm2 = _scalar_colors(f["umag"][model.mesh.facets[:, model.bfacets]].mean(axis=0), 0.0, max(umax, 1e-12), "viridis")
        outs.append(_draw(tri_d, colors2, base_path + "_deformed.png",
                          "displacement, deformation magnified x%.0f   max %.3f mm" % (scale, umax),
                          cbar=(sm2, "|u| [mm]")))
    elif res["type"] == "thermal" and f:
        tri, _ = _surface(model)
        Tv = f["T"][model.mesh.facets[:, model.bfacets]].mean(axis=0)
        colors, sm = _scalar_colors(Tv, float(f["T"].min()), float(f["T"].max()), "inferno")
        m = res["metrics"]
        outs.append(_draw(tri, colors, base_path + "_temperature.png",
                          "temperature   max %.1f C   min %.1f C" % (m["T_max_C"], m["T_min_C"]),
                          cbar=(sm, "T [C]")))
    elif res["type"] == "modal" and f:
        U = f["mode1_U"]
        diag = float(np.linalg.norm(model.bbox[1] - model.bbox[0]))
        mag = np.linalg.norm(U, axis=0)
        scale = 0.10 * diag / max(float(mag.max()), 1e-12)
        tri_d, _ = _surface(model, deform=U * scale)
        vals = mag[model.mesh.facets[:, model.bfacets]].mean(axis=0)
        colors, sm = _scalar_colors(vals, 0.0, float(mag.max()), "viridis")
        outs.append(_draw(tri_d, colors, base_path + "_mode1.png",
                          "mode 1 shape at %.1f Hz (relative amplitude, magnified for display)" % res["freq_Hz"][0],
                          cbar=(sm, "relative |u|")))
    return outs


def render_geometry_shape(shape, out, h=1.0):
    """Shaded picture of a CadQuery solid."""
    from . import meshing
    return render_geometry(meshing.tessellate(shape, h), out, title="geometry")


def render_result(res, out_dir):
    """Write one PNG per field of every simulated case (stress, deformation, temperature, mode shape)
    plus geometry.png. Needs an evaluate() result made with keep_fields=True. Returns {name: path}."""
    files = {}
    os.makedirs(out_dir, exist_ok=True)
    if res.get("_shape") is not None:
        files["geometry"] = render_geometry_shape(res["_shape"], os.path.join(out_dir, "geometry.png"))
    fields = {}
    for name, item in res.get("_render", {}).items():
        model, case = item["model"], item["res"]
        data = case.get("fields")
        if data:
            triangles, owners = _surface(model)
            if case["type"] == "static":
                values = data["vm_el_max"][owners]
            else:
                nodal = data["T"] if case["type"] == "thermal" else np.linalg.norm(data["mode1_U"], axis=0)
                values = nodal[model.mesh.facets[:, model.bfacets]].mean(axis=0)
            # Each row holds a surface triangle and the actual solver value used to colour it.
            archive_key = f"field_{len(fields)}"
            res["cases"][name]["surface_field"] = archive_key
            fields[archive_key] = np.column_stack((triangles.reshape(-1, 9), values)).astype("<f4")
        base = os.path.join(out_dir, name)
        for path in render_case(item["model"], item["res"], None, base):
            files[os.path.basename(path)[:-4]] = path
    if fields:
        files["surface_fields"] = os.path.join(out_dir, "surface_fields.npz")
        np.savez_compressed(files["surface_fields"], **fields)
    res.setdefault("files", {}).update(files)
    try:
        from .evaluate import write_result
        write_result(res, out_dir)
    except Exception:  # noqa: BLE001 - the pictures are already on disk
        pass
    return files
