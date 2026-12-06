# device-forge

An open-source toolchain, and an agent skill, that turns a rough hardware idea into a design package you can check: a written spec, parametric CAD, structural, thermal and vibration simulation cross-checked against hand calculations, a rule-checked circuit, a routed two-layer PCB with fabrication files, and a test plan.

Every number it reports is labelled **simulated**, **hand-calculated**, **datasheet** or **assumed**, so you know how far to trust it. It says what it did not check.

It works two ways:

- **As an agent skill.** [`SKILL.md`](SKILL.md) tells an AI agent how to run the whole workflow: spec, CAD, simulate, improve, electronics, PCB, report. It uses the `SKILL.md` skill format that Claude Code and Claude apps read.
- **As a plain command-line tool.** Everything the skill does lives in `scripts/forge.py`. You can use it without any agent.

Version 0.6.1. Read [What it cannot do](#what-it-cannot-do) before you trust a result.

## What is in it

| Command | What it does |
|---|---|
| `doctor` | Checks the toolchain; `--install` sets it up |
| `selftest` | 41 checks, about a minute: CAD, meshing and the solver against closed-form answers, SPICE, the PCB tools, print checks |
| `eval` | Builds a parametric `design.py`, meshes it, runs static, thermal and modal cases, writes STEP, STL, `result.json` and pictures |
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

Also included: reference notes for the agent (`references/`), starting templates (`assets/`), three worked examples (`examples/`), 150 KiCad footprints as pad data, and measurements of what real printed parts and boards look like, taken from fourteen open-hardware projects (numbers only).

## Install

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

Tested with Python 3.13 on Linux. macOS and Windows have not been tested; the automatic ngspice install is Linux only.

## Quick start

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
- It uses the network in two places only: `doctor --install` (pip packages, and on Linux a micromamba download from conda-forge to install ngspice) and `learn fetch` (a shallow git clone of a public `https://github.com/` address you give it).
- Some packages it installs have their own licences, some copyleft or restrictive. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Repository layout

```
SKILL.md              the workflow the agent follows
scripts/forge.py      command-line entry point
scripts/forgelib/     the toolchain: CAD, mesher, solver, ERC, PCB, SPICE, print check, learn
scripts/tools/        maintainer tools: package the skill, rebuild the data files
references/           notes the agent reads when it needs them
assets/               templates, SPICE decks, KiCad footprint data, norms data
examples/             bracket, cantilever sizing, sensor node with a PCB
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
