"""Worked example: battery-powered I2C temperature node (ATtiny1614 + LM75B + MCP1700 LDO).

Run:  python3 build_netlist.py   ->  netlist.json, power.json
Then: forge.py erc netlist.json ; forge.py bom netlist.json --out bom.csv ; forge.py power power.json

The pin tables below are written from memory for demonstration and are deliberately marked verified=False, so the checker
reports them (E15). In a real design every pin table comes from the datasheet (search for it) and is then marked verified.
The numbers in the power model (quiescent current, dropout, active/sleep currents, duty cycles) are illustrative assumptions
too, not datasheet values: replace each with the datasheet figure and say where it came from before trusting the battery life.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from forgelib.netlist import Circuit  # noqa: E402

here = os.path.dirname(os.path.abspath(__file__))
c = Circuit("temp_node")
c.ground("GND")
c.rail("VBAT", (3.0, 4.2))
c.rail("3V3", 3.3)

# MCU: ATtiny1614, SOIC-14
c.part("U1", "ATtiny1614", "SOIC-14", mpn="ATTINY1614-SSNR", mfr="Microchip", group="mcu", supply=(1.8, 5.5), pins=[
    ("1", "VCC", "pwr_in"), ("2", "PA4", "io"), ("3", "PA5", "io"), ("4", "PA6", "io"), ("5", "PA7", "io"),
    ("6", "PB3", "io"), ("7", "PB2", "io"), ("8", "SDA", "io"), ("9", "SCL", "io"), ("10", "UPDI", "io"),
    ("11", "PA1", "io"), ("12", "PA2", "io"), ("13", "LEDPIN", "io"), ("14", "GND", "gnd")])
# temperature sensor: LM75B, SOIC-8
c.part("U2", "LM75BD", "SOIC-8", mpn="LM75BD,118", mfr="NXP", group="sensor", supply=(2.8, 5.5), pins=[
    ("1", "SDA", "io"), ("2", "SCL", "in"), ("3", "OS", "oc"), ("4", "GND", "gnd"), ("5", "A2", "in"),
    ("6", "A1", "in"), ("7", "A0", "in"), ("8", "VCC", "pwr_in")])
# LDO: MCP1700-3302E/TT, SOT-23
c.part("U3", "MCP1700-3302E", "SOT-23", mpn="MCP1700T-3302E/TT", mfr="Microchip", group="power", supply=(2.3, 6.0), pins=[
    ("1", "GND", "gnd"), ("2", "VOUT", "pwr_out"), ("3", "VIN", "pwr_in")])
c.header("J1", ["BAT+", "BAT-"], value="battery lead header", footprint="PinHeader_1x02_P2.54mm", types=["pwr_out", "gnd"], group="power")
c.header("J2", ["UPDI", "3V3", "GND"], value="UPDI header", footprint="PinHeader_1x03_P2.54mm", group="prog")
c.C("C1", "1uF"); c.C("C2", "2.2uF"); c.C("C3", "100nF"); c.C("C4", "100nF")
c.R("R1", "4.7k"); c.R("R2", "4.7k"); c.R("R3", "1k")
c.LED("LED1", "green")

c.connect("VBAT", "J1.BAT+", "U3.VIN", "C1.1")
c.connect("3V3", "U3.VOUT", "C2.1", "U1.VCC", "C3.1", "U2.VCC", "C4.1", "R1.1", "R2.1", "J2.3V3")
c.connect("GND", "J1.BAT-", "U3.GND", "C1.2", "C2.2", "C3.2", "C4.2", "U1.GND", "U2.GND", "U2.A0", "U2.A1", "U2.A2", "LED1.K", "J2.GND")
c.connect("SDA", "U1.SDA", "U2.SDA", "R1.2")
c.connect("SCL", "U1.SCL", "U2.SCL", "R2.2")
c.connect("UPDI", "U1.UPDI", "J2.UPDI")
c.connect("LED_DRV", "U1.LEDPIN", "R3.1")
c.connect("LED_A", "R3.2", "LED1.A")
c.no_connect("U2.OS", "U1.PA4", "U1.PA5", "U1.PA6", "U1.PA7", "U1.PB3", "U1.PB2", "U1.PA1", "U1.PA2")
c.save(os.path.join(here, "netlist.json"))

power = {
    "ambient_C": 25,
    "battery": {"net": "VBAT", "capacity_mAh": 1000, "v_min": 3.0, "v_nom": 3.7, "v_max": 4.2, "derate": 0.8},
    "regulators": [{"name": "U3", "kind": "ldo", "vin_net": "VBAT", "net": "3V3", "vout": 3.3, "iq_uA": 1.6,
                    "imax_mA": 250, "dropout_mV": 250, "theta_ja": 212}],
    "loads": [
        {"name": "MCU (ATtiny1614)", "net": "3V3", "states": {"active": {"mA": 1.5, "duty": 0.003}, "sleep": {"uA": 1.0, "duty": 0.997}}},
        {"name": "Sensor (LM75B)", "net": "3V3", "states": {"convert": {"mA": 0.25, "duty": 0.003}, "shutdown": {"uA": 0.2, "duty": 0.997}}},
        {"name": "Status LED", "net": "3V3", "states": {"blink": {"mA": 1.5, "duty": 0.0005}}},
    ],
}
with open(os.path.join(here, "power.json"), "w") as f:
    json.dump(power, f, indent=1)
print("wrote netlist.json and power.json in", here)
