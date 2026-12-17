"""Verify a continuous weight-cap certificate from the two exact per-signal tables."""

import argparse
import csv
import json
from fractions import Fraction as Q
from hashlib import sha256
from io import StringIO
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE / "records/loads"
OLD = HERE.parents[1] / "loading/single/edge-four"
RESULT = BASE / "certificate.json"
SEAL = "256566f28156a152a5abb508ef008e410e6da7262028eb26efac2dc5030e39d0"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def guarantee(values):
    """Return the smallest strict preference for 285 over all real max weights.

    On each interval between reciprocal integers, negative minimum loss
    and negative minimum loss minus maximum loss are affine in the cap.
    Both must be strictly positive. Their minimum is concave there.
    """
    v = sorted(values)
    n = len(v)
    require(n and all(type(x) is Q for x in v), "empty or rounded comparison")
    # No shared prefix code with the exploratory frontier calculation.
    # At max weight 1/k the two signed support functions are exact averages.
    upper = lower = Q(0)
    margins = []
    for k in range(1, n + 1):
        lower += v[k - 1]
        upper += v[-k]
        margin = min(-lower, -lower - upper) / k
        require(margin > 0, f"no strict certificate at 1/{k}")
        margins.append(margin)
    lowest = min(margins)
    return lowest, [i + 1 for i, m in enumerate(margins) if m == lowest]


def named_losses(delta):
    score, near = guarantee(delta.values())
    lo, hi = min(delta.values()), max(delta.values())
    changed = []
    for net in sorted(delta):
        other = [v for key, v in delta.items() if key != net]
        old, new = max(0, -min(other)), max(0, max(other))
        if new >= old:
            changed.append([net, "210" if old < new else "tie"])
    return {
        "n": len(delta),
        "strict_minimum_advantage": str(score),
        "closest_reciprocals": near,
        "adversarial_210": str(max(0, -lo)),
        "adversarial_285": str(max(0, hi)),
        "exceptions_when_omitted_at_cap_one": changed,
    }


def read(folder):
    table = folder / "exact.csv"
    blob = table.read_bytes()
    rows = {}
    labels = ("common_data", "common_clocks", "target_data", "target_clocks")
    for row in csv.DictReader(StringIO(blob.decode())):
        key = row["signal"]
        require(
            key not in rows and all(row[q] in ("0", "1") for q in labels), "inventory"
        )
        rows[key] = (
            Q(row["bare"]),
            Q(row["filler"]),
            {q for q in labels if row[q] == "1"},
        )
    return rows, sha256(blob).hexdigest()


def compute():
    source = (BASE / "choice.json").read_bytes()
    require(sha256(source).hexdigest() == SEAL, "exploratory result")
    raw = json.loads(source)
    a, pin1 = read(OLD)
    b, pin2 = read(BASE)
    require(
        set(a) == set(b)
        and len(a) == 366
        and all(a[x][0] == b[x][0] and a[x][2] == b[x][2] for x in a),
        "different net populations",
    )
    output = {}
    for k in ("all", "target_data", "target_clocks", "common_data", "common_clocks"):
        delta = {x: b[x][1] - a[x][1] for x in a if k == "all" or k in a[x][2]}
        detail = output[k] = named_losses(delta)
        prior = raw["groups"][k]
        require(
            prior["ranges"] == [[1, len(delta), "285"]]
            and prior["at_one"]
            == {"210": detail["adversarial_210"], "285": detail["adversarial_285"]}
            and prior["single_omission"].get("285", 0)
            == len(delta) - len(detail["exceptions_when_omitted_at_cap_one"]),
            "independent calculation disagrees",
        )
        print(
            k,
            detail["closest_reciprocals"],
            float(Q(detail["strict_minimum_advantage"]) / 10**9),
            "fF",
            detail["exceptions_when_omitted_at_cap_one"],
            flush=True,
        )
    return {
        "schema": "sv-fill-cap-1",
        "units": "1e-24 F",
        "physical": False,
        "approved": False,
        "evidence": "analytical_bound_on_printed_capacitors",
        "choice": SEAL,
        "tables": {"210": pin1, "285": pin2},
        "groups": output,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    b = (json.dumps(compute(), sort_keys=True, indent=2) + "\n").encode()
    if args.record:
        with RESULT.open("xb") as f:
            f.write(b)
    require(RESULT.read_bytes() == b, "changed weight certificate")
