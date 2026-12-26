"""Sharp box bounds for the difference of two worst timing losses.

A context is a pin assignment and a cell corner. A period is stored in
integer fs; radii and the returned bounds are in quarter-femtoseconds.
"""

from itertools import product

from ..program import need

# Order: typical left/right, slow left/right, fast left/right.
PARTITIONS = {
    "free": (0, 1, 2, 3, 4, 5),
    "side": (0, 1, 0, 1, 0, 1),
    "corner": (0, 0, 1, 1, 2, 2),
    "shared": (0, 0, 0, 0, 0, 0),
}
RADII = (0, 2, 5, 10, 25, 50)
PS = 4000


def groups(table, identity, part):
    n = len(part)
    need(
        n > 0
        and table
        and table.keys() == identity.keys()
        and all(
            len(row) == n and all(type(v) is int for v in row) for row in table.values()
        ),
        "incomplete integer table",
    )
    # One group can appear in several rows and columns, always as their product.
    keys = sorted(set(product(identity.values(), part)))
    where = {key: i for i, key in enumerate(keys)}
    return {name: tuple(where[key, c] for c in part) for name, key in identity.items()}


def realized(t, ids, a, b, r, signs):
    count = max(k for row in ids.values() for k in row) + 1
    need(
        type(r) is int
        and r >= 0
        and len(signs) == count
        and all(x in (-1, 1) for x in signs),
        "bad witness",
    )
    times = {
        name: tuple(
            4 * x + r * signs[group] for x, group in zip(row, ids[name], strict=True)
        )
        for name, row in t.items()
    }
    mins = list(map(min, zip(*times.values(), strict=True)))

    def worst(k):
        return max(x - y for x, y in zip(times[k], mins, strict=True))

    return worst(a) - worst(b)


class Upper:
    """Upper envelope over A witnesses of a lower envelope over B witnesses."""

    def __init__(self, t, ids, a, b):
        self.t, self.ids, self.a, self.b = t, ids, a, b
        need(a in t and b in t, "unknown choice")
        self.rows = []
        sites = list(product(range(len(t[a])), sorted(t)))
        count = max(k for row in ids.values() for k in row) + 1
        for c, k in sites:
            # Before subtracting a particular B comparison, the coefficient
            # from A is +1, -1 or zero. The indicated signs maximize the
            # difference simultaneously for every B comparison.
            signs = [-1 if i in ids[b] else 1 for i in range(count)]
            pos, neg = ids[a][c], ids[k][c]
            if pos != neg:
                signs[pos] = 1
                signs[neg] = -1
            intercepts = {}
            for d, j in sites:
                base = 4 * (t[a][c] - t[k][c] - t[b][d] + t[j][d])
                slope = signs[pos] - signs[neg] - signs[ids[b][d]] + signs[ids[j][d]]
                need(slope in (0, 2, 4), "unexpected slope")
                intercepts[slope] = min(base, intercepts.get(slope, base))
            self.rows.append((tuple(sorted(intercepts.items())), tuple(signs), c, k))

    def endpoint(self, r):
        need(type(r) is int and r >= 0, "radius")
        value, signs, c, k = max(
            (min(base + slope * r for slope, base in lines), signs, c, k)
            for lines, signs, c, k in self.rows
        )
        need(
            realized(self.t, self.ids, self.a, self.b, r, signs) == value,
            "unattained bound",
        )
        return {
            "value_quarter_fs": value,
            "signs": list(signs),
            "setting": c,
            "competitor": k,
        }

    def first_nonnegative(self):
        candidates = []
        for lines, *_ in self.rows:
            if any(slope == 0 and base < 0 for slope, base in lines):
                continue
            need(
                all(not slope or base % slope == 0 for slope, base in lines),
                "radius grid",
            )
            candidates.append(
                max([0] + [-base // slope for slope, base in lines if slope])
            )
        if not candidates:
            return None
        r = min(candidates)
        need(
            self.endpoint(r)["value_quarter_fs"] >= 0
            and (r == 0 or self.endpoint(r - 1)["value_quarter_fs"] < 0),
            "first feasible radius",
        )
        return r


class Bounds:
    def __init__(self, t, a, b, identity, part):
        ids = groups(t, identity, part)
        self.upper = Upper(t, ids, a, b)
        self.reverse = Upper(t, ids, b, a)
        initial = self.upper.endpoint(0)["value_quarter_fs"]
        need(
            initial == -self.reverse.endpoint(0)["value_quarter_fs"],
            "unperturbed difference",
        )
        self.erase = (self.upper if initial < 0 else self.reverse).first_nonnegative()

    def interval(self, r):
        high, low = self.upper.endpoint(r), self.reverse.endpoint(r)
        low["value_quarter_fs"] *= -1
        left, right = low["value_quarter_fs"], high["value_quarter_fs"]
        need(
            left <= right
            and (left <= 0 <= right) == (self.erase is not None and r >= self.erase),
            "interval inclusion",
        )
        return low, high


def study(table, a, b, netlists):
    intervals = {}
    for mode in ("source", "mapped"):
        identity = netlists if mode == "mapped" else {j: j for j in table}
        for key, part in PARTITIONS.items():
            profile = Bounds(table, a, b, identity, part)
            initial = None
            samples = {}
            for ps in RADII:
                lower, upper = profile.interval(ps * PS)
                left, right = lower["value_quarter_fs"], upper["value_quarter_fs"]
                if initial is not None:
                    need(
                        left <= initial[0] and right >= initial[1],
                        "bounds shrink with radius",
                    )
                initial = left, right
                samples[str(ps)] = {"low": lower, "high": upper}
            intervals[mode + "-" + key] = {
                "erase_quarter_fs": profile.erase,
                "radii": samples,
            }

    def inside(inner, outer):
        for r in map(str, RADII):
            i, o = (intervals[x]["radii"][r] for x in (inner, outer))
            need(
                i["low"]["value_quarter_fs"] >= o["low"]["value_quarter_fs"]
                and i["high"]["value_quarter_fs"] <= o["high"]["value_quarter_fs"],
                "model inclusion",
            )

    for name in PARTITIONS:
        inside("mapped-" + name, "source-" + name)
    for mode in ("source-", "mapped-"):
        for name in ("side", "corner"):
            inside(mode + name, mode + "free")
            inside(mode + "shared", mode + name)
    return intervals
