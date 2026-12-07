#!/usr/bin/env python3
"""Fast checks for the repository.   Run:  python3 tests/test_smoke.py

The first three groups need only the Python standard library. The last group runs a real simulation and is
skipped when the toolchain is not installed (python3 scripts/forge.py doctor --install).
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORGE = os.path.join(ROOT, "scripts", "forge.py")
SENSOR = os.path.join(ROOT, "examples", "sensor_node")


def forge(*args, timeout=240):
    return subprocess.run([sys.executable, FORGE] + list(args), cwd=ROOT, capture_output=True, text=True, timeout=timeout)


def have(*modules):
    return all(importlib.util.find_spec(m) is not None for m in modules)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


class RepositoryHealth(unittest.TestCase):
    def test_skill_frontmatter(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts", "tools"))
        import package_skill
        self.assertEqual(package_skill.frontmatter_problems(os.path.join(ROOT, "SKILL.md")), [])

    def test_version_agrees_everywhere(self):
        version = read("VERSION").strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        first = re.search(r"^## (\d+\.\d+\.\d+)", read("CHANGELOG.md"), re.M)
        self.assertIsNotNone(first, "CHANGELOG.md has no version heading")
        self.assertEqual(first.group(1), version, "newest CHANGELOG entry differs from VERSION")
        self.assertIn("Version " + version, read("README.md"), "README.md names a different version")

    def test_files_named_in_skill_exist(self):
        paths = set(re.findall(r"`((?:references|assets|examples|scripts)/[A-Za-z0-9_./-]+)`", read("SKILL.md")))
        self.assertTrue(paths, "found no file references in SKILL.md")
        missing = sorted(p for p in paths if not os.path.exists(os.path.join(ROOT, p)))
        self.assertEqual(missing, [], "SKILL.md names files that are not in the repository")

    def test_licence_files_present(self):
        for rel in ("LICENSE", "THIRD_PARTY_NOTICES.md", "REUSE.toml", "LICENSES/MIT.txt", "LICENSES/CC-BY-SA-4.0.txt",
                    "LICENSES/LicenseRef-KiCad-Libraries.txt", "assets/footprints/NOTICE.md",
                    "assets/footprints/KICAD-LIBRARIES-LICENSE.md", "assets/footprints/kicad_subset.json"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, rel)), rel + " is missing")


class QuickCommands(unittest.TestCase):
    """Commands that need only the standard library."""

    def test_command_help_works_before_install(self):
        for command, option in (("calc", "--json"), ("spice", "--timeout"),
                                ("pcb", "footprints"), ("learn", "lessons")):
            with self.subTest(command=command):
                result = subprocess.run([sys.executable, "-S", FORGE, command, "--help"],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(option, result.stdout)

    def test_calc_flags_and_input_guidance(self):
        for args in (("--json", "rc", "r=1k", "c=1u"), ("rc", "--json", "r=1k", "c=1u")):
            result = forge("calc", *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertAlmostEqual(json.loads(result.stdout)["tau_s"], 0.001)
        for args, message in [(("r",), "expected key=value"), (("r=1k",), "Parameters: r, c")]:
            result = forge("calc", "rc", *args)
            self.assertEqual(result.returncode, 2)
            self.assertIn(message, result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_led_resistor(self):
        r = forge("calc", "led", "vs=3.3", "vf=2.0", "i=2m")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"R_E24_ohm\s+680\b")

    def test_erc_passes_on_the_sensor_node(self):
        r = forge("erc", os.path.join(SENSOR, "netlist.json"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("0 error(s)", r.stdout)

    def test_erc_fails_when_a_part_is_over_voltage(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        from forgelib.netlist import Circuit
        c = Circuit("overvolt")
        c.ground("GND")
        c.rail("5V", 5.0)
        c.part("U1", "TESTCHIP", "SOIC-8", pins=[("1", "VCC", "pwr_in"), ("2", "GND", "gnd")], supply=(1.8, 3.6),
               mpn="X", mfr="X", verified=True)
        c.connect("5V", "U1.VCC")
        c.connect("GND", "U1.GND")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "overvolt.json")
            c.save(path)
            r = forge("erc", path)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("E08", r.stdout)

    def test_power_budget_warns_about_dropout(self):
        r = forge("power", os.path.join(SENSOR, "power.json"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("dropout", r.stdout)

    def test_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "bom.csv")
            r = forge("bom", os.path.join(SENSOR, "netlist.json"), "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("13 parts", r.stdout)
            self.assertTrue(os.path.getsize(out) > 100)


class Packager(unittest.TestCase):
    def test_archive_layout_and_reproducibility(self):
        tool = os.path.join(ROOT, "scripts", "tools", "package_skill.py")
        with tempfile.TemporaryDirectory() as tmp:
            a, b = os.path.join(tmp, "a.skill"), os.path.join(tmp, "b.skill")
            for out in (a, b):
                r = subprocess.run([sys.executable, tool, "--out", out], capture_output=True, text=True, timeout=120)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with open(a, "rb") as fa, open(b, "rb") as fb:
                self.assertEqual(fa.read(), fb.read(), "two builds differ")
            names = zipfile.ZipFile(a).namelist()
        self.assertTrue(all(n.startswith("device-forge/") for n in names))
        for must in ("SKILL.md", "VERSION", "LICENSE", "scripts/forge.py", "LICENSES/MIT.txt", "assets/footprints/NOTICE.md",
                     "assets/footprints/kicad_subset.json", "references/pcb.md"):
            self.assertIn("device-forge/" + must, names)
        for part in ("/tests/", "/.git", "__pycache__", "/.github/", "/dist/"):
            self.assertFalse([n for n in names if part in n], part + " must not be packaged")


@unittest.skipUnless(have("numpy", "scipy", "skfem", "cadquery"), "toolchain not installed: run scripts/forge.py doctor --install")
class Simulation(unittest.TestCase):
    def test_region_normal_accepts_axis_shorthand(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        from forgelib.fem import _normal_vector
        self.assertEqual(list(_normal_vector("+z")), [0.0, 0.0, 1.0])
        self.assertEqual(list(_normal_vector("-X")), [-1.0, 0.0, 0.0])
        self.assertEqual(list(_normal_vector([0, 0, 2])), [0.0, 0.0, 2.0])
        for bad in ("up", [0, 0, 0], [1, 2]):
            with self.assertRaises(ValueError):
                _normal_vector(bad)

    def test_cantilever_tip_deflection_matches_the_beam_formula(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = forge("eval", os.path.join(ROOT, "examples", "cantilever_sizing", "design.py"), "--out", tmp)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with open(os.path.join(tmp, "result.json"), encoding="utf-8") as fh:
                metrics = json.load(fh)["metrics"]
        hand = 4 * 20.0 * 100.0 ** 3 / (68.9e3 * 6.0 * 6.0 ** 3)          # 4PL^3/(E b h^3), aluminium 6061-T6, mm and N
        self.assertAlmostEqual(metrics["static.max_disp_mm"] / hand, 1.0, delta=0.03)
        self.assertLess(metrics["static.equilibrium_err_pct"], 0.01)


if __name__ == "__main__":
    unittest.main(verbosity=2)
