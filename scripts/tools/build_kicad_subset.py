"""Build assets/footprints/kicad_subset.json from a checkout of KiCad's footprint library.

Developer tool: users of the skill never need to run it. It is kept here so the data file can be rebuilt and audited.

    git clone --depth 1 https://github.com/KiCad/kicad-footprints /path/to/kicad-footprints
    python3 -I scripts/tools/build_kicad_subset.py --library /path/to/kicad-footprints --out assets/footprints/kicad_subset.json

The library checkout is untrusted input: this tool only reads the .kicad_mod text files (no code from the checkout is run).
Footprints the tool cannot represent (slotted drills, non-plated holes, custom pad shapes) are skipped and listed in the file's
_meta.skipped, with the reason. Heights are typical values (KiCad footprint files do not carry them) and are marked as such.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # python3 -I does not add the script folder
from forgelib import footprints, kicadlib  # noqa: E402


def _lib(lib, names, default=True):
    return [(lib, n, default) for n in names]


WANT = []
WANT += _lib("Resistor_SMD", ["R_0402_1005Metric", "R_0603_1608Metric", "R_0805_2012Metric", "R_1206_3216Metric", "R_1210_3225Metric", "R_2512_6332Metric"])
WANT += _lib("Resistor_THT", ["R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"])
WANT += _lib("Capacitor_SMD", ["C_0402_1005Metric", "C_0603_1608Metric", "C_0805_2012Metric", "C_1206_3216Metric", "C_1210_3225Metric",
                               "CP_Elec_4x5.4", "CP_Elec_5x5.4", "CP_Elec_6.3x5.4", "CP_Elec_6.3x7.7", "CP_Elec_8x10"])
WANT += _lib("Capacitor_THT", ["CP_Radial_D5.0mm_P2.00mm", "CP_Radial_D6.3mm_P2.50mm", "CP_Radial_D8.0mm_P3.50mm", "CP_Radial_D10.0mm_P5.00mm",
                               "C_Disc_D5.0mm_W2.5mm_P5.00mm"])
WANT += _lib("LED_SMD", ["LED_0603_1608Metric", "LED_0805_2012Metric", "LED_1206_3216Metric"])
WANT += _lib("LED_THT", ["LED_D3.0mm", "LED_D5.0mm"])
WANT += _lib("Diode_SMD", ["D_SOD-123", "D_SOD-323", "D_SMA", "D_SMB", "D_SMC"])
WANT += _lib("Diode_THT", ["D_DO-41_SOD81_P10.16mm_Horizontal", "D_DO-35_SOD27_P7.62mm_Horizontal"])
WANT += _lib("Inductor_SMD", ["L_0603_1608Metric", "L_0805_2012Metric", "L_1206_3216Metric", "L_1210_3225Metric", "L_Bourns_SRN6045TA"])
WANT += _lib("Fuse", ["Fuse_0603_1608Metric", "Fuse_1206_3216Metric"])
WANT += _lib("Package_TO_SOT_SMD", ["SOT-23", "SOT-23-5", "SOT-23-6", "SOT-23-8", "SOT-223", "SOT-223-3_TabPin2", "SOT-89-3", "SOT-323_SC-70",
                                    "SOT-363_SC-70-6", "TO-252-2", "TO-263-2"])
WANT += _lib("Package_TO_SOT_THT", ["TO-92_Inline", "TO-92_Inline_Wide", "TO-220-3_Vertical", "TO-220-3_Horizontal_TabDown"])
WANT += _lib("Package_SO", ["SOIC-8_3.9x4.9mm_P1.27mm", "SOIC-14_3.9x8.7mm_P1.27mm", "SOIC-16_3.9x9.9mm_P1.27mm"])
WANT += _lib("Package_SO", ["SOIC-16W_7.5x10.3mm_P1.27mm", "SOIC-20W_7.5x12.8mm_P1.27mm", "SOIC-28W_7.5x17.9mm_P1.27mm", "TSSOP-8_3x3mm_P0.65mm",
                            "TSSOP-14_4.4x5mm_P0.65mm", "TSSOP-16_4.4x5mm_P0.65mm", "TSSOP-20_4.4x6.5mm_P0.65mm", "TSSOP-24_4.4x7.8mm_P0.65mm",
                            "TSSOP-28_4.4x9.7mm_P0.65mm", "MSOP-8_3x3mm_P0.65mm", "MSOP-10_3x3mm_P0.5mm", "SSOP-16_5.3x6.2mm_P0.65mm",
                            "SSOP-20_5.3x7.2mm_P0.65mm", "SSOP-28_5.3x10.2mm_P0.65mm"], default=False)
# QFN / DFN: the exposed-pad size differs per part, so these are common choices: take the size from the datasheet.
WANT += _lib("Package_DFN_QFN", ["QFN-16-1EP_3x3mm_P0.5mm_EP1.7x1.7mm", "QFN-20-1EP_4x4mm_P0.5mm_EP2.6x2.6mm", "QFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm",
                                 "QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm", "QFN-48-1EP_7x7mm_P0.5mm_EP5.15x5.15mm", "DFN-8-1EP_3x3mm_P0.5mm_EP1.65x2.38mm"],
                default=False)
WANT += _lib("Package_QFP", ["TQFP-32_7x7mm_P0.8mm", "TQFP-44_10x10mm_P0.8mm", "TQFP-48_7x7mm_P0.5mm", "TQFP-64_10x10mm_P0.5mm", "LQFP-48_7x7mm_P0.5mm",
                             "LQFP-64_10x10mm_P0.5mm", "LQFP-100_14x14mm_P0.5mm"], default=False)
WANT += _lib("Package_DIP", ["DIP-8_W7.62mm", "DIP-14_W7.62mm", "DIP-16_W7.62mm", "DIP-18_W7.62mm", "DIP-20_W7.62mm", "DIP-28_W7.62mm"])
WANT += _lib("Package_DIP", ["DIP-40_W15.24mm"], default=False)
WANT += _lib("Package_LGA", ["Bosch_LGA-8_2.5x2.5mm_P0.65mm_ClockwisePinNumbering"], default=False)
WANT += _lib("Connector_PinHeader_2.54mm", ["PinHeader_1x%02d_P2.54mm_Vertical" % n for n in range(2, 11)] +
             ["PinHeader_2x%02d_P2.54mm_Vertical" % n for n in (2, 3, 4, 5, 7, 8, 10)])
WANT += _lib("Connector_PinSocket_2.54mm", ["PinSocket_1x%02d_P2.54mm_Vertical" % n for n in range(2, 9)], default=False)
WANT += _lib("Connector_JST", ["JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", "JST_PH_B3B-PH-K_1x03_P2.00mm_Vertical", "JST_PH_B4B-PH-K_1x04_P2.00mm_Vertical",
                               "JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal", "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical",
                               "JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical", "JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
                               "JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal", "JST_GH_SM04B-GHS-TB_1x04-1MP_P1.25mm_Horizontal"], default=False)
WANT += _lib("Connector_USB", ["USB_C_Receptacle_HRO_TYPE-C-31-M-12", "USB_Micro-B_Molex-105017-0001", "USB_Micro-B_Amphenol_10103594-0001LF_Horizontal",
                               "USB_A_Molex_105057_Vertical", "USB_Mini-B_Lumberg_2486_01_Horizontal"], default=False)
WANT += _lib("TerminalBlock", ["TerminalBlock_bornier-2_P5.08mm", "TerminalBlock_bornier-3_P5.08mm", "TerminalBlock_Altech_AK300-2_P5.00mm",
                               "TerminalBlock_Altech_AK300-3_P5.00mm"])
WANT += _lib("Crystal", ["Crystal_SMD_3215-2Pin_3.2x1.5mm", "Crystal_SMD_2520-4Pin_2.5x2.0mm", "Crystal_SMD_3225-4Pin_3.2x2.5mm",
                         "Crystal_SMD_5032-2Pin_5.0x3.2mm", "Crystal_SMD_HC49-SD", "Crystal_HC49-U_Vertical"], default=False)
WANT += _lib("RF_Module", ["ESP32-WROOM-32", "ESP32-WROOM-32U", "ESP-12E", "ESP-WROOM-02", "ESP-07"], default=False)
WANT += _lib("Button_Switch_SMD", ["SW_SPST_PTS645", "SW_SPST_B3U-1000P", "SW_SPDT_PCM12"], default=False)
WANT += _lib("Button_Switch_THT", ["SW_PUSH_6mm", "SW_PUSH_6mm_H5mm", "SW_PUSH_6mm_H9.5mm"], default=False)
WANT += _lib("Battery", ["BatteryHolder_Keystone_3034_1x20mm", "BatteryHolder_Keystone_1058_1x2032", "BatteryHolder_Keystone_2460_1xAA"], default=False)
WANT += _lib("Buzzer_Beeper", ["Buzzer_12x9.5RM7.6"], default=False)
WANT += _lib("TestPoint", ["TestPoint_Pad_D1.5mm", "TestPoint_Pad_D2.0mm", "TestPoint_Pad_1.0x1.0mm"])

# short names this skill's generated patterns use -> the library footprint that replaces them
EXTRA_ALIASES = {
    "SOT-23": ["SOT-23-3"],
    "TestPoint_Pad_D1.5mm": ["TP_D1.5mm"],
    "TestPoint_Pad_D2.0mm": ["TP_D2.0mm"],
    "D_DO-41_SOD81_P10.16mm_Horizontal": ["D_DO-41_P10.16mm"],
    "R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal": ["R_Axial_P10.16mm"],
    "TerminalBlock_bornier-2_P5.08mm": ["TerminalBlock_5.08mm_1x02"],
    "TerminalBlock_bornier-3_P5.08mm": ["TerminalBlock_5.08mm_1x03"],
}

# typical body height above the board in mm (first match wins). KiCad footprint files do not carry heights.
HEIGHTS = [
    (r"^R_(0402|0603)", 0.45), (r"^R_", 0.6), (r"^R_Axial", 2.5), (r"^C_0402", 0.5), (r"^C_0603", 0.9), (r"^C_0805", 1.3), (r"^C_1206", 1.6),
    (r"^C_1210", 1.8), (r"^C_Disc", 5.0), (r"^CP_Elec_.*x(5\.4|7\.7|10)$", None), (r"^CP_Radial_D5", 11.0), (r"^CP_Radial_D6\.3", 11.5),
    (r"^CP_Radial_D8", 12.0), (r"^CP_Radial_D10", 16.0), (r"^LED_0603", 0.6), (r"^LED_0805", 0.8), (r"^LED_1206", 1.0), (r"^LED_D3", 5.0),
    (r"^LED_D5", 8.6), (r"^D_SOD-323", 0.95), (r"^D_SOD-123", 1.1), (r"^D_SM[ABC]", 2.4), (r"^D_DO", 5.0), (r"^L_Bourns", 4.5), (r"^L_", 1.5),
    (r"^Fuse", 0.6), (r"^SOT-23", 1.1), (r"^SOT-(223|89)", 1.7), (r"^SOT-(323|363)", 1.0), (r"^TO-(252|263)", 2.5), (r"^TO-92", 5.0), (r"^TO-220", 10.0),
    (r"^SOIC-\d+W", 2.65), (r"^SOIC", 1.75), (r"^(TSSOP|MSOP)", 1.1), (r"^SSOP", 2.0), (r"^(QFN|DFN)", 0.9), (r"^(TQFP|LQFP)", 1.6), (r"^DIP", 4.6),
    (r"^Bosch_LGA", 0.95), (r"^Pin(Header|Socket)", 8.5), (r"^JST_PH_B", 6.0), (r"^JST_XH", 7.0), (r"^JST_(SH|GH)", 4.3), (r"^JST_PH_S", 5.7),
    (r"^USB_", 7.0), (r"^TerminalBlock", 10.5), (r"^Crystal_SMD_(3215|3225|2520)", 0.9), (r"^Crystal_SMD_5032", 1.2), (r"^Crystal_SMD_HC49", 3.5),
    (r"^Crystal_HC49", 13.5), (r"^ESP", 3.2), (r"^SW_SP", 3.5), (r"^SW_PUSH_6mm_H5", 5.0), (r"^SW_PUSH_6mm_H9", 9.5), (r"^SW_PUSH_6mm", 5.0),
    (r"^BatteryHolder", 5.0), (r"^Buzzer", 9.5), (r"^TestPoint", 0.1),
]


def _height(name, generated):
    if generated is not None:
        return generated.height
    m = re.match(r"^CP_Elec_([\d.]+)x([\d.]+)$", name)
    if m:
        return float(m.group(2))
    for pat, h in HEIGHTS:
        if h is not None and re.search(pat, name):
            return h
    return 2.0


def _kind(name):
    for pat, k in ((r"^R_", "r"), (r"^(C_|CP_)", "c"), (r"^LED_", "led"), (r"^D_", "diode"), (r"^L_", "l")):
        if re.match(pat, name):
            return k
    return "ic"


def _polar(name):
    return bool(re.match(r"^(LED_|D_|CP_)", name))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--library", required=True, help="folder holding the *.pretty folders (a checkout of KiCad's footprint library)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    def git(*args):
        try:
            return subprocess.run(["git", "-C", a.library] + list(args), capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    out, skipped, missing, compare = {}, {}, [], []
    for lib, name, default in WANT:
        path = os.path.join(a.library, lib + ".pretty", name + ".kicad_mod")
        full = "%s:%s" % (lib, name)
        if not os.path.exists(path):
            missing.append(full)
            continue
        with open(path, encoding="utf-8") as f:
            text = f.read()
        try:
            fp = kicadlib.parse_kicad_mod(text)
        except kicadlib.Unsupported as e:
            skipped[full] = str(e)
            continue
        entry = {"name": name, "pads": fp["pads"], "court": fp["court"], "kind": _kind(name), "polar": _polar(name), "attr": fp["attr"]}
        if fp["notes"]:
            entry["notes"] = fp["notes"]
        short = footprints.normalize(name)
        gen = footprints._generate(short)       # the generated pattern with the same short name, if there is one
        entry["height"] = _height(name, gen)
        if default:
            entry["default"] = True
            entry["aliases"] = sorted({short} | set(EXTRA_ALIASES.get(name, [])))
            if gen is not None:
                dev = kicadlib.deviation(gen.pads, entry["pads"])
                compare.append((short, dev))
        out[full] = entry

    meta = {
        "source": "KiCad official footprint library, https://github.com/KiCad/kicad-footprints",
        "commit": git("rev-parse", "HEAD"),
        "snapshot_date": git("log", "-1", "--format=%cs"),
        "kicad_generation": "KiCad 5.1 era: the GitHub mirror is no longer updated",
        "license": "CC-BY-SA-4.0 with the KiCad libraries exception, see assets/footprints/NOTICE.md",
        "built_on": datetime.date.today().isoformat(),
        "built_with": "scripts/tools/build_kicad_subset.py",
        "height_note": "heights are typical values chosen by this skill, not part of the KiCad files",
        "count": len(out),
        "skipped": skipped,
        "missing": missing,
        "generated_vs_library": {k: v for k, v in compare},
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump({"_meta": meta, "footprints": out}, f, sort_keys=True, separators=(",", ":"))
    print("wrote %s: %d footprints, %d skipped, %d missing (%d bytes)" % (a.out, len(out), len(skipped), len(missing), os.path.getsize(a.out)))
    for k, v in sorted(skipped.items()):
        print("  skipped %-70s %s" % (k, v))
    for k in missing:
        print("  missing %s" % k)
    print("generated patterns compared with the library (largest pad difference, mm):")
    for short, dev in sorted(compare, key=lambda t: -t[1]):
        print("  %-28s %.3f" % (short, dev))
    return 0


if __name__ == "__main__":
    sys.exit(main())
