"""Five measured passes over the frozen whole panel or its two square members."""

from collections import Counter, defaultdict

from manufacturing.records import digest, formatted, require

from . import design as d

# Keep the two aliases as separate observations at their own addresses.
PASSES = ("alias_final", "complete", "minimum", "alias_complete", "alias_minimum")


def scope(pass_name, item):
    require(pass_name in PASSES, "unknown pass")
    return not pass_name.startswith("alias_") or item.index >= 6


def selected(pass_name, item, schedule):
    if pass_name.endswith("complete"):
        return list(range(len(item.prior)))
    if pass_name.endswith("minimum"):
        return sorted(schedule.get((item.address, item.trial), []))
    require(pass_name == "alias_final", "pass")
    return []


def programs():
    checks, schedule = d.series()
    for k, blob in checks.items():
        require((d.ROOT / k).read_bytes() == blob, "changed query table")
    require(max(i for _, i in schedule) < 48, "additional reset trials needed")
    shots = []
    raw = {}
    summary = {}
    for step, name in enumerate(PASSES):
        mutated = name.startswith("alias_")
        target = bytearray()
        stats = defaultdict(Counter)
        mismatch = {}
        for r in d.cases():
            if not scope(name, r):
                continue
            addrs = selected(name, r, schedule)
            shots.append((step, r.index, r.trial, len(addrs)))
            # (op,reset,cmd,value) only. No expected readback or fault outputs
            # travel to the simulator.
            for i, command in enumerate(r.actions):
                if i == 13:
                    shots.extend((6, 1, k, 0) for k in addrs)
                shots.append(command[:4])
            v = r.swapped if mutated else r.src
            original = r.before({r.src})
            actual = r.before({v})
            pre = bytes(actual[j] for j in addrs)
            post = r.final({v})
            initial = len(target)
            target.extend([128 + v, 208])
            target.extend(pre)
            target.extend([209, 212])
            target.extend(post)
            count = stats[str(r.address)]
            count["pulses"] += 14
            count["guards"] += 3
            count["private_writes"] += 1
            count["swapped"] += int(v != r.src)
            for label, indices, a, b, offset in (
                ("pre", addrs, bytes(original[k] for k in addrs), pre, initial + 2),
                (
                    "post",
                    list(range(len(post) // 2)) * 2,
                    r.truth,
                    post,
                    initial + 4 + len(pre),
                ),
            ):
                count[label + "_bytes"] += len(b)
                bad = [k for k, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
                count[label + "_errors"] += len(bad)
                if bad:
                    k = bad[0]
                    mismatch.setdefault(
                        str(r.address),
                        {
                            "trial": r.trial,
                            "phase": label,
                            "read": indices[k],
                            "pass_byte_offset": offset + k,
                            "expected": a[k],
                            "observed": b[k],
                        },
                    )
        raw[name] = bytes(target)
        summary[name] = {
            "counts": {k: dict(v) for k, v in stats.items()},
            "first_error": mismatch,
            "bytes": len(target),
            "sha256": digest(target),
        }
    body = "".join(" ".join(map(str, q)) + "\n" for q in shots).encode()
    return (
        body,
        raw,
        formatted(
            {
                "plan": d.PLAN,
                "stimulus": digest(body),
                "passes": summary,
                "physical": False,
                "assigned": False,
                "approved": False,
                "decision": "HOLD",
            }
        ),
    )


if __name__ == "__main__":
    import argparse
    import json

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    commands, replies, receipt = programs()
    target = d.ROOT / "predictions.json"
    if args.record:
        with target.open("xb") as f:
            f.write(receipt)
    require(target.read_bytes() == receipt, "prediction drift")
    for label, info in json.loads(receipt)["passes"].items():
        print(label, info["bytes"], info["first_error"])
    print(digest(receipt), len(commands), sum(map(len, replies.values())))
