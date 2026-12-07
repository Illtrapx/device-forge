#!/usr/bin/env python3
"""Package device-forge as a .skill file: a zip archive with the skill folder inside.

    python3 scripts/tools/package_skill.py                  # writes dist/device-forge.skill
    python3 scripts/tools/package_skill.py --out my.skill

The archive holds what the skill needs at run time (SKILL.md, VERSION, scripts, assets, references, examples)
and the licence files that must travel with it. Tests, repository files and generated output are left out.
The archive is reproducible: the same files give the same bytes.
"""
import argparse
import os
import json
import re
import stat
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NAME = "device-forge"
FILES = ["SKILL.md", "VERSION", "LICENSE", "THIRD_PARTY_NOTICES.md"]
DIRS = ["scripts", "assets", "references", "examples", "LICENSES"]
SKIP_DIRS = {"__pycache__", ".git", "dist", ".pytest_cache"}
SKIP_SUFFIXES = (".pyc", ".pyo")
STAMP = (2020, 1, 1, 0, 0, 0)


def frontmatter_problems(path):
    """Return a list of problems with the SKILL.md frontmatter (empty when it is fine)."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return ["SKILL.md has no frontmatter block"]
    fields = dict(re.findall(r"^([A-Za-z][\w-]*):\s*(.*)$", m.group(1), re.M))
    name = fields.get("name", "").strip().strip("\"'")
    desc = fields.get("description", "").strip()
    problems = []
    if name != NAME:
        problems.append("frontmatter name is %r, expected %r" % (name, NAME))
    if not desc:
        problems.append("frontmatter has no description")
    if len(desc) > 1024:
        problems.append("description is %d characters, the limit is 1024" % len(desc))
    if "<" in desc or ">" in desc:
        problems.append("description contains angle brackets")
    return problems


def collect():
    """Relative paths (forward slashes, sorted) of every file that goes into the archive."""
    found = []
    for rel in FILES:
        if not os.path.isfile(os.path.join(ROOT, rel)):
            raise SystemExit("missing file: " + rel)
        found.append(rel)
    for folder in DIRS:
        base = os.path.join(ROOT, folder)
        if not os.path.isdir(base):
            raise SystemExit("missing folder: " + folder)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for fname in sorted(filenames):
                if fname.endswith(SKIP_SUFFIXES):
                    continue
                found.append(os.path.relpath(os.path.join(dirpath, fname), ROOT).replace(os.sep, "/"))
    # The worked example regenerates its board preview with make_pcb.sh.
    return sorted(p for p in found if p != "examples/sensor_node/pcb_top_preview.png")


def write_skill(zf, names):
    for rel in names:
        full = os.path.join(ROOT, rel)
        info = zipfile.ZipInfo(NAME + "/" + rel, STAMP)
        executable = os.stat(full).st_mode & stat.S_IXUSR
        info.create_system = 3
        info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
        with open(full, "rb") as fh:
            data = fh.read()
        if rel == "assets/norms/open_hardware_norms.json":
            data = json.dumps(json.loads(data), ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        zf.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def build(out):
    problems = frontmatter_problems(os.path.join(ROOT, "SKILL.md"))
    if problems:
        raise SystemExit("not packaged: " + "; ".join(problems))
    names = collect()
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        write_skill(zf, names)
    os.replace(tmp, out)
    with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as fh:
        version = fh.read().strip()
    print("wrote %s: %d files, %.0f KB, version %s" % (out, len(names), os.path.getsize(out) / 1024.0, version))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Package device-forge as a .skill file")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", NAME + ".skill"), help="output file (default: dist/device-forge.skill)")
    build(ap.parse_args(argv).out)


if __name__ == "__main__":
    sys.exit(main())
