"""Independent contour and pin audit, including overlapping child boundaries."""

from collections import Counter, defaultdict

from asic.accumulator.study import unpack
from asic.recurrence import archives
from manufacturing.records import digest, require

from . import inspect, trace

PIN = "b4c6df03a4ac978b10f1b4b508f280b0bd1a5b443fe9e8ba8290fa1da8fd8be6"
METALS = (8, 10, 30, 50)
VIAS = {19: (8, 10), 29: (10, 30), 49: (30, 50)}


def segments(ring):
    return zip(ring, ring[1:] + ring[:1])


def measure(ring):
    require(
        len(ring) >= 4 and all(type(x) is type(y) is int for x, y in ring),
        "bad coordinates",
    )
    twice = length = 0
    for (x, y), (u, v) in segments(ring):
        require((x == u) != (y == v), "nonorthogonal edge")
        twice += x * v - y * u
        length += abs(x - u) + abs(y - v)
    require(twice and twice % 2 == 0, "area ambiguity")
    return abs(twice) // 2, length


def exposed(rings):
    """XOR collinear boundary segments of nonoverlapping KLayout polygons."""
    endpoints = defaultdict(list)
    for ring in rings:
        for (x, y), (u, v) in segments(ring):
            if x == u:
                endpoints["V", x].extend((y, v))
            else:
                endpoints["H", y].extend((x, u))
    length = 0
    for positions in endpoints.values():
        ordered = sorted(positions)
        length += sum(
            end - begin for begin, end in zip(ordered[::2], ordered[1::2], strict=True)
        )
    return length


def audit(geometries, row):
    require(geometries.keys() == row["layers"].keys(), "missing layer")
    for group, rings in geometries.items():
        require(
            int(group) in (*METALS, *VIAS) and all(len(parts) == 1 for parts in rings),
            "layer, hole or unsupported geometry",
        )
        dims = [measure(p[0]) for p in rings]
        a = sum(q[0] for q in dims)
        b = exposed([polys[0] for polys in rings])
        require(
            row["layers"][group] == [a, b, len(rings)],
            "KLayout perimeter or area mismatch",
        )
        if int(group) in VIAS:
            require(
                all(
                    d == (36100, 760) and len(p[0]) == 4
                    for d, p in zip(dims, rings, strict=True)
                ),
                "unexpected cut",
            )


def read(raw=False, fetch=False):
    require(
        digest((trace.HOME / "carrier-wire.json").read_bytes()) == PIN, "contour run"
    )
    channel, receipt = archives.read(
        "carrier-wire",
        ["route.json", "outline.json"],
        root=trace.HOME,
        prefix=trace.PREFIX,
    )
    if raw:
        archives.raw(receipt, "carrier-wire", fetch)
    report = channel["route.json"]
    require(
        report["source"] == inspect.FILES[inspect.GDS]
        and report["approved"] is report["physical"] is False
        and report["evidence"] == "external_layout",
        "contour identity",
    )
    d = trace.recovery(raw, fetch)
    design = trace.label_groups(d)
    require(design == report["probes"], "wrong probe selection")
    geometries = unpack(report["coordinates_nm"])
    rows = {}
    for part, labels in design["components"].items():
        for k, index in labels.items():
            rows[k] = d[part]["connections"][index]
    pad = report["pad"]
    (row,) = [s for s in pad["connections"] if "TOP/p2c" in trace.names(s)]
    require(
        not pad["unresolved"]
        and trace.names(row).count("TOP/p2c") == 2
        and [t[1] for t in row["probes"]] == [10, 30, 8]
        and trace.name(row["probes"][2][0]) == ("LevelDown", "core"),
        "pad output continuity",
    )
    rows["pad_core0"] = row
    require(geometries.keys() == rows.keys() and len(rows) == 64, "component scope")
    for label, shapes in geometries.items():
        audit(shapes, rows[label])
    return design, rows, geometries


def xy(placement):
    """KLayout mirrors at 0, 45 and 90 degrees and the two observed rotations."""
    if placement is None:
        return lambda p: tuple(p)
    ori, d = placement.split("@")[1].split()
    u, v = map(int, d.split(","))
    require(ori in ("r0", "r180", "m0", "m45", "m90"), "unexpected transform " + ori)

    def apply(p):
        x, y = p
        a, b = {
            "r0": (x, y),
            "r180": (-x, -y),
            "m0": (x, -y),
            "m45": (y, x),
            "m90": (-x, y),
        }[ori]
        return u + a, v + b

    return apply


class Network:
    def __init__(self):
        self.rings = defaultdict(list)
        self.pins = {}
        self.vias = []
        self.area = Counter()
        self.parts = []

    def add(self, name, orientation, rows, geometry):
        project = xy(orientation)
        self.parts.append(name)
        for n, parts in geometry[name].items():
            layer = int(n)
            for (origin,) in parts:
                ring = [project(p) for p in origin]
                a, b = measure(ring)
                if layer in VIAS:
                    cx = sum(p[0] for p in ring)
                    cy = sum(p[1] for p in ring)
                    require(cx % 4 == cy % 4 == 0, "via center")
                    self.vias.append((layer, cx // 4, cy // 4))
                else:
                    self.rings[layer].append(ring)
                    self.area[layer] += a
        for pin, n, x, y in rows[name]["probes"]:
            location = (n, *project((x, y)))
            require(
                (name, pin, n) not in self.pins or name == "leaf", "multiple terminals"
            )
            ident = name + (":" + orientation if name == "leaf" else "")
            require((ident, pin, n) not in self.pins, "multiple terminals")
            self.pins[ident, pin, n] = location


def assemblies(design, rows, coordinates):
    (ctrl,) = [
        p[0].split("/")[0]
        for p in rows["external"]["probes"]
        if p[0].startswith("tt_ctrl@")
    ]
    (pad,) = [
        p[0].split("/")[0] for p in rows["external"]["probes"] if "IOPadIn" in p[0]
    ]
    groups = {
        "pad": [("pad_core0", pad), ("external", None), ("pad_ctrl", ctrl)],
        "local": [("inside", None)],
        "bus": [("shared", None)],
    }
    for side in ("bot", "top"):
        groups["driver_" + side] = [("pad_" + side, ctrl)]
        groups[side] = [
            ("trunk_" + side, ctrl),
            ("spine_" + side, None),
            *(("leaf", k) for k, v in sorted(design["branches"].items()) if v == side),
        ]
    for slot in design["placed"]:
        name = slot["wire"]
        groups[name] = [("out" + str(slot["slot"]), slot["mux"]), (name, None)]
    for slot in range(12):
        groups["unused" + str(slot)] = [("out" + str(slot), None)]
    built = {}
    for key, parts in groups.items():
        circuit = Network()
        for name, tr in parts:
            circuit.add(name, tr, rows, coordinates)
        # Pin rectangles are represented both in the parent and in the
        # child. Corresponding transformed labels must coincide exactly.
        count = Counter(circuit.pins.values())
        require(
            all(n <= 2 for n in count.values())
            and sum(n == 2 for n in count.values()) == len(parts) - 1,
            "physical hierarchy mismatch " + key,
        )
        built[key] = circuit
    return built
