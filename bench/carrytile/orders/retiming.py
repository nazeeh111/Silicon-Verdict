"""Check the control study with the independent kit reader and quantify retiming.

No imports from the schedule or guard solvers. Adjust only the nominal bypass
request. Holding arithmetic fixed loses the same-clock interpretation.
"""

import argparse
import json
import zipfile
from fractions import Fraction
from itertools import product
from pathlib import Path

from asic.carrytile.bypass.design import write
from manufacturing.records import digest, formatted, require

from . import replay

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "asic/carrytile/encoded/layout/analysis"
SOURCE = "2b883b0499547c62d956405007d030a021330a3a4546bd2e9c273c973e3c792c"
NAME = "retiming.json"
LEVELS = ("arithmetic", "control", "targets", "word", "taps")


def tests(table, width, corner, pins, views):
    """Nominate bits with integer addition. Rebuild bypass polarity from the sums."""
    result = []
    for n, seen, gaps, period, bits, a, q, c, k, registers, selectors in replay.rows(
        table, width, corner, "encode"
    ):
        if not seen or gaps[0] * gaps[1] >= 0 or min(map(abs, gaps)) <= 50_000:
            continue
        pair = []
        for j, order in enumerate(replay.ORDERS):
            key = f"{order}-f{width}-{corner}"
            view = views[key]
            mask = 0
            indices = []
            for lane in range(2):
                i = lane + 2 * j
                b = bits[i]
                target = ((a + q + 1 - c) >> b) & 1
                require(((registers[i] >> b) & 1) != target, "invisible control")
                invert = (1 - c) ^ target
                mask += invert << lane
                indices.append(32 * lane + b)
            require(mask == selectors[j] >> 4, "mask from operand")
            stream = pins[key][mask * 2 + c]
            p = sorted(period[2 * j : 2 * j + 2])
            tap = view["taps_fs"]["fall" if c else "rise"]
            # Ordered constraints and independent raw periods in femtoseconds.
            low = (
                p[0],
                view["unrestricted"]["control_fs"],
                max(stream[x] for x in indices),
                max(stream),
                max(tap),
            )
            pair.append((low, p[1]))
        result.append((n, min(bits), pair))
    return result


def interval(lows, slow, level):
    goal = max(lows[: level + 1])
    return (goal + 50_999) // 1000, (slow - 50_001) // 1000


def recalc(group, level, share):
    """Filter ranges by intersections, then try each left endpoint."""
    rows = []
    for i, (n, _, pair) in enumerate(group):
        (a, b), (c, d) = [interval(u, v, level) for u, v in pair]
        if share:
            a = c = max(a, c)
            b = d = min(b, d)
        if a <= b and c <= d:
            rows.append((a, b, c, d, i, n))
    best = 0
    chosen = []
    ids = []
    for t in sorted({r[0] for r in rows}):
        selected = [r for r in rows if r[0] <= t <= r[1]]
        for s in [t] if share else sorted({r[2] for r in selected}):
            hits = [r for r in selected if r[2] <= s <= r[3]]
            mass = sum(r[5] for r in hits)
            if mass > best:
                best, chosen, ids = mass, [t, s], [r[4] for r in hits]
    return best, chosen, ids


def later(group, level, mass):
    """Enumerate all positive common ticks. Minimize nonnegative bypass offset."""
    events = {}
    for i, (_, _, pair) in enumerate(group):
        (a, b), (c, d) = [interval(u, v, 0) for u, v in pair]
        for t in range(max(a, c), min(b, d) + 1):
            events.setdefault(t, []).append(i)
    require(
        max((sum(group[i][0] for i in ids) for ids in events.values()), default=0)
        == mass,
        "arithmetic enumeration",
    )
    choices = []
    for tick, ids in events.items():
        if sum(group[i][0] for i in ids) != mass:
            continue
        needed = max(
            x for i in ids for low, _ in group[i][2] for x in low[2 : level + 1]
        )
        # The same interval must still meet every nonlaunch path in arithmetic.
        require(
            all(
                tick * 1000 - 25_000 >= low[1] + 25_000
                for i in ids
                for low, _ in group[i][2]
            ),
            "arithmetic command too short",
        )
        sep = max(0, (needed + 50_000 + 999) // 1000 - tick)
        require(
            (tick + sep) * 1000 - 25_000 >= needed + 25_000
            and (not sep or (tick + sep - 1) * 1000 - 25_000 < needed + 25_000),
            "minimum offset",
        )
        choices.append((sep, tick))
    if not choices:
        return {"ticks": 0, "unshifted": 0, "delay_ps": None, "requests_ps": []}
    shift, first = min(choices)
    return {
        "ticks": len(choices),
        "unshifted": sum(step == 0 for step, _ in choices),
        "delay_ps": shift,
        "requests_ps": [first, first + shift],
    }


def check(table, pins, views, records):
    count = 0
    results = {}
    for width, t in product((0, 8, 32), ("ff", "tt", "ss")):
        tests_for_key = tests(table, width, t, pins, views)
        for floor in (0, 1):
            data = [r for r in tests_for_key if r[1] >= floor]
            key = f"{width}/{t}/{floor}"
            expected = records["panels"][key]
            require(expected["cases"] == len(data), "case population")
            for level, name in enumerate(LEVELS):
                for rule in ("common", "separate"):
                    source = expected[rule][name]
                    actual = recalc(data, level, rule == "common")
                    require(
                        actual == (source["mass"], source["ticks_ps"], source["hits"])
                        and str(Fraction(actual[0], 1 << 65)) == source["fraction"],
                        "different " + key + "/" + rule + "/" + name,
                    )
                    count += 1
            base = expected["common"]["arithmetic"]
            shifted = {}
            for level in (2, 3):
                name = LEVELS[level]
                item = later(data, level, base["mass"])
                require(
                    item["ticks"] == base["original_optima"]["ticks"]
                    and item["unshifted"]
                    == expected["common"][name]["original_optima"]["ticks"],
                    "different surviving optima",
                )
                shifted[name] = item
            results[key] = shifted
            print(
                key,
                *(
                    f"{k} +{v['delay_ps']} ps"
                    if v["delay_ps"] is not None
                    else f"{k} unavailable"
                    for k, v in shifted.items()
                ),
                flush=True,
            )
    return count, results


def study():
    raw = (HERE / "controls.json").read_bytes()
    require(digest(raw) == SOURCE, "guard record")
    doc = json.loads(raw)
    kit = HERE.parents[2] / "output/replication/silicon-verdict-orders.zip"
    with zipfile.ZipFile(kit) as packet:
        (member,) = [
            m for m in packet.infolist() if Path(m.filename).name == "timing.u32le"
        ]
        require(member.file_size == 36864, "kit inventory")
        table = replay.timing(packet.read(member))
    body = replay.unpack((HERE / "reference.json.z").read_bytes(), 149715)
    require(digest(body) == doc["table"], "reference periods")
    raw_views = (DATA / "views.json").read_bytes()
    require(
        digest(raw_views)
        == "6312f8f7be9be602d0f57a1b76771c3ccefb7913f987fa5575523537b17322a0",
        "control inputs",
    )
    views = json.loads(raw_views)["views"]
    count, answers = check(table, json.loads(body), views, doc)
    return {
        "schema": "sv-later-bypass-1",
        "source": SOURCE,
        "checked": count,
        "evidence": "model_on_extracted_static_timing",
        "prospective": False,
        "physical": False,
        "measurements": 0,
        "approved": False,
        "decision": "HOLD",
        "panels": answers,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    body = formatted(study())
    if args.out:
        write(args.out, {NAME: body})
    require(((args.out or HERE) / NAME).read_bytes() == body, "offset record")
