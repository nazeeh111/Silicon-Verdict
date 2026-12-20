"""Translate the restricted routed PNL syntax with the actual PDK pin order."""

import argparse
import re
from collections import Counter
from pathlib import Path

from manufacturing.records import REV, TOP, digest, formatted, require, verify

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "build/devices/cdl"
CDL = "6354feb07a2e5a0f51ea44d782b8c8adc2dd477ca7fe3b0876f1a54717a66203"
SPICE = "7dd7f87104bf1c539be47a7dc2510166bc82e060fc0139d97d8617cdf8f4c5da"
PLAN = "d7a147172eeb4d83a821dffc7dca03d1dc173b7f852f27260d37fad454a06926"
DEFAULT = HERE.parents[1] / ".work/cmos/spice/sg13cmos5l_stdcell.spice"
PORTS = ["VGND", "VPWR", "clk", "ena", "rst_n"] + [
    f"{bus}[{i}]"
    for bus in ("ui_in", "uio_in", "uio_oe", "uio_out", "uo_out")
    for i in range(8)
]
FAULTS = ("reference", "flipflop", "width")


def library(raw):
    require(digest(raw) == SPICE, "unrecognized CMOS5L library")
    cells = {}
    for body in re.findall(
        r"^\.subckt .*?^\.ends\s*$", raw.decode(), re.MULTILINE | re.DOTALL
    ):
        lines = body.strip().splitlines()
        name, *pins = lines[0].split()[1:]
        require(
            name not in cells and pins and len(pins) == len(set(pins)),
            "invalid cell header",
        )
        parts = Counter()
        for line in lines[1:-1]:
            if not line.strip() or line.startswith("*"):
                continue
            require(line.startswith("X"), "unknown primitive syntax")
            elements = line.split()
            (device,) = [
                x
                for x in elements
                if x in {"sg13_lv_nmos", "sg13_lv_pmos", "dantenna", "dpantenna"}
            ]
            require("m=1" in elements, "unknown multiplicity")
            parts[device] += 1
        require(bool(parts) or "_fill_" in name, "unexpected empty cell")
        cells[name] = (pins, parts, body.strip())
    require(len(cells) == raw.count(b".subckt ") == 84, "partial library")
    return cells


def schematic_library(spice, cdl):
    """IHP uses X model calls in its simulation library, M/D primitives in CDL."""
    source = library(spice)
    require(digest(cdl) == CDL, "different CDL library")

    def signature(text):
        result = {}
        for line in text.splitlines()[1:-1]:
            if line and not line.startswith("*"):
                tokens = line.split()
                key = tokens[0][1:]
                require(key not in result, "duplicate primitive")
                params = dict(t.split("=", 1) for t in tokens if "=" in t)
                result[key] = (
                    [t for t in tokens[1:] if "=" not in t],
                    {k: params[k] for k in ("w", "l", "m", "ng") if k in params},
                )
        return result

    destination = {}
    for item in re.findall(
        r"^\.SUBCKT .*?^\.ENDS\s*$", cdl.decode(), re.MULTILINE | re.DOTALL
    ):
        name, *pins = item.splitlines()[0].split()[1:]
        require(
            name not in destination and pins == source[name][0], "different pin order"
        )
        require(
            signature(item.strip()) == signature(source[name][2]),
            "CDL structure mismatch " + name,
        )
        require(
            all(
                line.startswith(("M", "D", "*"))
                for line in item.strip().splitlines()[1:-1]
            ),
            "CDL contains non-primitive devices",
        )
        destination[name] = (pins, source[name][1], item.strip())
    require(destination.keys() == source.keys(), "CDL inventory")
    return destination


# A flattened Verilog instance can retain an escaped, dotted path. Require
# the whitespace terminator and keep each hierarchy segment in the name.
INSTANCE = r"(?:\w+|\\[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)+(?=\s))"

# The offset bank also emits escaped two-index names such as \result[12][0].
# Keep both indices, including the literal brackets, in the comparison.
WIRE = r"(?:\\[a-zA-Z_]\w*\[\d+\]\[\d+\]|\\?[.\w]+(?:\[\d+\])?)"


def netlist(raw, cells):
    """Accept only the exact statement types found in the published powered netlist."""
    text = raw.decode()
    header, body = text.split(";", 1)
    require(
        header.startswith("module " + TOP + " (")
        and header[header.index("(") + 1 : -1]
        .replace(" ", "")
        .replace("\n", "")
        .split(",")
        == [
            "clk",
            "ena",
            "rst_n",
            "VPWR",
            "VGND",
            "ui_in",
            "uio_in",
            "uio_oe",
            "uio_out",
            "uo_out",
        ],
        "unexpected interface",
    )
    statements = body.strip().split(";")
    require(statements.pop().strip() == "endmodule", "trailing netlist syntax")
    wires = set()
    ports = set()
    alias = {}
    instances = {}
    opens = []
    for entry in statements:
        stmt = entry.strip()
        if decl := re.fullmatch(
            rf"(input|output|inout|wire) (\[7:0\] )?({WIRE})", stmt
        ):
            if "][" in decl[3]:
                require(
                    decl[1] == "wire" and not decl[2] and entry[-1].isspace(),
                    "malformed array wire",
                )
            bank = wires if decl[1] == "wire" else ports
            name = decl[3].removeprefix("\\")
            names = [f"{name}[{i}]" for i in range(8)] if decl[2] else [name]
            for n in names:
                require(n not in wires and n not in ports, "duplicate net")
                bank.add(n)
        elif assignment := re.fullmatch(
            r"assign (uio_(?:oe|out)\[[0-7]\]) = (net\d*)", stmt
        ):
            name, wire = assignment.groups()
            require(
                name in ports
                and wire in wires
                and wire not in alias
                and name not in alias.values(),
                "invalid alias",
            )
            alias[wire] = name
        else:
            row = re.fullmatch(rf"(sg13cmos5l_\w+)\s+({INSTANCE})\s*\(([^;]+)\)", stmt)
            require(row, "unexpected PNL statement " + stmt[:60])
            typ, label, connections = row.groups()
            label = label.removeprefix("\\")
            require(
                typ in cells and label not in instances,
                "missing cell or duplicate instance",
            )
            pins = {}
            for item in connections.split(","):
                field = re.fullmatch(rf"\.(\w+)\(({WIRE})\s*\)", item.strip())
                require(field and field[1] not in pins, "invalid pin " + item[:48])
                pin, wire = field.groups()
                if "][" in wire:
                    require(
                        item.strip()[field.end(2)].isspace(), "unterminated array wire"
                    )
                name = wire.removeprefix("\\")
                require(name in ports or name in wires, "undeclared wire " + name)
                pins[pin] = name
            require(
                pins.get("VDD") == "VPWR" and pins.get("VSS") == "VGND",
                "supply mismatch",
            )
            expected = set(cells[typ][0])
            if re.fullmatch(r"clkload\d+", label) and expected != pins.keys():
                # A balance load may be a noninverting buffer (X) or an
                # inverter (Y). Neither open pin may be tied to a neighbor.
                missing = expected - pins.keys()
                out = "X" if typ.startswith("sg13cmos5l_buf_") else "Y"
                require(
                    re.fullmatch(r"sg13cmos5l_(?:buf|inv)_\d+", typ)
                    and missing == {out}
                    and set(pins) == {"A", "VDD", "VSS"},
                    "not a single-ended dummy clock load",
                )
                opens.append(label + "/" + out)
                pins[out] = "__floating_" + label
                require(pins[out] not in wires, "floating alias")
            require(pins.keys() == expected, "pin inventory " + label)
            instances[label] = (typ, pins)
    require(
        ports == set(PORTS)
        and len(alias) == 16
        and len(instances) == text.count("sg13cmos5l_"),
        "unexpected connections",
    )
    names = {v: "n" + str(j) for j, v in enumerate(sorted(wires))}
    names.update(alias)
    return instances, names, opens


def serialize(cells, instances, names, variant):
    require(variant in FAULTS, "unknown fault")
    lines = [
        "* Explicit standard-cell schematic from routed powered netlist and CMOS5L PDK"
    ]
    fault = None
    width = "sg13cmos5l_a21oi_1"
    for kind in sorted({typ for typ, _ in instances.values()}):
        sub = cells[kind][2]
        if variant == "width" and kind == width:
            sub, n = re.subn(
                r"(?m)^MN0 Y B1 VSS VSS sg13_lv_nmos m=1 w=740\.00n ",
                "MN0 Y B1 VSS VSS sg13_lv_nmos m=1 w=370.00n ",
                sub,
                count=1,
            )
            require(n == 1, "wrong MOS mutation target")
            fault = kind + "/MN0 w=740nm to 370nm"
        lines.append(sub)
    lines.append(".subckt " + TOP + " " + " ".join(PORTS))
    for label, (typ, pins) in instances.items():
        connections = dict(pins)
        if (
            variant == "flipflop"
            and typ.startswith("sg13cmos5l_dfrbpq_")
            and fault is None
        ):
            require(connections["D"] not in {"VPWR", "VGND"}, "expected data input")
            fault = label + "/D " + connections["D"] + " to VGND"
            connections["D"] = "VGND"
        nets = [names.get(connections[k], connections[k]) for k in cells[typ][0]]
        lines.append(" ".join(["X" + label, *nets, typ]))
    require((variant == "reference") == (fault is None), "missing mutation")
    lines += [".ends", ".end", ""]
    return "\n".join(lines).encode(), fault


def check_device_counts(expected, placed, antenna_cells):
    """Account separately for the diode pair in each pinned antenna cell."""
    types = {"sg13_lv_nmos", "sg13_lv_pmos"}
    if antenna_cells:
        types.update(("dantenna", "dpantenna"))
    require(
        set(expected) == types
        and all(type(q) is int and q > 0 for q in expected.values())
        and expected.get("dantenna", 0) == expected.get("dpantenna", 0) == antenna_cells
        and dict(placed) == expected,
        "unexpected device inventory",
    )


def stage(pnl, gds, spice, cdl, dest, *, expected_counts=None):
    require(digest((HERE / "protocol.md").read_bytes()) == PLAN, "protocol changed")
    dest.mkdir(exist_ok=True, parents=True)
    cells = schematic_library(spice, cdl)
    instances, names, opens = netlist(pnl, cells)
    types = Counter(t for t, _ in instances.values())
    placed = Counter()
    defs = Counter()
    for name, n in types.items():
        defs.update(cells[name][1])
        placed.update({k: v * n for k, v in cells[name][1].items()})
    if expected_counts is None:
        require(
            placed["sg13_lv_nmos"] > 10000 and placed["sg13_lv_pmos"] > 10000,
            "too few MOS devices",
        )
    else:
        check_device_counts(expected_counts, placed, types["sg13cmos5l_antennanp"])
    inventory = {
        "schema": "sv-internal-devices-v1",
        "physical": False,
        "authorization": False,
        "plan": PLAN,
        "revision": REV,
        "library_sha256": SPICE,
        "cdl_sha256": CDL,
        "pnl_sha256": digest(pnl),
        "gds_sha256": digest(gds),
        "instances": len(instances),
        "by_type": dict(types),
        "devices_per_definition": dict(defs),
        "devices_with_multiplicity": dict(placed),
        "floating_outputs": sorted(opens),
        "ports": PORTS,
        "variants": {},
    }

    def write(name, content):
        path = dest / name
        require(
            not path.exists() or path.read_bytes() == content,
            "refusing to replace " + name,
        )
        path.write_bytes(content)

    write("layout.gds", gds)
    for variant in FAULTS:
        source, fault = serialize(cells, instances, names, variant)
        write(variant + ".cir", source)
        inventory["variants"][variant] = {"sha256": digest(source), "fault": fault}
    write("inventory.json", formatted(inventory))
    return inventory


def sv1(lib=DEFAULT, dest=BASE / "sv1"):
    (_, files), _ = verify()
    pnl = files[f"final/pnl/{TOP}.pnl.v"]
    gds = files[f"submission/{TOP}.gds"]
    cdl = lib.parents[1] / "cdl/sg13cmos5l_stdcell.cdl"
    result = stage(pnl, gds, lib.read_bytes(), cdl.read_bytes(), dest)
    require(
        result["instances"] == 5147
        and len(result["by_type"]) == 41
        and result["floating_outputs"] == [f"clkload{i}/X" for i in range(7)],
        "unexpected design",
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--library", type=Path, default=DEFAULT)
    args = p.parse_args()
    print(formatted(sv1(args.library)).decode())
