"""Build a small, self-contained Codex skill installer from the distributable skill files."""
import argparse
from pathlib import Path
import os
import tempfile
import zipfile

from package_skill import STAMP, collect, write_skill

MAIN = '''"""Install Device Forge from this archive into Codex and provision its runtime."""
import argparse
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=Path(os.getenv("CODEX_HOME", Path.home()/".codex")) / "skills")
    args = parser.parse_args()
    root = args.dest.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    target = root / "device-forge"
    with tempfile.TemporaryDirectory(dir=root) as stage:
        extracted = Path(stage) / "device-forge"
        with zipfile.ZipFile(sys.argv[0]) as bundle:
            for entry in bundle.infolist():
                item = entry.filename
                if item.startswith("device-forge/"):
                    if not (Path(stage)/item).resolve().is_relative_to(extracted):
                        raise ValueError("Invalid archive path")
                    path = Path(bundle.extract(entry, stage))
                    if (entry.external_attr >> 16) & 0o100:
                        path.chmod(0o755)
        subprocess.run([sys.executable, str(extracted/"scripts/setup_runtime.py")], check=True,
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        if target.exists():
            # Upgrade package files individually after verifying this is a Device Forge installation.
            if not target.is_dir() or target.is_symlink() or not (target/"SKILL.md").is_file() or "name: device-forge" not in (target/"SKILL.md").read_text():
                raise ValueError(f"Destination already exists: {target}")
            for item in extracted.rglob("*"):
                if item.is_file():
                    output = target / item.relative_to(extracted)
                    if not output.resolve().is_relative_to(target):
                        raise ValueError(f"Unexpected symlink destination: {output}")
                    output.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(item, output)
        else:
            extracted.rename(target)
    print(f"Installed Device Forge in {target}")


if __name__ == "__main__":
    main()
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        archive = Path(temp) / "installer.pyz"
        with archive.open("wb") as stream:
            stream.write(b"#!/usr/bin/env python3\n")
            with zipfile.ZipFile(stream, "w") as bundle:
                entry = zipfile.ZipInfo("__main__.py", STAMP)
                entry.create_system = 3
                bundle.writestr(entry, MAIN, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
                write_skill(bundle, collect())
        archive.chmod(0o755)
        os.replace(archive, args.out)


if __name__ == "__main__":
    main()
