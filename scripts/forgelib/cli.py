"""Command line front-end:  python3 scripts/forge.py <command> ..."""
import argparse
import json
import os
import sys


def _params(args):
    p = {}
    if getattr(args, "params", None):
        with open(args.params) as f:
            p.update(json.load(f))
    for kv in getattr(args, "set", None) or []:
        k, v = kv.split("=", 1)
        try:
            p[k] = json.loads(v)
        except ValueError:
            p[k] = v
    return p


def main(argv=None):
    ap = argparse.ArgumentParser(prog="forge", description="device-forge toolchain")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("doctor", help="check (and with --install, set up) the toolchain")
    s.add_argument("--install", action="store_true")
    s.add_argument("--json", action="store_true")

    sub.add_parser("selftest", help="validate CAD -> mesh -> FEM against closed-form solutions")

    s = sub.add_parser("eval", help="build a design.py, run its simulation cases, print metrics")
    s.add_argument("design")
    s.add_argument("--params", help="JSON file of parameter overrides")
    s.add_argument("--set", nargs="*", metavar="k=v", help="parameter overrides, e.g. --set t=4 fillet=6")
    s.add_argument("--out", help="output directory (STEP/STL, result.json, pictures)")
    s.add_argument("--render", action="store_true", help="write stress / deformation / temperature / mode PNGs")
    s.add_argument("--h-scale", type=float, default=1.0, help="mesh size multiplier (<1 finer, >1 coarser)")
    s.add_argument("--only", nargs="*", help="run only these case names")
    s.add_argument("--max-tets", type=int, default=12000)

    s = sub.add_parser("optimize", help="surrogate-assisted sizing loop (config: see assets/opt_template.json)")
    s.add_argument("design")
    s.add_argument("--config", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--jobs", type=int, help="parallel evaluations (default from config, else 2)")

    s = sub.add_parser("calc", help="electronics hand calculations: led divider i2c ldo trace battery rc decoupling")
    s.add_argument("rest", nargs=argparse.REMAINDER)

    s = sub.add_parser("erc", help="electrical rule check of a netlist.json")
    s.add_argument("netlist")
    s.add_argument("--json", help="also write findings to this file")

    s = sub.add_parser("bom", help="write a BOM csv from a netlist.json")
    s.add_argument("netlist")
    s.add_argument("--out", required=True)

    s = sub.add_parser("power", help="power budget and battery life from a power.json")
    s.add_argument("config")
    s.add_argument("--json", help="also write results to this file")

    s = sub.add_parser("spice", help="run an ngspice batch deck and print its .meas results")
    s.add_argument("rest", nargs=argparse.REMAINDER)

    s = sub.add_parser("kicad-net", help="export a KiCad netlist (.net) with real KiCad footprint ids")
    s.add_argument("netlist")
    s.add_argument("--out", required=True)

    s = sub.add_parser("printcheck", help="FDM print check of an STL / STEP / design.py: bed fit, overhang per orientation, thin walls, bridges")
    s.add_argument("part")
    s.add_argument("--set", nargs="*", metavar="k=v", help="design.py parameter overrides")
    s.add_argument("--bed", help="bed size XxYxZ in mm (default 220x220x250)")
    s.add_argument("--nozzle", type=float, help="nozzle diameter in mm (default 0.4)")
    s.add_argument("--layer", type=float, help="layer height in mm (default 0.2)")
    s.add_argument("--overhang", type=float, help="steepest overhang printed without support, degrees from vertical (default 45)")
    s.add_argument("--bridge", type=float, help="longest flat bridge printed without support, mm (default 10)")
    s.add_argument("--out", help="write the full result as json")

    s = sub.add_parser("pcb", help="PCB: init place route drc export preview auto (see references/pcb.md)")
    s.add_argument("rest", nargs=argparse.REMAINDER)

    s = sub.add_parser("learn", help="study new open designs, keep lessons from your own projects (see references/learning.md)")
    s.add_argument("rest", nargs=argparse.REMAINDER)

    args = ap.parse_args(argv)

    if args.cmd == "doctor":
        from . import doctor
        cap = doctor.run(install=args.install, as_json=args.json)
        return 0 if cap["fem"] and cap["cad"] else 1
    if args.cmd == "selftest":
        from . import selftest
        return 0 if selftest.run() else 1
    if args.cmd == "eval":
        from . import evaluate
        res = evaluate.evaluate(args.design, _params(args), out_dir=args.out, h_scale=args.h_scale,
                                keep_fields=args.render, only=args.only, max_tets=args.max_tets)
        if args.render and res["ok"] and args.out:
            from . import render
            render.render_result(res, args.out)
        print(evaluate.summarize(res))
        if args.out:
            print("files: " + ", ".join(sorted(os.path.basename(v) for v in res.get("files", {}).values())))
            print("details: %s" % os.path.join(args.out, "result.json"))
        return 0 if res["ok"] else 2
    if args.cmd == "optimize":
        from . import optimize
        with open(args.config) as f:
            cfg = json.load(f)
        if args.jobs:
            cfg.setdefault("budget", {})["jobs"] = args.jobs
        design = os.path.abspath(args.design)
        best, rows, sens = optimize.optimize(design, cfg, args.out)
        print("\n=== best design ===")
        print("params:", json.dumps(best["params"]))
        print("search-fidelity metrics:", json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in best["metrics_search_fidelity"].items()}))
        if best.get("metrics_full_fidelity"):
            print("full-fidelity metrics: ", json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in best["metrics_full_fidelity"].items()}))
        for c in best.get("constraint_check", []):
            print("  %-28s %s (limit %s) %s" % (c["metric"], "%.4g" % c["value"] if c["value"] is not None else "n/a", c["limit"],
                                                "ok" if c["violation"] <= 1e-9 else "VIOLATED"))
        print("meets all constraints at full fidelity:", best["feasible_full_fidelity"])
        for k, v in list(sens.items())[:6]:
            print("sensitivity %-28s " % k + ", ".join("%s^%.2f" % (n, e) for n, e in v.items() if n != "r2") + "  (R2 %.2f)" % v["r2"])
        print("files in %s: best.json history.csv sensitivity.json convergence.png best/" % args.out)
        return 0 if best["feasible_full_fidelity"] else 3
    if args.cmd == "learn":
        from . import learn
        return learn.main(args.rest)
    if args.cmd == "calc":
        from . import calc
        return calc.main(args.rest)
    if args.cmd == "spice":
        from . import spice
        return spice.main(args.rest)
    if args.cmd == "erc":
        from . import erc, netlist
        found = erc.run(netlist.load(args.netlist))
        print(erc.format_findings(found))
        if args.json:
            with open(args.json, "w") as f:
                json.dump(found, f, indent=1)
        return 1 if any(x["severity"] == "ERROR" for x in found) else 0
    if args.cmd == "bom":
        from . import bom, netlist
        rows = bom.build(netlist.load(args.netlist))
        bom.write_csv(rows, args.out)
        print("wrote %s: %s" % (args.out, bom.summary(rows)))
        return 0
    if args.cmd == "power":
        from . import power
        res = power.run(power.load(args.config))
        print(power.format_report(res))
        if args.json:
            with open(args.json, "w") as f:
                json.dump(res, f, indent=1, default=float)
        return 0
    if args.cmd == "printcheck":
        from . import printcheck
        return printcheck.main(args)
    if args.cmd == "pcb":
        from . import pcbcli
        return pcbcli.main(args.rest)
    if args.cmd == "kicad-net":
        from . import netlist
        print("wrote", netlist.export_kicad_net(netlist.load(args.netlist), args.out))
        return 0
    return 1
