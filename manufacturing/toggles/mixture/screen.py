"""Extremal launch screen. Integer endpoints in 5e13 units per fF."""

import gzip
import hashlib
import struct
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
PLAN = "8f97298f7b46382f81c6f0411a6399f81f34385b21e7e4232c02d8f7d5372790"
FREEZE = "2cd3263585e013da78fe43f900b3cde5506487ed"
SCALE = 50_000_000_000_000
PPM = 1_000_000
N = 65536
DIFFERENTIAL = (0, 25, 50, 75, 100)
COMMON = (0, 1000, 10000)
PINS = {
    "mixed": (
        "8ed5ab0cbc0e81c7e03506f20f3a2e2aa5596a48c427c81b64dc56546519e23a",
        "519e6fb584f54ac079e2157f5b061061c25100507d9be0a8f96b9195c3fba1d4",
        "8e60892a92a98f13fb3e38ea94e34e2acb669c9eb1980814507ee64633ba37c4",
    ),
    "swapped": (
        "3b42188079c5d7254c80df4ab31455c79ea783720e83ece31702d6febf621822",
        "24ef9e4e47bb7da051e6af07a55678eb1e841921d5f4630660d9112a93f4bbd0",
        "a6218c1a6f11ca3f4ca929003294b14aa50400cdfa1506321435fb235ec61feb",
    ),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Bounds(NamedTuple):
    w0: int
    w1: int
    e0: int
    e1: int
    norm0: int
    norm1: int
    tw: int
    te: int

    def margin(self, d):
        return (PPM - d) * self.e0 - (PPM + d) * self.w1, (PPM - d) * self.e1 - (
            PPM + d
        ) * self.w0

    def coarse(self, r, d):
        """Sufficient at a point. Add before testing a workload with repetitions."""
        support = PPM * self.norm1 + d * (self.w1 + self.e1)
        return (PPM - r) * (PPM * self.margin(d)[0] - r * support) - r * r * (
            PPM - d
        ) * self.te

    def add(self, other, k):
        require(type(k) is int and k >= 0, "nonnegative extra multiplicity")
        return Bounds(*(a + k * b for a, b in zip(self, other, strict=True)))


def signal(mode):
    require(
        mode in PINS and digest((HERE / "plan.md").read_bytes()) == PLAN,
        "unknown mixture",
    )
    base = HERE.parent
    paths = (
        base / "shift" / mode / "words.csv.gz",
        base / "shared" / (mode + "-bounds.bin.gz"),
        base / "shift" / mode / "projected.json.gz",
    )
    data = [f.read_bytes() for f in paths]
    require(tuple(map(digest, data)) == PINS[mode], "different observations")
    table = gzip.decompress(data[0]).splitlines()
    raw = gzip.decompress(data[1])
    s = struct.Struct("<8q")
    require(
        len(table) == N + 1
        and len(raw) > N * s.size
        and (len(raw) - N * s.size) % 32 == 0,
        "wrong columns",
    )
    rows = []
    for i, msg in enumerate(table[1:]):
        f = msg.split(b",")
        require(len(f) == 44 and int(f[0]) == i, "wrong launch")
        a, b, c, d = (int(f[q]) for q in (30, 31, 42, 43))
        l, h, x, y, tw0, tw1, te0, te1 = [5 * v for v in s.unpack_from(raw, i * s.size)]
        require(
            0 < a <= b
            and 0 < c <= d
            and a - d <= h
            and b - c >= l
            and l <= h
            and 0 <= x <= y <= b + d
            and 0 <= tw0 <= tw1 <= b
            and 0 <= te0 <= te1 <= d,
            "inconsistent bounds",
        )
        rows.append(Bounds(a, b, c, d, x, y, tw1, te1))
    fields = list(map(sum, zip(*rows, strict=True)))
    x = y = 0
    netlo = nethi = 0
    for p in range(N * s.size, len(raw), 32):
        l, h = (
            5 * int.from_bytes(raw[j : j + 16], "little", signed=True)
            for j in (p, p + 16)
        )
        require(l <= h, "gradient ordering")
        netlo += l
        nethi += h
        x += max(0, l, -h)
        y += max(-l, h)
    require(
        fields[0] - fields[3] <= nethi
        and fields[1] - fields[2] >= netlo
        and y <= fields[5],
        "nonconserving gradients",
    )
    fields[4:6] = x, y
    return Bounds(*fields), rows


def simple(total, rows, d):
    """No common error. Return a strict endpoint on each side, with witness."""
    lo, hi = total.margin(d)
    minimum = min(row.margin(d)[0] for row in rows)
    best, i = min((row.margin(d)[1], i) for i, row in enumerate(rows))
    require(minimum <= best < 0 and lo <= hi, "no adverse direction")
    safe = (lo - 1) // (-minimum) if lo > 0 else -1
    reverse = hi // (-best) + 1 if hi >= 0 else 0
    return safe, reverse, i


def shortlist(total, rows, r, d, target):
    """A launch omitted here cannot break our strict guarantee through target."""
    start = total.coarse(r, d)
    if start <= 0:
        return None
    return [i for i, v in enumerate(rows) if start + target * v.coarse(r, d) <= 0]


if __name__ == "__main__":
    for mode in PINS:
        t, data = signal(mode)
        for d in DIFFERENTIAL:
            safe, k, w = simple(t, data, d)
            print(mode, d, "nominal", safe, k, w)
            for r in COMMON[1:]:
                rows = shortlist(t, data, r, d, k)
                print(
                    " ",
                    r,
                    "coarse",
                    t.coarse(r, d) // (PPM**3 * SCALE),
                    None if rows is None else len(rows),
                )
