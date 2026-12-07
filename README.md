# Device Forge

Turn a hardware brief into editable CAD, a checked circuit, and an engineering report. Open the HTML to rotate the model, trace nets and inspect simulation results. The PDF collects the drawings, assumptions and hand checks for review.

[Install](#install) · [Build the example](#generate-a-complete-design-review) · [Command reference](#what-is-in-it) · [Engineering limits](#what-it-cannot-do)

![Sensor-arm report showing the dimensions, CAD downloads and isometric model of the two-hole aluminium arm](docs/sensor-arm-review.png)

Use Device Forge as a Codex or Claude skill, or run its Python CLI directly. Reports distinguish simulated, hand-calculated, datasheet and assumed values. Version 0.6.1.

## Install

### Install the reporting edition in Codex

From a checkout of this revision, use Python 3.11 or newer to build and run the installer.

```sh
python3 scripts/tools/build_installer.py --out dist/device-forge-install.pyz
python3 dist/device-forge-install.pyz
```

The installer places the skill in the Codex skills directory and reuses an isolated runtime in `~/.forge/device-forge-runtime` across installations using the same Python minor version. Chrome, Chromium or Edge provides PDF printing. If a browser is unavailable, setup installs a Playwright Chromium headless shell. ngspice setup supports macOS with Homebrew, Linux, and Windows with conda. Other systems need ngspice on PATH.

With a copy-only skill host, first use of `python3 scripts/setup_runtime.py doctor` performs setup. See [report delivery](references/report-delivery.md) for the offline black-and-white HTML viewer, dimensioned drawings, electrical schematics, solver fields, downloadable CAD, and matching PDF. The viewer uses local fonts and embeds each distinct simulation surface once.

In a new Codex chat, describe what you are building, how it will be used, and any known loads or size limits. For example:

> $device-forge Design a clamp-mounted aluminium sensor arm that carries a 10 N downward load 72 mm from the clamp. Keep the tip displacement below 0.10 mm. Include the CAD, the load assumptions and a bench test plan.

### As a skill

Claude Code:

```bash
git clone https://github.com/oppachan-art/device-forge ~/.claude/skills/device-forge
```

For an app that takes a skill as a file, build one and upload it where that app accepts skills:

```bash
python3 scripts/tools/package_skill.py        # writes dist/device-forge.skill
```

### As a command-line tool

```bash
git clone https://github.com/oppachan-art/device-forge
cd device-forge
python3 scripts/forge.py doctor --install     # pip packages, plus ngspice on Linux
python3 scripts/forge.py selftest             # 41 checks, about a minute
```

The original CLI was tested with Python 3.13 on Linux. The shared runtime and report workflow were also tested on Apple silicon with Python 3.14. Windows installation still needs verification. The standalone `forge.py doctor --install` command provisions ngspice on Linux.

## Quick start

### Generate a complete design review

The [sensor-arm example](examples/sensor_arm/) combines a clamped aluminium arm and a low-pass input filter. From the repository root, run the following commands. The first invocation sets up the shared runtime if needed.

```sh
python3 scripts/setup_runtime.py eval examples/sensor_arm/design.py --render --out forge_out/sensor-arm
python3 scripts/setup_runtime.py erc examples/sensor_arm/netlist.json
python3 scripts/setup_runtime.py spice assets/spice/rc_lowpass.cir --json forge_out/sensor-arm/filter.json
python3 scripts/setup_runtime.py report forge_out/sensor-arm --title "Sensor arm & input filter" \
    --notes examples/sensor_arm/notes.md --netlist examples/sensor_arm/netlist.json \
    --spice forge_out/sensor-arm/filter.json --out forge_out/sensor-arm/review
```

Open `forge_out/sensor-arm/review/report.html` to rotate the model, inspect the stress field, trace a circuit net, or download the STEP and STL. The adjacent `report.pdf` contains the drawings, solver results, assumptions and hand checks. To use your own design, replace the example inputs and pass each additional research document with `--notes`. For a mechanical-only design, omit the circuit commands and options.

### Run individual tools

`calc`, `erc`, `power` and `bom` need only the Python standard library:

```bash
python3 scripts/forge.py calc led vs=3.3 vf=2.0 i=2m
python3 scripts/forge.py erc examples/sensor_node/netlist.json
python3 scripts/forge.py power examples/sensor_node/power.json
python3 scripts/forge.py bom examples/sensor_node/netlist.json --out sensor_node_bom.csv
```

With the toolchain installed (`doctor --install`):

```bash
# lay out a 40 x 30 mm board from that circuit (about 4 s): Gerbers, drills, previews, .kicad_pcb
sh examples/sensor_node/make_pcb.sh out/pcb

# simulate a part: aluminium cantilever arm, 20 N at the tip
python3 scripts/forge.py eval examples/cantilever_sizing/design.py --out out/cantilever

# size that arm for minimum mass, within a deflection and a stress limit
python3 scripts/forge.py optimize examples/cantilever_sizing/design.py \
    --config examples/cantilever_sizing/opt.json --out out/opt
```

The cantilever example reports a tip deflection of 0.894 mm. The beam formula `4PL³/(E·b·h³)` gives 0.896 mm for the same arm. Agreement like this is what `eval` asks you to check by hand before you believe any simulation.

The sizing run converges on an arm 3.0 mm wide and 6.74 mm thick (5.46 g), with deflection 1.26 mm against a 1.5 mm limit and stress 44.2 MPa against 45 MPa. The hand calculation in the example's docstring gives 6.73 mm and 5.45 g.

## What is in it

| Command | What it does |
|---|---|
| `doctor` | Checks the toolchain; `--install` sets it up |
| `selftest` | 41 checks, about a minute: CAD, meshing and the solver against closed-form answers, SPICE, the PCB tools, print checks |
| `eval` | Builds a parametric `design.py`, meshes it, runs static, thermal and modal cases, writes STEP, STL, `result.json` and pictures |
| `report` | Builds a self-contained interactive HTML review and a printable PDF from an evaluated model, research notes, and optional circuit evidence |
| `optimize` | Surrogate-assisted sizing loop. Every result it reports comes from a real solver run |
| `printcheck` | FDM print check of an STL, STEP or `design.py`: bed fit, overhang per orientation, thin walls, flat roofs, best orientation |
| `calc` | Hand calculations that print their formula: `led divider i2c ldo trace battery rc decoupling` |
| `erc` | Electrical rule check of a netlist written as code |
| `power` | Power budget, regulator margin, battery life |
| `spice` | Runs an ngspice batch deck and prints its `.meas` results |
| `bom` | BOM as CSV, with unverified parts flagged |
| `kicad-net` | KiCad netlist with real KiCad footprint ids |
| `pcb` | Places, routes and design-rule-checks a 2-layer board; writes Gerbers, drills, pick-and-place, `.kicad_pcb` and previews |
| `learn` | Studies public open designs, keeps lessons from your own projects |

Also included: reference notes for the agent (`references/`), starting templates (`assets/`), four worked examples (`examples/`), 150 KiCad footprints as pad data, and measurements of what real printed parts and boards look like, taken from fourteen open-hardware projects (numbers only).

## How the agent workflow runs

1. **Spec.** A vague prompt becomes a spec with numbers, a source for each, and a scored choice between concepts.
2. **Mechanical loop.** Parametric CAD, then simulate, resize automatically, change the shape by judgement, and re-simulate until the targets are met with margin or the gains stop.
3. **Electronics.** Block diagram, power budget, parts with datasheet-verified ratings, a netlist checked by `erc`, risky stages simulated, BOM.
4. **PCB.** Auto place and route, design-rule check, fabrication files, files read back with an independent parser.
5. **Report.** Results with their labels, risks, the three things most likely to be wrong, and a physical test plan.

The details, including the rules that keep the agent honest, are in [`SKILL.md`](SKILL.md).

## What it cannot do

- **Simulation** is linear static, steady heat and vibration modes. There is no contact, plasticity, fatigue, buckling, impact dynamics, fluid flow or electromagnetics. Use a hand calculation or a physical test for those.
- **Meshing** is solid tetrahedra with an element budget. Thin-walled parts can be under-resolved, and the tool warns when they are.
- **PCB** is two layers with parts on the top side. No high-speed, RF, impedance control or mains creepage. Footprints are generated from standard dimensions or read from a 2020 snapshot of KiCad's library, not copied from manufacturer drawings. The `.kicad_pcb` file was written and read back by a library and never opened in KiCad. The Gerbers were checked by an independent parser, not by a fab's CAM. The output is a rule-checked starting layout, not a certified board.
- **Not a sign-off.** Anything mains-powered, medical, automotive, aerospace, lifting people, or heavy on lithium cells needs qualified review. Nothing here is a safety claim.
- **Patterns and norms** come from fourteen open hobby-scale and research designs. They are typical values to start from, not a standard.

## What it touches on your machine

- It writes lessons and studied designs to `~/.device-forge` (set `DEVICE_FORGE_MEMORY` to move it) and tools to `~/.forge`.
- The installer and runtime setup download dependencies and, when needed, ngspice and a headless browser. `learn fetch` clones the public GitHub repository you supply. Generated HTML reports open offline.
- Some packages it installs have their own licences, some copyleft or restrictive. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Repository layout

```
SKILL.md              the workflow the agent follows
scripts/forge.py      command-line entry point
scripts/forgelib/     the toolchain: CAD, mesher, solver, ERC, PCB, SPICE, print check, learn
scripts/tools/        maintainer tools: package the skill, rebuild the data files
references/           notes the agent reads when it needs them
assets/               templates, SPICE decks, KiCad footprint data, norms data
examples/             bracket, cantilever sizing, sensor node PCB, sensor arm design review
tests/                fast checks; run python3 tests/test_smoke.py
LICENSES/             licence texts (REUSE layout)
```

## Contributing

Everyone is welcome, and you do not need to ask first. Small, checked changes are the most useful kind: a bug with a minimal failing case, a datasheet-verified example, a footprint, a machine pattern, a test on macOS or Windows. See [CONTRIBUTING.md](CONTRIBUTING.md) for the rules, and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Licence

- Code, documentation and examples: [MIT](LICENSE).
- `assets/footprints/`: pad data derived from the official KiCad library, CC-BY-SA-4.0 with the KiCad libraries exception. Keep its `NOTICE.md` with it. Boards you design using it are covered by the exception.
- `assets/norms/` and `references/open-hardware-norms.md`: measurements of other projects' published files, numbers only, with each project's name, licence and commit.

The repository follows the [REUSE](https://reuse.software) layout; see `REUSE.toml` and `LICENSES/`. Details in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

This software comes with no warranty. You are responsible for what you build with it.
