"""Bind each active interval to a frozen image, controller and response table."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory

from ...... import archive, intervene, transition
from ......check import need, sha
from ....live import packet
from ... import model, record, synthesis
from ..precheck import drive

HERE = Path(__file__).resolve().parent
REV = "a6af3ab2d5396e1e46502a754939ad3769011c72"
PLAN = "a6082e6d8126e3cb66533a082d85ff09e19eb83125881806673b9c061089d247"
SUMMARY = "50bcbe2cfd18d1e82277c6e7124f015eb21ed0008d7cedbcfd9957f2a147d3f7"
ARITHMETIC = "dfae065b367eb56321132297054f6375ea84573e859fb9ef34e3b6729b6b5cad"
NAMES = drive.IMAGES
PINS = ("TX", "LEDR_N", "LEDG_N")
# Ordered as in the protocol. Temporary receiver registers may differ.
FILTER = (
    (1118, 1119, 1121),
    (1145, 1147, 1146),
    (1143, 1144, 1145),
    (887, 888, 886),
)
TEMP = (
    (186, 323, 327, 426, 428, 429, 520, 521),
    (366, 367, 462, 476, 583, 642, 703, 707),
    (209, 210, 318, 319, 342, 442, 535, 536),
    (103, 232, 315, 353, 451, 452, 455, 85),
)
INVERT = re.compile(
    r"^assign +(n\d+) += \((.+)\) \^ \(fault_select == 6'd(\d+)\) \^ \(second_select == 6'd\3\);$"
)


def pin_sources():
    for path, expected in (
        (HERE / "plan.md", PLAN),
        (HERE.parent / "costs.json", ARITHMETIC),
        (drive.HERE / "returns/summary.json", SUMMARY),
    ):
        need(sha(path.read_bytes()) == expected, "boundary protocol " + path.name)


def published(name):
    buf = (drive.HERE / "returns" / (name + ".xz")).read_bytes()
    return packet.decode(buf)


def controls(tr):
    bits = {}
    for k, v in tr.inputs.items():
        if v in ("zero", "armed"):
            bits[k] = int(v == "armed")
        if v.startswith("cmd"):
            bits[k] = (47 >> int(v[-1])) & 1
    need(len(bits) == 13, "controller dimensions")
    return bits


def load(name):
    pin_sources()
    mode, n, changed = drive.image_spec(name)
    if changed:
        raw = record.read((record.BASE / mode / "experiment.tar.gz").read_bytes())
        with TemporaryDirectory() as tmp:
            for k, v in raw.items():
                synthesis.put(Path(tmp), k, v)
            tr = model.Trial(mode, Path(tmp))
        taps = tr.panel
    else:
        tr = transition.Trial(mode, archive.read(mode))
        taps = intervene.panel(tr)[:n]
    need(
        len(taps) == n and len(tr.net.regs) == 533 and len(set(tr.regs)) == 64,
        "image dimensions",
    )
    return tr, tuple(t["q"] for t in taps)


def fixture(name, tr, taps):
    files = drive.fixture(name)
    # Strip only the two selector XORs and their declarations. Require every
    # actual injection site to map to the same decoded driver and index.
    lines = []
    locations = {}
    for line in files["case.sv"].decode("ascii").splitlines():
        if line == "input [5:0] fault_select, second_select;":
            continue
        if line.startswith("module sv_stopped "):
            line = line.replace(", fault_select, second_select);", ");")
        elif m := INVERT.fullmatch(line):
            j = int(m[3])
            need(j not in locations, "repeated selector")
            locations[j] = m[1]
            line = f"assign {m[1]} = {m[2]};"
        lines.append(line)
    raw = tr.source.decode("ascii").splitlines()

    def clean(seq):
        return ["".join(line.split()) for line in seq if line.strip()]

    need(clean(lines) == clean(raw), "different switched equations")
    extra = int(NAMES.index(name) < 2)
    need(
        sorted(locations) == list(range(1, len(taps) + 1 + extra))
        and tuple(locations[k + 1] for k in range(len(taps))) == taps,
        "switch correspondence",
    )
    return files


def triples(name):
    j = NAMES.index(name)
    return tuple(f"n{x}" for x in FILTER[j]), tuple(f"n{x}" for x in TEMP[j])


def separated(name, tr):
    filt, temp = triples(name)
    members = set(filt + temp)
    need(
        len(members) == 11
        and members.isdisjoint(tr.inputs)
        and all(tr.net.regs[k].clock == "CLK" for k in members),
        "isolation sets",
    )
    return filt, temp


def sinks(tr):
    n = tr.net
    # Include both clock domains, enables, synchronous reset and outputs.
    roots = list(PINS)
    for k, r in n.regs.items():
        if k not in tr.regs:
            roots.extend((r.data, r.enable, r.reset, r.value))
    return n.union(roots)[0]


def reachable(tr, taps):
    ports = sinks(tr)
    return {j for j, k in enumerate(taps, 1) if k in ports}


def outcomes(name, pairs):
    mode = drive.image_spec(name)[0]
    nominal = b"".join(line[2] for line in drive.program_for(mode))
    meta, raw, logs, ends = published(name)
    need(
        meta
        == drive.receipt(name, meta["tools"], raw, logs, ends, drive.fixture(name)),
        "raw attribution",
    )
    need(raw[: 9 * 296] == nominal, "nominal reference")
    found = {}
    position = 0
    for k, (entry, pair) in enumerate(zip(ends.splitlines(), pairs, strict=True)):
        i, a, b, length, end, _, code = map(int, entry.split(b","))
        path = raw[position:end]
        head = (length - 1) * 296
        need(
            (i, a, b, code) == (k, *pair, 0)
            and 1 <= length <= 9
            and len(path) == length * 296
            and path[:head] == nominal[:head],
            "comparison sequence",
        )
        same = path[head:] == nominal[head : head + 296]
        need(not same or length == 9, "nonterminal pass")
        found[pair] = (length, same)
        position = end
    need(position == len(raw) and len(found) == len(pairs), "record extent")
    return found


def envelope(name):
    from ..precheck import readback

    tr, taps = load(name)
    pairs, classes, _ = readback.archive(name)
    valid = [p for p, (_, ok) in outcomes(name, pairs).items() if ok]
    hot = reachable(tr, taps)
    keep = sorted(pair for pair in valid if hot.intersection(pair))
    need(all(classes[pair] == 0 for pair in valid), "pass outside arithmetic class")
    return tr, taps, keep


def manifest():
    return {
        "plan": PLAN,
        "registered": REV,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
