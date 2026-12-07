#!/usr/bin/env python3
"""Regression checks for studying open designs and exporting corpus provenance."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SPAWN_STUDY = """
import multiprocessing
import sys
from unittest.mock import patch

sys.path.insert(0, sys.argv[1])
from forgelib import learn

multiprocessing.set_start_method('spawn')
with patch.object(learn._study_module(), 'commit_of', return_value='a' * 40):
    raise SystemExit(learn.study(sys.argv[2], 'demo', 'MIT', '', jobs=2))
"""


class Learning(unittest.TestCase):
    def test_study_runs_with_spawn_workers_and_records_checkout_head(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            design = root / "design"
            design.mkdir()
            for filename in ("first.stl", "second.stl"):
                (design / filename).write_text("invalid STL\n", encoding="utf-8")
            memory = root / "memory"
            result = subprocess.run(
                [sys.executable, "-c", SPAWN_STUDY, str(SCRIPTS), str(design)],
                env={**os.environ, "DEVICE_FORGE_MEMORY": str(memory)}, capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads((memory / "studied" / "demo.json").read_text(encoding="utf-8"))
            self.assertEqual(report["checkout_head"], "a" * 40)
            self.assertEqual(report["printed_parts"]["parts_skipped_or_failed"], 2)

    def test_norms_json_reports_corpus_and_legacy_study_without_truncation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            studies = Path(temp_dir) / "studied"
            studies.mkdir()
            legacy = {
                "name": "prior study", "licence": "MIT", "studied_on": "2026-01-01",
                "printed_parts": {"parts_measured": 5, "parts_skipped_or_failed": 1, "details": "x" * 2500},
                "boards": [{"file": "board.kicad_pcb", "copper_layers": 4}, {"file": "broken.kicad_pcb", "error": "parse error"}],
            }
            (studies / "legacy.json").write_text(json.dumps(legacy), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / "forge.py"), "learn", "norms", "--json"],
                env={**os.environ, "DEVICE_FORGE_MEMORY": temp_dir}, capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["schema_version"], 1)
            baseline = report["built_in"]
            self.assertIn("hobby-scale and research", baseline["applicability"])
            self.assertTrue(all(source["commit"] for source in baseline["_meta"]["sources"]))
            self.assertEqual(sum(baseline["coverage"]["boards_by_copper_layers"].values()), baseline["coverage"]["boards_measured"])
            study, = report["studied"]
            self.assertIsNone(study["checkout_head"])
            self.assertEqual(study["printed_parts"], legacy["printed_parts"])
            self.assertEqual(study["coverage"], {
                "parts_measured": 5, "parts_skipped_or_failed": 1, "boards_measured": 1,
                "boards_failed": 1, "boards_by_copper_layers": {"4": 1},
            })


if __name__ == "__main__":
    unittest.main()
