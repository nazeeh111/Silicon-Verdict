"""Second census from the actual gate netlist, walking towards each capture's source.

No SDF, Liberty, OpenSTA, path optimizer or generated C++ is used here. The
Boolean primitives implement four-valued transition envelopes independently.
"""

from collections import defaultdict
from functools import cache
import re

from characterization.crossmap.independent import (
    OPS,
    FULL,
    State,
    population,
    mask_hash,
    expect,
    sha,
)
from characterization.packed import transpose

FAC = {"add": (1, 1), "sub": (1, -1), "fir35": (3, 5), "fir57": (5, 7)}


def design(raw):
    pins = {}
    text = raw.decode()
    count = 0
    for line in text.split(";"):
        line = line.strip()
        if not line.startswith("sg13cmos5l_"):
            continue
        count += 1
        heading, body = line.split("(", 1)
        name, cell = heading.split()
        kind = re.sub(r"_\d+$", "", name[11:]) if name[:11] == "sg13cmos5l_" else None
        expect(kind, "PDK mismatch")
        args = {}
        for arg in body.rsplit(")", 1)[0].split(","):
            if not arg.strip():
                continue
            k, v = arg.strip().split("(", 1)
            key = k.removeprefix(".")
            expect(
                key not in args and k.startswith(".") and v.endswith(")"),
                "changed cell",
            )
            args[key] = v[:-1].strip().lstrip(chr(92))
        if set(args) <= {"A"}:
            expect(
                kind in ("fill", "decap", "antennanp") or cell.startswith("clkload"),
                "unwired output",
            )
            continue
        (out,) = set(args) & {"X", "Y", "Q", "L_LO", "L_HI"}
        source = args.pop(out)
        expect(source and source not in pins, "ambiguous output")
        pins[source] = (kind, cell, out, args)
    expect(
        count == text.count("sg13cmos5l_")
        and sum(v[2] == "Q" for v in pins.values()) == 400,
        "different netlist",
    )
    return pins


@cache
def expected(task):
    x, y = FAC[task]
    return transpose(
        bytes((x * a + y * b) & 255 for b in range(256) for a in range(256))
    )


def validate_case(task, driver, lane, bit, records):
    """Exact mask and a digest for every distinct directed route."""

    @cache
    def value(w):
        if w in ("rst_n", "ena"):
            return State(FULL)
        if p := re.fullmatch(r"(ui|uio)_in\[(\d)\]", w):
            return State(FULL if p[1] == "uio" and int(p[2]) in (4, 6, 7) else 0)
        if p := re.fullmatch(r"lane_(\d+)\.([ab])_q\[(\d)\]", w):
            expect(int(p[1]) == lane and driver[w][2] == "Q", "other launch bank")
            k = int(p[3]) + 8 * (p[2] == "b")
            a = population(k).before
            return State(a, a ^ FULL if k == bit else a)
        if p := re.fullmatch(r"([ab])1\[(\d)\]", w):
            k = int(p[2]) + 8 * (p[1] == "b")
            return State(population(k).before ^ (FULL if k == bit else 0))
        kind, _cell, q, inputs = driver[w]
        if kind in ("tiehi", "tielo"):
            return State(FULL if kind == "tiehi" else 0)
        expect(kind in OPS and q != "Q", "unknown leaf " + w)
        return OPS[kind](**{k: value(v) for k, v in inputs.items()})

    @cache
    def traces(w):
        v = value(w)
        change = v.before ^ v.after
        if not change:
            return ()
        _kind, _cell, q, inputs = driver[w]
        if q == "Q":
            expect(change == FULL and w.startswith(f"lane_{lane}."), "wrong start")
            return v.before, v.after
        cases = []
        union = 0
        for pin, parent in inputs.items():
            supported = change
            for other, s in inputs.items():
                if other != pin:
                    supported &= ~(value(s).lo ^ value(s).hi)
            if not supported:
                continue
            for earlier in traces(parent):
                for sign in (v.before, v.after):
                    active = sign & supported & earlier
                    if active:
                        expect(not (active & union), "double counting")
                        cases.append(active)
                        union |= active
        return tuple(cases)

    def check_probe(desc, word):
        target = desc["output"]
        _, ff, q, signals = driver[f"lane_{lane}.sampled[{target}]"]
        wire = signals["D"]
        pin = ff + "/D"
        expect(
            desc["capture_d"] == pin and desc["lane"] == lane and q == "Q",
            "invalid endpoint",
        )
        sides = {}
        cases = {}
        for pos in reversed(range(len(desc["path"]))):
            n, level, start, end = desc["path"][pos]
            _kind, cell, port, inputs = driver[wire]
            expect(
                n == wire
                and start == cell + "/" + port
                and end == pin
                and ((value(n).before >> word) & 1) == level
                and ((value(n).after >> word) & 1) != level,
                "bad sensitization",
            )
            if pos == 0:
                expect(port == "Q" and start == desc["launch_q"], "unexpected start")
                break
            inst, active = desc["path"][pos - 1][3].split("/")
            expect(port != "Q" and cell == inst and active in inputs, "no arc")
            for name, side in inputs.items():
                if name != active:
                    s = value(side)
                    expect(((s.hi ^ s.lo) >> word) & 1 == 0, "uncontrolled side")
                    sides[cell + "/" + name] = side
                    cases[cell + "/" + name] = (s.before >> word) & 1
            wire = inputs[active]
            pin = inst + "/" + active
        expect(
            sides == desc["side"] and cases == desc["case"], "incorrect forced values"
        )

    route = []
    for o, answer in enumerate(expected(task)):
        _, _, _, u = driver[f"lane_{lane}.sampled[{o}]"]
        w = u["D"]
        v = value(w)
        high = population(bit).before
        next_word = ((answer & high) >> (1 << bit)) | ((answer & ~high) << (1 << bit))
        expect((v.before, v.after) == (answer, next_word), "arithmetic disagreement")
        route.append(traces(w))
    for desc, word in records:
        check_probe(desc, word)
    value.cache_clear()
    traces.cache_clear()
    return route


def overlapping(groups):
    # Group by replicas first. Empty two-way intersections cannot contribute.
    def join(left, right):
        return tuple(x & y for x in left for y in right if x & y)

    a, b, c, d = groups
    return join(join(a, b), join(c, d))


def recount(net, tasks, probes=None, catalog=None, *, verify_mask=None):
    driver = design(net)
    summary = {}
    claims = defaultdict(list)
    if probes is not None:
        for row in probes.values():
            for descriptor in row["chosen"].values():
                for path in descriptor["paths"]:
                    claims[path["lane"], descriptor["flipped"]].append(
                        (path, descriptor["initial"])
                    )
    for j, task in enumerate(tasks):
        first = 2 + 6 * j
        comparisons = (("conventional", 1), ("graph", 2))
        allclasses = defaultdict(set)
        totals = defaultdict(int)
        for bit in range(16):
            t = {
                lane: validate_case(
                    task, driver, lane, bit, claims.pop((lane, bit), [])
                )
                for lane in range(first, first + 6)
            }
            for label, k in comparisons:
                key = task + "_" + label
                for out in range(8):
                    lanes = (first, first + 5, first + k, first + 5 - k)
                    used = 0
                    for mask in overlapping([t[lane][out] for lane in lanes]):
                        expect(not used & mask, "intersecting classes")
                        used |= mask
                        if verify_mask is not None:
                            verify_mask(key, out, bit, mask)
                        allclasses[key].add(
                            (
                                out,
                                bit,
                                (mask & -mask).bit_length() - 1,
                                mask.bit_count(),
                                mask_hash(mask),
                            )
                        )
                    if catalog is not None:
                        expect(
                            used == int(catalog[key]["masks"][16 * out + bit], 16),
                            "ineligible selections",
                        )
                    totals[key] += used.bit_count()
        for label, k in comparisons:
            key = task + "_" + label
            report = sorted(allclasses[key])
            if catalog is not None:
                expect(
                    [tuple(r[:5]) for r in catalog[key]["rows"]] == report,
                    "incorrect grouped masks",
                )
            summary[key] = {
                "count": totals[key],
                "classes": len(report),
                "inventory": sha(repr(report).encode()),
            }
            print(key, totals[key], len(report), flush=True)
    expect(not claims, "unreplayed claim")
    return summary
