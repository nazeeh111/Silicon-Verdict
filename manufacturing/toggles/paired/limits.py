"""How large an independent relative perturbation can a unique winner resist?"""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from .. import audit
from ..audit import ensure

HERE = Path(__file__).resolve().parent
PLAN = "3e30066d638114c269542bd5d5829cdfe8d75d5c9f09e5a55d907a75cf547234"
REV = "130a0c2544d87baf1b4217e42396da4817430722"
PPB = tuple(10**k for k in range(8))
UNIT = 10**15


def ordered(scores):
    ensure(
        len(scores) > 1 and all(0 <= lo <= hi for lo, hi in scores), "bad score range"
    )
    winner = min(range(len(scores)), key=lambda i: scores[i][1])
    a, b = scores[winner]
    others = scores[:winner] + scores[winner + 1 :]
    c = min(v[0] for v in others)
    d = min(v[1] for v in others)
    ensure(b < c, "no robustly unique winner")
    return winner, (a, b, c, d)


def radius(box):
    a, b, c, d = box
    # Outward integer rounding in 10^-15 per unit, before order statistics.
    return (c - b) * UNIT // (c + b), -((a - d) * UNIT // (d + a))


def counts(box, t):
    """Lower and upper indicator of a strict winner for t parts per billion."""
    ensure(0 <= t < 10**9 and type(t) is int, "invalid disturbance")
    a, b, c, d = box
    return (10**9 + t) * b < (10**9 - t) * c, (10**9 + t) * a < (10**9 - t) * d


def profile(mode):
    ensure(audit.hashbytes((HERE / "plan.md").read_bytes()) == PLAN, "different study")
    _, _, doc, rows = audit.records(mode)
    keys = audit.CANDIDATES[mode]
    totals = [[0, 0] for _ in keys]
    low = []
    high = []
    indicators = {k: [0, 0] for k in PPB}
    fingerprint = sha256()
    examples = {}
    unchanged = 0
    first = None
    for r in rows:
        word = int(r[0])
        scores = [(int(r[23 + 12 * j]), int(r[29 + 12 * j])) for j in range(len(keys))]
        if not int(r[3]):
            ensure(all(pair == (0, 0) for pair in scores), "invalid control")
            unchanged += 1
            continue
        for agg, (v, w) in zip(totals, scores, strict=True):
            agg[0] += v
            agg[1] += w
        winner, box = ordered(scores)
        ensure(r[14] == keys[winner] and r[15] == "1", "inconsistent full order")
        l, u = radius(box)
        ensure(0 <= l <= u <= UNIT, "inverted tolerance")
        low.append(l)
        high.append(u)
        if first is None or (u, word) < first:
            first = (u, word)
        if word in doc["examples"].values():
            examples[str(word)] = [l, u]
        fingerprint.update(f"{word},{winner},{l},{u}\n".encode())
        for k, acc in indicators.items():
            sure, possible = counts(box, k)
            acc[0] += sure
            acc[1] += possible
    size = len(low)
    ensure(size == 65280 and unchanged == 256 and first is not None, "invalid frame")
    low.sort()
    high.sort()
    idx, uniform = ordered(totals)
    ensure(doc["slices"]["all"]["average"] == [keys[idx]], "wrong mean optimum")
    return {
        "assignment": mode,
        "parent": audit.PINS[mode],
        "controls": unchanged,
        "changing": size,
        "radii_sha256": fingerprint.hexdigest(),
        "radius_examples": examples,
        "smallest_upper_word": first[1],
        "confirmed_minimizer": low[1] > high[0],
        "nearest_ranks": {
            str(r): [low[r - 1], high[r - 1]]
            for r in (1, (size + 19) // 20, (size + 1) // 2)
        },
        "strict_winners_at_ppb": {str(k): v for k, v in indicators.items()},
        "uniform": {
            "winner": keys[idx],
            "radius": radius(uniform),
            "sums": dict(zip(keys, totals, strict=True)),
        },
    }


def output(data, dest, record):
    raw = (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()
    if record:
        with dest.open("xb") as f:
            f.write(raw)
    ensure(dest.read_bytes() == raw, "changed result " + dest.name)
    print(dest.name, audit.hashbytes(raw), "HOLD", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    result = {
        "plan": PLAN,
        "revision": REV,
        "units_per_one": UNIT,
        "physical": False,
        "approved": False,
        "model": "independent relative boxes for printed capacitances on fixed graphs",
        "assignments": {},
    }
    for mode in audit.CANDIDATES:
        tab = profile(mode)
        print(
            mode,
            tab["nearest_ranks"],
            tab["strict_winners_at_ppb"],
            tab["uniform"]["radius"],
            flush=True,
        )
        result["assignments"][mode] = tab
    output(result, HERE / "radii.json", args.record)


if __name__ == "__main__":
    main()
