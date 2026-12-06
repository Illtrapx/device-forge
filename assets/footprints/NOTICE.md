# Notice: KiCad library data in this folder

`kicad_subset.json` contains pad data taken from the **KiCad official footprint library**.

- Source: the KiCad footprint library (`kicad-footprints`), GitHub mirror, commit `7ebfa6b23cc292a56f751b7b5f4a0e12eeef69dd`, dated 2020-10-02 (KiCad 5.1 era). The upstream project now lives at https://gitlab.com/kicad/libraries/kicad-footprints and has moved on since this snapshot, so newer KiCad releases may have different pads for some footprints.
- Copyright: the KiCad Library Team and the contributors to the KiCad libraries.
- License: Creative Commons Attribution-ShareAlike 4.0 (https://creativecommons.org/licenses/by-sa/4.0/legalcode) with the KiCad libraries exception. The license text distributed with the library is kept next to this file: `KICAD-LIBRARIES-LICENSE.md`.

## What was changed

`scripts/tools/build_kicad_subset.py` read 159 `.kicad_mod` files and kept, for 150 of them, only what the router, the design-rule checker and the exporters use:

- pad number, position, size, shape and drill diameter;
- the courtyard rectangle (the bounding box of the `F.CrtYd` lines);
- the name, the through-hole or SMD attribute.

Changes made to the data: converted from KiCad's Y-down to this skill's Y-up; rounded or trapezoid pad corners became square corners; a pad rotated by an odd angle was replaced by the box around it; component heights were added by this skill (typical values, not part of the KiCad files); 9 footprints were left out because they use slotted drills, non-plated holes or custom pad shapes (listed in `_meta.skipped`).

## What this means for you

- **Your own boards and the files made from them** (Gerber, KiCad files, reports) are not affected: the KiCad exception says that designs made with the library data, and the files generated from them, do not have to be shared under CC-BY-SA.
- **If you pass this skill on** (publish it, sell it, put it in a repository), `kicad_subset.json` is a redistributed part of the KiCad libraries. Keep this notice and `KICAD-LIBRARIES-LICENSE.md` with it, and keep the data file under CC-BY-SA 4.0. The exception does not apply to a redistributed collection.
- The data is provided without warranty. These are KiCad's pads, not the manufacturer's drawing: the part's datasheet decides.
