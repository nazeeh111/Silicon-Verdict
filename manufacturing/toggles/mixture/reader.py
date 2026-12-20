"""Check fixed-workload endpoints with a different integer scaling and no solver."""

import argparse
import gzip
import hashlib
import json
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = "8f97298f7b46382f81c6f0411a6399f81f34385b21e7e4232c02d8f7d5372790"
REV = "2cd3263585e013da78fe43f900b3cde5506487ed"
COUNT = 65536
KEYS = {"mixed": 3798, "swapped": 3782}
GRID = (0, 1000, 10000)
SPEC = (0, 25, 50, 75, 100)
UNIT = 40_000
# Pinned independently of the output JSON. These identify the signed pin
# vectors, the edge stream and the three input files at the public rebuild.
# Recomputing pin activity from the underlying gates is build.py's job.
STATES = {
    "mixed": "4de59f02491237a1b530d0e3334e743d1e6d0f5402cae5a3738cd4c0c23e6d4f",
    "swapped": "0c302c22955b05c4ddde65d3d486bab3a925d5d1d1189cae8e6d8771729c5905",
}
STREAM = {
    "mixed": "37c8fa57063af2e1c06021c5fee3b48b9654f02ac27ee7adb3a329717c8353d6",
    "swapped": "27e3404384262e8cf1ffd0671eea8bc7a890321453884960e228a7d3c34e7720",
}
PRIOR = {
    "mixed": [
        "8ed5ab0cbc0e81c7e03506f20f3a2e2aa5596a48c427c81b64dc56546519e23a",
        "519e6fb584f54ac079e2157f5b061061c25100507d9be0a8f96b9195c3fba1d4",
        "8e60892a92a98f13fb3e38ea94e34e2acb669c9eb1980814507ee64633ba37c4",
    ],
    "swapped": [
        "3b42188079c5d7254c80df4ab31455c79ea783720e83ece31702d6febf621822",
        "24ef9e4e47bb7da051e6af07a55678eb1e841921d5f4630660d9112a93f4bbd0",
        "a6218c1a6f11ca3f4ca929003294b14aa50400cdfa1506321435fb235ec61feb",
    ],
}


def verify(ok, what):
    if not ok:
        raise ValueError(what)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def inputs(mode, folder):
    src = HERE.parent
    certificate = json.loads((folder / (mode + ".json")).read_bytes())
    compressed = (folder / (mode + "-edges.json.gz")).read_bytes()
    verify(
        certificate["states_sha256"] == STATES[mode]
        and certificate["source_sha256"] == PRIOR[mode],
        "different pin vectors or inputs",
    )
    if folder.resolve() == HERE:
        verify(sha(compressed) == STREAM[mode], "different archival bytes")
    stream = gzip.decompress(compressed)
    by_edge = json.loads(stream)
    data = src / "shift" / mode
    raw = [
        p.read_bytes()
        for p in (
            data / "words.csv.gz",
            src / "shared" / (mode + "-bounds.bin.gz"),
            data / "projected.json.gz",
        )
    ]
    verify(
        certificate["model"] == mode
        and certificate["population"] == COUNT
        and certificate["decision"] == "HOLD"
        and certificate["approved"] is certificate["physical"] is False
        and certificate["freeze"] == REV
        and certificate["score_scale"] == 50 * 10**12
        and certificate["plan_sha256"] == sha((HERE / "plan.md").read_bytes()) == PLAN
        and certificate["endpoints_sha256"] == sha(stream)
        and certificate["source_sha256"] == list(map(sha, raw)),
        "wrong source or claim",
    )
    summary = json.loads((src / "shared" / (mode + "-response.json")).read_bytes())
    frozen = json.loads((data / "result.json").read_bytes())
    blob = gzip.decompress(raw[1])
    words = gzip.decompress(raw[0])
    verify(
        sha(blob) == summary["digest"]
        and sha(gzip.decompress(raw[2])) == frozen["projection"]
        and summary["inputs"]["units_per_fF"] == 10**13
        and summary["physical"] is frozen["physical"] is False
        and sha(json.dumps(by_edge["edges"], separators=(",", ":")).encode())
        == summary["inputs"]["endpoints"],
        "prior model",
    )
    k = len(by_edge["edges"])
    verify(
        certificate["keys"] == k == KEYS[mode]
        and len(blob) == 64 * COUNT + 32 * k
        and certificate["terms"] == len(by_edge["terms"]),
        "length",
    )
    header, *body = words.splitlines()
    cols = header.decode().split(",")
    indexes = [
        cols.index(a + "_full_" + b) for a in ("east", "west") for b in ("lo", "hi")
    ]
    # Each row holds East, West, support and the nonidentical East and West
    # floating contributions. This order differs from the generator.
    split = memoryview(blob)
    values = []
    for i, line in enumerate(body):
        x = line.split(b",")
        verify(i == int(x[0]) == int(x[1]) + 256 * int(x[2]), "wrong stimulus")
        l, u, p, q, v, w, s, t = struct.unpack_from("<8q", split, 64 * i)
        a, b, c, d = (int(x[j]) for j in indexes)
        verify(
            0 < a <= b
            and 0 < c <= d
            and c - b <= u * 5
            and d - a >= l * 5
            and 0 <= p <= q
            and 0 <= s <= t
            and 0 <= v <= w,
            "bad saved launch",
        )
        values.append((a, b, c, d, p * 5, q * 5, t * 5, w * 5))
    verify(len(values) == COUNT, "missing words")
    anchor = list(map(sum, zip(*values, strict=True)))
    head = tail = 0
    for j in range(64 * COUNT, len(blob), 32):
        a, b = (
            int.from_bytes(split[z : z + 16], "little", signed=True)
            for z in (j, j + 16)
        )
        verify(a <= b, "ill-ordered edge total")
        head += 5 * max(0, a, -b)
        tail += 5 * max(b, -a)
    verify(head <= tail <= anchor[5], "triangle")
    anchor[4:6] = head, tail
    vec = by_edge["terms"]
    verify("sum" in vec, "no initial condition")
    for key, lines in vec.items():
        if key == "sum":
            prev = anchor
        else:
            index = int(key)
            verify(str(index) == key and 0 <= index < COUNT, "bad launch address")
            prev = values[index]
        verify(len(lines) == k, "incomplete edge file")
        sums = [0] * 6
        for a, b, c, d in lines:
            verify(
                all(type(v) is int for v in (a, b, c, d))
                and 0 <= a <= b
                and 0 <= c <= d,
                "inconsistent energy",
            )
            for j, n in enumerate(
                (a, b, c, d, max(0, a - d, c - b), max(b - c, d - a))
            ):
                sums[j] += n
        a, b, c, d, dl, dh = sums
        verify(
            a <= prev[3]
            and c <= prev[1]
            and c - b <= prev[1] - prev[2]
            and d - a >= prev[0] - prev[3]
            and dl <= prev[5]
            and dh >= prev[4],
            "retained gradient or multiplier does not match earlier model",
        )
    return certificate, vec, anchor, values


def edge_margin(aggregate, states, extra, weight, rad, diff):
    """Use units of one part in 40,000 and reciprocal shared radii."""
    east = UNIT - diff
    west = UNIT + diff
    margin_lo = east * aggregate[0] - west * aggregate[3]
    margin_hi = east * aggregate[1] - west * aggregate[2]
    if not rad:
        return margin_lo, margin_hi, None
    left = right = 0
    # Start with a complete identical-pair term, then replace the retained
    # portion with its actual branch cost. Keep endpoint dependencies explicit.
    lo_total = aggregate[0] + aggregate[2]
    hi_total = aggregate[1] + aggregate[3]
    command = bytearray()
    for seed, repeat in zip(states, extra, strict=True):
        a, b, c, d = (i + weight * j for i, j in zip(seed, repeat, strict=True))
        lo_total -= b + d
        hi_total -= a + c
        low, high = east * c - west * b, east * d - west * a
        if low > 0:
            left += low
            command.append(2)
        elif high < 0:
            left -= high
            command.append(1)
        else:
            command.append(0)
        right += max(abs(low), abs(high))
    verify(hi_total >= 0, "missing terms")
    right += diff * hi_total
    left += diff * max(0, lo_total)
    low = (rad * margin_lo - right) * (rad - 1) - east * aggregate[6]
    high = (rad * margin_hi - left) * (rad - 1) + west * aggregate[7]
    fixed = margin_hi * rad * (rad - 1)
    verify(low <= min(high, fixed), "contradiction")
    return low, min(high, fixed), sha(command) if high < fixed else None


def confirm(row, lines, uniform, population):
    share = row["common_ppm"]
    diff = row["differential_ppm"]
    verify(share in GRID and diff in SPEC, "bad radii")
    q = 10**6 // share if share else 0
    v = diff // 25
    factor = 25 * (share or 10**6) ** 2
    denom = q * (q - 1) if q else 1
    verify(
        share * q in (0, 10**6)
        and v * 25 == diff
        and row["precision"] == factor * denom * UNIT,
        "wrong units",
    )

    def endpoint(i, n):
        if i is None:
            verify(n == 0, "absent direction")
            vector = lines["sum"]
            full = uniform
        else:
            verify(type(i) is int and 0 <= i < COUNT, "unknown direction")
            vector = lines[str(i)] if share else []
            full = [a + n * b for a, b in zip(uniform, population[i], strict=True)]
        return edge_margin(full, lines["sum"], vector, n, q, v)

    start, finish, _ = endpoint(None, 0)
    verify(
        row["uniform_lower"] == factor * start
        and row["uniform_upper"] == factor * finish,
        "wrong uniform bound",
    )
    a, b = UNIT - v, UNIT + v
    minimum, idx = min((a * x[1] - b * x[2], i) for i, x in enumerate(population))
    upper0 = a * uniform[1] - b * uniform[2]
    nominal = max(0, upper0 // (-minimum) + 1) if upper0 >= 0 else 0
    verify(
        minimum < 0
        and idx == row["anchor_word"]
        and nominal == row["nominal_common_zero_upper"],
        "wrong nominal competitor",
    )
    attack = row["reversed_at"]
    selected = row["repeated_word"]
    end = row["anchor_upper"]
    verify(0 <= attack <= end <= nominal, "unsupported reversal count")
    _, loss, pattern = endpoint(selected, attack)
    verify(
        loss < 0
        and row["reversed_upper"] == factor * loss
        and pattern == row["common_corner"],
        "adversary does not suffice",
    )
    if end:
        verify(
            endpoint(idx, end)[1] < 0 and endpoint(idx, end - 1)[1] >= 0,
            "bad screening point",
        )
    elif finish >= 0:
        raise ValueError("premature uniform reversal")
    safe = row["strict_through"]
    verify(
        row["open_integers"] == attack - (safe + 1 if safe is not None else 0),
        "misreported gap",
    )
    if safe is None:
        verify(
            start <= 0
            and not row["retained"]
            and row["strict_word"] is row["strict_lower"] is None,
            "missing lower proof",
        )
        return
    verify(start > 0 and 0 <= safe < attack, "unsupported budget")
    best = (None, None)
    retained = []
    for i, x in enumerate(population):
        bound = (a * x[0] - b * x[3]) * denom
        if q:
            bound -= (q - 1) * (UNIT * x[5] + v * (x[1] + x[3])) + a * x[6]
        if start + end * bound > 0:
            floor = start + safe * bound
        else:
            retained.append(i)
            floor = endpoint(i, safe)[0]
        verify(floor > 0, "unproved strict order")
        if best[0] is None or best[0] > floor:
            best = (floor, i)
    verify(
        retained == row["retained"]
        and best[1] == row["strict_word"]
        and best[0] * factor == row["strict_lower"],
        "wrong protected set",
    )
    if safe + 1 < attack:
        verify(
            any(endpoint(i, safe + 1)[0] <= 0 for i in retained), "gap can be tightened"
        )
    if not share:
        verify(safe == nominal - 1, "nominal gap")


def audit(mode, folder=HERE):
    doc, vectors, initial, rows = inputs(mode, folder)
    scenario = doc["conditions"]
    verify(
        [(v["differential_ppm"], v["common_ppm"]) for v in scenario]
        == [(d, g) for d in SPEC for g in GRID],
        "incomplete condition grid",
    )
    for item in scenario:
        confirm(item, vectors, initial, rows)
    prediction = scenario[5]["strict_through"]
    verify(
        doc["tests"]
        == {
            "strict_at_20_percent": prediction is not None and prediction >= 16384,
            "nominal_reversal_by_262144": scenario[0]["reversed_at"] <= 262144,
        },
        "forecast",
    )
    print(
        mode,
        len(rows),
        "launches",
        len(scenario),
        "conditions",
        doc["tests"],
        "HOLD",
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=HERE)
    cli.add_argument("--mode", choices=KEYS)
    opt = cli.parse_args()
    for mode in [opt.mode] if opt.mode else KEYS:
        audit(mode, opt.folder)
