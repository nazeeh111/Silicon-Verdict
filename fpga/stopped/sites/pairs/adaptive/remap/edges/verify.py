"""Independent verifier for the three-operand arithmetic decision.

Run with python3 -IB. Reads raw columns. The lower cost proof permits all
addresses at every step, even repeats. It uses no query dominance, residue
compression or frontier produced by the construction.
"""

import gzip
import json
from collections import Counter, defaultdict
from functools import cache
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
LATTICE = range(65536)
PINS = (
    (
        "recordings/four",
        "4d4dfbbee797078585240d4d70693f6f35587e1e798a0ec9bdad03fc6b785ae3",
    ),
    (
        "recordings/exchange4",
        "e876a386f13e31a8a4ad3bfc1e87c20ee608d0508563af1a7d276d79528ee5c4",
    ),
    (
        "adaptive/remap/records/four",
        "6ef62b01cbc7095c5444a38e03a3dc3d5d0a620558cb8627ae6d1a6cb6222b8e",
    ),
    (
        "adaptive/remap/records/exchange4",
        "62bd65bf28082e7c6d138d50846a494216901a8aaad4302c31751104d3e506e1",
    ),
)


def verify(ok, reason):
    if not ok:
        raise ValueError(reason)


def source():
    for k, (name, digest) in enumerate(PINS):
        root = HERE.parents[2] / name
        raw = (root / "index.json").read_bytes()
        verify(sha256(raw).hexdigest() == digest, "wrong dictionary")
        spec = json.loads(raw)
        zipped = (root / "columns.bin.gz").read_bytes()
        verify(sha256(zipped).hexdigest() == spec["gzip"], "changed samples")
        data = gzip.decompress(zipped)
        cols = [data[j : j + 65536] for j in range(0, len(data), 65536)]
        verify(
            len(set(cols)) == len(cols) == spec["columns"] and len(cols[-1]) == 65536,
            "different columns",
        )
        groups = Counter()
        for j, row in enumerate(spec["rows"]):
            if k >= 2 or j != 42:
                groups[tuple(cols[i] for i in row[2:10])] += 1
        yield groups


def next_value(x):
    a, q = x & 255, x >> 8
    y = (a + (a << 2) + (a << 4) + q + (q << 3) + (q << 4)) & 255
    return 256 * y + a


def inventory(images):
    """Binary tests on 3,170 labels, with one representative per class."""
    count = 0
    representatives = 0
    ordinary = defaultdict(int)
    required = []
    for i, groups in enumerate(images):
        healthy = next(iter(groups))[0]
        verify(
            healthy == bytes(next_value(k) >> 8 for k in LATTICE), "healthy trajectory"
        )

        @cache
        def differs(col, healthy=healthy):
            return int.from_bytes(
                bytes(a != b for a, b in zip(col, healthy, strict=True)), "little"
            )

        for j, (row, m) in enumerate(groups.items()):
            representatives |= 1 << count
            mask = 0
            for field in row:
                mask |= differs(field)
            verify(bool(mask) == bool(j), "wrong arithmetic class")
            predicate = mask.to_bytes(65536, "little")
            if (i, j) in ((2, 138), (0, 1), (0, 218)):
                required.append(predicate)
            ordinary[predicate] |= ((1 << m) - 1) << count
            count += m
    verify(count == 3170 and representatives.bit_count() == 1762, "population")
    verify(len(required) == 3 and all(map(any, required)), "packing")
    all_bits = (1 << count) - 1
    pass_group = ordinary[bytes(65536)]
    verify(
        pass_group.bit_count() == 58
        and (pass_group & representatives).bit_count() == 4,
        "healthy weight",
    )

    @cache
    def misses(flags):
        return all_bits ^ sum(
            m for yes, m in zip(flags, ordinary.values(), strict=True) if yes
        )

    pass_at = [misses(pattern) for pattern in zip(*ordinary, strict=True)]
    actions = []
    for x in LATTICE:
        y = next_value(x)
        z = next_value(y)
        # Check every repeated-edge trajectory, without assuming a
        # residue period or a particular location in the physical design.
        verify(sum(bool(r[x] or r[y] or r[z]) for r in required) <= 1, "shared witness")
        actions.append((pass_at[x], pass_at[y], pass_at[z]))
    return all_bits, representatives, pass_group, actions


def lower(active, actions, limit):
    """Look for a cheaper ordered cover. Failed labels leave the state."""
    states = {active: 0}
    evidence = []
    for j in range(3):
        out = {}
        checked = 0
        for state, previous in states.items():
            prefix = previous + state.bit_count()
            for a, b, c in actions:
                checked += 1
                left = state & a
                second = left & b
                tail = second & c
                used = prefix + left.bit_count() + second.bit_count()
                if used + tail.bit_count() >= limit or (j == 2 and tail):
                    continue
                out[tail] = min(used, out.get(tail, limit))
        evidence.append([len(states), checked, len(out)])
        states = out
    verify(not states, "cheaper valid order found")
    return evidence


def inspect(order, active, pass_group, actions):
    tail = active
    hist = Counter()
    for j, x in enumerate(order):
        for stage, mask in enumerate(actions[x], 1):
            exposed = tail & ~mask
            if exposed:
                hist[str(j * 3 + stage)] = exposed.bit_count()
            tail &= mask
    hist["accepted"] = (tail & pass_group).bit_count()
    if tail & ~pass_group:
        hist["missed"] = (tail & ~pass_group).bit_count()
    total = sum(
        (int(k) if k.isdigit() else len(order) * 3) * m for k, m in hist.items()
    )
    return {"at_first": dict(hist), "cost": total, "population": active.bit_count()}


def verify_certificate():
    path = HERE / "costs.json"
    data = json.loads(path.read_bytes())
    verify(
        data["protocol"] == sha256((HERE / "plan.md").read_bytes()).hexdigest()
        and data["minimum_operand_pairs"] == data["steps_per_operand"] == 3
        and data["physical"] is data["approved"] is False
        and data["decision"] == "HOLD",
        "contract",
    )
    masks, representatives, healthy, actions = inventory(list(source()))
    verify(set(data["optima"]) == {"classes", "labels"}, "weight definitions")
    # Deliberately loop over all 65,536 addresses, with duplicates.
    for key, active in (("classes", representatives), ("labels", masks)):
        for row in [*data["optima"].values(), *data["comparisons"].values()]:
            order = row["order"]
            verify(
                len(set(order)) == len(order)
                and all(type(x) is int and x in LATTICE for x in order),
                "invalid operand",
            )
            verify(
                inspect(order, active, healthy, actions) == row[key],
                "cost or histogram",
            )
        chosen = data["optima"][key]
        verify(
            len(chosen["order"]) == 3 and "missed" not in chosen[key]["at_first"],
            "incomplete cover",
        )
        target = chosen[key]["cost"]
        fixed = 9 * (active & healthy).bit_count()
        proof = lower(active & ~healthy, actions, target - fixed)
        print(
            key,
            "minimum",
            target,
            "including",
            fixed,
            "healthy-equivalent trials, frontiers",
            proof,
            flush=True,
        )
    print("Full-domain lower bounds met. Conditional arithmetic model only.")


if __name__ == "__main__":
    verify_certificate()
