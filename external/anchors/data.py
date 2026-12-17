"""Selection and checks for the DaRUS V1 calibration-budget experiment."""

import csv
import hashlib
import io
import itertools
import json
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
EARLIER = HERE.parent / "darus"
DATA = HERE / "records"
EXPORT = BASE / "build" / "anchors"
DONORS = tuple(range(1, 6))
HELD = tuple(range(6, 11))
ANCHORS = tuple(itertools.product((73, 80, 87), (-193, -98, -5), (5, 98, 193)))
OPTIONS = tuple(
    sorted(
        tuple(sorted((13, *choice)))
        for choice in itertools.combinations([i for i in range(27) if i != 13], 3)
    )
)
HEADER = ["dut", "vdd", "vbbn", "vbbp", "frequency", "vdd_current", "status"]
PIN = {
    "data/files.json": "6f5c1f00e9aafd13eefadd9d7a5a2f795dc1e815d67ce63ae5d6c4d98784cd9d",
    "data/fit.csv": "284426c7c26d71fed3862b5b929bec74b307dd3cea0be1d9bbcb7a0bd2354250",
    "source.py": "dbe66a58034ca11133360537302d086b1abaa61b461ddddac0f3bf1d52432374",
    "inputs.json": "1fc76df166622cd8f2648c93e269f843259d1d74e4b07601114b98ddb06c610f",
}
CREDIT = "Tim Strobel (2026), doi:10.18419/DARUS-5866 V1, CC BY 4.0, selected and transformed by Silicon Verdict."


def require(condition, label):
    if not condition:
        raise ValueError(label)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def content(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode(
        "ascii"
    )


def encode(rows):
    f = io.StringIO(newline="")
    csv.writer(f, lineterminator="\n").writerows(rows)
    return f.getvalue().encode("ascii")


def check_files():
    for file, pin in PIN.items():
        require(
            digest((EARLIER / file).read_bytes()) == pin, "prior source changed " + file
        )


@lru_cache(maxsize=1)
def targets():
    check_files()
    with (EARLIER / "data/fit.csv").open() as f:
        used = {tuple(map(int, row[1:4])) for row in list(csv.reader(f))[1:]}
    require(
        len(used) == 359 and not used.intersection(ANCHORS), "changed prior exposure"
    )
    avoid = used.union(ANCHORS)
    avoid.update(itertools.product((72, 88), (-199, 0), (0, 199)))
    result = []

    def key(t):
        return hashlib.sha256(
            f"sv-anchor-1|{t[0]}|{t[1]}|{t[2]}".encode("ascii")
        ).digest(), t

    for v in range(72, 89):
        grid = (
            (v, x, y)
            for x in range(-199, 1)
            for y in range(200)
            if (x or y) and (v, x, y) not in avoid
        )
        result.extend(sorted(grid, key=key)[:12])
    require(len(result) == len(set(result)) == 204, "allocation size")
    return tuple(sorted(result))


def distance(x, y):
    # Common denominator for all squared distances is (16*199)^2.
    return 199**2 * (x[0] - y[0]) ** 2 + 16**2 * sum(
        (a - b) ** 2 for a, b in zip(x[1:], y[1:], strict=True)
    )


def requests(phase):
    require(phase in ("fit", "assessment"), "unknown stage")
    if phase == "assessment":
        return {i: targets() for i in HELD}
    return {
        i: tuple(sorted(ANCHORS + targets())) if i in DONORS else ANCHORS
        for i in DONORS + HELD
    }


@lru_cache(maxsize=4096)
def code(s):
    x = Decimal(s) * 100
    require(x.is_finite() and abs(x - round(x)) <= Decimal(".000001"), "off-grid value")
    return round(x)


def value(s):
    if (
        not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,3})?", s)
        or len(s) > 48
    ):
        return None
    try:
        val = Decimal(s)
    except InvalidOperation:
        return None
    return (
        val
        if val.is_finite() and not val.is_zero() and -100 <= val.adjusted() <= 100
        else None
    )


def sample(path, wanted):
    wanted = set(wanted)
    observed = {}
    seen = bytearray(680000)
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f)
        header = next(rows)
        require(
            header[1:]
            == ["vdd", "vbbn", "vbbp", "frequency", "vdd_current", "jitter", "status"],
            "changed schema",
        )
        for row in rows:
            require(len(row) == 8, "short record")
            t = v, x, y = tuple(map(code, row[1:4]))
            require(
                72 <= v <= 88 and -199 <= x <= 0 and 0 <= y <= 199,
                "unexpected operating point",
            )
            k = ((v - 72) * 200 - x) * 200 + y
            require(seen[k] == 0, "duplicate operating point")
            seen[k] = 1
            if t not in wanted:
                continue
            if row[-1].strip() != "[]":
                observed[t] = ("", "", "flagged")
                continue
            fval, ival = map(value, row[4:6])
            if fval is None or fval < 0 or ival is None:
                observed[t] = ("", "", "invalid")
            else:
                observed[t] = (str(fval), str(ival), "ok")
    return sum(seen), {t: observed.get(t, ("", "", "absent")) for t in sorted(wanted)}


def acquire(phase):
    # Call only after checking the relevant phase's code and data locks.
    check_files()
    from external.darus.source import fetch

    files = json.loads((EARLIER / "data/files.json").read_bytes())
    selected = [HEADER]
    for device, keys in requests(phase).items():
        path, claims = fetch(device)
        spec = files[path.name]
        require(
            all(spec[k] == claims[k] for k in ("size", "sha256", "md5")),
            "wrong data revision",
        )
        count, part = sample(path, keys)
        require(count == spec["grid_rows"], "unexpected file length")
        print(
            "DUT",
            device,
            digest(path.read_bytes()),
            count,
            dict(Counter(q[2] for q in part.values())),
            flush=True,
        )
        selected.extend((device, *t, *v) for t, v in part.items())
    return encode(selected)


def read(blob, phase):
    rows = csv.reader(io.StringIO(blob.decode("ascii"), newline=""))
    require(next(rows) == HEADER, "unexpected table header")
    plan = requests(phase)
    answers = {device: {} for device in plan}
    prior = None
    for row in rows:
        require(len(row) == len(HEADER), "wrong table shape")
        device, *items = map(int, row[:4])
        t = tuple(items)
        require(device in plan and t in plan[device], "wrong phase or target")
        require(prior is None or prior < (device, t), "duplicate or unsorted row")
        prior = device, t
        freq, current, status = row[4:]
        if status == "ok":
            f = value(freq)
            i = value(current)
            require(f is not None and f > 0 and i is not None, "invalid observation")
            answers[device][t] = (Fraction(f), Fraction(i))
        else:
            require(
                status in ("absent", "flagged", "invalid") and not (freq or current),
                "invalid mask",
            )
            answers[device][t] = None
    for k in plan:
        require(set(answers[k]) == set(plan[k]), "missing table row")
    return answers


def signs(points):
    return sorted(
        {1 if pair[1] > 0 else -1 for pair in points.values() if pair is not None}
    )


def complete(points):
    return len(signs(points)) == 1 and None not in points.values()


def cost(pair, order=2):
    f, i = pair
    return abs(i) / f**order


def spread(a, b):
    return (a - b) / (a + b)


def record(blob, name):
    """Store a small, numerical CC BY extract in the run and in its audit trail."""
    require(name in ("fit.csv", "assessment.csv"), "unexpected extract")
    read(blob, name.split(".")[0])
    EXPORT.mkdir(exist_ok=True, parents=True)
    with (EXPORT / name).open("xb") as f:
        f.write(blob)
    print(CREDIT)
    print("Begin-table", name, digest(blob))
    for line in blob.decode().splitlines():
        print("CAL-ROW", line)
    print("End-table", name, digest(blob))
