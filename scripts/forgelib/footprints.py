"""Land patterns (pads, courtyard, height) for common packages.

Three sources, in this order (see get()):
  1. the designer's own pads (board.json "custom_footprints"), taken from the part's datasheet;
  2. KiCad's official pads, read from KiCad's own library files and bundled in assets/footprints/kicad_subset.json
     (a 2020 snapshot, KiCad 5 era: see assets/footprints/NOTICE.md), when the footprint is named as in KiCad ('Package_SO:SOIC-8_3.9x4.9mm_P1.27mm');
  3. GENERATED patterns for the short names used in this skill ('R_0603', 'SOIC-14', 'SOT-23'), written from KiCad-style dimensions.
     Each one is compared with the KiCad snapshot and the difference is reported (Footprint.xcheck, `forge.py pcb footprints`).
None of these is the manufacturer's drawing. Every export names the KiCad library footprint (Footprint.kicad) so KiCad's current pads can
be pulled in with "Update Footprints from Library". Before ordering boards, check each footprint against the part's datasheet land pattern
(references/pcb.md, section 3). For a package that is not listed, give the land pattern yourself: board.json -> "custom_footprints" (see custom()).

Coordinates: millimetres, footprint frame, Y UP, X right. (KiCad's library files use Y down; the tables below are written
in that convention and flipped on creation, so pin 1 appears top-left like the usual datasheet picture.)
Rotation is counter-clockwise in multiples of 90 degrees.
"""
import re

SOURCE = "generated land pattern (not a manufacturer drawing): verify against the datasheet / KiCad library"


def _pad(num, x, y, w, h, shape="rect", drill=0.0):
    """x, y given in the Y-DOWN library convention; stored Y-up."""
    return {"num": str(num), "x": float(x), "y": -float(y), "w": float(w), "h": float(h), "shape": shape, "drill": float(drill)}


def rot_pt(x, y, rot):
    r = int(round(rot)) % 360
    if r == 0:
        return x, y
    if r == 90:
        return -y, x
    if r == 180:
        return -x, -y
    if r == 270:
        return y, -x
    raise ValueError("rotation must be a multiple of 90 degrees, got %r" % rot)


class Footprint:
    def __init__(self, name, pads, height=1.0, kicad="", polar=False, court_margin=0.25, court=None, source=SOURCE, kind="ic", origin="generated"):
        self.name = name
        self.pads = pads
        self.height = float(height)
        self.kicad = kicad or name
        self.polar = polar
        self.source = source
        self.kind = kind
        self.origin = origin        # "generated" | "library" (KiCad's own pads, bundled snapshot) | "custom" (the designer's)
        self.xcheck = None          # {"library", "max_pad_diff_mm", "snapshot"} when a KiCad library copy of this package was compared
        if court is None:
            xs0 = min(p["x"] - p["w"] / 2 for p in pads)
            xs1 = max(p["x"] + p["w"] / 2 for p in pads)
            ys0 = min(p["y"] - p["h"] / 2 for p in pads)
            ys1 = max(p["y"] + p["h"] / 2 for p in pads)
            court = (xs0 - court_margin, ys0 - court_margin, xs1 + court_margin, ys1 + court_margin)
        self.court = tuple(float(v) for v in court)

    def pads_at(self, x, y, rot):
        out = []
        swap = int(round(rot)) % 180 == 90
        for p in self.pads:
            dx, dy = rot_pt(p["x"], p["y"], rot)
            q = dict(p)
            q["x"], q["y"] = x + dx, y + dy
            if swap:
                q["w"], q["h"] = p["h"], p["w"]
            q["thru"] = p["drill"] > 0
            out.append(q)
        return out

    def court_at(self, x, y, rot):
        xs, ys = [], []
        for cx, cy in ((self.court[0], self.court[1]), (self.court[2], self.court[1]), (self.court[2], self.court[3]), (self.court[0], self.court[3])):
            dx, dy = rot_pt(cx, cy, rot)
            xs.append(x + dx)
            ys.append(y + dy)
        return (min(xs), min(ys), max(xs), max(ys))

    def pad_bbox(self):
        return (min(p["x"] - p["w"] / 2 for p in self.pads), min(p["y"] - p["h"] / 2 for p in self.pads),
                max(p["x"] + p["w"] / 2 for p in self.pads), max(p["y"] + p["h"] / 2 for p in self.pads))

    def to_dict(self):
        return {"name": self.name, "pads": self.pads, "court": list(self.court), "height": self.height, "kicad": self.kicad}

    def check_text(self):
        """Where the pads come from and, for a generated pattern, how it compares with the bundled KiCad snapshot."""
        if self.origin == "library":
            return "KiCad library pads"
        if self.origin == "custom":
            return "the designer's own pads"
        if self.xcheck is None:
            return "generated, no KiCad copy to compare with"
        d = self.xcheck["max_pad_diff_mm"]
        if d >= 90:
            return "generated; pad numbers or count DIFFER from KiCad's %s" % self.xcheck["library"]
        return "generated; largest pad difference from the KiCad snapshot %.2f mm" % d

    def differs(self, limit=0.1):
        """True when a generated pattern differs from the KiCad snapshot by more than `limit` mm (or has other pad numbers)."""
        return self.origin == "generated" and self.xcheck is not None and self.xcheck["max_pad_diff_mm"] > limit


# ---- tables (Y-down library convention) ----------------------------------------------------------------------
# chip: (pad_w along X, pad_h along Y, centre offset x, height_R, height_C)
_CHIP_R = {"0402": (0.59, 0.64, 0.51, 0.35), "0603": (0.80, 0.95, 0.825, 0.45), "0805": (1.025, 1.40, 0.9125, 0.55),
           "1206": (1.25, 1.75, 1.40, 0.55)}
_CHIP_C = {"0402": (0.59, 0.64, 0.48, 0.5), "0603": (0.90, 0.95, 0.775, 0.9), "0805": (1.00, 1.45, 0.95, 1.3),
           "1206": (1.05, 1.75, 1.475, 1.6)}
_CHIP_LED = {"0603": (0.875, 0.95, 0.7875, 0.6), "0805": (0.975, 1.40, 0.9375, 0.8)}
_METRIC = {"0402": "1005", "0603": "1608", "0805": "2012", "1206": "3216"}


def _chip(prefix, size, table, lib):
    pw, ph, cx, h = table[size]
    name = "%s_%s" % (prefix, size)
    return Footprint(name, [_pad(1, -cx, 0, pw, ph), _pad(2, cx, 0, pw, ph)], height=h,
                     kicad="%s:%s_%s_%sMetric" % (lib, prefix, size, _METRIC[size]), polar=(prefix == "LED"), kind=prefix.lower())


def _sot23(n):
    if n == 3:
        pads = [_pad(1, -0.9375, -0.95, 1.475, 0.6), _pad(2, -0.9375, 0.95, 1.475, 0.6), _pad(3, 0.9375, 0, 1.475, 0.6)]
        return Footprint("SOT-23", pads, height=1.2, kicad="Package_TO_SOT_SMD:SOT-23", polar=True)
    if n == 5:
        pads = [_pad(1, -1.1375, -0.95, 1.325, 0.6), _pad(2, -1.1375, 0, 1.325, 0.6), _pad(3, -1.1375, 0.95, 1.325, 0.6),
                _pad(4, 1.1375, 0.95, 1.325, 0.6), _pad(5, 1.1375, -0.95, 1.325, 0.6)]
        return Footprint("SOT-23-5", pads, height=1.2, kicad="Package_TO_SOT_SMD:SOT-23-5", polar=True)
    pads = [_pad(1, -1.1375, -0.95, 1.325, 0.6), _pad(2, -1.1375, 0, 1.325, 0.6), _pad(3, -1.1375, 0.95, 1.325, 0.6),
            _pad(4, 1.1375, 0.95, 1.325, 0.6), _pad(5, 1.1375, 0, 1.325, 0.6), _pad(6, 1.1375, -0.95, 1.325, 0.6)]
    return Footprint("SOT-23-6", pads, height=1.2, kicad="Package_TO_SOT_SMD:SOT-23-6", polar=True)


_SOIC_KICAD = {8: "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", 14: "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", 16: "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"}


def _soic(n):
    if n not in _SOIC_KICAD:
        raise KeyError("SOIC-%d is not in the generator (have 8, 14, 16): give the land pattern in custom_footprints" % n)
    half = n // 2
    pitch = 1.27
    pads = []
    for i in range(half):
        y = (i - (half - 1) / 2.0) * pitch
        pads.append(_pad(i + 1, -2.475, y, 1.975, 0.6))
        pads.append(_pad(n - i, 2.475, y, 1.975, 0.6))
    pads.sort(key=lambda p: int(p["num"]))
    return Footprint("SOIC-%d" % n, pads, height=1.75, kicad=_SOIC_KICAD[n], polar=True)


def _header(rows, n):
    pads = []
    for c in range(n):
        for r in range(rows):
            num = c * rows + r + 1
            pads.append(_pad(num, r * 2.54, c * 2.54, 1.7, 1.7, "rect" if num == 1 else "oval", drill=1.0))
    return Footprint("PinHeader_%dx%02d_P2.54mm" % (rows, n), pads, height=8.5, polar=True, court_margin=0.35,
                     kicad="Connector_PinHeader_2.54mm:PinHeader_%dx%02d_P2.54mm_Vertical" % (rows, n), kind="conn")


def _dip(n):
    if n % 2 or n < 4 or n > 40:
        raise KeyError("DIP-%d not supported" % n)
    half = n // 2
    pads = []
    for i in range(half):
        pads.append(_pad(i + 1, 0, i * 2.54, 1.6, 1.6, "rect" if i == 0 else "oval", drill=0.8))
        pads.append(_pad(n - i, 7.62, i * 2.54, 1.6, 1.6, "oval", drill=0.8))
    pads.sort(key=lambda p: int(p["num"]))
    return Footprint("DIP-%d" % n, pads, height=4.5, polar=True, court_margin=0.5, kicad="Package_DIP:DIP-%d_W7.62mm" % n)



def _axial(pitch):
    return Footprint("R_Axial_P%.2fmm" % pitch, [_pad(1, -pitch / 2, 0, 1.6, 1.6, "rect", drill=0.8), _pad(2, pitch / 2, 0, 1.6, 1.6, "oval", drill=0.8)],
                     height=2.5, kicad="Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P%.2fmm_Horizontal" % pitch, court_margin=0.5, kind="res")


def _radial(d, pitch):
    return Footprint("CP_Radial_D%.1fmm_P%.2fmm" % (d, pitch),
                     [_pad(1, -pitch / 2, 0, 1.6, 1.6, "rect", drill=0.8), _pad(2, pitch / 2, 0, 1.6, 1.6, "oval", drill=0.8)],
                     height=d * 1.6, kicad="Capacitor_THT:CP_Radial_D%.1fmm_P%.2fmm" % (d, pitch), polar=True, kind="cap",
                     court=(-d / 2 - 0.25, -d / 2 - 0.25, d / 2 + 0.25, d / 2 + 0.25))


def _to220():
    pads = [_pad(1, 0, 0, 1.905, 2.0, "rect", drill=1.1), _pad(2, 2.54, 0, 1.905, 2.0, "oval", drill=1.1), _pad(3, 5.08, 0, 1.905, 2.0, "oval", drill=1.1)]
    return Footprint("TO-220-3_Vertical", pads, height=15.0, kicad="Package_TO_SOT_THT:TO-220-3_Vertical", polar=True,
                     court=(-1.6, -3.3, 6.7, 2.0))


def _do41():
    return Footprint("D_DO-41_P10.16mm", [_pad(1, -5.08, 0, 2.2, 2.2, "rect", drill=1.1), _pad(2, 5.08, 0, 2.2, 2.2, "oval", drill=1.1)],
                     height=3.0, kicad="Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal", polar=True, court_margin=0.5, kind="diode")


def _terminal(n, pitch=5.08):
    pads = [_pad(i + 1, i * pitch, 0, 2.6, 2.6, "rect" if i == 0 else "oval", drill=1.3) for i in range(n)]
    return Footprint("TerminalBlock_%.2fmm_1x%02d" % (pitch, n), pads, height=10.0, polar=True, court_margin=0.5, kind="conn",
                     kicad="TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-%d-%.2f_1x%02d_P%.2fmm_Horizontal" % (n, pitch, n, pitch),
                     court=(-pitch / 2 - 0.5, -3.5, (n - 1) * pitch + pitch / 2 + 0.5, 4.0))


def _testpoint(d):
    return Footprint("TP_D%.1fmm" % d, [_pad(1, 0, 0, d, d, "circle")], height=0.1, kicad="TestPoint:TestPoint_Pad_D%.1fmm" % d,
                     court_margin=0.3, kind="tp")


def normalize(name):
    """Map KiCad-style names to the short names used here ('Resistor_SMD:R_0603_1608Metric' -> 'R_0603')."""
    n = name.split(":")[-1]
    m = re.fullmatch(r"(R|C|LED)_(\d{4})_\d{4}Metric", n)
    if m:
        return "%s_%s" % (m.group(1), m.group(2))
    m = re.fullmatch(r"SOIC-(8|14|16)_3\.9x[\d.]+mm_P1\.27mm", n)       # only the 3.9 mm (150 mil) body; wider bodies keep their own name
    if m:
        return "SOIC-%s" % m.group(1)
    m = re.fullmatch(r"PinHeader_(\d)x(\d+)_P2\.54mm(_Vertical)?", n)
    if m:
        return "PinHeader_%sx%02d_P2.54mm" % (m.group(1), int(m.group(2)))
    m = re.fullmatch(r"DIP-(\d+)_W7\.62mm", n)
    if m:
        return "DIP-%s" % m.group(1)
    return n


def custom(name, d):
    """Footprint from a dict: {"pads": [{"num","x","y","w","h","shape","drill"}...] (Y UP), "court": [x0,y0,x1,y1] (optional),
    "height": mm, "kicad": "Lib:Name"}. Use it for any package the generator does not know, with dimensions from the datasheet."""
    pads = []
    for p in d["pads"]:
        pads.append({"num": str(p["num"]), "x": float(p["x"]), "y": float(p["y"]), "w": float(p["w"]), "h": float(p["h"]),
                     "shape": p.get("shape", "rect"), "drill": float(p.get("drill", 0.0))})
    return Footprint(name, pads, height=d.get("height", 1.0), kicad=d.get("kicad", name), polar=d.get("polar", True),
                     court=d.get("court"), source="custom land pattern supplied by the designer", origin="custom")


_CACHE = {}


def _generate(n):
    """Generated land pattern for the normalised short name, or None."""
    fp = None
    m = re.fullmatch(r"R_(\d{4})", n)
    if m and m.group(1) in _CHIP_R:
        fp = _chip("R", m.group(1), _CHIP_R, "Resistor_SMD")
    m = re.fullmatch(r"C_(\d{4})", n)
    if m and m.group(1) in _CHIP_C:
        fp = _chip("C", m.group(1), _CHIP_C, "Capacitor_SMD")
    m = re.fullmatch(r"LED_(\d{4})", n)
    if m and m.group(1) in _CHIP_LED:
        fp = _chip("LED", m.group(1), _CHIP_LED, "LED_SMD")
    if n == "D_SOD-123":
        fp = Footprint("D_SOD-123", [_pad(1, -1.635, 0, 0.91, 1.22), _pad(2, 1.635, 0, 0.91, 1.22)], height=1.1,
                       kicad="Diode_SMD:D_SOD-123", polar=True, kind="diode")
    if n in ("SOT-23", "SOT-23-3"):
        fp = _sot23(3)
    elif n == "SOT-23-5":
        fp = _sot23(5)
    elif n == "SOT-23-6":
        fp = _sot23(6)
    m = re.fullmatch(r"SOIC-(\d+)", n)
    if m:
        fp = _soic(int(m.group(1)))
    m = re.fullmatch(r"PinHeader_(\d)x(\d+)_P2\.54mm", n)
    if m and int(m.group(1)) in (1, 2):
        fp = _header(int(m.group(1)), int(m.group(2)))
    m = re.fullmatch(r"DIP-(\d+)", n)
    if m:
        fp = _dip(int(m.group(1)))
    m = re.fullmatch(r"TP_D([\d.]+)mm", n)
    if m:
        fp = _testpoint(float(m.group(1)))
    m = re.fullmatch(r"R_Axial_P([\d.]+)mm", n)
    if m:
        fp = _axial(float(m.group(1)))
    m = re.fullmatch(r"CP_Radial_D([\d.]+)mm_P([\d.]+)mm", n)
    if m:
        fp = _radial(float(m.group(1)), float(m.group(2)))
    if n == "TO-220-3_Vertical":
        fp = _to220()
    if n == "D_DO-41_P10.16mm":
        fp = _do41()
    m = re.fullmatch(r"TerminalBlock_([\d.]+)mm_1x(\d+)", n)
    if m:
        fp = _terminal(int(m.group(2)), float(m.group(1)))
    return fp


def get(name, customs=None):
    """Land pattern for a footprint name. Order:
    1. the designer's own (board.json custom_footprints);
    2. KiCad's official pads from the bundled subset, when the name is a KiCad library name ('Package_SO:SOIC-8_3.9x4.9mm_P1.27mm',
       'SOIC-16W_7.5x10.3mm_P1.27mm', 'R_0603_1608Metric'): the designer asked for that exact footprint;
    3. the generated pattern for the short names used here ('SOIC-14', 'R_0603', 'SOT-23'), cross-checked against the library copy
       (Footprint.xcheck);
    4. the library, for short names only it has ('TP_D2.0mm')."""
    customs = customs or {}
    if name in customs:
        return custom(name, customs[name])
    n = normalize(name)
    if n in customs:
        return custom(n, customs[n])
    if name in _CACHE:
        return _CACHE[name]
    from . import kicadlib
    fp = kicadlib.lookup_exact(name) if (":" in name or name != n) else None
    if fp is None:
        fp = _generate(n)
        ref = kicadlib.lookup_alias(n)
        if fp is not None and ref is not None:
            fp.xcheck = {"library": ref.kicad, "max_pad_diff_mm": kicadlib.deviation(fp.pads, ref.pads), "snapshot": kicadlib.snapshot_date()}
        elif fp is None:
            fp = ref or kicadlib.lookup_exact(name)
    if fp is None:
        raise KeyError("no land pattern for footprint %r. Built in: %s. Supply one in board.json 'custom_footprints' (from the datasheet)." % (name, ", ".join(available())))
    _CACHE[name] = fp
    return fp


def available():
    from . import kicadlib
    lib = kicadlib.names()
    return (["%d KiCad-library footprints (python3 <skill>/scripts/forge.py pcb footprints --library)" % len(lib)] if lib else []) + (["R_%s" % s for s in _CHIP_R] + ["C_%s" % s for s in _CHIP_C] + ["LED_%s" % s for s in _CHIP_LED] +
            ["D_SOD-123", "SOT-23", "SOT-23-5", "SOT-23-6", "SOIC-8", "SOIC-14", "SOIC-16", "PinHeader_1xNN_P2.54mm",
             "PinHeader_2xNN_P2.54mm", "DIP-N (even N)", "TP_D1.5mm", "R_Axial_P10.16mm", "CP_Radial_D5.0mm_P2.00mm (also D6.3 P2.50, D8 P3.50)",
             "TO-220-3_Vertical", "D_DO-41_P10.16mm", "TerminalBlock_5.08mm_1xNN"])
