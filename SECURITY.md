# Security

## Reporting a problem

If private vulnerability reporting is switched on for this repository, use the Security tab and choose "Report a vulnerability". If it is not, open an issue that says you have a security problem, without the details, and ask for a private way to send them.

## What the tool does on your machine

- `forge.py doctor --install` runs `pip install` for the packages it needs. On Linux it also downloads micromamba from conda-forge and uses it to install ngspice into `~/.forge`.
- `forge.py learn fetch <url>` runs a shallow `git clone` of a public `https://github.com/` address you give it, and checks out only STL, KiCad board, licence and readme files. It does not execute anything from the repository it fetches; `learn study` then reads the STL and board files with parsers.
- `forge.py eval`, `optimize` and `printcheck` run a `design.py` file you give them as Python code. Do not run a `design.py` you have not read.
- Lessons and studied designs are written to `~/.device-forge`.

The tool does not upload anything or collect usage data.
