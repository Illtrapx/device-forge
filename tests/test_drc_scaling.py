#!/usr/bin/env python3
"""Regression checks for the spatial indexes used by PCB DRC."""
import importlib.util
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from forgelib.netlist import Circuit


@unittest.skipUnless(importlib.util.find_spec("shapely"), "Shapely is required for PCB DRC")
class DrcSpatialQueries(unittest.TestCase):
    def test_hole_clearance_uses_circle_distances_and_input_order(self):
        from forgelib import drc, pcb

        holes = [(5, 5, 0.3), (5.6, 5, 0.3), (5.7, 5, 0.3), (10, 10, 0.6), (10.75, 10.75, 0.6)]
        board = pcb.new_board(Circuit("drills").to_dict(), 20, 20, holes=holes)

        findings = [f["msg"] for f in drc.run(board) if f["code"] == "D07"]
        self.assertEqual(findings, [
            "holes mounting hole 1 and mounting hole 2 are 0.300 mm apart edge to edge (minimum 0.400)",
            "holes mounting hole 2 and mounting hole 3 are -0.200 mm apart edge to edge (minimum 0.400)",
        ])

    def test_courtyard_and_via_findings_keep_their_original_order(self):
        from forgelib import drc, pcb

        circuit = Circuit("overlapping")
        for ref in ("R10", "R2", "R3"):
            circuit.R(ref, "10k")
        circuit.connect("SIGNAL", "R2.1")
        board = pcb.new_board(circuit.to_dict(), 20, 20)
        for ref in board.refs():
            board.set_place(ref, 5, 5, 0)
        pad = board.pads(["R2"])[0]
        board.d["vias"].append({"net": "SIGNAL", "x": pad["x"], "y": pad["y"], "drill": 0.3, "pad": 0.6})

        findings = drc.run(board)
        self.assertEqual([f["msg"] for f in findings if f["code"] == "D09"], [
            "courtyards of R10 and R2 overlap",
            "courtyards of R10 and R3 overlap",
            "courtyards of R2 and R3 overlap",
        ])
        self.assertEqual([f["msg"].split()[-1] for f in findings if f["code"] == "D12"], ["R2.1", "R3.1", "R10.1"])

    def test_via_connects_top_pad_to_through_hole_on_bottom(self):
        from forgelib import drc, pcb

        circuit = Circuit("two_layers")
        circuit.R("R1", "10k")
        circuit.header("J1", ["SIGNAL"])
        circuit.connect("SIGNAL", "R1.1", "J1.1")
        board = pcb.new_board(circuit.to_dict(), 20, 20)
        board.set_place("R1", 4, 4, 0)
        board.set_place("J1", 12, 4, 0)
        source = board.pads(["R1"])[0]
        target = board.pads(["J1"])[0]
        via = [source["x"], 7.0]
        board.d["tracks"].extend([
            {"net": "SIGNAL", "layer": "top", "w": 0.25, "pts": [[source["x"], source["y"]], via]},
            {"net": "SIGNAL", "layer": "bottom", "w": 0.25, "pts": [via, [target["x"], target["y"]]]},
        ])
        board.d["vias"].append({"net": "SIGNAL", "x": via[0], "y": via[1], "drill": 0.3, "pad": 0.6})

        self.assertEqual(drc.run(board), [])
        board.d["vias"].clear()
        self.assertEqual([(f["code"], f["where"]) for f in drc.run(board)], [
            ("D03", None), ("D13", [round(via[0], 3), via[1]]), ("D13", [round(via[0], 3), via[1]]),
        ])


if __name__ == "__main__":
    unittest.main(verbosity=2)
