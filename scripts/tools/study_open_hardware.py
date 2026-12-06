"""Measure open-source hardware designs and write what they show to assets/norms/open_hardware_norms.json.

Developer tool: users of the skill never need to run it. It is kept so the numbers in references/open-hardware-norms.md can be
re-measured and audited. It reads files only (STL meshes, .kicad_pcb text): no code from the checkouts is run.

    mkdir corpus && cd corpus
    git clone --depth 1 --filter=blob:none --no-checkout https://github.com/<owner>/<repo>     # then check out the STL / kicad_pcb files
    python3 -I scripts/tools/study_open_hardware.py --corpus corpus --out assets/norms/open_hardware_norms.json [--parts-csv parts.csv]

What it measures
  printed parts (STL): size, mass (as PLA), the walls (cuts along X, Y, Z; material thinner than a width is found by a morphological
                       opening), the round holes, overhang per orientation (the same code as `forge.py printcheck`), and whether the
                       orientation the designers chose (the STL as published) is the one `printcheck` would pick.
  circuit boards (.kicad_pcb): size, copper layers, parts, nets, track widths by length, via sizes, through-hole drills.
Only aggregated numbers go into the output file; the per-part table is optional (--parts-csv) and stays with the person who ran it.
"""
import argparse
import collections
import csv
import datetime
import json
import math
import multiprocessing
import os
import re
import statistics
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # python3 -I does not add the script folder

PLA_G_PER_MM3 = 1.24e-3
MAX_FACES = 150000                           # finer meshes (belt pulleys with teeth, scanned shapes) take minutes each and one stalled a worker

SOURCES = {
    "SO-ARM100": {"url": "https://github.com/TheRobotStudio/SO-ARM100", "licence": "Apache-2.0", "what": "6-axis desktop robot arm (printed links, 6 serial-bus servos)"},
    "Thor": {"url": "https://github.com/AngelLM/Thor", "licence": "CC-BY-SA-4.0", "what": "6-axis printed robot arm driven by stepper motors"},
    "PAROL6": {"url": "https://github.com/PCrnjak/PAROL6-Desktop-robot-arm", "licence": "CERN-OHL-S-2.0 (hardware)",
               "what": "6-axis printed desktop robot arm (steppers, planetary gearboxes, belts)"},
    "Voron-0": {"url": "https://github.com/VoronDesign/Voron-0", "licence": "GPL-3.0", "what": "enclosed CoreXY 3D printer (printed frame parts, toolhead, mounts)"},
    "open-source-rover": {"url": "https://github.com/nasa-jpl/open-source-rover", "licence": "Apache-2.0",
                          "what": "six-wheel rocker-bogie rover (laser-cut body, servo-driven steering, control board)"},
    "splitflap": {"url": "https://github.com/scottbez1/splitflap", "licence": "Apache-2.0", "what": "split-flap display (laser-cut and printed parts, stepper drivers, ESP32)"},
    "moteus": {"url": "https://github.com/mjbots/moteus", "licence": "Apache-2.0", "what": "brushless motor controllers (dense 4-layer boards, high current)"},
    "Drone": {"url": "https://github.com/MarkSherstan/Drone", "licence": "MIT", "what": "quadcopter electronics (flight controller, power board, light board)"},
    "Hexy": {"url": "https://github.com/arcbotics/hexy", "licence": "CC-BY-SA-3.0", "what": "six-legged walking robot (printed parts, hobby servos)"},
    "Metabot": {"url": "https://github.com/resibots/Metabot", "licence": "CC-BY-NC-3.0 (numbers only used)", "what": "small four-legged robot (printed parts, servos, control board)"},
    "sesame-robot": {"url": "https://github.com/dorianborian/sesame-robot", "licence": "Apache-2.0", "what": "small servo-driven walking robot (printed shell and frame)"},
    "Easyduino": {"url": "https://github.com/Hanqaqa/Easyduino", "licence": "CERN-OHL-P-2.0", "what": "six small microcontroller dev boards (Uno, Nano, ESP32, ESP32-S3, Pico, Bluepill)"},
    "ODRI-actuator": {"url": "https://github.com/open-dynamic-robot-initiative/open_robot_actuator_hardware", "licence": "BSD-3-Clause",
                      "what": "quadruped-robot joint actuator (brushless motor, belt/cable reduction, printed and machined parts)"},
    "Original-Prusa-i3": {"url": "https://github.com/prusa3d/Original-Prusa-i3", "licence": "GPL-2.0", "what": "Cartesian 3D printer (printed frame, carriage and mounts)"},
}


# ---- printed parts -----------------------------------------------------------------------------------------------------

def _holes(mesh, n_slices=12):
    """Round holes seen in cuts along X, Y and Z (a hole shows as a closed circle in a cut across its axis). Diameters in mm."""
    from shapely.geometry import Polygon

    from forgelib import printcheck as pc
    lo, hi = mesh.bounds
    holes = {}
    for axis in range(3):
        span = float(hi[axis] - lo[axis])
        if span < 1e-6:
            continue
        for i in range(n_slices):
            region = pc._section_polygon(mesh, axis, float(lo[axis] + (i + 0.5 + 0.0137) * span / n_slices))
            if region is None:
                continue
            for poly in pc._components(region):
                for ring in poly.interiors:
                    pol = Polygon(ring)
                    a, per = pol.area, ring.length
                    if a <= 0 or per <= 0:
                        continue
                    d = 2.0 * math.sqrt(a / math.pi)
                    if 4.0 * math.pi * a / (per * per) > 0.9 and 1.5 <= d <= 40.0:          # a circle
                        c = pol.centroid
                        holes[(axis, round(c.x / 0.5), round(c.y / 0.5), round(d, 1))] = round(d, 1)
    return list(holes.values())


def _wall_samples(mesh, n=3000):
    """Local thickness at points spread evenly over the surface: the distance from the point, straight into the material, to the far side.
    A plate 2 mm thick gives 2.0 on both faces; a solid block gives its depth. Returns the distances in mm (rays that never leave are dropped)."""
    import numpy as np
    import trimesh
    pts, fidx = trimesh.sample.sample_surface(mesh, n, seed=0)
    nrm = mesh.face_normals[fidx]
    origins = pts - nrm * 1e-3
    loc, ray_i, _ = mesh.ray.intersects_location(origins, -nrm, multiple_hits=False)
    return np.linalg.norm(loc - origins[ray_i], axis=1) if len(loc) else np.array([])


BINS = [(0.0, 0.8), (0.8, 1.2), (1.2, 1.6), (1.6, 2.0), (2.0, 2.4), (2.4, 3.0), (3.0, 4.0), (4.0, 6.0)]


def analyse_mesh(task):
    path, group = task
    name = os.path.basename(path)
    t0 = time.time()
    try:
        import trimesh

        from forgelib import printcheck as pc
        m = trimesh.load(path, force="mesh")
        if len(m.faces) > MAX_FACES:
            return {"file": name, "group": group, "skipped": "%d faces" % len(m.faces)}
        if float(max(m.extents)) < 1.0:                        # a whole part under 1 mm long: the file is in metres (simulation/visual model), not a print file
            return {"file": name, "group": group, "skipped": "units look like metres (longest side %.3f)" % float(max(m.extents))}
        cfg = dict(pc.DEFAULTS)
        cfg["slices"] = 20
        res = pc.check_mesh(m, name, "mesh file", cfg)
        holes = _holes(m)
        d = _wall_samples(m) if res["watertight"] else []
        d = [float(x) for x in d]
        wall = [x for x in d if x <= 6.0]
        ext = sorted(res["size_mm"], reverse=True)
        o_prov = next(o for o in res["orientations"] if o["name"] == "+Z up")
        fit = [o for o in res["orientations"] if o["fits_bed"]]
        best = min(fit, key=lambda o: o["overhang_area_mm2"]) if fit else None
        vol = res["volume_mm3"]
        return {
            "file": name, "group": group, "faces": res["faces"], "watertight": res["watertight"],
            "size_mm": ext, "volume_mm3": vol, "mass_g_pla": round(vol * PLA_G_PER_MM3, 2) if vol else None,
            "mean_wall_2v_over_a": round(2.0 * vol / res["surface_mm2"], 2) if vol and res["surface_mm2"] else None,
            "wall_samples": len(d), "wall_like_share": round(len(wall) / len(d), 3) if d else None,
            "wall_like_median_mm": round(statistics.median(wall), 2) if len(wall) >= 30 else None,
            "wall_mix": [round(sum(1 for x in wall if lo <= x < hi) / len(wall), 3) for lo, hi in BINS] if len(wall) >= 30 else None,
            "thinnest_between_mm": res["thin_walls"]["thinnest_wall_between_mm"],
            "fits_bed": bool(fit),
            "provided_overhang_pct": o_prov["overhang_pct_of_surface"], "provided_overhang_mm2": o_prov["overhang_area_mm2"],
            "best_overhang_pct": best["overhang_pct_of_surface"] if best else None, "best_overhang_mm2": best["overhang_area_mm2"] if best else None,
            "provided_matches_best": bool(best and o_prov["fits_bed"] and o_prov["overhang_area_mm2"] <= best["overhang_area_mm2"] * 1.05 + 5.0),
            "provided_long_bridges": o_prov["long_bridges"], "provided_bed_contact_mm2": o_prov["bed_contact_mm2"],
            "holes": holes, "seconds": round(time.time() - t0, 1),
        }
    except Exception as e:  # noqa: BLE001 - one bad file must not stop the study
        return {"file": name, "group": group, "error": "%s: %s" % (type(e).__name__, str(e)[:120])}


# ---- circuit boards ----------------------------------------------------------------------------------------------------

def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _kids(node, key):
    return [k for k in node if isinstance(k, list) and k and k[0] == key]


def _first(node, key):
    k = _kids(node, key)
    return k[0] if k else None


# files that hold several boards on one sheet: their size says nothing about one board
MULTI_BOARD = {os.path.join("open-source-rover", "electrical", "pcb", "control_board", "Control_Boards.kicad_pcb"): "several boards drawn on one sheet (size is the sheet, not one board)"}


def analyse_pcb(path, rel):
    from forgelib import kicadlib
    with open(path, encoding="utf-8", errors="replace") as f:
        tree = kicadlib.parse_sexp(f.read())
    root = tree[0]
    ver = _first(root, "version")
    layers = [l[1] for l in (_first(root, "layers") or [])[1:] if isinstance(l, list) and len(l) > 1 and str(l[1]).endswith(".Cu")]
    parts = [k for k in root if isinstance(k, list) and k and k[0] in ("footprint", "module")]
    smd = tht = back = 0
    drills = collections.Counter()
    pad_min = None
    for fp in parts:
        a = _first(fp, "attr")
        if a and "smd" in a[1:]:
            smd += 1
        elif a and "through_hole" in a[1:]:
            tht += 1
        else:
            pads = _kids(fp, "pad")
            if any(len(p) > 2 and p[2] in ("thru_hole",) for p in pads):
                tht += 1
            elif pads:
                smd += 1
        lay = _first(fp, "layer")
        if lay and len(lay) > 1 and str(lay[1]).startswith("B."):
            back += 1
        for pad in _kids(fp, "pad"):
            d = _first(pad, "drill")
            if d:
                atoms = [x for x in d[1:] if isinstance(x, str) and _num(x) is not None]
                if atoms and len(pad) > 2 and pad[2] == "thru_hole":
                    drills[round(float(atoms[0]), 2)] += 1
            sz = _first(pad, "size")
            if sz and len(sz) > 2 and len(pad) > 2 and pad[2] == "smd":
                m = min(_num(sz[1]) or 9e9, _num(sz[2]) or 9e9)
                pad_min = m if pad_min is None else min(pad_min, m)
    track_w = collections.Counter()
    n_seg = 0
    for seg in _kids(root, "segment"):
        s, e, w = _first(seg, "start"), _first(seg, "end"), _first(seg, "width")
        if s and e and w:
            ln = math.hypot(float(e[1]) - float(s[1]), float(e[2]) - float(s[2]))
            track_w[round(float(w[1]), 3)] += ln
            n_seg += 1
    vias = collections.Counter()
    for v in _kids(root, "via"):
        sz, dr = _first(v, "size"), _first(v, "drill")
        if sz and dr:
            vias["%s/%s" % (sz[1], dr[1])] += 1
    xs, ys = [], []
    for item in root:
        if not (isinstance(item, list) and item and item[0] in ("gr_line", "gr_rect", "gr_arc", "gr_circle", "gr_poly")):
            continue
        lay = _first(item, "layer")
        if not lay or "Edge.Cuts" not in str(lay[1]):
            continue
        for key in ("start", "end"):
            k = _first(item, key)
            if k:
                xs.append(float(k[1]))
                ys.append(float(k[2]))
        k = _first(item, "center")
        if k and item[0] == "gr_circle":
            e = _first(item, "end")
            r = math.hypot(float(e[1]) - float(k[1]), float(e[2]) - float(k[2])) if e else 0.0
            xs += [float(k[1]) - r, float(k[1]) + r]
            ys += [float(k[2]) - r, float(k[2]) + r]
        pk = _first(item, "pts")
        if pk:
            for q in _kids(pk, "xy"):
                xs.append(float(q[1]))
                ys.append(float(q[2]))
    board = [round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)] if xs else None
    nets = [n for n in _kids(root, "net") if len(n) > 2 and n[2]]
    if not nets:                                            # KiCad 9 and later do not list the nets: each track names its own
        names = {n[1] for t in _kids(root, "segment") + _kids(root, "via") for n in [_first(t, "net")] if n and len(n) > 1 and isinstance(n[1], str) and n[1]}
        nets = sorted(names)
    zones = _kids(root, "zone")
    total_len = sum(track_w.values())
    return {
        "file": rel, "format_version": ver[1] if ver else None, "copper_layers": len(layers), "board_mm": board,
        "parts": len(parts), "smd_parts": smd, "through_hole_parts": tht, "parts_on_back": back, "nets": len(nets), "zones": len(zones),
        "track_mm": round(total_len), "track_width_mm_by_length": {str(w): round(l) for w, l in sorted(track_w.items())},
        "widest_share": {str(w): round(l / total_len, 3) for w, l in sorted(track_w.items(), key=lambda kv: -kv[1])[:4]} if total_len else {},
        "min_track_mm": min(track_w) if track_w else None, "vias": dict(vias), "via_count": sum(vias.values()),
        "through_hole_drills_mm": {str(d): n for d, n in sorted(drills.items())}, "smallest_smd_pad_mm": pad_min,
        **({"note": MULTI_BOARD[rel]} if rel in MULTI_BOARD else {}),
    }


# ---- aggregation -------------------------------------------------------------------------------------------------------

def _pct(vals, qs=(10, 50, 90)):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return {}
    out = {}
    for q in qs:
        k = (len(vals) - 1) * q / 100.0
        f = math.floor(k)
        c = min(f + 1, len(vals) - 1)
        out["p%d" % q] = round(vals[f] + (vals[c] - vals[f]) * (k - f), 2)
    return out


def summarise_parts(rows):
    ok = [r for r in rows if "error" not in r and "skipped" not in r]
    holes = collections.Counter()
    for r in ok:
        for d in r["holes"]:
            holes[d] += 1
    n_holes = sum(holes.values())
    mixes = [r["wall_mix"] for r in ok if r.get("wall_mix")]
    mix = [round(sum(m[k] for m in mixes) / len(mixes), 3) for k in range(len(BINS))] if mixes else []
    thinnest = collections.Counter()
    for r in ok:
        t = r["thinnest_between_mm"]
        thinnest["none below 2.0" if t is None else "below %g" % t[1]] += 1
    prov = [r for r in ok if r["fits_bed"]]
    return {
        "parts_measured": len(ok), "parts_skipped_or_failed": len(rows) - len(ok),
        "longest_side_mm": _pct([r["size_mm"][0] for r in ok]), "mass_g_as_pla": _pct([r["mass_g_pla"] for r in ok if r["mass_g_pla"]]),
        "mean_wall_mm_2V_over_A": _pct([r["mean_wall_2v_over_a"] for r in ok if r["mean_wall_2v_over_a"]]),
        "wall_like_surface": {"note": "surface points whose local thickness is 6 mm or less (watertight meshes only)",
                              "share_of_surface": _pct([r["wall_like_share"] for r in ok if r.get("wall_like_share") is not None]),
                              "median_thickness_mm": _pct([r["wall_like_median_mm"] for r in ok if r.get("wall_like_median_mm") is not None]),
                              "parts_with_wall_like_surface": len(mixes),
                              "mix_of_wall_like_surface": {"%g-%g mm" % b: m for b, m in zip(BINS, mix)}},
        "thinnest_material_counts": dict(thinnest),
        "share_fitting_220x220x250_bed": round(sum(1 for r in ok if r["fits_bed"]) / len(ok), 3) if ok else None,
        "overhang_pct_as_published": _pct([r["provided_overhang_pct"] for r in ok]),
        "overhang_pct_best_orientation": _pct([r["best_overhang_pct"] for r in ok if r["best_overhang_pct"] is not None]),
        "published_orientation_matches_printcheck_pick": {
            "matches": sum(1 for r in prov if r["provided_matches_best"]), "of": len(prov),
            "rule": "published overhang area <= 1.05 x the best of the six orientations + 5 mm2"},
        "published_with_flat_roof_over_10mm": sum(1 for r in ok if r["provided_long_bridges"]),
        "round_holes": {"count": n_holes, "top_diameters_mm": [[d, n, round(n / n_holes, 3)] for d, n in holes.most_common(18)] if n_holes else []},
    }


def commit_of(repo):
    try:
        r = subprocess.run(["git", "-c", "core.fsmonitor=false", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, timeout=30)
        return r.stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def find_files(corpus):
    meshes, boards = [], []
    skip_dirs = ("multibody",)                           # several parts in one file: not one printed part
    skip_names = {"mods", "small_print_bed"}             # variants of parts that are already counted
    for repo in sorted(os.listdir(corpus)):
        base = os.path.join(corpus, repo)
        if not os.path.isdir(base):
            continue
        for dp, dn, fn in os.walk(base):
            dn[:] = [d for d in dn if d != ".git"]
            rel = os.path.relpath(dp, base)
            low = rel.lower()
            variant = any(part in skip_names for part in low.split(os.sep))
            for f in fn:
                p = os.path.join(dp, f)
                if f.lower().endswith(".stl") and not variant and not any(s in low for s in skip_dirs):
                    parts = rel.split(os.sep)
                    sub = parts[1] if len(parts) > 1 else parts[0]
                    group = "%s/%s" % (repo, sub.upper() if repo == "SO-ARM100" else sub)
                    meshes.append((p, group))
                elif f.lower().endswith(".kicad_pcb"):
                    # the newest revision of each board only: skip archived revision folders (moteus keeps hw/<board>/r1.0, hw/<board>/r1.1, ...)
                    parts = rel.split(os.sep)
                    if repo == "moteus" and len(parts) >= 3 and re.fullmatch(r"r\d+(\.\d+)*", parts[2]):
                        continue
                    boards.append(p)
    return meshes, boards


def analyse_mesh_keyed(task):
    """analyse_mesh, plus the path it was run on (the key of the --cache file)."""
    r = analyse_mesh(task)
    r["_path"] = task[0]
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--corpus", required=True, help="folder holding one checkout per project")
    ap.add_argument("--out", required=True)
    ap.add_argument("--parts-csv", help="also write the per-part table here (not for the skill)")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0, help="only the first N meshes (testing)")
    ap.add_argument("--cache", help="append each finished mesh to this file and skip the ones already in it, so an interrupted run can be continued")
    a = ap.parse_args()
    corpus = os.path.abspath(a.corpus)
    meshes, boards = find_files(corpus)
    if a.limit:
        meshes = meshes[:a.limit]
    print("%d meshes, %d boards" % (len(meshes), len(boards)), flush=True)
    t0 = time.time()
    done = {}
    if a.cache and os.path.exists(a.cache):
        for line in open(a.cache):
            try:
                r = json.loads(line)
                if "size_mm" in r and max(r["size_mm"]) < 1.0:       # cached before the metres check existed: redo (it becomes a skip)
                    continue
                done[r["_path"]] = r
            except (ValueError, KeyError):
                pass                                        # a half-written last line after an interruption
    rows = [done[m[0]] for m in meshes if m[0] in done]
    todo = [m for m in meshes if m[0] not in done]
    if done:
        print("  %d meshes taken from the cache, %d to do" % (len(rows), len(todo)), flush=True)
    cache = open(a.cache, "a") if a.cache else None
    with multiprocessing.Pool(a.jobs) as pool:
        for i, r in enumerate(pool.imap_unordered(analyse_mesh_keyed, todo, chunksize=1), 1):
            rows.append(r)
            if cache:
                cache.write(json.dumps(r) + "\n")
                cache.flush()
            if i % 10 == 0 or i == len(todo):
                print("  %d/%d meshes, %.0f s" % (len(rows), len(meshes), time.time() - t0), flush=True)
    if cache:
        cache.close()
    pcb_rows = []
    for b in boards:
        try:
            pcb_rows.append(analyse_pcb(b, os.path.relpath(b, corpus)))
            print("  board %s: %s" % (os.path.relpath(b, corpus), pcb_rows[-1]["board_mm"]), flush=True)
        except Exception as e:  # noqa: BLE001
            pcb_rows.append({"file": os.path.relpath(b, corpus), "error": "%s: %s" % (type(e).__name__, str(e)[:120])})
    by_group = collections.defaultdict(list)
    for r in rows:
        by_group[r["group"]].append(r)
    out = {
        "_meta": {
            "built_on": datetime.date.today().isoformat(), "built_with": "scripts/tools/study_open_hardware.py",
            "note": "Measurements of other people's published designs, as numbers only: no file of theirs is included. Printed parts are measured "
                    "with the same code as `forge.py printcheck` (see its limits); mass assumes PLA at 1.24 g/cm3; 'thin' means material narrower "
                    "than the width, found by cutting along X, Y and Z.",
            "sources": [{"name": n, **s, "commit": commit_of(os.path.join(corpus, n)),
                         "files_measured": sum(1 for r in rows if r["group"].startswith(n + "/") and "error" not in r and "skipped" not in r) +
                         sum(1 for p in pcb_rows if p["file"].startswith(n + os.sep) and "error" not in p)}
                        for n, s in SOURCES.items() if os.path.isdir(os.path.join(corpus, n))],
        },
        "printed_parts": {"all": summarise_parts(rows), "by_group": {g: summarise_parts(v) for g, v in sorted(by_group.items()) if len(v) >= 3}},
        "boards": [{k: v for k, v in b.items()} for b in pcb_rows],
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    if a.parts_csv:
        keys = ["group", "file", "size_mm", "mass_g_pla", "mean_wall_2v_over_a", "wall_like_median_mm", "thinnest_between_mm", "fits_bed",
                "provided_overhang_pct", "best_overhang_pct", "provided_matches_best", "provided_long_bridges", "watertight", "faces", "seconds"]
        with open(a.parts_csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(keys + ["error"])
            for r in sorted(rows, key=lambda r: (r["group"], r["file"])):
                w.writerow([json.dumps(r.get(k)) if isinstance(r.get(k), (list, dict)) else r.get(k) for k in keys] + [r.get("error", r.get("skipped", ""))])
    print("wrote %s (%.0f s)" % (a.out, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
