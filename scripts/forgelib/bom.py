"""Bill of materials from a netlist, with the columns recommended in references/electronics.md."""
import csv
import re


def _natkey(ref):
    m = re.match(r"([A-Za-z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


_PREFIX_ORDER = {"U": 0, "Q": 1, "D": 2, "LED": 2, "R": 3, "C": 4, "L": 5, "J": 6, "SW": 7, "TP": 8}


def build(nl):
    groups = {}
    for ref, p in nl["parts"].items():
        key = (p["value"], p["footprint"], p.get("mpn", ""), p.get("mfr", ""))
        groups.setdefault(key, []).append(ref)
    rows = []
    for (value, fp, mpn, mfr), refs in groups.items():
        refs = sorted(refs, key=_natkey)
        p = nl["parts"][refs[0]]
        rows.append({"Reference": " ".join(refs), "Qty": len(refs), "Value": value, "Footprint": fp, "Manufacturer": mfr,
                     "MPN": mpn, "Datasheet": p.get("datasheet", ""), "Verified": "yes" if p.get("verified") else "NO - check datasheet",
                     "Alternate": p.get("alt", ""), "Notes": p.get("notes", "")})
    rows.sort(key=lambda r: (_PREFIX_ORDER.get(_natkey(r["Reference"].split()[0])[0], 9), _natkey(r["Reference"].split()[0])))
    return rows


def write_csv(rows, path):
    cols = ["Reference", "Qty", "Value", "Footprint", "Manufacturer", "MPN", "Datasheet", "Verified", "Alternate", "Notes"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return path


def summary(rows):
    n_unver = sum(1 for r in rows if r["Verified"] != "yes")
    n_nompn = sum(1 for r in rows if not r["MPN"] and not re.match(r"^(R|C|LED)", r["Reference"].split()[0]))
    return "%d lines, %d parts; %d line(s) unverified, %d non-passive line(s) without an MPN" % (
        len(rows), sum(r["Qty"] for r in rows), n_unver, n_nompn)
