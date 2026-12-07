"""Learning from outside designs and from the skill's own projects.

A skill cannot retrain a model. What it can do is keep notes that the next run reads. Two kinds:

  study    measure a design someone published (STL printed parts, .kicad_pcb boards) with the same code as the built-in study and
           save the aggregated numbers to the memory folder. `norms` then shows them next to the built-in ones.
  lessons  one-line notes written after a design of your own (what failed, what fixed it); `lessons show` reads them back.

Memory folder: $DEVICE_FORGE_MEMORY, else ~/.device-forge. Nothing is written into the skill folder. If the folder is wiped between
chats (some hosts do that), `learn export` / `learn import` move the notes in and out as one JSON file.
Only numbers and notes are stored, never the other designs' files. Files you study are read as data; no code in them is run.
"""
import argparse
from collections import Counter
import datetime
import importlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, "..", ".."))
BUILTIN = os.path.join(SKILL, "assets", "norms", "open_hardware_norms.json")
BUILTIN_APPLICABILITY = (
    "Exploratory measurements from hobby-scale and research projects. The corpus covers printed parts and board geometry. "
    "Industrial equipment, injection-moulded parts, sheet metal and high-speed boards need separate reference data."
)


def memory_dir():
    d = os.environ.get("DEVICE_FORGE_MEMORY") or os.path.join(os.path.expanduser("~"), ".device-forge")
    os.makedirs(os.path.join(d, "studied"), exist_ok=True)
    return d


def _study_module():
    tools = os.path.join(SKILL, "scripts", "tools")
    # Spawned workers inherit sys.path, so they can import the same module by name.
    if tools not in sys.path:
        sys.path.insert(0, tools)
    return importlib.import_module("study_open_hardware")


def fetch(url, dest):
    """Partial clone of a public GitHub repo with only STL / kicad_pcb files checked out (needs network access to github)."""
    if not url.startswith("https://github.com/"):
        raise SystemExit("only https://github.com/<owner>/<repo> addresses are accepted")
    os.makedirs(dest, exist_ok=True)
    g = ["git", "-c", "gc.auto=0"]
    subprocess.run(g + ["clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout", url, dest], check=True, timeout=300)
    ls = subprocess.run(g + ["ls-tree", "-r", "-z", "--name-only", "HEAD"], cwd=dest, capture_output=True, check=True, timeout=120).stdout
    keep = [f for f in ls.split(b"\0") if f.lower().endswith((b".stl", b".kicad_pcb")) or os.path.basename(f).lower().startswith((b"licen", b"readme"))]
    subprocess.run(g + ["--literal-pathspecs", "checkout", "HEAD", "--pathspec-from-file=-", "--pathspec-file-nul"], cwd=dest,
                   input=b"\0".join(keep), check=True, timeout=600)
    print("fetched %d files into %s" % (len(keep), dest))


def study(folder, name, licence, url, jobs=2):
    if jobs < 1:
        raise ValueError("jobs must be at least 1")
    sm = _study_module()
    folder = os.path.abspath(folder)
    name = name or os.path.basename(folder.rstrip("/"))
    checkout_head = sm.commit_of(folder) or None
    with tempfile.TemporaryDirectory() as tmp:
        os.symlink(folder, os.path.join(tmp, name))
        meshes, boards = sm.find_files(tmp)
        print("%s: %d meshes, %d boards" % (name, len(meshes), len(boards)), flush=True)
        meshes.sort()
        workers = min(jobs, len(meshes))
        if workers > 1:
            import multiprocessing

            with multiprocessing.Pool(workers) as pool:
                rows = list(pool.imap(sm.analyse_mesh_keyed, meshes, chunksize=1))
        else:
            rows = [sm.analyse_mesh_keyed(mesh) for mesh in meshes]
        pcbs = []
        for b in sorted(boards):
            try:
                pcbs.append(sm.analyse_pcb(b, os.path.relpath(b, tmp)))
            except Exception as e:  # noqa: BLE001
                pcbs.append({"file": os.path.relpath(b, tmp), "error": "%s: %s" % (type(e).__name__, str(e)[:100])})
    out = {"name": name, "url": url, "licence": licence, "checkout_head": checkout_head,
           "studied_on": datetime.date.today().isoformat(),
           "printed_parts": sm.summarise_parts(rows), "boards": pcbs}
    path = os.path.join(memory_dir(), "studied", name + ".json")
    with open(path, "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    p = out["printed_parts"]
    print("saved %s" % path)
    print(json.dumps({k: p.get(k) for k in list(p)[:8]}, indent=1)[:1200])
    return 0


def _coverage(printed_parts, boards):
    measured_boards = [board for board in boards if "error" not in board]
    layers = Counter(str(board.get("copper_layers") or "unknown") for board in measured_boards)
    return {
        "parts_measured": printed_parts.get("parts_measured"),
        "parts_skipped_or_failed": printed_parts.get("parts_skipped_or_failed"),
        "boards_measured": len(measured_boards),
        "boards_failed": len(boards) - len(measured_boards),
        "boards_by_copper_layers": dict(sorted(layers.items())),
    }


def norms(show_json=False):
    with open(BUILTIN, encoding="utf-8") as f:
        baseline = json.load(f)
    baseline["coverage"] = _coverage(baseline["printed_parts"]["all"], baseline["boards"])
    baseline["applicability"] = BUILTIN_APPLICABILITY
    studies = []
    directory = os.path.join(memory_dir(), "studied")
    for filename in sorted(os.listdir(directory)):
        path = os.path.join(directory, filename)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            study = json.load(f)
        study.setdefault("checkout_head", None)
        study["coverage"] = _coverage(study["printed_parts"], study["boards"])
        studies.append(study)

    if show_json:
        print(json.dumps({"schema_version": 1, "built_in": baseline, "studied": studies}, indent=2))
        return 0

    sources = baseline["_meta"]["sources"]
    coverage = baseline["coverage"]
    print("built-in: %d designs, %s printed parts, %d boards" % (
        len(sources), coverage["parts_measured"], coverage["boards_measured"],
    ))
    print(BUILTIN_APPLICABILITY)
    for source in sources:
        print("  - %s (%s): %s" % (source["name"], source["licence"], source["what"]))
    print("studied by you: %d" % len(studies))
    for study in studies:
        coverage = study["coverage"]
        print("  - %s (%s, %s): %s parts, %d boards" % (
            study["name"], study.get("licence") or "licence not noted", study["studied_on"],
            coverage["parts_measured"] if coverage["parts_measured"] is not None else "?", coverage["boards_measured"],
        ))
    return 0


def _lessons_path():
    return os.path.join(memory_dir(), "lessons.jsonl")


def lessons(action, text=None, device=None, tags=None):
    path = _lessons_path()
    if action == "add":
        rec = {"date": datetime.date.today().isoformat(), "device": device or "", "tags": tags or [], "lesson": text}
        with open(path, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print("saved lesson #%d" % sum(1 for _ in open(path)))
        return 0
    if not os.path.exists(path):
        print("no lessons yet")
        return 0
    for i, line in enumerate(open(path), 1):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if device and device.lower() not in r.get("device", "").lower() and device.lower() not in " ".join(r.get("tags", [])).lower():
            continue
        print("#%d %s [%s] %s" % (i, r["date"], r.get("device") or "-", r["lesson"]))
    return 0


def export_all(path):
    out = {"lessons": [], "studied": {}}
    if os.path.exists(_lessons_path()):
        out["lessons"] = [json.loads(l) for l in open(_lessons_path()) if l.strip()]
    d = os.path.join(memory_dir(), "studied")
    for fn in os.listdir(d):
        with open(os.path.join(d, fn)) as f:
            out["studied"][fn] = json.load(f)
    with open(path, "w") as f:
        json.dump(out, f, indent=1)
    print("exported %d lessons, %d studied designs to %s" % (len(out["lessons"]), len(out["studied"]), path))
    return 0


def import_all(path):
    with open(path) as f:
        j = json.load(f)
    with open(_lessons_path(), "a") as f:
        for r in j.get("lessons", []):
            f.write(json.dumps(r) + "\n")
    for fn, v in j.get("studied", {}).items():
        with open(os.path.join(memory_dir(), "studied", os.path.basename(fn)), "w") as f:
            json.dump(v, f, indent=1)
    print("imported %d lessons, %d studied designs" % (len(j.get("lessons", [])), len(j.get("studied", {}))))
    return 0


def main(argv):
    ap = argparse.ArgumentParser(prog="forge learn", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("fetch", help="download only the STL / kicad_pcb files of a public GitHub repo")
    s.add_argument("url")
    s.add_argument("dest")
    s = sub.add_parser("study", help="measure a folder holding one design and save the numbers")
    s.add_argument("folder")
    s.add_argument("--name")
    s.add_argument("--licence", default="")
    s.add_argument("--url", default="")
    s.add_argument("--jobs", type=int, default=2)
    s = sub.add_parser("norms", help="list what the skill has learned from (built-in and your own)")
    s.add_argument("--json", action="store_true", help="emit complete measurements, provenance and coverage as one JSON document")
    s = sub.add_parser("lessons", help="add or show one-line lessons from your own projects")
    s.add_argument("action", choices=["add", "show"])
    s.add_argument("text", nargs="?")
    s.add_argument("--device")
    s.add_argument("--tags", nargs="*")
    s = sub.add_parser("export")
    s.add_argument("path")
    s = sub.add_parser("import")
    s.add_argument("path")
    a = ap.parse_args(argv)
    if a.cmd == "fetch":
        fetch(a.url, a.dest)
        return 0
    if a.cmd == "study":
        return study(a.folder, a.name, a.licence, a.url, a.jobs)
    if a.cmd == "norms":
        return norms(a.json)
    if a.cmd == "lessons":
        if a.action == "add" and not a.text:
            raise SystemExit("lessons add needs the lesson text")
        return lessons(a.action, a.text, a.device, a.tags)
    if a.cmd == "export":
        return export_all(a.path)
    return import_all(a.path)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
