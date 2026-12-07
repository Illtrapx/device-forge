### Bench sensor mount

The reference simulation applies an assumed 10 N end load to a 72 × 21 × 5 mm arm and predicts a tip displacement of **0.0813 mm**. That leaves about 0.019 mm of margin against an assumed 0.10 mm displacement target. The two through-holes allow the prototype sensor to be moved between mounting positions.

### Mechanical assumptions and cross-check

The model fixes the full 21 × 5 mm root face and distributes a downward load over the flat end face. It uses the Device Forge handbook defaults for 6061-T6 aluminium, with an assumed elastic modulus of 68.9 GPa, Poisson ratio of 0.33 and density of 2,700 kg/m³.

For a solid rectangular cantilever, the hand calculation gives 4PL³/(Ebh³) = **0.08255 mm** using P = 10 N, L = 72 mm, b = 21 mm and h = 5 mm. This reference omits the holes, rounded end and three-dimensional clamp effects. The simulated tip displacement differs by about 1.5%. A second simulation with `--h-scale 0.85` increased the mesh from 11,138 to 15,497 tetrahedra. Tip displacement changed from 0.08128 to 0.08131 mm (0.033%) and peak stress from 8.62 to 8.96 MPa. The 0.70 mesh scale exceeded the 110,000-degree-of-freedom limit before solving. Treat stress close to the clamp as mesh-sensitive.

### Signal conditioning

The schematic uses generic parts and assumed connector pin assignments. The circuit models a 1 kΩ series resistor and a 1 µF shunt capacitor feeding a high-impedance input. Hand calculation gives a 1 ms time constant and 159.15 Hz cutoff. The ngspice AC sweep found **159.155 Hz**. In the transient simulation, a 1 V input step reached **0.6321 V** at 1 ms, consistent with 1 − exp(−1).

### Source record and next measurements

- The mechanical model uses the [Device Forge material table](https://github.com/oppachan-art/device-forge/blob/cc7951448af5d93fd3b29ccc0faa40baeeea447a/scripts/forgelib/data/materials.json). Verify the alloy and temper against the stock certificate.
- The filter calculation uses the [RC test deck](https://github.com/oppachan-art/device-forge/blob/cc7951448af5d93fd3b29ccc0faa40baeeea447a/assets/spice/rc_lowpass.cir). The circuit assumes ideal components, a low-impedance source and negligible load current.
- Test the actual clamped arm with a 10 N load and a dial indicator. Measure the filter cutoff with the sensor and receiving electronics connected. Check connector protection before use outside the bench.
