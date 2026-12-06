# Open-hardware norms: what real printed parts and real boards look like

Why this exists: a design check is only useful if it agrees with designs that are known to work. These numbers were measured on files published by fourteen open-hardware projects, and they were used to calibrate `forge.py printcheck` (see section 5) and to sanity-check the defaults of the PCB tools. They show what is ordinary. They are not a standard and not a sample of industry: fourteen hobby-scale and research projects, 514 printed parts and 21 boards.

Nothing from those projects is included here or in the skill, only numbers measured from their files. The numbers are in `assets/norms/open_hardware_norms.json` with the commit of each project; the machine-level lessons from the same designs are in `machine-patterns.md`.

## Contents
1. What was measured, and how
2. Printed parts
3. Circuit boards
4. How to use the numbers
5. What changed in device-forge because of them
6. Limits, and how to refresh

## 1. What was measured, and how

| Design | Kind | Licence | Printed parts | Boards |
|---|---|---|---|---|
| SO-ARM100 / SO-101 | servo robot arm | Apache-2.0 | 40 | 0 |
| Thor | stepper robot arm | CC-BY-SA-4.0 | 49 | 0 |
| PAROL6 | stepper robot arm | CERN-OHL-S-2.0 | 34 (7 too fine to measure) | 0 |
| Voron Zero | CoreXY printer | GPL-3.0 | 126 | 0 |
| Original Prusa i3 | Cartesian printer | GPL-2.0 | 45 | 0 |
| ODRI open robot actuator | quadruped, biped and finger joints | BSD-3-Clause | 170 (37 skipped: files in metres, not print files; 1 too fine) | 0 |
| Hexy | hexapod walker | CC-BY-SA-3.0 | 23 | 0 |
| Metabot | small quadruped | CC-BY-NC-3.0 (only numbers used) | 12 | 0 |
| Sesame robot | small walking robot | Apache-2.0 | 15 | 0 |
| JPL Open Source Rover | six-wheel rover | Apache-2.0 | 0 | 1 |
| splitflap | split-flap display | Apache-2.0 | 0 | 7 |
| moteus | BLDC controllers | Apache-2.0 | 0 | 4 |
| Drone (M. Sherstan) | quadcopter electronics | MIT | 0 | 3 |
| Easyduino | microcontroller dev boards | CERN-OHL-P-2.0 | 0 | 6 |

Links and commits: `machine-patterns.md` section 8 and the `_meta` of the JSON file. Method: the STL files and `.kicad_pcb` files were read as data (no code from the projects was run). Printed parts went through the same code as `forge.py printcheck` plus an inward-ray wall measurement; boards were read with this skill's own KiCad file reader. Mass assumes PLA at 1.24 g/cm3. Files published as several bodies in one STL ("multibody") and alternate versions of a part (Thor "mods", PAROL6 "small print bed") were left out so no part counts twice. Meshes with more than 150 000 triangles (seven PAROL6 pulleys and large parts, one ODRI body part) take minutes each and were skipped. 37 ODRI meshes whose longest side is under 1 mm are in metres (simulation and visual models) and were dropped.

**Imbalance to keep in mind:** ODRI contributes 170 of the 514 parts (33%) and Voron 126 (25%), so the overall percentiles lean toward quadruped joints and printer parts. Per-design medians are given below so a different kind of machine can be read on its own.

## 2. Printed parts (514 parts)

| Measure | 10th percentile / median / 90th percentile |
|---|---|
| Longest side (mm) | 24 / 60 / 184 |
| Mass as PLA (g) | 1.4 / 12.8 / 88 |
| Mean wall thickness, 2 x volume / area (mm) | 1.7 / 2.8 / 6.1 |
| Median thickness of the wall-like surface (mm) | 1.6 / 3.2 / 5.0 |
| Overhang area as published (% of surface) | 0 / 3.8 / 20 |
| Overhang area in the best of 6 orientations (% of surface) | 0 / 2.4 / 6.5 |

Per design (median longest side, mass, mean wall): Voron 40 mm, 6.6 g, 2.7 mm; Prusa i3 39 mm, 6.4 g, 2.6 mm; Hexy 47 mm, 5.1 g, 2.7 mm; Metabot 61 mm, 4.8 g, 2.2 mm; sesame 58 mm, 6.5 g, 2.8 mm; ODRI 110 mm, 20 g, 2.4 mm; Thor 65 mm, 27.5 g, 3.8 mm; PAROL6 54 mm, 24.9 g, 3.8 mm; SO-ARM100 82 mm, 37.8 g, 4.3 mm. Printers, small walkers and joint parts are small and thin (2 to 3 mm walls); stepper and servo arm links are bigger and thicker (about 4 mm).

**Bed fit.** 97% fit a 220 x 220 x 250 mm bed. The 15 that do not are Thor's body and covers (290 x 130 mm, 4 parts) and ODRI's large plates (11 parts, 280 to 385 mm: quadruped body plates, test-stand carriages, calibration tools). PAROL6 publishes its too-big parts also as split halves joined with dowel pins.

**Wall thickness.** Share of the wall-like surface (points whose local thickness is 6 mm or less) by thickness:

| Thickness (mm) | 0 to 0.8 | 0.8 to 1.2 | 1.2 to 1.6 | 1.6 to 2 | 2 to 2.4 | 2.4 to 3 | 3 to 4 | 4 to 6 |
|---|---|---|---|---|---|---|---|---|
| Share | 2% | 6% | 9% | 9% | 6% | 16% | 16% | 36% |

So 74% of that surface is 2 mm or thicker and 36% is 4 to 6 mm. This agrees with the rule in `mechanical-design.md`: 2 to 3 mm for housings and covers, 3 to 5 mm where there is load. Walls under 1.2 mm are only 8% of the surface: they exist (clips, covers, light-diffuser plates) but they are the exception.

**Thin material** found by `printcheck` (a piece thinner than the width, at least 4 widths-squared in area in a cut, persisting over 1 mm). One of the 514 parts has material thinner than one nozzle width (0.4 mm): a Prusa MMU2S sensor cover. The thinnest material of 17 parts (3%) is between 0.4 and 0.8 mm (covers, doors, a faceplate, a latch, some Prusa carriage parts, a hat for the sesame robot), of 69 parts (13%) between 0.8 and 1.2 mm, of 104 (20%) between 1.2 and 2 mm; 323 parts (63%) have nothing under 2 mm.

**Round holes** (3828 found in the cuts; diameter to 0.1 mm):

| Diameter (mm) | Share of holes | Probably for (an interpretation; not checked part by part) |
|---|---|---|
| 3.4 | 10.9% | M3 clearance, the ISO 273 "medium" size |
| 2.5 / 2.6 / 2.9 | 7.3% / 6.1% / 6.7% | M3 pilot or M2.5 clearance, tapping or heat-set pockets |
| 3.0 / 3.1 / 3.2 / 3.3 | 4.9% / 3.4% / 3.0% / 2.5% | M3 close-fit clearance and small pins |
| 4.0 / 4.1 | 2.8% / 1.9% | pockets for M3 heat-set inserts or nuts; the insert's datasheet decides |
| 5.9 / 6.0 | 2.4% / 2.8% | 6 mm pins, rods or small bearings |
| 1.6 | 2.1% | M2 self-tapping pilot |
| 5.0 / 5.6 | 2.1% / 1.9% | M5 clearance or larger pins |
| 2.4 / 2.8 | 1.8% / 1.8% | M2 clearance, tapping pilot for M3 |

Takeaway: 3.4 mm is still the single most common hole (one in nine), and designers draw it at the nominal size rather than adding more (the printer makes it a little smaller). With the actuator parts added, small 2.5 to 3.3 mm holes are common too (about 37% of all holes are between 2.4 and 3.3 mm, not counting 3.4): these are mixes of pilots, inserts and tight pins, so match the hole to the fastener or insert actually chosen. `mechanical-design.md` section 4 says printed holes need about +0.2 mm: use 3.4 for a screw that should be located by the hole, 3.6 where it must pass freely.

**Orientation and overhang.** For 293 of 499 parts (59%) the orientation the file is published in has about the least overhang of the six axis-aligned orientations (rule: published overhang area at most 1.05 times the best plus 5 mm2). The agreement is high where the files are laid out for printing (Voron 91 of 126, Prusa i3 36 of 45, Hexy 19 of 23, Thor 32 of 49) and low where they are not (PAROL6 10 of 34, files probably saved in assembly position; SO-ARM100 20 of 40, whose 'Individual' files are for print services; ODRI 85 of 170; Metabot 0 of 12 and sesame 0 of 15, whose files are probably flat laser-cut shapes or chosen for other reasons). So the minimum-overhang pick from `printcheck` is a good first choice, not a verdict: designers also choose for strength, surface finish and layer direction. 131 of the 514 parts (25%) have a flat roof wider than 10 mm in the orientation they were published in, so the roof warning (P04) means "check this", not "redesign".

## 3. Circuit boards (21 boards)

| Board | Cu layers | Size (mm) | Parts (SMD / through-hole) | Main track widths (share of track length) | Vias, pad/drill (count) | Smallest SMD pad (mm) |
|---|---|---|---|---|---|---|
| Drone flight controller | 2 | 50 x 50 | 78 (73 / 5) | 0.254 (92%), 0.508 (8%) | 0.8/0.4 (80) | 0.25 |
| Drone power board | 2 | 50 x 50 | 12 (2 / 10) | 7.62 (84%), 0.762 (16%) | 0.8/0.4 (21) | 0.6 |
| Drone light board | 2 | 21 x 7.5 | 6 (4 / 2) | 0.254 | 0.8/0.4 (2) | 0.6 |
| Easyduino Arduino Uno clone | 4 | n/a | 38 (35 / 3) | 0.2 (84%), 0.5 (10%), 0.3 (3%) | 0.5/0.3 (104), 0.7/0.5 (2) | 0.3 |
| Easyduino ESP32 | 4 | n/a | 29 (28 / 1) | 0.2 (89%), 0.3 (6%), 0.4 (4%) | 0.5/0.3 (62), 0.7/0.4 (2) | 0.25 |
| Easyduino STM32F103 "Bluepill" | 4 | 23 x 53 | 30 (27 / 3) | 0.2 (86%), 0.4 (10%), 0.3 (4%) | 0.5/0.3 (73), 0.7/0.5 (2) | 0.3 |
| Easyduino RP2040 (Pico) | 4 | 21 x 51 | 65 (62 / 3) | 0.2 (90%), 0.5 (8%), 0.25 (1%) | 0.6/0.3 (88) | 0.2 |
| Easyduino Arduino Nano clone | 4 | n/a | 31 (29 / 2) | 0.2 (89%), 0.3 (6%), 0.25 (2%) | 0.5/0.3 (57) | 0.25 |
| Easyduino ESP32-S3 | 4 | n/a | 35 (34 / 1) | 0.15 (77%), 0.2 (15%), 0.3 (5%) | 0.5/0.3 (137) | 0.25 |
| moteus r5 | 4 | 40 x 40 | 142 (127 / 15) | 0.152 (62%), 0.384 (11%), 0.4 (9%) | 0.559/0.254 (521), 0.407/0.254 (64) | 0.152 |
| moteus x1 | 6 | 56 x 56 | 187 (167 / 20) | 0.254 (66%), 0.384 (10%), 0.152 (8%) | 0.559/0.254 (1087) | 0.229 |
| moteus c1 | 4 | 38 x 38 | 125 (110 / 15) | 0.152 (62%), 0.3 (25%), 0.216 (5%) | 0.458/0.254 (290) | 0.23 |
| moteus mjuart | 4 | 24.5 x 14 | 16 (16 / 0) | 0.25 (62%), 0.4 (16%), 0.3 (12%) | 0.6/0.3 (37) | 0.25 |
| splitflap driver | 2 | 198 x 30.5 | 65 (43 / 22) | 0.2 (72%), 0.35 (9%), 0.55 (8%) | 0.5/0.3 (93), 0.8/0.4 (18) | 0.6 |
| splitflap base | 2 | 98 x 190 | 128 (96 / 27) | 0.16 (75%), 0.35 (17%), 0.5 (8%) | 0.8/0.4 (259) | 0.45 |
| splitflap driver tester | 2 | 198 x 95 | 141 (32 / 108) | 0.15 (37%), 0.2 (27%), 0.55 (14%) | 0.5/0.3 (97) | 0.45 |
| splitflap sensor (SMD) | 2 | 40 x 20 | 7 (5 / 2) | 0.25 | 0.8/0.4 (2) | 0.7 |
| splitflap T-Display buddy | 2 | 75 x 50 | 13 (2 / 10) | 0.5 (64%), 0.25 (36%) | none | 1.3 |
| splitflap sensor (through-hole) | 2 | 16 x 16 | 3 (0 / 3) | 0.5 | none | none |
| splitflap breadboard buddy | 2 | 33 x 19 | 2 (0 / 2) | 0.25 (62%), 0.5 (38%) | 0.8/0.4 (5) | none |
| JPL rover control board (several boards on one 220 x 329 mm sheet) | 2 | n/a | 148 (0 / 148) | 0.25 (78%), 1.2 (15%), 0.5 (6%) | 0.8/0.4 (265) | none (all through-hole) |

What the boards agree on:

- **Two-layer hobby boards** use 0.25 mm for signals (flight controller 92% of track length, rover 78%) and go down to 0.15 to 0.2 mm only where the board is dense (splitflap driver and tester). The next most common widths are 0.35 to 0.55 mm (probably supplies); motor power gets 1.2 mm (rover) and a drone battery path 7.62 mm (300 mil).
- **Vias** are 0.8 / 0.4 mm (pad / drill) on nearly every two-layer board, 0.5 / 0.3 mm where the board is dense. Four- and six-layer boards use 0.56 / 0.25 mm or 0.46 / 0.25 mm and need a capable fabricator.
- **Through-hole drills**: 1.0 mm is the most common drill on the splitflap and flight-controller boards and 1.02 mm on the rover; mounting holes are 3.2 mm (M3) and 2.2 mm (M2).
- **Smallest SMD pads** are 0.25 to 0.7 mm on most two-layer boards (1.3 mm on one) and 0.15 to 0.23 mm on the dense moteus boards.
- **Small four-layer dev boards** (the six Easyduino boards, 29 to 65 parts) route 77 to 90% of the track length at 0.2 mm (one at 0.15 mm), use 0.5 / 0.3 mm vias (0.6 / 0.3 on the Pico) and 1.0 or 0.8 mm drills for header pins. Their outline size is n/a where the outline is drawn inside a footprint, which the reader does not follow. They need a fabricator that makes 0.2 mm tracks and 0.3 mm drills, which cheap four-layer services do.
- **Size and parts**: from 16 x 16 mm with 3 parts to 98 x 190 mm with 128 parts, and 187 parts on a 56 x 56 mm six-layer board. The 198 mm boards are chained module drivers.

## 4. How to use the numbers

- Turning a vague wish into a dimension: if the user gives no wall thickness, 2 to 3 mm is what real housings use and 3 to 5 mm where there is load.
- Before defending an unusual dimension (a 1 mm wall, a 2.9 mm M3 hole), look here: if real designs rarely do it, say why this one needs to.
- PCB rules: the defaults of the PCB tools (track 0.25 mm, power 0.4 mm, clearance 0.2 mm, via 0.6 / 0.3 mm; `--rules tight`: 0.2 / 0.3 / 0.15 mm) sit inside what the hobby boards above use. Only the via is smaller than the usual 0.8 / 0.4 mm, which every fabricator can make. Dense four-layer work like moteus needs 0.15 mm tracks, 0.25 mm drills and a fabricator that confirms it.
- Count screw sizes: designs use few. In the one bill of materials that was counted (PAROL6), about two thirds of the screws were M3.

## 5. What changed in device-forge because of them

- **`printcheck` thin-material warnings were recalibrated.** Before the study, any thin piece counted and anything under two nozzle widths was an ERROR. On the real parts that gave false alarms: counting every piece over 0.25 x width-squared that persists over 1 mm, 53 of the first 166 working parts had "material thinner than one nozzle width", mostly sharp tips and chamfer edges, which are thin but are not walls. Now only thin pieces of real size count, the finding is a WARN whose message says how that thickness prints, and one of the 514 real parts is flagged under one nozzle width (a thin sensor cover) and none of the others.
- **A bug that filled holes** when `printcheck` cut the model (so holes and hollow walls were missed) was found while checking the study output, and is fixed and covered by tests in this version.
- **`machine-patterns.md`** was written from the same designs, and `SKILL.md` now sends the agent to it when a request names a kind of machine.

## 6. Limits, and how to refresh

- Fourteen hobby, maker and research-lab projects, mostly printed. Industrial machines, injection-moulded parts, sheet metal and high-speed boards are not represented.
- Wall thickness comes from rays shot inward from points on the surface; thin features can be missed and curved parts are approximate. "Probably for" labels on hole sizes are an interpretation, not stated by the designers.
- Published orientation is not always print orientation.
- The skill does not retrain the model, but it can measure more designs and keep notes: `forge.py learn` (see `learning.md`). To rebuild the built-in table from a folder of clones, run

```
python3 -I <skill>/scripts/tools/study_open_hardware.py --corpus <folder> --out norms.json --cache progress.jsonl
```

  (needs `trimesh`, `shapely`, `rtree`; no code from the cloned projects is run; `--cache` lets an interrupted run continue). Add the new project to the `SOURCES` table in that script so its licence and link are recorded, then copy the result over `assets/norms/open_hardware_norms.json` and update the tables here.
