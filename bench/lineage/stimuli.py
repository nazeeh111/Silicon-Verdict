"""Check limiting data-path exercise on two functions per practice vehicle."""

from collections import defaultdict
from functools import lru_cache
from types import SimpleNamespace
import re

from characterization.exercise import model, polarity, symbolic
from manufacturing.records import require
from .screen import CORNERS
from ..study import BANKS


@lru_cache(None)
def golden(coefficients):
    """One bit per input word in each of eight output masks."""
    x, y = coefficients
    values = bytes((x * (w % 256) + y * (w // 256)) % 256 for w in range(65536))
    result = []
    for k in range(8):
        packed = bytearray(8192)
        for j, v in enumerate(values):
            packed[j >> 3] |= ((v >> k) & 1) << (j & 7)
        result.append(int.from_bytes(packed, "little"))
    return result


class Inputs(model.Stimulus):
    def __init__(self, bit, coefficients):
        self.coefficients = coefficients
        super().__init__(bit)

    def answers(self, _kind):
        from transitions import flip

        expected = golden(self.coefficients)
        if self.bit is not None:
            return expected, [flip(v, self.bit) for v in expected]
        return tuple(
            [
                sum(((a >> words[t]) & 1) << j for j, words in enumerate(self.records))
                for a in expected
            ]
            for t in (0, 1)
        )


def limits(views, groups, polarity_data, device):
    focus = defaultdict(list)
    for c in CORNERS:
        raw = views[c]
        stamp = polarity_data[c]
        require(
            polarity.sha(raw) == stamp["json_sha256"], "different timing path source"
        )
        cases = polarity.candidates(raw, groups)
        disputes = dict(stamp["second_report_differences"])
        tracks = defaultdict(list)
        for row, edges in zip(cases, stamp["edges"], strict=True):
            lane = int(groups[row["endpoint"][:-2]][-2:])
            path = device.path(row, edges, lane)
            tracks[lane].append((row, path, edges))
        require(set(tracks) == set(range(2, 14)), "missing lane")
        for lane, seq in tracks.items():
            require(
                sorted(p["output"] for _, p, _ in seq) == list(range(8)),
                "incomplete captured byte",
            )
            minimum = min(item["slack"] for item, _, _ in seq)
            for row, path, edges in seq:
                if row["slack"] == minimum:
                    line = {
                        "corner": c,
                        "lane": lane,
                        "bit": path["output"],
                        "endpoint": row["endpoint"],
                        "direction_bits": edges,
                        "dispute": disputes.get(row["endpoint"]),
                        "path_sha256": model.digest_row(row),
                        "launch_bit": path["launch"],
                    }
                    focus[lane].append((line, path))
    return focus


def solve(body, conditions):
    program = [*symbolic.HEADER, *body]
    for term in conditions:
        program.extend(symbolic.block(term))
    program.append("(exit)")
    return symbolic.consensus("\n".join(program) + "\n", len(conditions))


def fixed(pair, query):
    a, b = pair
    return symbolic.both([query, f"(= w #x{b:04x}{a:04x})"])


def single(lane, coefficients, device, requests, scenes):
    """Require settled arithmetic and verify the one-bit reduction independently."""
    cone = device.cone(lane)
    require(
        all(
            not re.match(r"[ab]0\[", w)
            and (not w.startswith("lane_") or w.startswith(f"lane_{lane}."))
            for w in cone[0]
        ),
        "foreign lane or prior storage bit",
    )
    instance = symbolic.Lane(lane, cone, coefficients=coefficients)
    queries = [instance.wrong]
    by_corner = defaultdict(list)
    workload = Inputs(None, coefficients)
    base = device.evaluate(lane, cone, workload)
    cache = {}
    for row, path in requests:
        bit = path["launch"]
        if bit not in cache:
            pop = Inputs(bit, coefficients)
            cache[bit] = device.evaluate(lane, cone, pop)
        witness = model.masks(cache[bit], path, model.FULL)[-1]
        matches = model.masks(base, path, workload.mask)[-1]
        levels = instance.queries(path)
        queries.extend(levels)
        row.update(
            single_count=witness.bit_count(),
            workload_count=matches.bit_count(),
            witness=None,
        )
        require(not matches or witness, "single-bit reduction contradicted")
        if witness:
            index = (witness & -witness).bit_length() - 1
            pair = index, index ^ (1 << bit)
            row["witness"] = model.vector(pair)
            queries.append(fixed(pair, levels[-1]))
            scenes[pair].append(path)
        by_corner[row["corner"]].append((row, path, levels[-1]))
    results = iter(solve(instance.body, queries))
    require(not next(results), "arithmetic mismatch")
    for row, _ in requests:
        answers = [next(results) for _ in symbolic.LEVELS]
        require(
            answers == sorted(answers, reverse=True)
            and bool(row["single_count"]) == answers[-1],
            "incorrect unrestricted witness set",
        )
        row.update(dict(zip(symbolic.LEVELS, answers, strict=True)))
        if row["witness"] is not None:
            require(next(results), "one-bit witness rejected by symbolic replay")
    require(next(results, None) is None, "query count")
    return instance, by_corner


def joint(logic, requests, scenes):
    """Each simultaneous query uses one common pair of arbitrary 16-bit operands."""
    results = []
    for bank in BANKS:
        for pair in bank:
            combined = [line for lane in pair for line in logic[lane].body]
            for corner in CORNERS:
                bundle = [item for lane in pair for item in requests[lane][corner]]
                require(
                    len(bundle) >= 2 and set(pair) == {r["lane"] for r, _, _ in bundle},
                    "missing tied endpoint",
                )
                query = symbolic.both(x for _, _, x in bundle)
                (possible,) = solve(combined, [query])
                prereq = all(r["robust"] for r, _, _ in bundle)
                require(not possible or prereq, "invalid simultaneous witness")
                example = None
                if possible:
                    words = symbolic.witness(SimpleNamespace(body=combined), query)
                    example = model.vector(words)
                    scenes[words].extend(path for _, path, _ in bundle)
                results.append(
                    {
                        "lanes": list(pair),
                        "corner": corner,
                        "individually": prereq,
                        "same_pair": possible,
                        "witness": example,
                        "disputed": any(r["dispute"] is not None for r, _, _ in bundle),
                    }
                )
    return results
