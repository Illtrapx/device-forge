---
name: device-forge
description: Turn a rough, vague or even one-line idea for a physical device, machine, gadget, bracket, enclosure, mechanism or electronics product into an engineered design package. Hardens the prompt into a spec, builds parametric CAD, runs structural, thermal and vibration simulation, loops on the design (resize, add fillets and ribs, swap material, re-simulate) until targets are met, then designs the electronics (block diagram, power budget, part selection, rule-checked netlist, circuit simulation, BOM) and lays out the PCB (automatic placement and routing, design-rule check, Gerber/drill files, KiCad board and netlist). Use whenever the user wants to design, prototype, engineer, optimise, simulate, strengthen, lighten, cool or "make better" any hardware product, even if they never say CAD, FEA or PCB. Also use for "build me a ...", "design a ... that ...", sensor nodes, IoT gadgets, robot arms, rovers, drones, printers, mounts, housings, and for polishing a messy hardware idea into something buildable.
---

# device-forge

Turns "make me a smart plant watering thing" into a defensible design package: spec, CAD (STEP/STL), simulation results that were cross-checked by hand, an improvement log, a checked circuit, a PCB and a test plan. The point is that the user gets something they can build and trust the right amount, and knows exactly which numbers are solid and which are assumptions.

## How to behave

1. **Start working; don't interrogate.** Vague prompts are normal. Make decisions, write them down as assumptions, and carry on. Ask at most three questions, only where a wrong guess would waste the whole design (power source, manufacturing method, a safety-critical use). Ask them alongside the first results, not instead of them.
2. **Show a draft early.** Send the spec table as soon as it exists so the user can redirect you before the expensive steps.
3. **Label every number** as *simulated*, *hand-calculated*, *datasheet* or *assumed*. A simulation is a model of the part, not the part; say what it ignores.
4. **Never invent facts about real parts.** Pinouts, supply ranges, footprints and part numbers must come from a datasheet (search the web for it when search is available) or be flagged "unverified, check the datasheet before ordering". Wrong pinouts make dead boards.
5. **Loop, then stop.** Iterate until the targets are met with margin, or the last two rounds gained under 2%, or six rounds are spent. Polishing past that costs the user time and buys nothing.
6. **Say what you did not do.** Out of scope items go in the report, not under the rug (see "Limits").
7. **Keep the work resumable.** Sessions get cut off (usage limits, timeouts) and anything that lives only in the conversation is lost. After each step write or update `forge_out/<device-slug>/PROGRESS.md`: what is done, the key numbers with their labels, the files, and the next step. If that file already exists when you start, read it and carry on from it instead of starting over. A full run is long: if the person looks short on usage (a small plan, or a limit message), finish and deliver the step you are on, then offer the next one.

## Step 0. Set up the tools (once per session)

```bash
python3 <skill>/scripts/forge.py doctor --install      # installs/checks CadQuery, solver, meshers, PCB libs
python3 <skill>/scripts/forge.py selftest              # ~30 s; proves the simulation chain is accurate here
```
```bash
python3 <skill>/scripts/forge.py learn lessons show     # notes from earlier projects, if any (references/learning.md)
```
`selftest` compares the solver with closed-form answers (beam deflection, vibration frequency, heat fin). If it fails, do not trust simulation output; say so and fall back to hand calculations. Work in `forge_out/<device-slug>/` and keep every file there. `<skill>` is the folder containing this SKILL.md.

## Step 1. Harden the prompt into a spec

Copy `assets/spec_template.md` and fill it in. For a trash prompt this is where most of the value is created:

- Infer purpose, user, environment, size, how it is made (default: FDM 3D printing in PETG for enclosures, CNC aluminium for load-bearing parts), power (default: Li-ion cell or USB-C 5 V; avoid mains), and quantity (default: one prototype).
- Turn every vague wish into a number with a source: "sturdy" becomes "survives 1 m drop / 50 N push, safety factor 2 on yield" (assumed); "small" becomes an envelope; "long battery life" becomes days and an average current.
- Choose the loads yourself and write down why that number. See `references/simulation-playbook.md` for sensible defaults.
- If the request names a kind of machine (robot arm, legged robot, rover, drone, printer, flipping display, motor controller), read `references/machine-patterns.md` first: the usual subsystems, the actuator choices and the numbers that fourteen real open designs landed on. Use them to fill gaps and mark them *assumed (typical of real designs)*; the simulation and the review decide, not the pattern.
- List 2 to 3 concepts, score them on 4 to 5 criteria in one small table, pick one. Do not skip this: it is what stops you polishing the wrong design.

- If the user links a public design of the same kind (GitHub), or you need more examples than the built-in ones, study it with `forge.py learn fetch` and `learn study` (references/learning.md) and compare its numbers with the norms table before using them.

Read `references/mechanical-design.md` for manufacturing-process rules before choosing dimensions. `references/open-hardware-norms.md` shows what real printed parts and real boards look like when measured (hole sizes, wall thickness mix, track, via and drill sizes): use it to check that a dimension is ordinary before defending an unusual one.

## Step 2. Mechanical design loop

### 2a. Write `mech/design.py`
Start from `assets/design_template.py` (a bracket with rib, fillet and bolt holes). Contract: `PARAMS` (every dimension, mm), `MATERIAL`, `build(p)` returning one connected solid, `cases(p)` returning simulation cases, optional `build_sim(p)` for a simplified or symmetric model. Make every dimension a parameter so the loop can change it. Put fillets on load-carrying inside corners. Model what carries load; leave out logos and cosmetic detail.

Case schema, region selectors, loads, boundary conditions, thermal and modal cases are in `references/simulation-playbook.md`. Read it before writing `cases()`.

### 2b. Evaluate the baseline
```bash
python3 <skill>/scripts/forge.py eval mech/design.py --out mech/runs/iter00 --render
```
Writes STEP, STL, `result.json` and stress/temperature pictures. Then sanity-check before believing anything:

- `equilibrium_err_pct` ≈ 0 and reactions equal the applied load (otherwise a support or load region is wrong).
- Mass matches your expectation. Max displacement matches a hand calculation within about 10%. Do the hand calculation (beam, plate, or Roark-style formula) and put it in the report.
- Open the PNG (Read tool). Is the stress where you would expect it? Stress at supports and under point loads is a numerical singularity, so judge the part with `probes` placed away from them (the template shows how) and with `vm_p99_MPa`.
- Check `warnings` (mesh coarsened, sliver elements, "fTetWild used instead"). Walls thinner than about 3 mm with a big part need `build_sim`.

### 2c. Improve it, in two kinds of move
1. **Sizing** (automatic). Write an `opt.json` (see `assets/opt_template.json`): variables with bounds, an objective (usually minimum mass), constraints on any simulation metric.
   ```bash
   python3 <skill>/scripts/forge.py optimize mech/design.py --config mech/opt.json --out mech/runs/opt1
   ```
   It evaluates a space-filling sample, fits a surrogate, searches it, and checks candidates with the real solver. Every result it reports is a real FEM result, and the winner is re-run at full mesh fidelity. Read `sensitivity.json`: the exponents say which variable matters (deflection ∝ thickness^-3 etc.), which tells you where to spend effort. If the full-fidelity check fails, tighten the limit about 5% and re-run.
2. **Shape** (you, with judgment). Read the stress picture and `hotspots`. Add a fillet where stress spikes at a corner, a rib or gusset where a wall bends, a taper where a rib ends abruptly, a different material or process where sizing alone cannot meet the target. Edit `design.py`, re-evaluate, and decide by the numbers.

Keep an **iteration log** (a table: change, why, mass, deflection, stress, verdict). It goes in the report: it is the evidence that the design was improved rather than just drawn.

### 2d. Verify the winner
- Re-run with `--h-scale 0.7`. Deflection should move under 5% and probe stress under 10%; if not, the mesh is too coarse for this part.
- Run every load case and a worst-case combination.
- Check the material limits that FEM does not: service temperature (`tmax_C`), creep for plastics under sustained load, anisotropy of printed parts (knock-downs in `references/mechanical-design.md`), fastener and thread strength, buckling for slender compression members (hand calculation).
- Check manufacturability with the rules for the chosen process (wall thickness, overhang, tolerances, tool access). For 3D printing run
  `python3 <skill>/scripts/forge.py printcheck mech/runs/final/part.stl`: bed fit, overhang per orientation, thin walls, flat roofs, small holes, and the best print orientation (`references/mechanical-design.md` section 9). Put the orientation it picks in the report.

## Step 3. Electronics (when the device has any)

Read `references/electronics.md`. Workflow: block diagram → power budget (average and peak current, battery life) → choose parts with datasheet-verified ratings → write the schematic as a netlist → check it → simulate the risky analog blocks → BOM.

### 3a. Write the netlist as code (it is checked while you build it)
`examples/sensor_node/build_netlist.py` is a complete worked example (MCU + sensor + LDO + LED + programming header). The pattern:

```python
import sys; sys.path.insert(0, "<skill>/scripts")
from forgelib.netlist import Circuit
c = Circuit("my_device"); c.ground("GND"); c.rail("VBAT", (3.0, 4.2)); c.rail("3V3", 3.3)
c.part("U1", "ATtiny1614", "SOIC-14", pins=[("1","VCC","pwr_in"), ("14","GND","gnd"), ...],  # pin table FROM THE DATASHEET
       supply=(1.8, 5.5), mpn="ATTINY1614-SSNR", mfr="Microchip", verified=True)           # verified=True only after you checked
c.R("R1", "4.7k"); c.C("C1", "100nF"); c.LED("D1"); c.header("J1", ["UPDI", "3V3", "GND"])
c.connect("3V3", "U1.VCC", "C1.1", "R1.1")   # "REF.pinname" or "REF.pinnumber"; a name shared by several pins connects all of them
c.no_connect("U1.PA4"); c.save("elec/netlist.json")
```
Pin types: `in out io pwr_in pwr_out gnd passive oc tri nc` (`pwr_out` marks a source: battery +, regulator output, USB VBUS). Footprint names are the built-in short names (`forge.py pcb footprints` lists them) or KiCad library names (150 are bundled: `forge.py pcb footprints --library --grep QFN`); a package that is in neither place needs its land pattern supplied from the datasheet (Step 4).

### 3b. Check, calculate, simulate
```bash
python3 <skill>/scripts/forge.py erc elec/netlist.json                 # exit 1 on ERROR
python3 <skill>/scripts/forge.py power elec/power.json                 # per-rail current, regulator margin and Tj, battery life incl. self-discharge
python3 <skill>/scripts/forge.py calc led vs=3.3 vf=2.0 i=2m           # also: divider i2c ldo trace battery rc decoupling (prints the formula)
python3 <skill>/scripts/forge.py spice elec/sim/stage.cir              # ngspice batch, prints .meas results; deck templates in assets/spice/
python3 <skill>/scripts/forge.py bom elec/netlist.json --out elec/bom.csv
python3 <skill>/scripts/forge.py kicad-net elec/netlist.json --out elec/netlist.net   # KiCad netlist with real library footprint ids
```
How to use the results honestly:

- Fix every ERC **ERROR**. Fix every **WARN** or justify it in the report. `E15` lists parts whose pinout or polarity (diodes included) was not marked verified: that is a to-do list, not noise.
- ERC checks the circuit's *structure* and the voltages you declared. It cannot know that a pinout is correct: only the datasheet can, so never mark `verified=True` from memory.
- `power` warns when a regulator drops out at minimum battery voltage or runs hot: act on it (lower the rail, change the regulator, or check every load still works at the sagged voltage).
- Use ngspice for filters, dividers, LED/MOSFET stages and anything with a real model (a datasheet or vendor SPICE model; the templates use generic models and say so). Where no model exists, rely on the hand calculation and label the block "calculated, not simulated". Always compare the simulated number with the hand number.
- State formulas and inputs in the report; `calc` prints them.

Do a written design review against the checklist in `references/electronics.md` (floating inputs, decoupling on every supply pin, reset/boot straps, level compatibility, reverse polarity, ESD on external connectors, battery protection, programming access) before moving on.

## Step 4. PCB

Read `references/pcb.md`. Take the board outline and mounting holes from the mechanical design (they must agree: use shared parameters), choose a 2-layer stack unless there is a reason not to, and design for the fab's real capability (typical low-cost fabs: 0.127 mm track/space minimum, 0.3 mm drill; design at 0.2 mm or better and confirm with the fab you will use). Check the footprint of every part against its datasheet land pattern: footprints are the most common cause of dead first boards.

The PCB tools take the checked `netlist.json` and give back a placed, routed, rule-checked board with fabrication files:

```
python3 <skill>/scripts/forge.py pcb footprints elec/netlist.json --out pcb/footprints.csv   # land pattern per package, where its pads come from, the datasheet-check list
python3 <skill>/scripts/forge.py pcb auto elec/netlist.json --size 60x45 --hole 3.5,3.5,3.2 --hole 56.5,3.5,3.2 --out pcb/
```

`auto` places the parts (decoupling capacitors beside the supply pins they serve, connectors pulled to an edge, nothing overlapping), routes both copper layers with a ground pour on the bottom, runs the design-rule check, and only if that is clean writes the Gerbers (also as one zip), drill files, pick-and-place CSV, a fab readme, top and bottom PNGs and a `.kicad_pcb`. It then reads every file back with an independent parser and compares it with the board model (PASS/FAIL lines). Seconds for a small board, under a minute for 40 parts, and the same inputs always give the same board. Then:

1. **Look at the PNGs** before reporting. Check connector positions against the enclosure. Pin a part to a mechanical position with `--lock REF=x,y,rot`, pull one to an edge with `--edge REF=left|right|top|bottom`, then re-run.
2. **Read the DRC and PASS/FAIL lines.** Clean means zero errors in this tool's own checks. WARNINGs (silkscreen text left out, courtyards under 0.3 mm apart, dangling stubs) go into the report.
3. **If it fails, it says why.** "No legal placement" prints a board size to try. Unrouted nets mean a bigger board, `--rules tight` (0.15 mm clearance, 0.2 mm tracks: confirm the fab can build it) or `--placements 6`. It retries at a finer grid on its own for fine-pitch parts.
4. **A package that is in neither the short-name list nor the bundled KiCad subset** (USB connectors, special modules) stops the run with the list. Write its land pattern from the datasheet into a JSON file and pass `--footprints file.json` (format in `references/pcb.md`). Never guess pad dimensions. The run prints where each package's pads came from and marks any generated pattern that differs from KiCad's by more than 0.1 mm with CHECK: look those up first.

> **What the PCB tools are, and are not.** Two copper layers, every part on the top side, no differential pairs, length matching, impedance control or RF, and mains-voltage creepage is not checked. The footprints are generated from standard dimensions or read from a 2020 snapshot of KiCad's library (150 packages), not taken from manufacturer drawings. The `.kicad_pcb` was written and read back by a library, never opened in KiCad itself. The Gerbers were checked by an independent parser, not by a fab's CAM. So the output is a complete, rule-checked starting layout, not a certified board. Before ordering: tick off every package in the footprint list against its datasheet, open the Gerbers in a viewer, and run the fab's own DFM check (or open the `.kicad_pcb` in KiCad, press B to refill the zone, run its DRC). Dense, high-speed, RF or high-current boards need hand layout in KiCad.

## Step 5. Report and delivery

Produce one report (a Docs artifact or HTML page if those tools exist, otherwise a markdown file) plus the files. Structure:

1. One-paragraph summary and the verdict (does it meet the spec? with what margin?).
2. Spec and assumptions table (what the user said vs what you assumed).
3. Concept choice (the small scoring table).
4. Iteration log and final numbers, each labeled simulated / hand-calculated / datasheet / assumed, with the stress or temperature picture.
5. Electronics: block diagram, power budget, netlist, BOM, calculations.
6. PCB: board size and rules, the top and bottom pictures, the DRC and verification results, the footprint list with what is and is not checked against datasheets.
7. Risks and unknowns, and a physical **test plan** (what to measure on the first prototype to confirm each assumption).
8. Files delivered and how to use them (STEP into any CAD or slicer, STL to print, the Gerber zip for a fab, the `.kicad_pcb` and netlist for KiCad).

Before finishing, save the lessons: one line each, with the number and what it was observed in (`forge.py learn lessons add "..." --device "<kind>"`), only things seen in a simulation, print check or test. If the memory folder may not survive (hosted chat), `forge.py learn export notes.json` and send the file.

Send the files with the report (STEP, STL, pictures, `history.csv`, BOM, netlist, the PCB folder). Give the user a short list of the three things most likely to be wrong.

## Limits (say these plainly, do not bury them)

- Linear static, steady heat and vibration modes only. No contact, plasticity, fatigue, buckling, impact dynamics, fluid flow or electromagnetics: use a hand calculation and label it as such, or recommend a physical test.
- Solid tetrahedral meshing: thin-walled housings are expensive; use symmetry or a sub-model.
- Not a substitute for certification or an engineer's sign-off. Anything mains-powered, medical, automotive, aerospace, lifting/people-carrying, or lithium-battery-heavy needs qualified review. For radio and high-speed digital, use pre-certified modules and reference designs rather than designing the RF yourself.
- CAD output is STEP/STL. No drawings with tolerances; recommend them for CNC.
- PCB: 2 layers, top-side parts, no high-speed or RF design, footprints generated or from a 2020 KiCad snapshot rather than copied from manufacturer drawings, KiCad file never opened in KiCad (Step 4 has the pre-order checklist).
- Print check: reads the shape only; it does not slice, and its wall measurement is approximate (see `references/mechanical-design.md` section 9).
- Machine patterns and norms come from fourteen open hobby-scale and research-lab designs. They are typical values to start from, not a standard and not a statistical sample of industry; for industrial, medical or safety-critical machines use the applicable standards.
- A polished package from a vague prompt means a good, honest starting design with its assumptions visible, not a guaranteed-correct product. The test plan is what closes the gap.

## Files in this skill

- `scripts/forge.py`: `doctor`, `selftest`, `eval`, `optimize`, `printcheck`, `calc`, `erc`, `bom`, `power`, `spice`, `kicad-net`, `pcb`, `learn` (`lessons`, `fetch`, `study`, `norms`, `export`, `import`) (`footprints`, `auto`, or step by step: `init`, `place`, `route`, `drc`, `export`, `preview`).
- `assets/`: `design_template.py`, `opt_template.json`, `spec_template.md`, `spice/` (RC filter, MOSFET switch, LED drive decks), `footprints/` (150 KiCad library footprints as pad data, with `NOTICE.md` and the licence text: keep them together if you pass the skill on).
- `references/`: `simulation-playbook.md` (read before writing cases), `mechanical-design.md`, `electronics.md`, `pcb.md`, `machine-patterns.md` (how real machines of each kind are built), `open-hardware-norms.md` (measurements of real printed parts and boards), `learning.md` (lessons and studying more designs).
- `assets/norms/open_hardware_norms.json`: the same measurements as numbers, with sources, licences and commits. `scripts/tools/study_open_hardware.py` re-measures a folder of cloned open designs (needs `trimesh`, `shapely`, `rtree`); `forge.py learn` runs the same measurements on any new design and keeps the results and your lessons between projects.
- `examples/cantilever_sizing/`: a worked sizing problem whose answer was checked by hand.
- `examples/sensor_node/`: a worked circuit (netlist builder, power budget, BOM) for the electronics step, and `make_pcb.sh` that lays it out (`pcb_top_preview.png` is what comes out).
