# <Device name>: requirements and assumptions

*Draft v1. Everything marked **assumed** was filled in by the designer because the request did not say. Change any of it and the design is re-run.*

## 1. What it is for
- **Purpose (one sentence):**
- **User / environment:** (indoor desk, outdoor, vehicle, workshop, wet, dusty, hot)
- **How it is made:** (3D printer type + material, CNC, sheet metal, injection) **assumed:**
- **Quantity / budget:** (one prototype, 10, 1000; target unit cost)

## 2. Hard requirements (pass / fail, with numbers)
| # | Requirement | Target | Source (user / assumed / standard) | Verified by |
|---|-------------|--------|------------------------------------|-------------|
| R1 | Envelope | ≤ 100 × 60 × 30 mm | assumed | CAD bbox |
| R2 | Mass | ≤ 80 g | assumed | CAD |
| R3 | Survives <load> | safety factor ≥ 2 on yield | assumed | FEA + hand calc |
| R4 | Stiffness | deflection ≤ x mm under <load> | assumed | FEA |
| R5 | Temperature | ≤ x °C surface, parts below their limit | assumed | thermal FEA |
| R6 | Battery life | ≥ x days | assumed | power budget |
| R7 | Interfaces | USB-C, 2 buttons, 1 LED | user | ERC + PCB |

## 3. Loads and environment (numbers the simulations will use)
| Case | Magnitude | Where | Why this number |
|------|-----------|-------|-----------------|

## 4. Electronics summary (if any)
- Functions, supply (battery chemistry / voltage / mains-free), sensors, actuators, radio, interfaces.
- Estimated average / peak current.

## 5. Decisions already taken
- Concept chosen and the two it beat (one line each).

## 6. Open questions the user may want to answer
(at most three; each says what changes if the answer differs)

## 7. Out of scope for this package
(what was not designed: certification, firmware, tooling, packaging)
