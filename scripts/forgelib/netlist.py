"""Circuit description: parts with typed pins + named nets. Written from Python, stored as JSON, and read by
erc / bom / power / the PCB tools. No KiCad needed.

    from forgelib.netlist import Circuit
    c = Circuit("node")
    c.ground("GND"); c.rail("3V3", 3.3); c.rail("VBAT", (3.0, 4.2))
    u1 = c.part("U1", "ATtiny1614", "SOIC-14", pins=[("1", "VCC", "pwr_in"), ("14", "GND", "gnd"), ...], supply=(1.8, 5.5))
    c.C("C1", "100nF"); c.R("R1", "4.7k")
    c.connect("3V3", "U1.VCC", "C1.1", "R1.1")      # "REF.pinname" or "REF.pinnumber"; a name shared by several pins connects all
    c.save("netlist.json")

Pin types: in, out, io, pwr_in, pwr_out (a source: battery +, regulator output, USB VBUS), gnd, passive, oc (open drain/collector),
tri, nc.  Footprint names are those of forgelib.footprints (or any KiCad library id for netlist export).
"""
import json
import re

PIN_TYPES = ("in", "out", "io", "pwr_in", "pwr_out", "gnd", "passive", "oc", "tri", "nc")


class Circuit:
    def __init__(self, name="circuit"):
        self.name = name
        self.parts = {}
        self.nets = {}
        self.rails = {}
        self.nc = set()

    # ---- rails -----------------------------------------------------------------------
    def ground(self, net="GND"):
        self.rails[net] = {"vmin": 0.0, "vmax": 0.0, "ground": True}

    def rail(self, net, v):
        lo, hi = (v, v) if isinstance(v, (int, float)) else v
        self.rails[net] = {"vmin": float(lo), "vmax": float(hi), "ground": False}

    # ---- parts -----------------------------------------------------------------------
    def part(self, ref, value, footprint, pins=None, mpn="", mfr="", datasheet="", verified=False, supply=None,
             group="", kind="", external=False, notes="", alt=""):
        if ref in self.parts:
            raise ValueError("duplicate reference %s" % ref)
        pd = {}
        for p in (pins or []):
            num, name, typ = (str(p[0]), p[1], p[2]) if not isinstance(p, dict) else (str(p["num"]), p["name"], p["type"])
            if typ not in PIN_TYPES:
                raise ValueError("%s pin %s: unknown type %r (use %s)" % (ref, num, typ, ", ".join(PIN_TYPES)))
            if num in pd:
                raise ValueError("%s: pin number %s listed twice" % (ref, num))
            pd[num] = {"name": name, "type": typ}
        self.parts[ref] = {"value": str(value), "footprint": footprint, "mpn": mpn, "mfr": mfr, "datasheet": datasheet,
                           "verified": bool(verified), "supply": list(supply) if supply else None, "group": group,
                           "kind": kind, "external": bool(external), "notes": notes, "alt": alt, "pins": pd}
        return ref

    def R(self, ref, value, footprint="R_0603", **kw):
        return self.part(ref, value, footprint, [("1", "1", "passive"), ("2", "2", "passive")], kind="res", verified=True, **kw)

    def C(self, ref, value, footprint="C_0603", **kw):
        return self.part(ref, value, footprint, [("1", "1", "passive"), ("2", "2", "passive")], kind="cap", verified=True, **kw)

    def LED(self, ref, value="LED", footprint="LED_0603", **kw):
        # KiCad convention: pad 1 = cathode, pad 2 = anode
        return self.part(ref, value, footprint, [("1", "K", "passive"), ("2", "A", "passive")], kind="led", verified=True, **kw)

    def diode(self, ref, value, footprint="D_SOD-123", **kw):
        return self.part(ref, value, footprint, [("1", "K", "passive"), ("2", "A", "passive")], kind="diode", **kw)

    def header(self, ref, names, value=None, footprint=None, types=None, external=False, **kw):
        """Pin header / connector: names is a list of signal names, pin 1 first. types default to 'passive'."""
        n = len(names)
        types = types or ["passive"] * n
        return self.part(ref, value or "Header_1x%d" % n, footprint or "PinHeader_1x%02d_P2.54mm" % n,
                         [(str(i + 1), nm, t) for i, (nm, t) in enumerate(zip(names, types))], kind="conn",
                         external=external, verified=True, **kw)

    # ---- connectivity -------------------------------------------------------------------
    def _resolve(self, token):
        ref, _, pin = token.partition(".")
        if ref not in self.parts or not pin:
            raise ValueError("unknown pin reference %r (expected REF.pin, parts: %s)" % (token, ", ".join(self.parts)))
        pins = self.parts[ref]["pins"]
        if pin in pins:
            return [ref + "." + pin]
        hits = [n for n, d in pins.items() if d["name"].lower() == pin.lower()]
        if not hits:
            raise ValueError("%s has no pin %r (pins: %s)" % (ref, pin, ", ".join("%s=%s" % (n, d["name"]) for n, d in pins.items())))
        return [ref + "." + n for n in hits]

    def connect(self, net, *tokens):
        for t in tokens:
            for pin in self._resolve(t):
                for other, members in self.nets.items():
                    if pin in members and other != net:
                        raise ValueError("%s is already on net %s, cannot also be on %s" % (pin, other, net))
                if pin in self.nc:
                    raise ValueError("%s was marked no-connect" % pin)
                self.nets.setdefault(net, [])
                if pin not in self.nets[net]:
                    self.nets[net].append(pin)

    def no_connect(self, *tokens):
        for t in tokens:
            for pin in self._resolve(t):
                self.nc.add(pin)

    # ---- io ------------------------------------------------------------------------------
    def to_dict(self):
        return {"name": self.name, "rails": self.rails, "parts": self.parts, "nets": self.nets, "nc": sorted(self.nc)}

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=1)
        return path


def load(path):
    with open(path) as f:
        d = json.load(f)
    for k in ("parts", "nets"):
        if k not in d:
            raise ValueError("%s is not a netlist (missing %r)" % (path, k))
    d.setdefault("rails", {})
    d.setdefault("nc", [])
    return d


def pin_net_map(nl):
    return {pin: net for net, pins in nl["nets"].items() for pin in pins}


# ---- KiCad netlist export (.net) so a KiCad user can pull in REAL library footprints ------------------
KICAD_FOOTPRINT = {
    "R_0402": "Resistor_SMD:R_0402_1005Metric", "R_0603": "Resistor_SMD:R_0603_1608Metric",
    "R_0805": "Resistor_SMD:R_0805_2012Metric", "R_1206": "Resistor_SMD:R_1206_3216Metric",
    "C_0402": "Capacitor_SMD:C_0402_1005Metric", "C_0603": "Capacitor_SMD:C_0603_1608Metric",
    "C_0805": "Capacitor_SMD:C_0805_2012Metric", "C_1206": "Capacitor_SMD:C_1206_3216Metric",
    "LED_0603": "LED_SMD:LED_0603_1608Metric", "LED_0805": "LED_SMD:LED_0805_2012Metric",
    "D_SOD-123": "Diode_SMD:D_SOD-123", "SOT-23": "Package_TO_SOT_SMD:SOT-23", "SOT-23-5": "Package_TO_SOT_SMD:SOT-23-5",
    "SOT-23-6": "Package_TO_SOT_SMD:SOT-23-6", "SOIC-8": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    "SOIC-14": "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", "SOIC-16": "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm",
}


def kicad_footprint_id(fp):
    m = re.fullmatch(r"PinHeader_(1|2)x(\d+)_P2\.54mm", fp)
    if m:
        return "Connector_PinHeader_2.54mm:PinHeader_%sx%02d_P2.54mm_Vertical" % (m.group(1), int(m.group(2)))
    return KICAD_FOOTPRINT.get(fp, fp)


def export_kicad_net(nl, path):
    def q(s):
        return '"%s"' % str(s).replace('"', "'")
    lines = ["(export (version \"E\")", "  (design (source %s) (tool \"device-forge\"))" % q(nl.get("name", "circuit")), "  (components"]
    for ref, p in sorted(nl["parts"].items()):
        lines.append("    (comp (ref %s) (value %s) (footprint %s))" % (q(ref), q(p["value"]), q(kicad_footprint_id(p["footprint"]))))
    lines.append("  )")
    lines.append("  (nets")
    for i, (net, pins) in enumerate(sorted(nl["nets"].items()), 1):
        lines.append("    (net (code %s) (name %s)" % (q(i), q(net)))
        for pin in pins:
            ref, _, num = pin.partition(".")
            lines.append("      (node (ref %s) (pin %s))" % (q(ref), q(num)))
        lines.append("    )")
    lines += ["  )", ")"]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return path
