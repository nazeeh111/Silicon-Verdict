"""Pack simultaneous readback obligations. The previous catalog stays unchanged."""

from argparse import ArgumentParser
from collections import defaultdict

from ..model import digest, dumps, loads, require
from . import catalog

FILE = catalog.HOME / "suites.json"
PIN = "42352b43813355ab7484803d9fc2e27c5d37dbcf14a06105f15ba0ed89326ad2"
PACKED = ("position", "directed")
MODES = ("deduplicated", *PACKED)
COUNT = {"deduplicated": (236, 548), "position": (46, 548), "directed": (182, 1978)}


def derive():
    """Full repository only. Recompute the assignment from the verified cover."""
    from asic.compaction import exercise, verify

    verify.check()
    menu = catalog.read("mask")
    doc = {
        "catalog": catalog.PIN,
        "netlist": menu["netlist"],
        "certificate": verify.PIN,
        "physical": False,
        "approved": False,
        "position": [],
        "directed": [],
    }
    for view in exercise.project().values():
        for u, targets in view["dut"].items():
            doc[view["mode"]].append([view["launch"], u, targets])
    return (dumps(doc) + "\n").encode()


def read(scheme):
    require(scheme in MODES, "unknown suite")
    menu = catalog.read("mask")
    original = menu["vectors"]
    if scheme == "deduplicated":
        return menu
    data = FILE.read_bytes()
    require(digest(data) == PIN, "unverified assignment")
    book = loads(data)
    require(
        book["catalog"] == catalog.PIN
        and book["netlist"] == menu["netlist"]
        and book["physical"] is book["approved"] is False,
        "wrong logic",
    )
    rows = {}
    for launch, u, targets in book[scheme]:
        v = u ^ (1 << launch)
        for bit, i, j in targets:
            key = f"p{i}{j}-{launch}-{bit}"
            ref = original[key]
            tag = key + (
                "-cover"
                if scheme == "position"
                else f"-d{(u >> launch) & 1}{(v >> bit) & 1}"
            )
            require(
                tag not in rows
                and ref["bit"] == bit
                and ref["launch"] == launch
                and ref["lanes"] == [i, 5 - i, j, 5 - j],
                "position identity",
            )
            rows[tag] = dict(ref, operands=[u, v], witness=scheme)
    require((len(groups(rows)), len(rows)) == COUNT[scheme], "coverage changed")
    return dict(menu, vectors=rows, proof=book["certificate"])


def groups(arms):
    sets = defaultdict(list)
    for name, trial in sorted(arms.items()):
        sets[tuple(trial["operands"])].append(name)
    return {row[0]: row for row in sets.values()}


def faults(f, event):
    """An artificial lane/bit threshold shared across simultaneous obligations."""
    errors = {}
    for tag in f["profile"]["groups"][event[1]]:
        case = f["profile"]["arms"][tag]
        bit = case["bit"]
        for lane in case["lanes"]:
            if event[3] < 1300 + ((lane + bit) % 4) * 300:
                index = 2 * lane + bit // 8
                errors[index] = errors.get(index, 0) | (1 << (bit % 8))
    return errors


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--issue", action="store_true")
    a = p.parse_args()
    raw = derive()
    if a.issue:
        require(PIN is None, "immutable suite")
        with FILE.open("xb") as out:
            out.write(raw)
    require(
        raw == FILE.read_bytes() and (PIN == digest(raw) or a.issue and PIN is None),
        "different assignment",
    )
    print("MENU", digest(raw))
