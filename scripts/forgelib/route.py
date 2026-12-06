"""Grid router: two copper layers, 45-degree A* with vias, per-net track width, ground pour.

How it works
  * Copper that is already on the board is rasterised on a grid (default 0.1 mm), one integer net id per cell and layer.
  * For the net being routed, every cell closer than  clearance + width/2 + margin  to copper of ANOTHER net is blocked
    (exact Euclidean distance transform), so a track centre line can only run where the real clearance is kept.
  * Nets are routed as a minimum spanning tree of their pads, each connection by A* (octile moves, turn / layer / via costs).
  * Pads of the pour net (ground) that sit on the top layer get a short stub and a via to the bottom pour; through-hole pins
    of that net join the pour directly. The pour itself is computed in pcb.compute_pour().
  * If some net fails, the order is changed and everything is tried again (a few attempts), and the best attempt is kept.
The result is only as good as the checks that follow: always run drc.
"""
import heapq
import math
import random
import time

import numpy as np
from scipy import ndimage
from shapely import contains_xy
from shapely.geometry import Point

from .pcb import pad_poly, track_poly, via_poly

SQ2 = math.sqrt(2.0)
LAYER = ("top", "bottom")


class _Grid:
    def __init__(self, b, g):
        minx, miny, maxx, maxy = b.outline_poly().bounds
        self.g, self.x0, self.y0 = g, minx, miny
        self.nx = int(round((maxx - minx) / g)) + 1
        self.ny = int(round((maxy - miny) / g)) + 1
        self.Wp, self.Hp = self.nx + 2, self.ny + 2          # one blocked cell of padding all round
        self.S = self.Wp * self.Hp
        xs = self.x0 + np.arange(self.nx) * g
        ys = self.y0 + np.arange(self.ny) * g
        self.XX, self.YY = np.meshgrid(xs, ys)               # shape (ny, nx)

    def cell(self, x, y):
        return int(round((x - self.x0) / self.g)), int(round((y - self.y0) / self.g))

    def idx(self, layer, i, j):
        return layer * self.S + (j + 1) * self.Wp + (i + 1)

    def unidx(self, k):
        layer, r = divmod(k, self.S)
        j, i = divmod(r, self.Wp)
        return layer, i - 1, j - 1

    def xy(self, i, j):
        return self.x0 + i * self.g, self.y0 + j * self.g

    def raster(self, poly, buffer=0.0):
        """Boolean (ny, nx) mask of cell centres inside poly (grown by buffer)."""
        m = np.zeros((self.ny, self.nx), dtype=bool)
        minx, miny, maxx, maxy = poly.bounds
        i0, j0 = self.cell(minx - buffer - self.g, miny - buffer - self.g)
        i1, j1 = self.cell(maxx + buffer + self.g, maxy + buffer + self.g)
        i0, j0, i1, j1 = max(i0, 0), max(j0, 0), min(i1, self.nx - 1), min(j1, self.ny - 1)
        if i1 < i0 or j1 < j0:
            return m
        P = poly.buffer(buffer, quad_segs=4) if buffer else poly
        m[j0:j1 + 1, i0:i1 + 1] = contains_xy(P, self.XX[j0:j1 + 1, i0:i1 + 1], self.YY[j0:j1 + 1, i0:i1 + 1])
        return m


class Router:
    def __init__(self, b, grid=0.1, via_cost=2.0, bottom_mult=1.5, turn_cost=0.03, margin=None, log=None):
        self.b = b
        self.r = b.rules
        self.G = _Grid(b, grid)
        self.g = grid
        self.margin = grid * 1.0 if margin is None else margin
        self.via_cost, self.bottom_mult, self.turn_cost = via_cost, bottom_mult, turn_cost
        self.log = log or (lambda s: None)
        self.nets = [n for n in b.nl["nets"]]
        self.net_id = {n: i + 1 for i, n in enumerate(self.nets)}
        self._edge_cache = {}

    # ---- occupancy -----------------------------------------------------------------------------
    def _reset(self):
        G = self.G
        self.occ = [np.zeros((G.ny, G.nx), dtype=np.int32) for _ in range(2)]
        self.new_tracks, self.new_vias = [], []
        self._forbid = None
        self._vforbid = np.zeros((G.ny, G.nx), dtype=bool)      # cells where a new via would sit too close to an existing hole
        self.gnd_cells = set()
        nid = len(self.nets) + 1
        self.pad_info = []
        for p in self.b.pads():
            net = p["net"]
            if net is None:
                pid, nid = nid, nid + 1
            else:
                pid = self.net_id[net]
            poly = pad_poly(p)
            layers = (0, 1) if p["thru"] else (0,)
            for l in layers:
                self._paint(poly, l, pid)
            self.pad_info.append({"pad": p, "id": pid, "poly": poly, "layers": layers})
        for h in self.b.d["holes"]:
            disc = Point(h["x"], h["y"]).buffer(h["keepout"] / 2.0, quad_segs=16)
            for l in (0, 1):
                self._paint(disc, l, -1)
        for pi in self.pad_info:
            if pi["pad"]["drill"] > 0:
                self._hole_keepout(pi["pad"]["x"], pi["pad"]["y"], pi["pad"]["drill"])
        # existing tracks and vias (a re-route keeps what is on the board only if the caller left it there)
        for t in self.b.d["tracks"]:
            self._paint(track_poly(t), LAYER.index(t["layer"]), self.net_id.get(t["net"], -1))
        for v in self.b.d["vias"]:
            for l in (0, 1):
                self._paint(via_poly(v), l, self.net_id.get(v["net"], -1))
            self._hole_keepout(v["x"], v["y"], v["drill"])

    def _hole_keepout(self, x, y, d):
        """No new via closer to this hole than hole_to_hole (edge to edge), and not on top of another via pad."""
        r = self.r
        rad = max(d / 2.0 + r["via_drill"] / 2.0 + r["hole_to_hole"], d / 2.0 + r["via_pad"] / 2.0) + 0.5 * self.g
        self._vforbid |= self.G.raster(Point(x, y).buffer(rad, quad_segs=8))

    def _paint(self, poly, layer, nid):
        m = self.G.raster(poly, buffer=0.5 * self.g)
        o = self.occ[layer]
        clash = m & (o != 0) & (o != nid)
        o[m & (o == 0)] = nid
        o[clash] = -1

    def _inset_mask(self, half):
        key = round(half, 4)
        if key not in self._edge_cache:
            inner = self.b.outline_poly().buffer(-(self.r["edge_clearance"] + half), quad_segs=8)
            self._edge_cache[key] = self.G.raster(inner) if not inner.is_empty else np.zeros((self.G.ny, self.G.nx), dtype=bool)
        return self._edge_cache[key]

    def _prepare(self, nid, w):
        """Free-cell masks for a net of track width w: (flat free bytearray for both layers, via_ok bytearray, dist arrays)."""
        G, r = self.G, self.r
        need = r["clearance"] + w / 2.0 + self.margin
        need_via = r["clearance"] + r["via_pad"] / 2.0 + self.margin
        dists = []
        for l in (0, 1):
            other = (self.occ[l] != 0) & (self.occ[l] != nid)
            if other.any():
                d = ndimage.distance_transform_edt(~other) * self.g
            else:
                d = np.full(other.shape, 1e9)
            dists.append(d)
        edge_t = self._inset_mask(w / 2.0)
        edge_v = self._inset_mask(r["via_pad"] / 2.0)
        free = [(dists[l] >= need) & edge_t for l in (0, 1)]
        via_ok = (dists[0] >= need_via) & (dists[1] >= need_via) & edge_v & free[0] & free[1]
        # no vias inside or touching an SMD pad (solder wicking): keep via pads a little clear of every pad
        if getattr(self, "_forbid", None) is None:
            fb = np.zeros_like(via_ok)
            for pi in self.pad_info:
                if not pi["pad"]["thru"]:
                    fb |= G.raster(pi["poly"], buffer=r["via_pad"] / 2.0 + 0.1)
            self._forbid = fb
        via_ok &= ~self._forbid
        via_ok &= ~self._vforbid
        flat_free = bytearray(2 * G.S)
        flat_via = bytearray(G.S)
        for l in (0, 1):
            blk = np.zeros((G.Hp, G.Wp), dtype=np.uint8)
            blk[1:-1, 1:-1] = free[l]
            flat_free[l * G.S:(l + 1) * G.S] = blk.tobytes()
        vb = np.zeros((G.Hp, G.Wp), dtype=np.uint8)
        vb[1:-1, 1:-1] = via_ok
        flat_via[:] = vb.tobytes()
        return flat_free, flat_via

    # ---- search ----------------------------------------------------------------------------------
    def _cells_in_pad(self, pi, free):
        G = self.G
        m = G.raster(pi["poly"])
        js, is_ = np.nonzero(m)
        out = []
        for l in pi["layers"]:
            for j, i in zip(js.tolist(), is_.tolist()):
                k = G.idx(l, i, j)
                if free[k]:
                    out.append(k)
        return out

    def _astar(self, free, via_ok, sources, targets, tx, ty, slack, stop_on_via=False, extra_targets=None, max_pop=500000):
        """A* over (layer, cell). Ends at any cell in `targets`; with stop_on_via it is a Dijkstra search that ends on the first
        top-layer cell where a via is allowed (or any cell of extra_targets)."""
        G, g = self.G, self.g
        Wp, S = G.Wp, G.S
        orth = (1, -1, Wp, -Wp)
        diag = ((Wp + 1, 1, Wp), (Wp - 1, -1, Wp), (-Wp + 1, 1, -Wp), (-Wp - 1, -1, -Wp))
        gs, par, dr = {}, {}, {}
        closed = set()
        heap = []
        tpx, tpy = G.cell(tx, ty)
        tpx, tpy = tpx + 1, tpy + 1
        base_h = (SQ2 - 1.0)

        def h(k):
            if stop_on_via:
                return 0.0
            j, i = divmod(k % S, Wp)
            dx, dy = abs(i - tpx), abs(j - tpy)
            v = g * (max(dx, dy) + base_h * min(dx, dy)) - slack
            return v if v > 0 else 0.0

        for k in sources:
            gs[k] = 0.0
            par[k] = -1
            dr[k] = -1
            heapq.heappush(heap, (h(k), k))
        pops = 0
        bm, vc, tc = self.bottom_mult, self.via_cost, self.turn_cost
        extra = extra_targets or ()
        while heap:
            f, k = heapq.heappop(heap)
            if k in closed:
                continue
            closed.add(k)
            if stop_on_via:
                if par[k] != -1 and ((k < S and via_ok[k]) or k in extra):
                    return self._path(par, k)
            elif k in targets:
                return self._path(par, k)
            pops += 1
            if pops > max_pop:
                return None
            gk = gs[k]
            layer = 1 if k >= S else 0
            base = k - layer * S
            mult = bm if layer else 1.0
            pd = dr[k]
            for off in orth:
                n = k + off
                if free[n] and n not in closed:
                    c = gk + g * mult + (tc if (pd != -1 and pd != off) else 0.0)
                    if c < gs.get(n, 1e18):
                        gs[n] = c
                        par[n] = k
                        dr[n] = off
                        heapq.heappush(heap, (c + h(n), n))
            for off, ox, oy in diag:
                n = k + off
                if free[n] and n not in closed and free[k + ox] and free[k + oy]:
                    c = gk + g * SQ2 * mult + (tc if (pd != -1 and pd != off) else 0.0)
                    if c < gs.get(n, 1e18):
                        gs[n] = c
                        par[n] = k
                        dr[n] = off
                        heapq.heappush(heap, (c + h(n), n))
            if via_ok[base]:
                n = base + (0 if layer else S)
                if free[n] and n not in closed:
                    c = gk + vc
                    if c < gs.get(n, 1e18):
                        gs[n] = c
                        par[n] = k
                        dr[n] = 0
                        heapq.heappush(heap, (c + h(n), n))
        return None

    @staticmethod
    def _path(par, k):
        out = []
        while k != -1:
            out.append(k)
            k = par[k]
        out.reverse()
        return out

    # ---- path -> copper -----------------------------------------------------------------------------------
    def _emit(self, net, w, path, start_xy, end_xy):
        """Turn a cell path into track polylines and vias on the board; paint them as obstacles. Returns length (mm)."""
        G = self.G
        cells = [G.unidx(k) for k in path]
        runs = []
        cur = [cells[0]]
        for c in cells[1:]:
            if c[0] != cur[-1][0]:
                runs.append(cur)
                cur = [c]
            else:
                cur.append(c)
        runs.append(cur)
        length = 0.0
        nid = self.net_id[net]
        for ri, run in enumerate(runs):
            pts = [G.xy(i, j) for _, i, j in run]
            if ri == 0 and start_xy is not None:
                pts.insert(0, start_xy)
            if ri == len(runs) - 1 and end_xy is not None:
                pts.append(end_xy)
            simp = [pts[0]]
            for p in pts[1:]:
                if abs(p[0] - simp[-1][0]) < 1e-9 and abs(p[1] - simp[-1][1]) < 1e-9:
                    continue
                simp.append(p)
            out = [simp[0]]
            for a, c in zip(simp[1:-1], simp[2:]):
                d1 = (a[0] - out[-1][0], a[1] - out[-1][1])
                d2 = (c[0] - a[0], c[1] - a[1])
                if abs(d1[0] * d2[1] - d1[1] * d2[0]) > 1e-9 or d1[0] * d2[0] + d1[1] * d2[1] < 0:
                    out.append(a)
            if len(simp) > 1:
                out.append(simp[-1])
            if len(out) < 2:
                continue
            t = {"net": net, "layer": LAYER[run[0][0]], "w": w, "pts": [[round(x, 4), round(y, 4)] for x, y in out]}
            self.new_tracks.append(t)
            self.b.d["tracks"].append(t)
            self._paint(track_poly(t), run[0][0], nid)
            length += sum(math.hypot(out[q + 1][0] - out[q][0], out[q + 1][1] - out[q][1]) for q in range(len(out) - 1))
        for a, c in zip(cells[:-1], cells[1:]):
            if a[0] != c[0]:
                x, y = G.xy(a[1], a[2])
                v = {"net": net, "x": round(x, 4), "y": round(y, 4), "drill": self.r["via_drill"], "pad": self.r["via_pad"]}
                self.new_vias.append(v)
                self.b.d["vias"].append(v)
                for l in (0, 1):
                    self._paint(via_poly(v), l, nid)
                self._hole_keepout(x, y, v["drill"])
        return length

    # ---- one net ---------------------------------------------------------------------------------------------
    def _route_net(self, net):
        b = self.b
        w = b.track_width(net)
        nid = self.net_id[net]
        pads = [pi for pi in self.pad_info if pi["pad"]["net"] == net]
        if len(pads) < 2:
            return True, 0.0
        free, via_ok = self._prepare(nid, w)
        # minimum spanning tree over pad centres (Prim, Manhattan)
        intree = [0]
        rest = list(range(1, len(pads)))
        total = 0.0
        ok = True
        while rest:
            best = None
            for u in intree:
                for v in rest:
                    d = abs(pads[u]["pad"]["x"] - pads[v]["pad"]["x"]) + abs(pads[u]["pad"]["y"] - pads[v]["pad"]["y"])
                    if best is None or d < best[0]:
                        best = (d, u, v)
            _, u, v = best
            src = self._cells_in_pad(pads[u], free)
            tgt = set(self._cells_in_pad(pads[v], free))
            if not src or not tgt:
                ok = False
                self.log("    %s: pad %s.%s has no free cell (boxed in)" % (net, pads[v if not tgt else u]["pad"]["ref"], pads[v if not tgt else u]["pad"]["num"]))
                rest.remove(v)
                continue
            pv = pads[v]["pad"]
            slack = 0.5 * max(pv["w"], pv["h"])
            path = self._astar(free, via_ok, src, tgt, pv["x"], pv["y"], slack)
            if path is None:
                ok = False
                self.log("    %s: no path %s.%s -> %s.%s" % (net, pads[u]["pad"]["ref"], pads[u]["pad"]["num"], pv["ref"], pv["num"]))
                rest.remove(v)
                continue
            pu = pads[u]["pad"]
            total += self._emit(net, w, path, (pu["x"], pu["y"]), (pv["x"], pv["y"]))
            # the new copper belongs to this net: refresh the masks only if later connections could conflict (they cannot: same net)
            intree.append(v)
            rest.remove(v)
        return ok, total

    # ---- ground stubs + vias -----------------------------------------------------------------------------------
    def _pour_vias(self):
        net = self.b.pour_net()
        if not net:
            return [], 0
        nid = self.net_id[net]
        failed, count = [], 0
        w = self.b.track_width(net)
        free, via_ok = self._prepare(nid, w)
        for pi in self.pad_info:
            p = pi["pad"]
            if p["net"] != net or p["thru"]:
                continue
            # already connected to a pour via by an earlier stub? (a via within reach of this pad's copper)
            src = self._cells_in_pad(pi, free)
            if not src:
                failed.append("%s.%s" % (p["ref"], p["num"]))
                continue
            path = self._astar(free, via_ok, src, set(), p["x"], p["y"], 0.0, stop_on_via=True,
                               extra_targets={k for k in self.gnd_cells if free[k]}, max_pop=200000)
            if path is None:
                failed.append("%s.%s" % (p["ref"], p["num"]))
                continue
            # append the via transition (the path ends on a top cell where a via is allowed)
            G = self.G
            last = path[-1]
            l, i, j = G.unidx(last)
            if last in self.gnd_cells and not via_ok[last]:
                self._emit(net, w, path, (p["x"], p["y"]), None)       # joins an existing ground stub / via
            else:
                bottom = G.idx(1, i, j)
                self._emit(net, w, path + [bottom], (p["x"], p["y"]), None)
                count += 1
            for k in path:
                if k < G.S:
                    self.gnd_cells.add(k)
            free, via_ok = self._prepare(nid, w)
        return failed, count

    # ---- everything ----------------------------------------------------------------------------------------------
    def run(self, order=None):
        b = self.b
        self._reset()
        pour = b.pour_net()
        nets = [n for n in self.nets if n != pour and len([1 for pi in self.pad_info if pi["pad"]["net"] == n]) >= 2]
        if order is None:
            def hp(n):
                ps = [pi["pad"] for pi in self.pad_info if pi["pad"]["net"] == n]
                xs, ys = [p["x"] for p in ps], [p["y"] for p in ps]
                return (max(xs) - min(xs)) + (max(ys) - min(ys))
            nets.sort(key=lambda n: (0 if n in b.d["net_classes"] else 1, hp(n)))
        else:
            nets = [n for n in order if n in nets]
        failed_vias, nvias = self._pour_vias()
        res = {"failed": [], "length": 0.0, "pour_vias": nvias, "pour_via_failed": failed_vias}
        for n in nets:
            ok, ln = self._route_net(n)
            res["length"] += ln
            if not ok:
                res["failed"].append(n)
        res["routed"] = len(nets) - len(res["failed"])
        res["total"] = len(nets)
        res["vias"] = len(self.new_vias)
        return res


def route(b, grid=0.1, attempts=6, seed=1, margin=None, log=None, clear_existing=True):
    """Route the whole board (existing tracks and vias are removed first). Returns a report dict; the board is updated in place."""
    log = log or (lambda s: None)
    t0 = time.time()
    rng = random.Random(seed)
    best = None
    names = list(b.nl["nets"])
    for a in range(attempts):
        if clear_existing:
            b.d["tracks"], b.d["vias"] = [], []
        rt = Router(b, grid=grid, margin=margin, log=log)
        order = None
        if a > 0:
            order = names[:]
            rng.shuffle(order)
            if best and best[1]["failed"]:
                # put the nets that failed last time first
                order = best[1]["failed"] + [n for n in order if n not in best[1]["failed"]]
        res = rt.run(order)
        score = (len(res["failed"]) + len(res["pour_via_failed"]), res["length"] + 2.0 * res["vias"])
        log("  attempt %d: routed %d/%d nets, %d vias, %.1f mm, %d ground stubs (%d failed)" % (
            a + 1, res["routed"], res["total"], res["vias"], res["length"], res["pour_vias"], len(res["pour_via_failed"])))
        if best is None or score < best[0]:
            best = (score, res, [dict(t) for t in b.d["tracks"]], [dict(v) for v in b.d["vias"]])
        if score[0] == 0:
            break
    _, res, tracks, vias = best
    b.d["tracks"], b.d["vias"] = tracks, vias
    res["seconds"] = time.time() - t0
    res["attempts"] = a + 1
    b.log("routed %d/%d nets, %d vias, %.1f mm" % (res["routed"], res["total"], res["vias"], res["length"]))
    return res
