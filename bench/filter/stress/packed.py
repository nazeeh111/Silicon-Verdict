"""Bind the emitted timing graph to the connected pins of the packed design."""

import json
import re
from collections import Counter

LC, IO, GB = "ICESTORM_LC", "SB_IO", "SB_GB"
SIGNALS = {LC: {"O", "COUT", "LO"}, IO: {"D_IN_0"}, GB: {"GLOBAL_BUFFER_OUTPUT"}}
SINKS = {
    LC: {"I0", "I1", "I2", "I3", "CIN", "CLK", "CEN", "SR"},
    IO: {"D_OUT_0"},
    GB: {"USER_SIGNAL_TO_GLOBAL_BUFFER"},
}


def need(test, msg):
    if not test:
        raise ValueError(msg)


def unique(pairs):
    data = dict(pairs)
    need(len(data) == len(pairs), "repeated packed key")
    return data


def compact(raw):
    modules = json.loads(raw, object_pairs_hook=unique)["modules"]
    need(list(modules) == ["top"], "expected a single packed top")
    cells = modules["top"]["cells"]
    info = {}
    for name, cell in cells.items():
        kind = cell["type"]
        need(kind in SIGNALS, "unknown packed primitive")
        nets = {}
        for key, arr in cell["connections"].items():
            if not arr or (kind == IO and key == "PACKAGE_PIN"):
                continue
            (bit,) = arr
            need(type(bit) is int, "net ID")
            nets[key] = bit
            expect = "output" if key in SIGNALS[kind] else "input"
            need(cell["port_directions"][key] == expect, "packed direction")
        cfg = cell["parameters"]
        if kind == LC:
            need(cfg["ASYNC_SR"] == cfg["NEG_CLK"] == "0", "unsupported register")
            need(
                cfg["DFF_ENABLE"] in ("0", "1") and cfg["CARRY_ENABLE"] in ("0", "1"),
                "unknown state",
            )
            need(bool(int(cfg["DFF_ENABLE"])) == ("CLK" in nets), "unexpected clock")
            need("COUT" not in nets or cfg["CARRY_ENABLE"] == "1", "carry disabled")
            lut = cfg["LUT_INIT"]
            need(re.fullmatch("[01]{16}", lut), "unknown LUT entries")
            init = int(lut, 2)
        elif kind == IO:
            need(cfg["NEG_TRIGGER"] == "0", "I/O polarity")
            init = None
        else:
            init = None
        info[name] = [kind, cell["attributes"]["NEXTPNR_BEL"], init, nets]
    return info


def depends(bits, n):
    return any((bits >> i ^ bits >> (i ^ (1 << n))) & 1 for i in range(16))


def expect(info):
    """Derive the whole net list and all internal setup data arcs."""
    origins = {}
    ends = {}
    logic = set()
    setup = set()
    launch = set()
    idle = set()
    sites = set()
    types = {}
    for label, (model, site, lut, ports) in info.items():
        need(
            site not in sites and re.fullmatch(r"X[0-9]+/Y[0-9]+/[a-zA-Z0-9_]+", site),
            "packed location",
        )
        sites.add(site)
        types[label] = model
        for p, bit in ports.items():
            need(type(bit) is int and bit >= 0, "numeric wire")
            if p in SIGNALS[model]:
                need(bit not in origins, "multiple drivers")
                origins[bit] = (label, p)
            else:
                need(p in SINKS[model], "unexpected input")
                ends[label, p] = bit
        if model != LC:
            need(lut is None, "unexpected LUT")
            continue
        need(
            type(lut) is int and 0 <= lut < 65536 and "LO" not in ports,
            "unsupported logic output",
        )
        if "CLK" in ports:
            need("O" in ports, "unused register")
            launch.add(label)
        for pin in ("I0", "I1", "I2", "I3", "CIN", "SR", "CEN"):
            if pin not in ports:
                continue
            active = False
            if "COUT" in ports and pin in ("I1", "I2", "CIN"):
                logic.add((label, pin, "COUT"))
                active = True
            if pin != "CIN" and "CLK" in ports:
                setup.add((label, pin))
                active = True
            elif pin.startswith("I") and "O" in ports and depends(lut, int(pin[1])):
                logic.add((label, pin, "O"))
                active = True
            if not active:
                need(pin == "CIN" or pin.startswith("I"), "control with no timing arc")
                idle.add((label, pin))
    need(
        Counter(types.values())[GB] == 1 and Counter(types.values())[IO] == 3,
        "harness type",
    )
    need(set(ends.values()) <= set(origins), "undriven packed input")
    links = {dst: origins[bit] for dst, bit in ends.items()}
    return types, links, logic, setup, launch, idle
