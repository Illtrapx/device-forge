# Final reports

For a completed design build one HTML file and one PDF from the same final model and research record. Work from a clean output folder for the chosen design revision. If a simulation fails, record its failure and remedial work. When delivering a partial design, identify the missing validation in both reports.

For a worked example, use the model, netlist and notes in `examples/sensor_arm/` with the bundled `assets/spice/rc_lowpass.cir` deck.

1. Save the full narrative and each research or iteration report as Markdown. Include the original brief, sources, specifications, supplied and assumed dimensions, concept choices, materials, loads, boundary conditions, hand checks with units, numerical convergence, electrical validation, limitations and a prototype test plan. Distinguish measured, simulated, hand-calculated, assumed and datasheet values. Use source links for publications and parts. Pass every report as a separate `--notes` argument in reading order. Provide figures as PNG files with `--image`.
2. Run `eval DESIGN --render --out FINAL` with the accepted parameters. It saves the original STEP/STL, field plots, surface fields and result JSON together. For unanalysed geometry use a CAD-only design and explain why the case has no physics result. For a circuit, include its actual netlist and run `spice DECK --json MEASUREMENTS` for each simulated stage. Define units for each SPICE measurement and explain the relationship between each deck and the circuit.
3. Use the launcher for all commands. Build the report with:

   ```sh
   python3 <skill>/scripts/setup_runtime.py report FINAL --title "Device name" \
     --notes research.md --notes design-report.md --netlist elec/netlist.json \
     --spice filter.json --image pcb/top.png --out delivery
   ```

   Omit the electronics options when the design has no electronics. Extra figures and measured stages are repeatable. The offline layout uses local typefaces, grayscale figures, and numeric field legends. For source diagrams that distinguish traces by color, identify them with labels or line patterns and include the original figure with the design files. The report reads exported data and never reruns a submitted design.
4. Open the HTML locally, rotate the model and inspect each available field. Compare a few net labels with the checked netlist. The schematic uses repeated net names as electrical connections. Open the PDF to check diagrams and text. Deliver both reports and the final editable/manufacturing artifacts. The HTML also embeds the STEP/STL for offline download.

The runtime uses [Trimesh](https://github.com/mikedh/trimesh) to read the evaluated mesh and [markdown-it-py](https://github.com/executablebooks/markdown-it-py) to render research notes. HTML assets are embedded so the recipient can open the report offline. An installed browser provides [Chrome headless PDF printing](https://developer.chrome.com/docs/chromium/headless). The installer uses [uv environments](https://github.com/astral-sh/uv/blob/main/docs/pip/environments.md) when uv is available and falls back to pip.
