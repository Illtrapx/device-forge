# Machine patterns: how real machines of each kind are built

Read this when the request names a kind of machine and leaves the details out ("a robot arm", "a rover", "a drone", "a printer", "a display with flipping letters"). It gives the usual subsystems, the numbers real designs land on and the lessons their authors wrote down, so the brief can be filled in with realistic values instead of guesses.

Where the facts come from. **(S)** = read in the documents or files of one of the fourteen open designs that were studied (list, licences and links at the end; measurements in `open-hardware-norms.md`). Text without (S), and every "Starting numbers" paragraph, is general engineering practice or advice added by this skill, not something those designs say. All of it is a starting point: the simulation and the review checklist decide, not this file. Nothing was copied from those repositories; only numbers and ideas, restated, with credit.

## Contents
1. Desktop robot arm (6 axes)
2. Mobile robot (rover)
3. CoreXY or Cartesian machine (printer, plotter, small CNC)
4. Electromechanical display (many small identical actuators)
5. Motor controller (BLDC / FOC)
6. Drone electronics (flight controller and power board)
7. What repeats in every design
8. Studied designs

## 1. Desktop robot arm (6 axes)

| Subsystem | What the studied arms did | Notes for a new design |
|---|---|---|
| Joints | 6 axes in all three (in SO-ARM100 the sixth is the gripper) (S) | shoulder pan, shoulder lift, elbow, wrist flex, wrist roll, gripper or end tool |
| Actuator, option A | 6 serial-bus smart servos on one bus with one driver board (SO-ARM100: STS3215, about 16.5 kg.cm at 7.4 V and 30 kg.cm at 12 V) (S) | simplest wiring and feedback; torque is the limit; check stall current against the supply |
| Actuator, option B | NEMA 17 steppers with planetary gearboxes (10:1 and 20:1) or toothed belts; PAROL6 has 6 TMC5160 drivers, a 24 V 5 A supply and HTD3M 6 mm belts with idler bearings (S) | more torque and precision, more parts, needs homing sensors |
| Links | 3D printed. The servo arm's print-service instructions say PLA+ at 20% infill (S) | print each link so the layers are not in bending tension |
| Big parts | PAROL6 publishes its upper arm and one turret part also as split halves for small beds, joined with dowel pins and epoxy (S) | draw big parts so they can be split along a flat face with pin holes |
| Bearings | PAROL6 uses tapered-roller and thrust bearings on its large joints (S) | a light servo arm can rely on the servo's own bearing; a kilogram-class stepper arm needs real bearings |
| Homing and safety | PAROL6: 3 limit switches and 3 inductive sensors, a normally-closed e-stop, a 40 mm fan on the driver board (S) | a stepper arm without homing is not repeatable; the e-stop must cut power, not depend on software |
| Control | USB to a PC with an STM32 board (PAROL6); G-code on GRBL or RRF, or ROS 2 (Thor) (S) | choose the control path early; the electronics follow from it |

Numbers (S): Thor is 625 mm tall, lifts 750 g and costs under 350 EUR in parts. PAROL6 reaches 408 mm, lifts 0.5 to 1 kg, repeats to 0.1 mm and weighs 5.5 kg.

Lessons the authors wrote down (S): cheaper planetary gearboxes work but have more backlash (PAROL6's BOM names precision ones at 15 to 20 arc-minutes and offers cheaper ones with more). A leader and follower pair (SO-ARM100) shares nine of its printed parts, so the print order sets quantity 2 for those.

Starting numbers (general): 6 axes; 300 to 450 mm reach; a few hundred grams at full reach for a servo arm and about 1 kg for a stepper arm, because a long arm turns a small payload into a large moment at the shoulder; 24 V for steppers, 7.4 to 12 V for bus servos; PETG or PLA+ links; a safety factor of at least 3 on the shoulder joint, which carries everything.

## 2. Mobile robot (rover)

NASA JPL Open Source Rover (S): six wheels on a rocker-bogie suspension with a differential pivot and six-wheel Ackermann steering. Ten motors (six to drive, four to steer the corner wheels), an aluminium structure built mostly from off-the-shelf goBILDA parts, a Raspberry Pi as the brain, a 7.2 Ah LiPo for 3 hours or more of driving, about 1.6 m/s top speed (depends on the motor), about 1600 USD. The body is laser-cut plate with the boards on standoffs underneath. Wheel assembly, body and rocker-bogie are built as separate subassemblies, in parallel.

Electronics (S): two boards, a motor board and a brain board, with separate power nets (the schematic names them `..._motor` and `..._brain`), Roboclaw motor controllers, encoder signals buffered by LM358 voltage followers, and a diode and fuse in the battery path. Its schematic notes carry two KiCad lessons: put `PWR_FLAG` on a supply net that no output pin drives (a battery connector, a rail fed through a fuse), and make alternative power inputs passive so the electrical rules check does not report two power outputs on one bus. Keep reference designators stable when a board is revised, because forum posts refer to them.

Starting numbers (general): 6 wheels for rough ground, 4 indoors; wheel diameter at least twice the obstacle height on a simple chassis; battery capacity = average current x hours / 0.8; a fuse or current limit on every motor channel.

## 3. CoreXY or Cartesian machine (printer, plotter, small CNC)

Voron Zero (S): 120 x 120 x 120 mm build volume, CoreXY, a low-mass direct-drive extruder, an enclosed chamber, a 24 V heated bed, Klipper firmware and a filament-runout sensor. Its printed parts are grouped by function: skirts and feet, toolhead (extruder body, cooling ducts, hotend mounts, accelerometer mounts, a Bowden variant), tophat, panel clips and hinges, electronics mounts (one per supported controller board), display mounts and tools. The panel clips are small (4 to 6 mm tall) and several have sections thinner than one 0.4 mm nozzle width, on purpose (measured, see `open-hardware-norms.md`).

Habits worth copying (S): the file name carries the quantity (`_x3`); accent-colour parts are marked `[a]` and translucent parts `[c]`; parts that depend on an option (controller board, toolhead) carry no quantity and are chosen per build; a printed-parts guide lists every part with a picture and where it is used.

Starting numbers (general): 2020 aluminium extrusion frame, GT2 6 mm belts, 24 V, a triangulated frame beats a thicker one, keep the moving mass of the toolhead low, keep heat-sensitive electronics out of the heated chamber.

## 4. Electromechanical display (many small identical actuators)

splitflap (S): each module has a 28BYJ-48 geared stepper (12 V, 64:1, about 100 ohm half-coil), a sensor board that reads a magnet to find the home position, and a set of flaps (52 per module in version 2; 40 is still supported). The enclosure is laser-cut. One driver board runs 6 modules (108 modules use 18 boards) and driver boards are chained with 8-pin ribbon cable from an ESP32. Wire gauge follows the module count: 22 AWG for 3.3 V, 20 to 14 AWG for 12 V. Version 2 replaced a mechanical sensor adjustment with software calibration. Continuous integration builds the renders and electronics files for every release.

The sourcing lesson in its motor guide is the most reusable thing in the project (S): motors sold as "28BYJ-48" come in gear ratios of about 16:1, 64:1 and 63.7:1 and coil resistances from 26 to 185 ohm, and sellers change what they ship without changing the listing. My advice: write the parameters that matter (ratio, resistance, voltage) into the BOM instead of a product name, measure a sample of every batch, and make the control tolerate the spread.

## 5. Motor controller (BLDC / FOC)

moteus (S): an STM32G4 microcontroller and CAN-FD at up to 5 Mbit/s. The family covers supplies from 10 to 54 V and peak phase currents from 20 to 120 A, with one board per power class, each in its own folder with a subfolder per hardware revision. Its boards use 4 to 6 copper layers and 125 to 187 parts, tracks mostly 0.15 to 0.25 mm (0.127 to 0.15 mm at the narrowest), vias of 0.56/0.25 or 0.46/0.25 mm (pad/drill) and SMD pads down to 0.15 to 0.25 mm wide. That is fine-pitch work for a good fabricator, not for the cheapest service.

Starting numbers (general): bus voltage 24 V or 48 V; current limit from the MOSFET rating with 30% margin; a bulk capacitor on the bus sized for the energy returned when braking; current-sense resistors connected with Kelvin traces; a thermal path from the FETs into a ground plane.

## 6. Drone electronics (flight controller and power board)

A student quadcopter (S): a 2-layer 50 x 50 mm flight controller with 78 parts. An ATmega32U4 with a 16 MHz crystal, an ICM-20689 IMU, linear regulators for 5 V and 3.3 V (LM1117-5.0, LP2985-3.3), a 15 V 500 mA resettable fuse, a ferrite bead, two BSS138 FETs, two P-channel FETs, an RGB LED, 1.25 mm JST-GH connectors for four ESCs, a receiver, an auxiliary port and the power input, micro-USB, an ICSP header and four M2 holes. Passives are 0603 with hand-solder pads. Tracks are 0.254 mm (0.508 mm for power) and vias 0.8/0.4 mm. The power board uses 0.762 mm tracks and a 7.62 mm track for the battery path, which shows how wide a high-current path gets on 1 oz copper. The frame was drawn in Fusion 360 and printed on a Prusa MK3; the repository has no STL files, so the frame is not in the measurements.

The notes in that project work out the crystal load capacitors: C1 = C2 = 2 x (CL - Cstray) with Cstray about 4 pF (S). The BOM lists a 7 pF crystal with 22 pF capacitors, and the README lists "test the crystal: how much time are we losing?" as open. For a CL of 7 pF the formula gives about 6 pF. Run the formula, do not copy a common value.

Starting numbers (general): thrust-to-weight of at least 2 for a camera drone and 4 or more for racing; the IMU on a soft mount and away from the motors; filtered battery input with reverse-polarity protection; the 30.5 x 30.5 mm hole pattern if the controller must fit common frames.

## 6b. Legged robot (walker, quadruped, hexapod, biped)

What the studied designs show (S): small hobby walkers (Hexy, Metabot, Sesame) are made of small parts, a median of about 5 to 7 g and 47 to 61 mm long, with walls of 2.2 to 2.8 mm; Metabot is offered both printed and laser-cut from 3 mm acrylic, and Sesame is an ESP32 robot whose README quotes 50 to 60 US dollars of hardware. The research-lab actuator design (ODRI) covers two quadrupeds (Solo8, Solo12), a biped (Bolt), single legs and fingers with its own motor-driver and master boards (the README lists them); its printed parts are a median of 110 mm long, 20 g, 2.4 mm walls, and its large body plates are 280 to 385 mm (they do not fit a 220 mm bed). Measured numbers are in `open-hardware-norms.md`.

Starting numbers (general): 2 or 3 joints per leg (12 for a quadruped, 18 for a hexapod, 6 per biped); each joint needs a servo or a motor with a gearbox, so joint count drives cost, battery and wiring more than anything else; size the hip and knee torque from the body weight split over the legs that stand at once (a trotting quadruped has two feet down) times the leg length, and use servos at no more than half of their stall torque; keep the legs light (motors close to the body) because leg inertia limits speed; plan a flat foot pad of rubber or TPU; split large body plates into parts that fit the bed or use laser-cut sheet; budget a battery that can supply every joint stalling at once, or a current limit; give the IMU a soft mount. These are general engineering defaults, not statements from the designs.

## 7. What repeats in every design

1. **Buy the hard parts, design the holders.** Motors, gearboxes, bearings, belts and drivers are off-the-shelf in the arms, rover and display studied; the printed or cut parts hold, align and cover them (S). Choose the commodity parts first, then draw the parts around their real dimensions.
2. **Few fastener sizes.** In the one BOM that was counted (PAROL6), 162 of 242 screws were M3, 70 were M4 and 10 were M2 (S). The most frequent hole in the printed parts of all the designs was the M3 clearance hole (see `open-hardware-norms.md`).
3. **Make big parts splittable and variants explicit.** Dowelled halves for small beds (PAROL6), option parts without a quantity (Voron) (S).
4. **Separate power domains.** A motor board apart from the logic (rover), a driver board apart from the controller (display), the power stage as its own board (moteus) (S).
5. **Chain identical modules** with a ribbon or a bus and one driver per N modules (display, servo arm) (S).
6. **Calibrate in software** rather than adjust by hand (display version 2) (S).
7. **Revision discipline.** A folder per hardware revision (moteus), stable reference designators (rover), generated release files (display) (S).
8. **Test the commodity parts.** Measure a sample of every batch (general advice, after the display's motor guide) and write the parameters, not the product name.
9. **Safety is hardware.** A normally-closed e-stop, a fuse in the battery path, a fan or heat path where drivers run hot (arm, rover, drone) (S).

## 8. Studied designs

| Design | Kind | Licence | Source |
|---|---|---|---|
| SO-ARM100 / SO-101 | servo robot arm | Apache-2.0 | https://github.com/TheRobotStudio/SO-ARM100 |
| Thor | stepper robot arm | CC-BY-SA-4.0 | https://github.com/AngelLM/Thor |
| PAROL6 | stepper robot arm | CERN-OHL-S-2.0 | https://github.com/PCrnjak/PAROL6-Desktop-robot-arm |
| Voron Zero | CoreXY printer | GPL-3.0 | https://github.com/VoronDesign/Voron-0 |
| JPL Open Source Rover | six-wheel rover | Apache-2.0 | https://github.com/nasa-jpl/open-source-rover |
| splitflap | split-flap display | Apache-2.0 | https://github.com/scottbez1/splitflap |
| moteus | BLDC controllers | Apache-2.0 | https://github.com/mjbots/moteus |
| Drone (M. Sherstan) | quadcopter electronics | MIT | https://github.com/MarkSherstan/Drone |
| Original Prusa i3 | Cartesian printer | GPL-2.0 | https://github.com/prusa3d/Original-Prusa-i3 |
| ODRI open robot actuator hardware | quadruped, biped, finger joints | BSD-3-Clause | https://github.com/open-dynamic-robot-initiative/open_robot_actuator_hardware |
| Hexy | hexapod walker | CC-BY-SA-3.0 | https://github.com/arcbotics/hexy |
| Metabot | small quadruped | CC-BY-NC-3.0 (numbers only) | https://github.com/resibots/Metabot |
| Sesame robot | small walking robot | Apache-2.0 | https://github.com/dorianborian/sesame-robot |
| Easyduino | microcontroller dev boards | CERN-OHL-P-2.0 | https://github.com/Hanqaqa/Easyduino |

Exact commits and the number of files measured per design are in `assets/norms/open_hardware_norms.json` (`_meta`). This file restates facts read in the repositories' own documents; go to the repositories for the designs themselves.
