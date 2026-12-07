"""Run an ngspice batch deck and return its .meas results.

Write the deck with `.control ... meas ... wrdata ... .endc`, run:  forge.py spice deck.cir
ngspice is found via $NGSPICE, PATH or ~/.forge/env (installed by `forge.py doctor --install`).
"""
import json
import os
import re
import subprocess

from .doctor import find_ngspice

_MEAS = re.compile(r"^\s*([A-Za-z_][\w.]*)\s*=\s*([-+]?\d+\.?\d*(?:[eE][-+]?\d+)?)\b(?:\s+at\s*=\s*([-+]?\d+\.?\d*(?:[eE][-+]?\d+)?))?")
_ERR = re.compile(r"(error|singular matrix|no such|unknown|could not find|not found|fatal)", re.I)


def run_deck(path, timeout=180):
    ng = find_ngspice()
    if not ng:
        raise RuntimeError("ngspice not found. Run `forge.py doctor --install`, or fall back to `forge.py calc` and say the block is 'calculated, not simulated'.")
    path = os.path.abspath(path)
    r = subprocess.run([ng, "-b", path], cwd=os.path.dirname(path), capture_output=True, text=True, timeout=timeout)
    text = (r.stdout or "") + "\n" + (r.stderr or "")
    measures, errors = {}, []
    for line in text.splitlines():
        m = _MEAS.match(line)
        if m:
            measures[m.group(1).lower()] = float(m.group(2))
            if m.group(3) is not None:
                measures[m.group(1).lower() + "_at"] = float(m.group(3))     # where a MAX / MIN / FIND happened
        elif _ERR.search(line) and "warning" not in line.lower():
            errors.append(line.strip()[:200])
    return {"returncode": r.returncode, "measures": measures, "errors": errors[:10],
            "log_tail": "\n".join(text.strip().splitlines()[-15:])}


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="forge spice")
    ap.add_argument("deck")
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--json", help="save the measured values and solver status for the report")
    a = ap.parse_args(argv)
    res = run_deck(a.deck, a.timeout)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as output:
            json.dump(res, output, indent=2)
    for k, v in sorted(res["measures"].items()):
        print("%-24s %.6g" % (k, v))
    for e in res["errors"]:
        print("ERROR:", e)
    if not res["measures"] and not res["errors"]:
        print("(no .meas results; wrdata/plot files are written next to the deck)")
    return 0 if res["returncode"] == 0 and not res["errors"] else 1
