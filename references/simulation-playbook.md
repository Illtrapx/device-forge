# Simulation playbook

Read this before writing `cases(p)` in `design.py`. It documents exactly what the solver accepts, how to pick loads and supports that mean something, and how to tell a good result from a plausible-looking wrong one.

## Contents
1. Which analysis answers which question
2. Case format (static, thermal, modal)
3. Region selectors
4. Metrics you can constrain
5. Choosing loads and safety factors
6. Supports, and what makes a result wrong
7. Reading results: singularities, probes, convergence
8. Hand-calculation cross-checks
9. Thin-walled housings and symmetry (`build_sim`)
10. Size and speed
11. Pitfall checklist

## 1. Which analysis answers which question

| Question | Use | Notes |
|---|---|---|
| Will it break / bend too much when loaded? | `static` | Linear elastic. Compare peak stress with yield / safety factor. |
| Will it overheat? Where is the hot spot? | `thermal` (steady) | You must supply power and a heat path (convection or a fixed-temperature surface). |
| Will it rattle / resonate with the motor, fan, vehicle? | `modal` | Keep the first frequency at least 2x above the strongest excitation. |
| Drop, snap-fit, impact, fatigue, buckling, contact, creep, fluid flow | not available | Use a hand calculation or a physical test and say so in the report. A static equivalent (mass x deceleration) is a screening check only. |

## 2. Case format

`cases(p)` returns `{"name": case, ...}`. Metric names become `name.metric` (for example `pull.max_disp_mm`). Units: mm, N, MPa, N*mm, MPa for pressure, W, deg C, W/m2K.

### Static
```python
"pull": {
  "type": "static",
  "material": "PETG",                       # optional, defaults to design MATERIAL
  "fixed": [ {"region": R, "dofs": "xyz"} ],# dofs: any of x y z. "value": mm prescribes a displacement
  "loads": [
     {"region": R, "force": [Fx, Fy, Fz]},                 # total force N, spread evenly over the region
     {"region": R, "pressure": 0.05},                      # MPa, positive pushes INTO the surface
     {"region": R, "torque": 500, "axis": "z", "center": [x, y, z]},  # N*mm about an axis through center
     {"gravity": [0, 0, -9810]},                           # mm/s2 body acceleration, or
     {"accel_g": [0, 0, -3]},                              # in g
  ],
  "probes": [ {"name": "corner", "region": R, "quantity": "vm_max"} ],   # vm_max | vm_mean | disp_max | disp_mean
  "mesh": {"h": 2.0},                       # optional element size mm; otherwise automatic
}
```
At least one `fixed` entry is required (otherwise the part floats). Symmetry planes are `fixed` with a single DOF, for example `"dofs": "x"` on the cut face normal to x.

### Thermal (steady state)
```python
"hot": {
  "type": "thermal", "T_amb": 25,
  "material": {"base": "ABS", "k_WmK": 0.2},
  "sources": [ {"region": {"box": [[10,10,2],[40,30,6]]}, "power_W": 1.5} ],  # heat generated inside (element centroids in region)
  "flux":    [ {"region": R, "power_W": 0.5} ],                               # heat entering through a surface
  "convection": [ {"region": {"all": True, "not": [R_mount]}, "h_Wm2K": 10, "T_amb": 25} ],
  "fixed_T": [ {"region": R_heatsink_face, "T": 40} ],
  "probes": [ {"name": "chip", "region": R, "quantity": "T_max"} ],
}
```
Needs a way for heat to leave (`convection` or `fixed_T`). The solver reports an energy balance; it should be under 1%. Typical film coefficients: still air on a plastic or painted surface 8 to 12 W/m2K (about 5 from convection plus about 5 from radiation), a bare shiny metal surface 5 to 7, a small fan 25 to 60, strong forced air 50 to 150. Use the lower number when unsure.

### Modal
```python
"shake": {"type": "modal", "n_modes": 4, "fixed": [ {"region": R_mount} ]}
```
Leave out `fixed` for a free-free body (rigid-body modes are skipped). Attached masses (PCB, battery, motor) are not modeled automatically: model them as solids with the right total mass in `build_sim`, or add the mass by adjusting the density of a block. Frequencies for the bare part are an upper bound.

## 3. Region selectors

A region picks boundary faces whose vertices ALL lie inside it, so a region that is slightly too small picks nothing (and raises an error rather than being ignored).

| Selector | Meaning |
|---|---|
| `{"plane": {"axis": "x", "at": 0}}` | faces lying on that plane |
| `{"box": [[x0,y0,z0],[x1,y1,z1]]}` | faces entirely inside the box (use a thin box to pick one face patch) |
| `{"cyl": {"axis": "z", "center": [a, b], "r": 2.3, "range": [0, 4]}}` | hole wall: `center` is the two coordinates perpendicular to the axis, in x,y,z order (axis z: [x,y]; axis x: [y,z]; axis y: [x,z]); `r` = outer radius to accept, optional `r_min`, `range` |
| `{"all": True}` | every boundary face |
| `{"normal": [0,0,1], "angle": 20}` | keep only faces whose outward normal is within the angle (an axis shorthand such as `"+z"` or `"-x"` also works) |
| `{"not": [R1, R2]}` | subtract regions |

Keys inside one region combine with AND. `"tol": 0.1` loosens the match. For `probes`, `vm_*` select elements whose centroid is in the region (use box or cyl), `disp_*` and `T_*` select mesh vertices. Pass `"all"` or omit the region to cover the whole part.

## 4. Metrics you can constrain

CAD (always): `cad.mass_g`, `cad.volume_mm3`, `cad.area_mm2`, `cad.bbox_x`, `cad.bbox_y`, `cad.bbox_z`.
Static: `max_disp_mm`, `max_vm_MPa` (raw peak), `vm_p99_MPa`, `sf_peak`, `sf_p99` (yield / stress), `strain_energy_mJ`, `equilibrium_err_pct`, `probe.<name>`.
Thermal: `T_max_C`, `T_min_C`, `T_mean_C`, `heat_in_W`, `heat_out_convection_W`, `heat_out_fixedT_W`, `energy_balance_err_pct`, `probe.<name>`.
Modal: `f1_Hz`, `f2_Hz`, ...

In `opt.json` constrain a probe or a safety factor rather than the raw peak stress: the raw peak is dominated by singularities (section 7) and will make the optimiser fatten parts for no reason.

## 5. Choosing loads and safety factors

State where each number came from. Defaults when the user gave nothing:

| Situation | Screening load |
|---|---|
| Hand pressing a button / panel | 20 to 50 N on a 10 to 20 mm patch |
| Person pushing or leaning on a housing | 100 to 250 N spread over a hand-sized patch |
| Cable pull on a connector or mount | 20 to 50 N |
| Hanging weight | mass x 9.81, with a 2x dynamic factor for carried items |
| Small handheld device drop (1 m, hard floor) | not a static problem. As a screening check use m x a with a = 100 to 300 g applied at the heaviest internal item, then confirm by dropping a prototype |
| Vehicle / vibration environment | modal: keep f1 above 2x the highest strong excitation (motor rpm/60, blade-pass frequency) |

Safety factor on yield (peak stress read with a probe, not at a singularity):

| Part | SF |
|---|---|
| Machined or sheet metal, static, well-known load | 1.5 to 2 |
| Same, uncertain load or consumer use | 2 to 3 |
| 3D-printed or moulded plastic, static | 3 to 4 (creep, layer adhesion, moisture) |
| Any part with repeated loading (fatigue) | 5 or more, and recommend a test |
| Anything that carries people or protects them | out of scope: needs qualified review |

3D-printed FDM parts are weaker across layers: use about 50% of the quoted yield where the layers are in tension (load pulling layers apart), and always keep sustained stress under about 25% of yield for plastics that creep (PLA, PETG, PP).

## 6. Supports, and what makes a result wrong

- A support that is stiffer than reality (a fully fixed face where the real part sits on a bolt head) concentrates stress and reduces deflection. Prefer fixing the hole wall of a bolt, or the contact patch under the bolt head, over the whole mounting face.
- Not enough supports: the solver stops with an error (rigid body motion). Too many: results look great and are wrong. Constrain the minimum that represents the real mounting.
- Symmetry: cut the model at a symmetry plane and fix only the DOF normal to that plane (`"dofs": "x"`). Loads and geometry must both be symmetric. A quarter model needs two symmetry planes. Do not use symmetry for modal analysis unless you accept missing modes of other symmetry types.
- Check `reaction_N` equals minus `applied_N`, and that the applied total is what you intended. The solver warns when a force region assembles to the wrong total.

## 7. Reading results

- **Singularities.** Stress under a point/patch load, at a sharp inside corner, or at an edge where a support starts keeps growing as the mesh is refined. Do not size to it. Either put a fillet in the CAD (the peak becomes finite and meaningful), or read a `probe` placed away from the feature, or use `vm_p99_MPa`.
- **Probes.** A probe region is a box around where you care. Stress is evaluated at quadrature points inside elements, so probe values sit a few percent below the true surface stress: that is conservative to ignore, so add a few percent.
- **Mesh convergence.** Re-run with `--h-scale 0.7`. Displacement should change under 5%, probe stress under 10%. If not, refine locally by shrinking the part (sub-model) or accept the uncertainty and raise the safety factor. The solver uses quadratic (P2) tetrahedra, which are accurate at about two elements through a wall; linear tetrahedra under-predict bending by 10 to 40% and are not used.
- **Which mesher ran.** TetGen is used first because it keeps the CAD surface exactly. Fillets on a thin part can make it over-refine and produce sliver elements; the tool then switches to fTetWild and records it as a warning ("TetGen gave ... fTetWild used instead"). fTetWild approximates the surface a little (loads and supports are picked with a looser tolerance), and its element count changes by a few percent from run to run, so two identical runs can differ by a couple of percent in stress. Judge a result by the mesh-convergence check, not by the third digit.
- **Always compare with a hand calculation** (section 8). If FEM and hand number disagree by more than 15% find out why before continuing: usually a wrong load region, wrong units, or a support that is too stiff.
- Colours in the pictures are element averages, so they look lower than the reported peak (a point value).

## 8. Hand-calculation cross-checks

Beam (length L, load P, modulus E, second moment I = b h^3 / 12, section modulus Z = b h^2 / 6):
- Cantilever, tip load: deflection P L^3 / (3 E I), max stress P L / Z at the support.
- Simply supported, centre load: deflection P L^3 / (48 E I), max stress P L / (4 Z).
- Uniform load w per length: cantilever w L^4 / (8 E I); simply supported 5 w L^4 / (384 E I).
- Cantilever first bending frequency: f1 = (1.875^2 / (2 pi)) sqrt(E I / (rho A L^4)).
- Euler buckling of a column: P_cr = pi^2 E I / (K L)^2 (K = 2 cantilever, 1 pinned-pinned, 0.7 pinned-fixed, 0.5 fixed-fixed). Not covered by the solver: check it by hand for slender members.
- Axial stress F / A. Torsion of a round shaft: tau = T r / J, J = pi d^4 / 32. Pressure vessel hoop stress p r / t.
- Bolt: tensile stress area M3 5.03 mm2, M4 8.78, M5 14.2, M6 20.1. Shear in the thread of plastic is usually the limit: thread-in-plastic pull-out is typically only a few hundred N for M3.

Heat:
- Conduction R = L / (k A) (K/W). Convection R = 1 / (h A). Temperature rise = power x total resistance.
- Fin: heat rate q = sqrt(h P k A) (T0 - Tamb) tanh(m L), m = sqrt(h P / (k A)).
- Enclosure with no vents, power P, outer area A, h about 10 W/m2K: surface rise about P / (h A). A 2 W device in a 100 x 60 x 30 mm box (A about 0.0192 m2) rises about 10 K above ambient.

## 9. Thin-walled housings and symmetry

Solid tetrahedral meshing needs at least about one quadratic element across a wall, so a large shell-like housing with 2 mm walls needs tens of thousands of elements. The solver refuses oversized models with a message instead of running out of memory. Use `build_sim(p)` to give it a smaller model:

```python
def build_sim(p):
    # Half model of a symmetric housing about y = 0, with the cut face given a symmetry support in cases():
    #   "fixed": [{"region": {"plane": {"axis": "y", "at": 0}}, "dofs": "y"}, ...]
    return build(p).intersect(cq.Workplane("XY").box(p["length"], p["width"]/2, p["height"], centered=False).translate((0, 0, 0)))
```
Other options: simulate only the load-carrying feature (one wall with its rib and boss, clamped at the edges) and use plate formulas (Roark) for the rest; strip cosmetic features; thicken the walls in the simulation model if the real design has locally thick ribs. Say in the report which simplification was used.

## 10. Size and speed (measured)

| Elements | Degrees of freedom | Solve time |
|---|---|---|
| 5,600 | 29,000 | about 1 s |
| 10,000 | 49,000 | about 3 s |
| 11,600 | 59,000 | about 10 s |
| 19,800 | 93,000 | about 21 s |

Evaluations in the optimiser run at 1.5x coarser mesh and the winner is re-run at full fidelity. The default automatic mesh target is 12,000 elements at full fidelity, and the default solver guard is 110,000 degrees of freedom. A direct solver at this scale can use gigabytes.

- `eval --max-tets N` sets the automatic sizing target before `--h-scale`. A case with `mesh.h` uses its explicit size. The result records the actual mesh size and warns if automatic meshing exceeds its target after retries.
- `eval --tet-limit N` checks the actual number of tetrahedra before FEM assembly, including cases with `mesh.h`. Choose the mesh size with `--max-tets`, `--h-scale`, or `mesh.h`. The solve limit runs after meshing, so the mesher itself can still allocate a larger candidate.
- For `optimize`, `budget.max_tets` and `budget.tet_limit` apply to both the search and final verification. `budget.max_evals` caps search evaluations. The final verification is one additional run.

## 11. Pitfall checklist

- Region matched nothing or too much: check `n_facets` and `area_mm2` echoed in `result.json` against what you expect.
- Units: mm, N, MPa. A pressure in Pa is a million times too big.
- Material has the wrong yield for the process (printed vs moulded vs machined).
- Reading the raw peak stress at a support or load patch.
- Two bodies that should be bonded but are separate solids: `build()` must return one fused solid.
- Thermal case with no heat path, or h chosen too optimistically. Use the low end.
- A loop that "improves" the design by moving a constraint (check the final metrics against the original spec, not only the optimiser's own limits).
