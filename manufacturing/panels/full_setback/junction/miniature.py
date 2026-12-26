"""Compare both geometric bounds to exact optima on reduced 5 nm grids."""

import itertools
import random
import subprocess
from collections import Counter
from functools import lru_cache

from manufacturing.panels.full_setback import oracle as small
from manufacturing.records import require


def exact(items):
    """Exhaust the compatible subsets without cuts or an ordering assumption."""
    items = sorted(items, key=lambda b: (-small.area(b), b))
    allowed = [
        sum(1 << j for j in range(i + 1, len(items)) if small.clear(r, items[j]))
        for i, r in enumerate(items)
    ]

    @lru_cache(None)
    def visit(rest):
        best = 0
        while rest:
            one = rest & -rest
            j = one.bit_length() - 1
            rest ^= one
            best = max(best, small.area(items[j]) + visit(rest & allowed[j]))
        return best

    return visit((1 << len(items)) - 1)


def trials():
    yield from [
        (w, h, [])
        for w, h in [(9, 9), (13, 13), (19, 20), (20, 19), (15, 23), (21, 21), (30, 14)]
    ]
    yield 20, 20, [(0, 0, 20, 20)]
    yield 36, 15, [(15, 3, 16, 13)]
    yield 13, 36, [(4, 17, 7, 18)]
    rng = random.Random(847255)
    for _ in range(244):
        w, h = (rng.randrange(13, 25) for _ in "xy")

        def wire(w=w, h=h):
            x, y = rng.randrange(w), rng.randrange(h)
            return x, y, min(w, x + rng.randint(1, 4)), min(h, y + rng.randint(1, 4))

        yield w, h, [wire() for _ in range(rng.randint(1, 4))]


def encode(rows):
    data = []
    for w, h, obs in rows:
        data.append(f"{w * 5} {h * 5} {len(obs)} 0")
        data.extend(" ".join(str(x * 5) for x in r) for r in obs)
    return ("\n".join(data) + "\n").encode("ascii")


def check(exe_a, exe_b):
    cases = list(trials())
    batch = encode(cases)

    def stream(exe):
        out = subprocess.check_output([exe], input=batch, timeout=900)
        return iter(out.decode("ascii").splitlines())

    stages, direct = stream(exe_a), stream(exe_b)
    result = Counter()
    for w, h, obs in cases:
        sup, options = small.catalog(w, h, obs)
        answer = exact(options)
        groups = {}
        witness = []
        while True:
            tag, *raw = next(stages).split()
            values = list(map(int, raw))
            if tag == "final":
                n, closed, held, gain, slack = values
                require(
                    n == len(groups)
                    and gain % 25 == slack % 25 == 0
                    and closed
                    == sum(s == min(b, d) for _, s, _, b, _, d in groups.values())
                    and 0 <= held <= len(witness)
                    and sum(s for _, s, *_other in groups.values()) * 25 == gain
                    and sum(min(b, d) for _, _, _, b, _, d in groups.values()) * 25
                    == gain + slack,
                    "small totals",
                )
                break
            if tag == "group":
                k, count, n, prior, score, ceil, a, b, c, d, x, y, u, v = values
                require(
                    k == len(groups) and n == prior == 0 and score <= ceil == min(b, d),
                    "small group",
                )
                groups[(x, y, u, v)] = (count, score, a, b, c, d)
            else:
                require(tag == "accept" and values[1] == 0, "small edit")
                for _ in range(values[2]):
                    rec = list(map(int, next(stages).split()))
                    require(
                        len(rec) == 4 and all(x % 5 == 0 for x in rec), "witness grid"
                    )
                    witness.append(tuple(x // 5 for x in rec))
        checked = {}
        while True:
            tag, *raw = next(direct).split()
            if tag == "end":
                require(list(map(int, raw)) == [len(checked)], "zone total")
                break
            require(
                tag == "limit" and len(raw) == 10 and raw[4:6] == ["0", "0"],
                "zone record",
            )
            checked[tuple(map(int, raw[:4]))] = tuple(map(int, raw[6:]))
        require(
            {k: v[2:] for k, v in groups.items()} == checked,
            f"independent small ranges {w, h, obs, checked, groups}",
        )
        require(sum(v[0] for v in groups.values()) == len(sup), "support count")
        require(
            all(r in options for r in witness)
            and all(small.clear(a, b) for a, b in itertools.combinations(witness, 2))
            and sum(map(small.area, witness)) == gain // 25,
            "small witness",
        )
        require(gain <= answer * 25 <= gain + slack, "small exhaustive bound")
        result.update(
            cases=1,
            legal=len(options),
            supports=len(sup),
            components=len(groups),
            exact_upper=int(answer * 25 == gain + slack),
            positive=int(answer > 0),
            both=int(slack == 0),
            several=int(len(groups) > 1),
        )
    require(next(stages, None) is next(direct, None) is None, "trailing records")
    return dict(sorted(result.items()))
