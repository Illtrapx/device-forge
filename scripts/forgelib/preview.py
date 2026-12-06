"""Pictures of a board: top view (with silkscreen and reference designators) and bottom view (copper only)."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.path import Path
from matplotlib.patches import PathPatch, Circle
from shapely.geometry import MultiPolygon

from . import silk
from .pcb import compute_pour, pad_poly, track_poly, via_poly

BOARD, TOP, BOT, VIA, SILK = "#1f5c3f", "#e0b04a", "#5b8fd6", "#cfcfcf", "#f4f4f4"


def _patch(geom, **kw):
    polys = list(geom.geoms) if isinstance(geom, MultiPolygon) else [geom]
    verts, codes = [], []
    for p in polys:
        if p.is_empty or p.geom_type != "Polygon":
            continue
        for ring in [p.exterior] + list(p.interiors):
            pts = list(ring.coords)
            verts += pts
            codes += [Path.MOVETO] + [Path.LINETO] * (len(pts) - 2) + [Path.CLOSEPOLY]
    if not verts:
        return None
    return PathPatch(Path(verts, codes), **kw)


def _add(ax, geom, **kw):
    p = _patch(geom, **kw)
    if p is not None:
        ax.add_patch(p)


def render(b, path, side="top", dpi=200, with_silk=True):
    W, H = b.width, b.height
    fig_w = 9.0
    fig, ax = plt.subplots(figsize=(fig_w, fig_w * H / W + 0.4))
    ol = b.outline_poly()
    _add(ax, ol, fc=BOARD, ec="k", lw=0.8, zorder=0)
    pour = compute_pour(b)
    P = b.d.get("pour", {})
    pad_color = TOP if side == "top" else BOT
    layers = ("bottom", "top") if side == "top" else ("top", "bottom")
    for layer in layers:
        face = (layer == side)
        col = TOP if layer == "top" else BOT
        alpha = 0.95 if face else 0.35
        z = 3 if face else 2
        if pour is not None and P.get("layer", "bottom") == layer:
            _add(ax, pour, fc=col, ec="none", alpha=0.55 if face else 0.18, zorder=z - 1)
        for t in b.d["tracks"]:
            if t["layer"] == layer:
                _add(ax, track_poly(t), fc=col, ec="none", alpha=alpha, zorder=z)
    for p in b.pads():
        if side == "top" or p["thru"]:
            _add(ax, pad_poly(p), fc=pad_color, ec="none", zorder=5)
    for v in b.d["vias"]:
        _add(ax, via_poly(v), fc=VIA, ec="none", zorder=6)
        ax.add_patch(Circle((v["x"], v["y"]), v["drill"] / 2, fc=BOARD, ec="none", zorder=7))
    for p in b.pads():
        if p["drill"] > 0:
            ax.add_patch(Circle((p["x"], p["y"]), p["drill"] / 2, fc=BOARD, ec="none", zorder=7))
    for h in b.d["holes"]:
        ax.add_patch(Circle((h["x"], h["y"]), h["d"] / 2, fc="white", ec="k", lw=0.6, zorder=7))
    if with_silk and side == "top":
        s = silk.build(b)
        for (x1, y1, x2, y2) in s["lines"]:
            ax.plot([x1, x2], [y1, y2], color=SILK, lw=0.9, solid_capstyle="round", zorder=8)
        for (x, y, d) in s["dots"]:
            ax.add_patch(Circle((x, y), d / 2, fc=SILK, ec="none", zorder=8))
    ax.set_xlim(-1, W + 1)
    ax.set_ylim(-1, H + 1)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("%s: %s side, %.1f x %.1f mm" % (b.d.get("name", "board"), side, W, H), fontsize=10)
    fig.savefig(path, dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path
