"""Read SDF independently into register-pair lower bounds and certify the reserve limit."""

import argparse
import re
import zlib
from functools import lru_cache

from asic.carryjoint.assay import DelayFile
from asic.carrytile.bypass import review
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import bounds, count, probes
from . import protocol as wire

ROOT = count.ARCHIVE
LIMITS = ROOT / "limits.json.z"
HOLD = "51efb29465b68c5228910c7876df7bf46544f1fc4d03e3fe2f7f4ced9246655f"


def reserve(table, cq, enabled):
    """Strict inequality. A safe ordering below the limit and a closed set at equality."""

    def gaps(safe):
        delta = {
            i: (cq[i] if i in safe else 0)
            for i in table
            if i not in safe or i in enabled
        }
        return {
            j: min((v + delta[i] for i, v in pairs.items() if i in delta), default=None)
            for j, pairs in table.items()
            if j not in safe
        }

    def ranks(row):
        return [(j, float("inf") if v is None else v) for j, v in row.items()]

    safe = set()
    stages = []
    while len(safe) < len(table):
        available = ranks(gaps(safe))
        best = max(v for _, v in available)
        chosen = sorted(j for j, v in available if v == best)
        require(chosen, "no progressing stage")
        stages.append([None if best == float("inf") else best, chosen])
        safe.update(chosen)
    boundary = min(v for v, _ in stages if v is not None)

    # A batch is certified using only earlier batches. At equality
    # repeatedly exhaust everything strictly above the limiting value.
    def prove(allowance):
        safe = set()
        steps = []
        while True:
            choices = [j for j, g in ranks(gaps(safe)) if g > allowance]
            if not choices:
                break
            safe.update(choices)
            steps.append(sorted(choices))
        return sorted(set(table) - safe), steps

    blocked, _ = prove(boundary)
    empty, steps = prove(boundary - 1)
    require(blocked and not empty, "no strict boundary")
    return {
        "critical": boundary,
        "blocked_at_limit": blocked,
        "stages_below_limit": steps,
    }, prove


def compare(doc, net, name, enabled, reported):
    body = bounds.sdf(doc, name)
    delays = DelayFile(net, doc, name, body)
    by_name = {n: j for j, n in net.state.items()}
    apertures = {}
    for chunk in body.decode().split("\n (CELL\n")[1:]:
        where = re.search(r"\(INSTANCE (\w+)\)", chunk)
        if not where or where[1] not in by_name:
            continue
        records = re.findall(
            r"\(HOLD \((\w+) D\) \(posedge CLK\) \(([^()]+)\)\)", chunk
        )
        require(
            sorted(s for s, _ in records) == ["negedge", "posedge"], "both hold limits"
        )
        limits = [
            int(v.replace(".", ""))
            for _, triple in records
            for v in triple.split(":")
            if re.fullmatch(r"-?[0-9]+\.\d{3}", v)
        ]
        require(len(limits) == 6, "hold delay field")
        apertures[by_name[where[1]]] = max(0, 2 * max(limits) + 1)

    def source(n, p):
        w = net.pins[n][p]
        return net.drivers.get(w)

    def small(n, p, wire):
        values = [
            delays.interconnect(n, p, j) if wire else delays.arcs[n, p, j]
            for j in (0, 1)
        ]
        return max(0, min(x for x, _ in values) * 2 - 1)

    def clock(n):
        # Walk just the positive transition back to the pad. DelayFile.clock
        # on its own does not incorporate the rounding sensitivity.
        pin = "CLK"
        low = high = 0
        seen = set()
        while True:
            require(n not in seen, "clock loop")
            seen.add(n)
            a, b = delays.interconnect(n, pin, 0)
            low += max(0, 2 * a - 1)
            high += 2 * b + 1
            driver = source(n, pin)
            if driver is None:
                require(net.pins[n][pin] == "clk", "clock source")
                return low, high
            require(net.kind[driver].startswith("sg13cmos5l_buf_"), "clock buffer")
            n, pin = driver, "A"
            a, b = delays.arcs[n, pin, 0]
            low += max(0, 2 * a - 1)
            high += 2 * b + 1

    @lru_cache(None)
    def shortest(n, p):
        """All launching registers with a path to this input pin."""
        driver = source(n, p)
        if driver is None:
            require(net.pins[n][p] != "clk", "clock reaches data")
            return {}
        t = small(n, p, True)
        if driver in by_name:
            return {by_name[driver]: t}
        out = {}
        for port in net.pins[driver]:
            if port == net.out[driver]:
                continue
            inc = small(driver, port, False) + t
            for j, d in shortest(driver, port).items():
                out[j] = min(d + inc, out.get(j, d + inc))
        return out

    clocks = {j: clock(n) for j, n in net.state.items()}
    cq = {j: small(n, "CLK", False) for j, n in net.state.items()}
    table = {
        j: {
            i: clocks[i][0] + distance - clocks[j][1] - apertures[j]
            for i, distance in shortest(n, "D").items()
        }
        for j, n in net.state.items()
    }
    require(len(table) == len(apertures) == 142, "register coverage")
    conventional = sorted(
        (min((d + cq[i], i) for i, d in parents.items()), j)
        for j, parents in table.items()
    )
    expected = [[dst, src, v] for (v, src), dst in conventional]
    require(
        reported["rows"] == sorted(expected, key=lambda r: (r[2], r[0], r[1])),
        "contamination matrix differs",
    )
    result, prove = reserve(table, cq, enabled)
    for test in reported["screens"]:
        unresolved, steps = prove(test["reserve"])
        require(
            test["inductive"]
            == {
                "safe": 142 - len(unresolved),
                "rounds": steps,
                "unresolved": unresolved,
            }
            and test["conventional"] == sum(x[2] > test["reserve"] for x in expected)
            and test["all_register_margin"]
            == min(r[2] for r in expected) - test["reserve"],
            "sampling screen differs",
        )
    result["paths"] = sum(map(len, table.values()))
    result["matrix_sha256"] = digest(formatted(table))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    verify(args.fetch)
    if args.fetch:
        probes.obtain(wire.LAYOUTS)
    archived = count.decode(ROOT / "hold.json.z")
    require(digest(formatted(archived)) == HOLD, "unbound sampling census")
    tables = {}
    for mode in wire.LAYOUTS:
        doc = review.delivered(mode)
        net = probes.Network(
            probes.bound(doc["pin"]["evidence"], probes.NET, doc["net_sha256"]), 64
        )
        info = archived["layouts"][mode]
        require(info["switching"] == [288, 289, 330, 331], "switching union")
        tables[mode] = {}
        for name in bounds.NAMES:
            row = compare(doc, net, name, set(info["switching"]), info[name])
            tables[mode][name] = row
            print(
                mode,
                name,
                row["paths"],
                "register pairs, critical reserve",
                row["critical"] / 2,
                "ps, unresolved at equality",
                len(row["blocked_at_limit"]),
                flush=True,
            )
    report = formatted(
        {
            "schema": "sv-sampling-limit-1",
            "evidence": "bounded_SDF_model",
            "physical": False,
            "unit_fs": 500,
            "hold_sha256": HOLD,
            "layouts": tables,
        }
    )
    if args.record:
        with LIMITS.open("xb") as f:
            f.write(zlib.compress(report, 9))
    require(formatted(count.decode(LIMITS)) == report, "reserve analysis changed")
    print(digest(report))


if __name__ == "__main__":
    main()
