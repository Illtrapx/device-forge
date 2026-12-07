import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
HAS_SIMULATION = all(importlib.util.find_spec(module) for module in ("numpy", "scipy", "skfem"))


class Doctor(unittest.TestCase):
    def test_import_timeout_is_reported_as_a_module_failure(self):
        from forgelib import doctor

        with (patch.object(doctor.importlib.util, "find_spec", return_value=object()),
              patch.object(doctor.subprocess, "run", side_effect=subprocess.TimeoutExpired("cadquery", 300)) as run):
            self.assertEqual(doctor._importable("cadquery"), (False, "import timed out after 300 seconds"))

        self.assertEqual(run.call_args.kwargs["timeout"], 300)


@unittest.skipUnless(HAS_SIMULATION, "simulation dependencies are not installed")
class MeshLimits(unittest.TestCase):
    def test_mesh_over_limit_stops_before_fem_at_the_requested_resolution(self):
        from forgelib import evaluate

        shape = {"valid": True, "volume_mm3": 10, "area_mm2": 12,
                 "bbox_x": 2, "bbox_y": 2, "bbox_z": 2}
        info = {"n_tets": 51, "h_mm": 1.0, "geom_tol": 0.0001}
        for mesh_cfg, expected_target in [({"h": 1.0}, None), ({}, 12000)]:
            with self.subTest(mesh_cfg=mesh_cfg):
                design = SimpleNamespace(PARAMS={}, MATERIAL="Al6061-T6", build=lambda p: None,
                                         cases=lambda p: {"load": {"mesh": mesh_cfg}})
                with (patch.object(evaluate.cad, "load_design", return_value=design),
                      patch.object(evaluate.cad, "to_solid", return_value=(None, 1)),
                      patch.object(evaluate.cad, "shape_info", return_value=shape),
                      patch.object(evaluate.meshing, "auto_h", return_value=(1.0, "ok", 51)) as auto_h,
                      patch.object(evaluate.meshing, "mesh_shape", return_value=([], [], info)) as mesh,
                      patch.object(evaluate.fem, "Model") as model):
                    result = evaluate.evaluate("design.py", tet_limit=50)

                self.assertFalse(result["ok"])
                self.assertIn("load: mesh has 51 tetrahedra", result["error"])
                self.assertIn("solve limit of 50", result["error"])
                mesh.assert_called_once_with(None, 1.0, "auto", max_tets=expected_target)
                model.assert_not_called()
                if expected_target is not None:
                    self.assertEqual(auto_h.call_args.args[-1], expected_target)
                else:
                    auto_h.assert_not_called()

    def test_usable_fallback_can_rescue_an_over_budget_mesh(self):
        from forgelib import meshing

        primary = {"backend": "tetgen", "n_tets": 80, "min_quality": 0.20, "h_mm": 1.0}
        fallback = {"backend": "tetwild", "n_tets": 45, "min_quality": 0.10, "h_mm": 1.0}
        with patch.object(meshing, "_mesh_loop", side_effect=[([], [], primary), ([], [], fallback)]):
            _, _, actual = meshing.mesh_shape(None, 1.0, max_tets=50)

        self.assertEqual(actual["backend"], "tetwild")
        self.assertIn("fTetWild used instead", actual["switched_from_tetgen"])

    def test_optimizer_caps_initial_and_parallel_batches(self):
        import numpy as np
        from forgelib import optimize

        for max_evals, init_samples in [(1, 3), (4, 3)]:
            with self.subTest(max_evals=max_evals):
                calls = []

                class DummyWorker:
                    def run(self, job, timeout):
                        calls.append(job)
                        return {"ok": True, "metrics": {"mass": job["params"]["t"]}}

                    def kill(self):
                        pass

                config = {
                    "variables": [{"name": "t", "lo": 1.0, "hi": 2.0}],
                    "objective": {"metric": "mass"},
                    "budget": {"max_evals": max_evals, "init_samples": init_samples, "jobs": 8,
                               "max_tets": 500, "tet_limit": 600},
                }
                with (tempfile.TemporaryDirectory() as out,
                      patch.object(optimize, "Worker", side_effect=DummyWorker) as workers,
                      patch.object(optimize, "_plot"),
                      patch("scipy.optimize.differential_evolution", return_value=SimpleNamespace(x=np.array([0.5])))):
                    _, rows, _ = optimize.optimize("design.py", config, out, log=lambda _: None)

                self.assertEqual(len(rows), max_evals)
                self.assertEqual(len(calls), max_evals + 1)
                self.assertLessEqual(workers.call_count, min(max_evals, init_samples))
                self.assertTrue(calls[-1]["render"])
                self.assertTrue(all(call["max_tets"] == 500 and call["tet_limit"] == 600 for call in calls))


if __name__ == "__main__":
    unittest.main()
