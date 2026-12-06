# Mechanical design rules

Typical values from common practice. Machines, materials and suppliers differ, so treat numbers as starting points and check the supplier's design guide before committing. When the process is unknown, assume FDM printing for enclosures and brackets, CNC aluminium for anything that must be stiff, precise or hot.

## Contents
1. Choosing process and material
2. Rules by process
3. Enclosure design
4. Fasteners and joints
5. Printed-part strength
6. Heat
7. Fits and tolerances
8. Design review checklist
9. Checking printability with `forge.py printcheck`

## 1. Choosing process and material

| Need | Good first choice | Why |
|---|---|---|
| One-off enclosure, bracket, mount | FDM PETG (ASA outdoors, PLA only for indoor non-load parts) | Cheap, fast, tough enough |
| Fine detail, smooth surface, small parts | SLA/resin | Brittle, UV and heat sensitive |
| Complex, durable, no supports | SLS/MJF nylon (PA12) | Near-isotropic, tough |
| Stiff, precise, hot, or heat-sinking | CNC Al 6061-T6 | Strength, conductivity |
| Flat brackets, panels, chassis | Sheet metal (Al 5052, mild steel, SS304) | Cheap in quantity |
| 500+ units | Injection moulding (ABS, PC-ABS, PP, PA) | Needs a mould, so freeze the design first |

Heat limits matter more than strength for plastics: PLA softens near 55 C (do not use in a car, near a motor or regulator), PETG about 70 C, ABS/ASA about 90 C, PC about 115 C, PA12 about 80 C. Compare with the thermal simulation, using the surface temperature plus margin.

## 2. Rules by process (typical)

**FDM (0.4 mm nozzle)**
- Walls: at least 2 perimeters, so 0.8 to 1.2 mm minimum, 2 to 3 mm for housings. Load-bearing sections 3 to 5 mm.
- Overhangs over 45 degrees from vertical need support; bridges up to 10 mm are usually fine. Prefer 45-degree chamfers over horizontal ceilings.
- Orient so layers are not in tension under load. The strongest direction is along the layers (XY).
- Hole diameters print 0.2 to 0.4 mm small: model screw holes with clearance (below).
- Large flat parts warp (ABS/ASA/PC especially): round the corners, avoid thin 150 mm+ slabs, add ribs.
- Minimum feature 0.8 mm, minimum gap between moving parts 0.3 to 0.5 mm.

**SLA/resin**: walls 1 mm minimum, drain holes in hollow parts, brittle: avoid snap-fits.

**SLS/MJF nylon**: walls 0.8 to 1 mm minimum, powder escape holes 4 mm or larger in hollow parts, living hinges work.

**CNC milling**: inside corner radius at least 1/3 of the pocket depth (use a cutter radius, never a sharp corner), pocket depth up to 4x its width, wall at least 1 mm metal, thread depth about 2x the diameter, hole depth up to 5x diameter. Every feature must be reachable from some side with a straight tool: no undercuts without an extra setup.

**Sheet metal**: inside bend radius about 1x thickness (aluminium 5052), flange at least 4x thickness, holes at least 2x thickness from a bend and from an edge, bend relief at corners.

**Injection moulding**: uniform wall 1.5 to 3 mm, draft 1 to 2 degrees on all vertical faces, ribs 50 to 60% of the wall thickness and no taller than 3x the wall, radius all inside corners at least 0.5x the wall. Sink marks appear opposite ribs and bosses.

## 3. Enclosure design

- Split the housing so every part prints or moulds without support and is assemblable: base + lid, screws from the lid into bosses in the base.
- Screw bosses: outer diameter about 2x the screw/insert hole, supported by two or more ribs to the wall, with a fillet at the base. A boss standing alone on a thin wall cracks.
- Prefer heat-set brass inserts for repeated assembly in printed plastic. Hole size depends on the insert (for an M3 insert commonly 4.0 to 4.6 mm); use the supplier's drawing.
- Wire and connector openings: leave 0.3 to 0.5 mm clearance around connectors, add strain relief, put USB and power on a side that will not be blocked.
- Ventilation: slots 1.5 to 2.5 mm wide, in a bottom + top pattern for chimney airflow. Vents cut ingress protection.
- Dust and splash: a gasket (2 to 3 mm silicone cord or printed TPU) plus a compression of about 20 to 30% needs a groove and a stiff lid. Treat an IP rating as a testing outcome, never a design claim.
- Internal: leave a keep-out for the PCB, connectors, battery and cable bend radius (at least 5x the cable diameter). Check clearances with the real component heights (see `pcb.md`) before releasing.
- Show where the PCB mounts: 4 posts at the corners, 2.5 mm standoffs minimum under the board so solder joints and through-hole leads clear.
- Battery: give lithium cells a retained pocket with space to swell, no sharp edges, and away from heat sources. See `electronics.md`.
- Buttons and light pipes: a printed button needs a flex arm or a captured pocket and about 0.3 mm clearance. A 3 mm clear-resin or a short fibre-optic light pipe works over an LED.

## 4. Fasteners and joints (typical)

| Screw | Clearance hole | Self-tap pilot in plastic | Notes |
|---|---|---|---|
| M2 | 2.4 | 1.6 to 1.8 | |
| M2.5 | 2.9 | 2.0 to 2.2 | |
| M3 | 3.4 | 2.5 to 2.7 | most common |
| M4 | 4.5 | 3.4 to 3.6 | |
| M5 | 5.5 | 4.3 to 4.5 | |

Printed holes need about +0.2 mm over these. (In 514 measured printed parts of fourteen open designs, 11% of all round holes were 3.4 mm, the M3 clearance in the table and the single most common size, and designers rarely added more than that: the printer shrinks the hole, so use 3.4 where the hole should locate the screw and 3.6 where it must pass freely; see `open-hardware-norms.md`.) Keep screw engagement in plastic at 2x the diameter at least. Do not rely on printed threads for load; use inserts, nuts in hex pockets, or through-bolts. A bolted joint under load needs a washer or a rigid stack so the plastic does not creep and loosen.

Snap-fits: strain at the root should stay under about 2% for PETG/ABS/PC and 1% for PLA (PLA snap-fits break). Cantilever snap strain: epsilon = 1.5 t d / L^2 (t thickness, d deflection, L length).

## 5. Printed-part strength

Values in `scripts/forgelib/data/materials.json` are for loading along the layers. Apply knock-downs:
- Load across layers (layers pulling apart): use 40 to 60% of yield.
- Sustained load: stress under 25% of yield for PLA/PETG/PP (they creep and relax); PA and PC creep less.
- Infill: simulation assumes a solid part. For infill under 100% scale stiffness and strength roughly by the effective volume fraction; critical parts should be printed with 100% infill in the load path or with at least 4 perimeters.
- Moisture (PA, PETG slightly) lowers stiffness and strength.

## 6. Heat

Heat sources are regulators, motor drivers, MCUs under load, LEDs, batteries on charge. Estimate dissipated power first (P = V x I for a linear regulator drop, I^2 R for a conductor). Convert to temperature with the thermal simulation or R = 1 / (h A). Keep plastic parts about 15 K under their softening limit, keep Li-ion cells under 45 C when charging (0 to 45 C) and under 60 C in use, and keep electrolytic capacitors well below their rating (life halves per 10 K).

## 7. Fits and tolerances (FDM, typical)

Printed parts end up about 0.1 to 0.3 mm off. Plan: sliding fit 0.3 mm per side, snug press-in 0.1 to 0.15 mm per side, clearance for loose lids 0.4 mm. Check one fit coupon before printing a big housing. CNC holds around 0.1 mm without special instruction; give tolerances for bearing and press fits.

## 8. Design review checklist

- Every part can be made by the chosen process and assembled in a sequence.
- Walls, radii, bosses, ribs and draft respect section 2.
- Fasteners, inserts and access for a screwdriver.
- Operating temperature vs material limit; creep for sustained loads.
- Loads and supports in the simulation match the real mounting and use.
- Clearances to PCB, connectors, battery, cables, moving parts.
- Weight, centre of mass, and the cost of the chosen process.
- A prototype test that would reveal the biggest assumption.

## 9. Checking printability with `forge.py printcheck`

```
python3 <skill>/scripts/forge.py printcheck mech/runs/final/part.stl --bed 220x220x250 --nozzle 0.4 --layer 0.2
python3 <skill>/scripts/forge.py printcheck mech/design.py --set t=4 --out mech/print.json      # also takes STEP files
```

It reads the shape and reports, for each of the six axis-aligned orientations, the bed fit, the overhang area (faces flatter than 45 degrees from horizontal, minus the face on the bed), the bed contact area and flat roofs wider than 10 mm, then names the orientation that needs the least support. It also reports material thinner than half a nozzle width, one nozzle width or two nozzle widths (finding P02, always a WARN, and the message says how that thickness prints: dropped by the slicer, one thin line, or a single perimeter), and holes under 2 mm. Thin material is a warning and not an error because working designs contain it on purpose: clips, flexures, sacrificial layers and logos (see `open-hardware-norms.md`). Sharp tips, chamfer edges and fillet corners are thin too but are not counted; only thin pieces at least 4 widths-squared in area that persist over 1 mm are. Run it on the winning design, before the report, and use the printing orientation it picks as the orientation for the strength knock-downs in section 5.

What it cannot do: slice the part, know your printer, or see warping, stringing and layer adhesion. Walls are measured in planar cuts, so an angled thin wall is over-estimated and a needle can slip between cuts. Overhang is area, not support volume. A chamfer instead of a flat ceiling usually removes the support; a rib under a long flat roof shortens the bridge.
