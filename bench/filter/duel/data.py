"""Decision after bounded-error comparisons of fixed route envelopes."""

import hashlib
import json
import re
from itertools import combinations
from pathlib import Path

ONE = 1000000


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def raw(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode("ascii")


def digest(value):
    return hashlib.sha256(raw(value)).hexdigest()


def load(path):
    def distinct(items):
        d = dict(items)
        require(len(items) == len(d), "duplicate field")
        return d

    def reject(value):
        raise ValueError("expected integer or fraction string")

    return json.loads(
        Path(path).read_bytes(),
        object_pairs_hook=distinct,
        parse_float=reject,
        parse_constant=reject,
    )


def save(path, value):
    with Path(path).open("xb") as f:
        f.write(raw(value))


def validate(p):
    require(
        type(p) is dict
        and set(p) - {"coupling", "ranked"}
        == {"names", "lines", "shared_ppm", "local_ppm", "tests", "budget"},
        "unexpected model fields",
    )
    require(
        p.get("coupling", "shared") in ("shared", "separate", "one-free"), "coupling"
    )
    names = p["names"]
    n = len(names)
    require(
        type(p.get("ranked", n)) is int and 2 <= p.get("ranked", n) <= n, "ranked count"
    )
    require(
        type(names) is list
        and 2 <= n <= 7
        and all(
            type(v) is str and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,38}", v)
            for v in names
        )
        and len({v.lower() for v in names}) == n,
        "distinct labels",
    )
    require(
        type(p["lines"]) is list and len(p["lines"]) == n, "one envelope per choice"
    )

    def ints(v, k):
        return (
            type(v) is list
            and len(v) == k
            and all(type(i) is int and 0 <= i <= 10**12 for i in v)
        )

    for row in p["lines"]:
        require(
            type(row) is list
            and 1 <= len(row) <= 128
            and all(ints(t, 2) and t[0] > 0 for t in row),
            "positive intercept, nonnegative slope",
        )
    require(
        ints([p["shared_ppm"], p["local_ppm"], p["budget"]], 3)
        and p["shared_ppm"] < ONE
        and p["local_ppm"] <= ONE,
        "invalid uncertainty or budget",
    )
    require(type(p["tests"]) is list and len(p["tests"]) <= 24, "test list")
    for t in p["tests"]:
        require(ints(t, 6), "six integers per test")
        i, j, a, b, w, c = t
        require(
            i < n and j < n and i != j and min(a, b, c) > 0 and w <= ONE,
            "invalid comparison",
        )
    return p


def from_wire(data, budget=2, noise=1000):
    kind, names, seeds, paths, _history, settings = data
    m = len(seeds)
    require(
        kind == "wire-1" and m > 0 and len(paths) == len(names) * m and all(paths),
        "need all declared placements",
    )
    require(
        len(set(seeds)) == m and all(type(j) is int and j > 0 for j in seeds),
        "seed identity",
    )
    require(type(settings) is list and len(settings) == 3, "wire settings")
    return validate(
        {
            "names": names,
            "lines": [
                [line for cell in paths[i : i + m] for line in cell]
                for i in range(0, len(paths), m)
            ],
            "shared_ppm": settings[0],
            "local_ppm": settings[1],
            "budget": budget,
            "tests": [
                [i, j, 1, 1, noise, 1] for i, j in combinations(range(len(names)), 2)
            ],
        }
    )


def routes():
    f = Path(__file__).resolve().parents[1] / "stress"
    for file in ("live-paths.json", "paths.json"):
        for group, cases in json.loads((f / file).read_bytes()).items():
            for key, rows in cases.items():
                seeds = sorted(map(int, next(iter(rows.values()))))
                require(
                    all(sorted(map(int, v)) == seeds for v in rows.values()),
                    "missing route",
                )
                yield (
                    group + "-" + key,
                    [
                        "wire-1",
                        list(rows),
                        seeds,
                        [
                            row[str(s)]["segments"]
                            for row in rows.values()
                            for s in seeds
                        ],
                        None,
                        [200000, 10000, 0],
                    ],
                )
