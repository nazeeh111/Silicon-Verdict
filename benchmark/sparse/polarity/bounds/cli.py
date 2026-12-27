"""Create or verify an exact bound on a supplied pair of timing choices.

The verification branch imports only the checker and standard library.
Input and proof use integer femtoseconds or reduced fractions in strings.
"""

import argparse
import hashlib
import json
import sys
from fractions import Fraction as Q
from pathlib import Path

from .check import check, verify


def unique(items):
    d = {}
    for k, v in items:
        check(k not in d, "duplicate key")
        d[k] = v
    return d


def number(x):
    check(type(x) in (int, str), "use integers or quoted exact fractions")
    value = Q(x)
    check(str(value) == str(x), "not a reduced fraction")
    return value


def parse(blob):
    case = json.loads(blob, object_pairs_hook=unique)
    check(
        set(case) == {"period_fs", "groups", "error_fs", "first", "second"},
        "unexpected input fields",
    )
    t = case["period_fs"]
    g = case["groups"]
    a, b = case["first"], case["second"]
    check(t and a in t and b in t and t.keys() == g.keys(), "candidate names")
    check(
        all(
            isinstance(t[k], list)
            and isinstance(g[k], list)
            and len(t[k]) == len(t[a]) == len(g[k]) > 0
            for k in t
        ),
        "table shape",
    )
    check(
        all(type(y) is int and y > 0 for row in t.values() for y in row),
        "periods must be positive integers",
    )
    check(all(type(v) is str and v for row in g.values() for v in row), "invalid group")
    limits = case["error_fs"]
    check(
        {v for row in g.values() for v in row} == limits.keys(),
        "missing or extra group",
    )
    box = {}
    for name, bounds in limits.items():
        check(
            isinstance(bounds, list) and len(bounds) == 2, "expected two error limits"
        )
        lo, hi = map(number, bounds)
        check(lo <= hi, "inverted error interval")
        box[name] = (lo, hi)
    return t, g, a, b, box


def encode(item):
    return {
        "value_fs": str(item["value"]),
        "offset_fs": {k: str(v) for k, v in item["offsets"].items()},
        "walks": [[p, q, list(w)] for (p, q), w in sorted(item["walks"].items())],
    }


def decode(spec):
    check(set(spec) == {"value_fs", "offset_fs", "walks"}, "certificate fields")
    walks = unique(((p, q), w) for p, q, w in spec["walks"])
    check(all(isinstance(w, list) for w in walks.values()), "walks must be arrays")
    return {
        "value": number(spec["value_fs"]),
        "offsets": {k: number(v) for k, v in spec["offset_fs"].items()},
        "walks": walks,
    }


def header(blob):
    return {
        "schema": "sv-timing-box-1",
        "input_sha256": hashlib.sha256(blob).hexdigest(),
        "physical": False,
        "approved": False,
    }


def confirm(blob, stored):
    t, g, a, b, box = parse(blob)
    data = json.loads(stored, object_pairs_hook=unique)
    expected = header(blob)
    check(
        data.keys() == expected.keys() | {"bounds_fs", "forward", "reverse"}
        and all(data[k] == v and type(data[k]) is type(v) for k, v in expected.items()),
        "wrong evidence or input",
    )
    lower = -verify(t, g, b, a, box, decode(data["reverse"]))
    upper = verify(t, g, a, b, box, decode(data["forward"]))
    check(
        data["bounds_fs"] == [str(lower), str(upper)] and upper >= lower,
        "incorrect interval",
    )
    return lower, upper


def create(blob):
    from .model import upper

    t, g, a, b, box = parse(blob)
    forward = upper(t, g, a, b, box)
    reverse = upper(t, g, b, a, box)
    result = {
        **header(blob),
        "bounds_fs": [str(-reverse["value"]), str(forward["value"])],
        "forward": encode(forward),
        "reverse": encode(reverse),
    }
    raw = (
        json.dumps(result, indent=2, ensure_ascii=True, sort_keys=True) + "\n"
    ).encode("ascii")
    confirm(blob, raw)
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timing", type=Path)
    parser.add_argument("--verify", metavar="PROOF", type=Path)
    args = parser.parse_args()
    try:
        payload = args.timing.read_bytes()
        if args.verify is None:
            sys.stdout.buffer.write(create(payload))
        else:
            lo, hi = confirm(payload, args.verify.read_bytes())
            print(
                f"Verified loss(first) - loss(second) in [{lo}, {hi}] fs. Timing model only."
            )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        ZeroDivisionError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
