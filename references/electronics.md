# Electronics design

The goal is a circuit that works the first time. The usual causes of dead first boards are wrong pinouts or footprints, power problems, missing pull-ups or straps, and parts that cannot be bought. The process below targets those.

## Contents
1. Process
2. Choosing architecture and parts
3. Power design
4. Protection and external connectors
5. Interfaces and pull-ups
6. Batteries and charging
7. Motors, relays, loads
8. Design review checklist
9. Calculations
10. BOM rules

## 1. Process

1. **Functions**: list what the device senses, decides, drives and communicates. Draw a block diagram (boxes and the supply rails between them).
2. **Power budget** before parts: average and peak current per rail, the supply (battery, USB-C 5 V, adapter), and the battery life or run time target.
3. **Select parts.** Prefer parts the user can actually buy and solder: stocked at a major distributor (check availability when you can search), in packages suited to the build (0603 / SOIC / QFN with exposed pad is fine for reflow, 0402 and BGA only with a good reason), and with a reference design or a development module. When an MCU module (ESP32, RP2040, nRF52) exists, use the pre-certified module for radio, not a discrete RF design.
4. **Verify from datasheets**: supply range, absolute maximum ratings, pin functions, strapping pins, recommended external components, footprint land pattern. Record the source in the BOM. Never fill pin tables from memory.
5. **Write the netlist** as a table: reference, part, value, footprint, and for each net the list of pins. Keep nets named and meaningful (VBAT, 3V3, GND, SDA, SCL, RESET). Group by function.
6. **Review** with the checklist (section 8), **calculate** the risky values (section 9), **simulate** analog blocks with ngspice when a real model exists.
7. **BOM**, with manufacturer part numbers, alternates for scarce parts, and a note for every unverified field.

## 2. Choosing architecture and parts

Match the device class to a platform; do not over-build:

| Need | Typical choice | Notes |
|---|---|---|
| Wi-Fi/BLE sensor, simple UI | ESP32-C3 / ESP32-S3 module | Pre-certified module; mind strapping pins and WiFi current peaks |
| Low-power BLE, coin cell | nRF52-class module | Best for months/years of battery life |
| General control, USB, PIO tricks | RP2040 / RP2350 | No radio, cheap, needs external flash |
| Industrial robustness, rich peripherals | STM32 family | Larger design effort |
| Very simple logic or sensor read | ATtiny / small MCU | Few pins, UPDI programming |
| Analog front end | Op-amp + ADC | Use a part with a SPICE model if you want to simulate |

Use a module with an on-board antenna rather than routing RF. Keep the antenna area free of copper, ground and metal as the datasheet says. For anything that connects to mains, stop: see the limits in `SKILL.md`.

Sensors: prefer I2C/SPI digital parts with a datasheet reference circuit. Level: confirm the logic voltage of every part on a bus.

## 3. Power design

- **Input**: USB-C sink needs 5.1 kohm from each CC pin to ground to get 5 V. Add a polyfuse or current-limit switch for external ports.
- **Regulator choice**: linear (LDO) is simple and quiet but dissipates (Vin - Vout) x I as heat; use it when the drop is small or the current low. A buck converter is efficient for larger drops or currents above about 200 mA, but needs a proper inductor and layout.
- **Margins**: size the regulator for the peak current with 30% headroom; check dropout at minimum battery voltage; check LDO junction temperature (Tj = Tamb + P x theta_JA).
- **Decoupling**: 100 nF ceramic on every supply pin as close as possible, plus bulk capacitance per rail (10 uF typical, 22 to 100 uF where there are radio bursts or motors). Check the regulator datasheet for stable output capacitor type and ESR.
- **Rails and sequencing**: each rail has a source and a ground. Know which parts must never be powered while another rail is off (leakage through I/O clamp diodes).
- **Brown-out**: a battery that sags under a radio burst can reset the MCU. Budget peak current at end-of-discharge voltage and add bulk capacitance.

## 4. Protection and external connectors

- Reverse-polarity protection on any user-connected supply: P-channel MOSFET ideal diode, or a Schottky diode if the drop is acceptable.
- ESD diodes on USB data lines and any externally accessible I/O.
- TVS or fuse on the main supply input where hot-plugging or long wires occur.
- Series resistors (22 to 100 ohm) on exposed I/O to limit current into clamp diodes.
- Keep external connectors on a board edge with mechanical retention, and match their position to the enclosure openings.

## 5. Interfaces and pull-ups

- **I2C**: needs pull-ups to the bus supply on SDA and SCL, typically 2.2 to 10 kohm; 4.7 kohm at 3.3 V and 100 kHz is the default. Rise-time limit: Rp <= t_r / (0.8473 x Cb), with t_r 1000 ns (100 kHz) or 300 ns (400 kHz) and Cb the bus capacitance. Sink-current limit: Rp >= (Vdd - 0.4 V) / 3 mA. Only one set of pull-ups per bus (modules often include their own).
- **SPI**: no pull-ups needed except on chip-select lines of devices that must stay deselected during reset (10 kohm up).
- **UART**: cross TX and RX, share ground, match voltages.
- **Reset / boot / strapping pins**: each MCU has pins sampled at reset to select boot mode. Read the datasheet: the default state, the pull resistor and the correct external resistor for each. Do not use strapping pins for loads that pull them to the wrong level at power-up.
- **Programming access**: always bring out a programming/debug header or pads (UART + boot + reset, SWD, UPDI, or USB bootloader) and a place to measure rails.
- **Unused inputs** must not float: tie to a rail or set as output / pull in firmware, and add the external pull where the datasheet says.
- **LED**: R = (Vsupply - Vf) / I, with 1 to 5 mA enough for indicator LEDs. Check the MCU pin can source that current.
- **Analog input divider**: keep source impedance under what the ADC datasheet recommends (often 10 kohm or less) or add a capacitor at the pin; check the divider cannot exceed the ADC input maximum when the battery is full.

## 6. Batteries and charging

- Use a dedicated charger IC with the correct chemistry profile, plus protection against over-charge, over-discharge and short circuit (a protection IC or a cell with a built-in protection circuit). A bare cell connected to a circuit is a fire risk.
- Li-ion / LiPo: 3.0 to 4.2 V per cell, charge between 0 and 45 C only (add a thermistor if the product may be used cold), do not charge faster than the cell datasheet allows (typically 0.5 C to 1 C), keep away from heat, leave swelling room.
- Estimate battery life: average current I_avg = sum(I_state x time_fraction); life (h) = capacity (mAh) x 0.8 / I_avg (the 0.8 covers aging, temperature and cut-off). Sleep currents dominate: confirm the regulator quiescent current and leakage of every part in sleep.
- Primary cells (alkaline, coin cell) have high internal resistance: a coin cell cannot supply a Wi-Fi burst without a large capacitor or a different cell.
- A product with a Li-ion cell that is shipped or sold needs transport and safety certification (UN 38.3, IEC 62133) at the cell/pack level: use certified cells and say so in the report.

## 7. Motors, relays, loads

- Inductive loads need a flyback diode (relays, solenoids) or a driver with built-in clamp; a motor needs a driver IC or an H-bridge rated for stall current.
- Switch low-side loads with a logic-level N-MOSFET whose Rds(on) is specified at your gate voltage; add a gate resistor (100 ohm) and a pull-down (100 kohm).
- Current sensing: a shunt resistor with an amplifier, sized so full-scale current gives a usable signal at acceptable dissipation (P = I^2 R).
- Servos and motors cause supply dips: give them their own regulator or bulk capacitor, and keep their return current away from sensitive grounds.

## 8. Design review checklist

Go through every item and write the result:

- [ ] Every pin of every part is connected or deliberately no-connect; no floating inputs.
- [ ] Every supply pin has decoupling; rails have bulk capacitance.
- [ ] Supply voltage within every part's recommended range at min and max battery voltage.
- [ ] Logic levels compatible across all connections.
- [ ] Reset, boot and strapping pins are in the correct state at power-up.
- [ ] Pull-ups on I2C (one set); CS lines handled.
- [ ] Programming/debug access present and tested for pin order.
- [ ] Regulator current, dropout and thermal margin checked.
- [ ] Reverse polarity, ESD and overcurrent considered on external connectors.
- [ ] Battery protection and charger present; charge temperature limits handled.
- [ ] LED and base/gate resistors computed.
- [ ] Footprints verified against the datasheet land patterns.
- [ ] All parts obtainable; alternates for scarce ones.
- [ ] Test points for rails, reset, and serial.

## 9. Calculations (show formulas and inputs in the report)

- Divider: Vout = Vin R2 / (R1 + R2); with 1% resistors the worst-case ratio error is about 2%.
- LED resistor, I2C pull-up and rise time, regulator dissipation: formulas above.
- Trace width, IPC-2221 external: I = 0.048 x dT^0.44 x A^0.725 with A in square mils, dT in C, I in amps; width = A / (1.378 mil x copper ounces); for internal layers use 0.024. Example: 1 A with a 10 C rise on 1 oz external copper needs about 0.3 mm (12 mil). Use wider tracks for margin.
- Battery average current and life: see section 6.
- RC filter cutoff: fc = 1 / (2 pi R C). Time constant tau = R C.
- Ripple / decoupling: charge needed for a current burst dI over time dt: C >= I x dt / dV.

For circuit simulation with ngspice, write the SPICE deck for the block under test with real or datasheet-derived models, run it in batch, and compare the key number with the hand calculation. Where no model exists, rely on the calculation and flag the block "calculated, not simulated".

## 10. BOM rules

Columns: reference(s), quantity, value, package/footprint, manufacturer, MPN, supplier link or SKU, datasheet link, notes (verified / unverified, alternates). Group identical parts. Passives: 1% resistors, X7R/X5R capacitors with a voltage rating at least 2x the rail (ceramic capacitance drops with DC bias, so derate), and keep a small set of values to lower cost. Flag any part that is a single source, end-of-life or long lead time.
