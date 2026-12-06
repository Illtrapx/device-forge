# Changelog

All notable changes are listed here, newest first. The version is in `VERSION`.

## 0.6.1 - 2026-12-07

First public release of the repository. Versions before this were developed privately.

### What the release contains

- A skill (`SKILL.md`) and a command-line toolchain (`scripts/forge.py`) with these commands: `doctor`, `selftest`, `eval`, `optimize`, `printcheck`, `calc`, `erc`, `bom`, `power`, `spice`, `kicad-net`, `pcb` and `learn`.
- A built-in self-test of 41 checks that compares the CAD, meshing and solver chain with closed-form answers, and exercises the SPICE, PCB, KiCad export and print-check tools.
- 150 KiCad footprints as pad data (CC-BY-SA-4.0 with the KiCad libraries exception, notice included).
- Norms and machine patterns measured from fourteen open-hardware projects (numbers only).
- Three worked examples: a bracket, a cantilever sizing run, and a sensor node with a routed PCB.

### Fixed

- `eval` failed on `examples/bracket/design.py` with `could not convert string to float: '+z'`. A region `normal` now accepts an axis shorthand (`"+z"`, `"-x"`) as well as a vector, and anything else is rejected with a message that says what is accepted.
- `doctor` no longer assumes a certificate bundle at a fixed path; it uses `SSL_CERT_FILE` or `REQUESTS_CA_BUNDLE` when one is set.

### Changed

- The bracket example's docstring explains why `eval` warns that its thin walls may be under-resolved.
- Wording in the reference notes was made neutral.
