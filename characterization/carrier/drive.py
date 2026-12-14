"""Generate the pad, two bus halves, selected branch and twelve slot gates."""

import json
import math
from collections import Counter
from functools import lru_cache

from characterization.transient import cone
from characterization.transient import simulator as sim
from characterization.transient.reduce import load
from manufacturing.records import digest, require

from . import geometry, moment, surface
from . import references as ref

LOCATIONS = "eb20358e7dcf988e0cd6dd5d405fcc30594c3f6832e5a463d22ba5ee6874d938"
FIRST = 16500
GUARD = 5000
SETTINGS = {
    "base": (40000, "1e-4", 6),
    "fine": (20000, "2e-5", 3),
    "ideal": (0, "1e-4", 6),
    "light": (40000, "1e-4", 6),
    "heavy": (40000, "1e-4", 6),
}
GP = "sg13cmos5l_"


def locations():
    require(digest(moment.STORE.read_bytes()) == LOCATIONS, "frozen location table")
    rows = json.loads(moment.STORE.read_bytes())["views"]["40000"]
    return {
        k: next(x for x in rows["locations"] if x["wire"] == rows[k])
        for k in ("low", "high")
    }


@lru_cache(None)
def panel(pitch):
    return surface.panel(pitch or 40000)


@lru_cache(None)
def load_ff(corner):
    return moment.terminate()[corner]


def role(sheet, cell, pin, owner=None, section=None):
    ((_, _, node),) = [
        a
        for a in moment.terminal(sheet, cell, pin)
        if (owner is None or a[1].split("/")[0] == owner)
        and (section is None or a[0] == section)
    ]
    return node


def owner(sheet, kind, pin):
    (node,) = moment.terminal(sheet, kind, pin)
    return node[1].split("/")[0]


def source_wave(p):
    pulses = [
        (4000, 1000),
        (4000 + GUARD, 1000),
        (FIRST, min(1000, p / 2)),
        (FIRST + p, min(1000, p / 2)),
    ]
    return [(0, 0)] + [e for k, w in pulses for e in ((k, 1), (k + w, 0))]


class Build:
    def __init__(self, sheets, ideal):
        self.sheets = sheets
        self.ideal = ideal
        self.body = []
        self.added = {}
        self.watch = {}
        self.instances = Counter()

    def circuit(self, key):
        require(key not in self.added, "requested wire twice")
        s = self.sheets[key]
        alias = "v" + str(len(self.added)) + "_"
        nodes = {x: alias + str(0 if self.ideal else i) for x, i in s.index.items()}
        self.added[key] = nodes
        if not self.ideal:
            for (a, b), g in sorted(s.g.items()):
                self.body.append(
                    f"R{len(self.body)} {nodes[a]} {nodes[b]} {1 / g:.12g}"
                )
            for k, c in sorted(s.c.items()):
                self.cap(nodes[k], c)
        return nodes

    def cell(self, kind, *pins):
        require(kind in ("antennanp", "and2_2", "buf_8"), "unknown IO cell")
        self.instances[kind] += 1
        self.body.append(
            f"Xcell{sum(self.instances.values())} "
            + " ".join(pins)
            + " rail 0 "
            + GP
            + kind
        )

    def cap(self, node, ff):
        require(ff > 0, "nonpositive load")
        self.body.append(f"C{len(self.body)} {node} 0 {ff:.12g}f")

    def probe(self, name, node):
        require(name not in self.watch, "duplicate logical probe")
        self.watch[name] = "v(" + node + ")"
        return node

    def transistors(self, revision, view, site, scale):
        s = self.sheets
        pad = self.circuit("pad")
        primary = self.probe("p2c", pad[role(s["pad"], "LevelDown", "core")])
        self.body.append(ref.driver(revision, "inputpin", primary))
        self.cell("antennanp", pad[role(s["pad"], "antennanp", "A")])
        paths = {}
        for half in ("bot", "top"):
            drive = "driver_" + half
            active = half == site["side"]
            short = self.circuit(drive)
            trunk = self.circuit(half)
            ctrl = owner(s[drive], "and2_2", "X")
            in_a = pad[role(s["pad"], "and2_2", "A", ctrl)]
            out_x = short[role(s[drive], "and2_2", "X")]
            buf_a = short[role(s[drive], "buf_8", "A")]
            buf_x = trunk[role(s[half], "buf_8", "X")]
            self.cell("and2_2", out_x, in_a, "rail" if active else "0")
            self.cell("buf_8", buf_x, buf_a)
            if active:
                self.probe("ctrl_input", in_a)
                self.probe("ctrl_gate", out_x)
                self.probe("spine_drive", buf_x)
            else:
                self.probe("idle_half", buf_x)
            for sec, _, where in moment.terminal(s[half], "and2_2", "A"):
                unit = sec.removeprefix("leaf:")
                require(unit not in paths, "mux visited twice")
                paths[unit] = trunk[where]
                diode = role(s[half], "antennanp", "A", section=sec)
                self.cell("antennanp", trunk[diode])
        local = self.circuit("local")
        bus = self.circuit("bus")
        active_x = local[role(s["local"], "and2_2", "X")]
        active_a = local[role(s["local"], "buf_8", "A")]
        common = bus[role(s["bus"], "buf_8", "X")]
        receiver = float(load(view, GP + "and2_2", "A") * 1000)
        for number, (u, a) in enumerate(sorted(paths.items())):
            if u == site["mux"]:
                self.probe("mux_input", a)
                self.cell("and2_2", self.probe("mux_gate", active_x), a, "rail")
                self.cell("buf_8", self.probe("mux_drive", common), active_a)
            else:
                n, z = "branch" + str(number), "inactive" + str(number)
                self.cell("and2_2", n, a, "0")
                self.cell("buf_8", z, n)
                if not self.ideal:
                    self.cap(n, s["local"].total())
                self.cap(z, 12 * receiver + (0 if self.ideal else s["bus"].total()))
        return bus

    def terminate(self, bus, site, view, scale):
        s = self.sheets
        index = geometry.read()[0]
        known = {
            k["slot"]: k["wire"] for k in index["placed"] if k["mux"] == site["mux"]
        }
        taps = set()
        for i in range(12):
            key = known.get(i, "unused" + str(i))
            driver = owner(s[key], "and2_2", "X")
            taps.add(driver)
            gate_a = bus[role(s["bus"], "and2_2", "A", driver)]
            if i == site["slot"]:
                require(key == site["wire"], "wrong output stub")
                stub = self.circuit(key)
                output = stub[role(s[key], "and2_2", "X")]
                (last,) = [
                    node
                    for (_, label, _), node in s[key].pins.items()
                    if label.endswith("/clk")
                ]
                self.cell(
                    "and2_2",
                    self.probe("slot_gate", output),
                    self.probe("slot_input", gate_a),
                    "rail",
                )
                self.cap(self.probe("project", stub[last]), scale * load_ff(view))
            else:
                node = "other" + str(i)
                self.cell("and2_2", node, gate_a, "0")
                if not self.ideal:
                    self.cap(node, s[key].total())
                if i in known:
                    self.cap(node, load_ff(view))
                if i == (site["slot"] + 1) % 12:
                    self.probe("idle_project", node)
        require(
            len(taps) == 12
            and self.instances == {"and2_2": 31, "buf_8": 19, "antennanp": 18},
            "cell and selection counts",
        )


def generate(position, revision, view, quality, period=None):
    site = locations()[position]
    pitch, rel, step = SETTINGS[quality]
    scale = {"light": 0.5, "heavy": 2}.get(quality, 1)
    p = moment.PREDICT[view] if period is None else period
    require(400 <= p <= 5000, "clock interval outside test model")
    s = panel(pitch)
    dut = Build(s, pitch == 0)
    dut.probe("pad", "inputpin")
    bus = dut.transistors(revision, view, site, scale)
    dut.terminate(bus, site, view, scale)
    sub = sim.selected_library({GP + k for k in dut.instances})
    for line in (
        ".subckt sg13cmos5l_and2_2 X A B VDD VSS",
        ".subckt sg13cmos5l_buf_8 X A VDD VSS",
        ".subckt sg13cmos5l_antennanp A VDD VSS",
    ):
        require(line in sub.splitlines(), "changed formal pin order")
    v, t = sim.VIEWS[view]
    io = ref.IO[view]
    stimulus = cone.drive(0, "pad", "inputpin", source_wave(p), io, 150)
    stop = math.ceil(FIRST + p + 6400)
    # In the metal-free comparison some logical probes denote the same node.
    # Request it only once and retain all aliases in the metadata.
    terms = list(dict.fromkeys(dut.watch.values()))
    cols = [
        next(label for label, w in dut.watch.items() if w == term) for term in terms
    ]
    alias = {k: cols[terms.index(t)] for k, t in dut.watch.items()}
    meta = {
        "pos": position,
        "revision": revision,
        "corner": view,
        "quality": quality,
        "period_ps": p,
        "limit_ps": stop,
        "pitch_nm": pitch,
        "termination_af": round(scale * load_ff(view) * 1000),
        "gates": dict(dut.instances),
        "mesh_nodes": sum(len(set(x.values())) for x in dut.added.values()),
        "components": list(dut.added),
        "observables": dut.watch,
        "columns": alias,
        "location": LOCATIONS,
    }
    body = f"""TT0004 historical geometry {position} {revision} {view} {quality}
{ref.preamble(view)}
.temp {t}
.option reltol={rel} abstol=1e-14 vntol=1e-7
{ref.schematic(revision)[0]}
{sub}
Vcore rail 0 {v}
Vio io 0 {io}
{stimulus}
{chr(10).join(dut.body)}
.control
set wr_singlescale
set numdgt=11
tran {step}p {stop}p 0 {step}p
wrdata raw.dat {" ".join(terms)}
echo SV_TRANSIENT_COMPLETE
quit
.endc
.end
"""
    return body, cols, meta
