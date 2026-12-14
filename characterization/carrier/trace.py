"""Find the historical clock fanout by named pin and connected component."""

import re
from collections import Counter

from asic.recurrence import archives
from manufacturing.records import digest, require

from .inspect import BASE, FILES, GDS, REV

HOME = BASE / "records"
PREFIX = "audit/carrier/reports/"
LAYOUT_PIN = "19ac0cd2dc833fbd339078dab43746b6da23c8203cc7ed218f7bb473eaa0701e"
METAL_PIN = "a9600aa0d399898dc024721d104cc46f42c78d3cb0f735447fd6da69ca2ee544"
SECTIONS = ["tt_ctrl", "tt_mux", "TT0004"]


def recovery(raw=False, fetch=False):
    for key, h in (("carrier-outline", LAYOUT_PIN), ("carrier-metal", METAL_PIN)):
        require(
            digest((HOME / (key + ".json")).read_bytes()) == h,
            "historical carrier receipt",
        )
        names = ["outline.json"] + (
            [x + ".json" for x in SECTIONS] if key == "carrier-metal" else []
        )
        data, receipt = archives.read(key, names, root=HOME, prefix=PREFIX)
        require(
            set(receipt["manifest"]["files"]) == {PREFIX + k for k in names},
            "probe inventory",
        )
        if raw:
            archives.raw(receipt, key, fetch)
    top = data["outline.json"]
    require(
        top["revision"] == REV
        and top["inputs"] == FILES
        and top["layout"]["dbu"] == 0.001
        and top["layout"]["top"] == "TT0004"
        and top["netlist"]["projects"] == 40
        and len(top["netlist"]["branches"]) == 17
        and top["device_tested"] is top["approved"] is False,
        "historical chip",
    )
    return {name: data[name + ".json"] for name in SECTIONS}


def names(row):
    return [x[0] for x in row["probes"]]


def lookup(block):
    key = block["section"]
    require(
        block["source"] == FILES[GDS]
        and block["approved"] is block["physical"] is False
        and block["plan"] == digest((BASE / "metal.md").read_bytes())
        and block["evidence"] == "historical_routing"
        and not block["unresolved"],
        "unqualified geometry",
    )
    pins = {}
    for i, row in enumerate(block["connections"]):
        require(
            row["layers"]
            and all(len(a) == 3 and min(a) > 0 for a in row["layers"].values()),
            "component without signal area",
        )
        for pin, level, x, y in row["probes"]:
            source, local = pin.split("/")
            if key == "TT0004" and source.startswith("sg13cmos5l_IOPadIn@"):
                require(local == "p2c" and level in (10, 30), "unrecognized pad label")
                pin += f"#{level}"
            require(
                (source == "TOP" or source in block["instances"])
                and str(level) in row["layers"]
                and pin not in pins
                and x >= 0
                and y >= 0,
                "terminal " + pin,
            )
            pins[pin] = i
    require(
        len(pins) == {"tt_ctrl": 922, "tt_mux": 2816, "TT0004": 4818}[key],
        "probe count",
    )
    if key == "TT0004":
        pads = [k for k in block["instances"] if k.startswith("sg13cmos5l_IOPadIn@")]
        require(
            len(pads) == 16
            and all(k + "/p2c#10" in pins and k + "/p2c#30" in pins for k in pads),
            "missing pad terminals",
        )
    return pins


def name(pin):
    owner, port = pin.split("/")
    cell = owner.split("@")[0].split("$")[0].removeprefix("sg13cmos5l_")
    return cell, port


def sinks(row, driver, expected):
    rest = names(row)
    require(rest.count(driver) == 1, "driver missing or repeated")
    rest.remove(driver)
    require(
        Counter(map(name, rest)) == Counter(expected), "unrecognized fork " + driver
    )
    return rest


def label_groups(d):
    mapping = {}

    def bind(title, idx):
        require(
            title not in mapping and idx not in mapping.values(),
            "duplicate wire assignment",
        )
        mapping[title] = idx

    cells = d["tt_ctrl"]
    pins = lookup(cells)
    net = cells["connections"]
    start = "TOP/pad_ui_in[0]"
    bind("pad_ctrl", pins[start])
    first = sinks(net[pins[start]], start, [("and2_2", "A")] * 2 + [("antennanp", "A")])
    for port in first:
        if name(port)[0] == "antennanp":
            continue
        x = port.rsplit("/", 1)[0] + "/X"
        (b,) = sinks(net[pins[x]], x, [("buf_8", "A")])
        z = b.rsplit("/", 1)[0] + "/X"
        (peer,) = [k for k in names(net[pins[z]]) if k != z]
        side = re.fullmatch(r"TOP/spine_(bot|top)_iw\[11\]", peer)[1]
        sinks(net[pins[z]], z, [name(peer)])
        bind("pad_" + side, pins[x])
        bind("trunk_" + side, pins[z])
    require(len(mapping) == 5, "controller path")
    groups = {"tt_ctrl": mapping}

    cells = d["tt_mux"]
    pins = lookup(cells)
    net = cells["connections"]
    mapping = {}
    start = "TOP/spine_iw[11]"
    bind("leaf", pins[start])
    arm = sinks(net[pins[start]], start, [("and2_2", "A"), ("antennanp", "A")])
    (gate,) = [k for k in arm if name(k)[0] == "and2_2"]
    x = gate.rsplit("/", 1)[0] + "/X"
    bind("inside", pins[x])
    (b,) = sinks(net[pins[x]], x, [("buf_8", "A")])
    z = b.rsplit("/", 1)[0] + "/X"
    bind("shared", pins[z])
    outputs = sinks(net[pins[z]], z, [("and2_2", "A")] * 12)
    for k in outputs:
        x = k.rsplit("/", 1)[0] + "/X"
        (peer,) = [t for t in names(net[pins[x]]) if t != x]
        (slot,) = [j for j in range(12) if peer == f"TOP/um_iw[{18 * j}]"]
        bind("out" + str(slot), pins[x])
    require(len(mapping) == 15, "not all slots")
    groups["tt_mux"] = mapping

    top = d["TT0004"]
    pins = lookup(top)
    net = top["connections"]
    (ctrl,) = [k for k in top["instances"] if k.startswith("tt_ctrl@")]
    muxes = {k for k in top["instances"] if k.startswith("tt_mux@")}
    mapping = {}
    pad = ctrl + "/pad_ui_in[0]"
    bind("external", pins[pad])
    (io,) = sinks(net[pins[pad]], pad, [("IOPadIn", "p2c")])
    require(
        pins[io + "#30"] == pins[pad] and len(names(net[pins[io + "#10"]])) == 1,
        "unexpected external pad connection",
    )
    branch = {}
    for side, count in (("bot", 8), ("top", 9)):
        driver = ctrl + "/spine_" + side + "_iw[11]"
        bind("spine_" + side, pins[driver])
        for target in sinks(
            net[pins[driver]], driver, [("tt_mux", "spine_iw[11]")] * count
        ):
            instance = target.split("/")[0]
            require(instance not in branch, "multiply driven mux")
            branch[instance] = side
    require(set(branch) == muxes, "unconnected branch input")
    placed = []
    lonely = 0
    for k in sorted(muxes):
        for j in range(12):
            output = k + f"/um_iw[{18 * j}]"
            endpoints = names(net[pins[output]])
            endpoints.remove(output)
            if not endpoints:
                lonely += 1
                continue
            (target,) = endpoints
            require(
                target.startswith("tt_um_") and target.endswith("/clk"),
                "slot crosses output type",
            )
            label = "stub" + str(len(placed))
            bind(label, pins[output])
            placed.append(
                {
                    "slot": j,
                    "side": branch[k],
                    "mux": k,
                    "project": target.removesuffix("/clk"),
                    "wire": label,
                }
            )
    require(
        lonely == 164
        and len(placed) == len({x["project"] for x in placed}) == 40
        and {v["slot"] for v in placed} == set(range(12)),
        "endpoint census",
    )
    groups["TT0004"] = mapping
    return {
        "components": groups,
        "branches": branch,
        "placed": placed,
        "unused": lonely,
        "physical": False,
        "approved": False,
        "revision": REV,
        "source_sha256": METAL_PIN,
    }


if __name__ == "__main__":
    d = recovery()
    r = label_groups(d)
    print(r["components"], Counter(v["slot"] for v in r["placed"]))
