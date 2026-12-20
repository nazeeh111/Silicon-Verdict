"""Standalone audit of the fixed test schedule. Run with python3 -IB.

Use integer addition to predict every pin hit, without the RTL generator, path
checker, optimizer or any third-party dependency. Read only the published inputs
and reports. The archived support counts themselves come from the symbolic jobs.
"""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "records"
LOCK = "973a72a73016806381326d9736cc002d75075b61ad004381e8db52fe5c4b7f91"
MANIFESTS = {
    "carrytile": "96e70a1afdf1d97fa166e21f7c512c77cda027051b75817f0d1c6339a74824c1",
    "carryrace": "d2c3c7ff2e227ec48b773a064a0ac36547ae9d05adbc724163489eb6ee059189",
    "carrybase": "527fae641509e816fb306df7bfce4e44a98bf440b87603705b3424b11900cb50",
}
POLICIES = ("broadcast", "private", "ordered", "assignment")
FULL = 2**32 - 1
CORNERS = ("ff", "tt", "ss")


def require(ok, what):
    if not ok:
        raise ValueError(what)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (
        json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()


def read(path, expected):
    data = path.read_bytes()
    if path.suffix == ".gz":
        data = gzip.decompress(data)
    require(digest(data) == expected, "digest " + str(path))
    return json.loads(data)


def archive(group):
    base = ROOT / "pins" / group
    receipt = json.loads((base / "manifest.json").read_bytes())
    m = receipt["manifest"]
    require(
        digest(encoded(m)) == MANIFESTS[group]
        and m["conclusion"] == "success"
        and len(m["files"]) == 8,
        "manifest",
    )

    def get(name):
        doc = read(
            base / (name + ".json.gz"),
            m["files"]["audit/carryline-reports/" + name + ".json"],
        )
        require(
            doc["approved"] is doc["physical"] is False and doc["scheduled"] == LOCK,
            "assay scope",
        )
        return doc

    return get


def floor(sample, sign):
    """Count the most specific low-bit residues for each lane and for their union."""
    lanes = [set(), set()]
    for corner in sample.values():
        for j, end in enumerate(corner["arithmetic"][sign][:64]):
            k = 1 << (j % 32)
            # Initial sum bit is the low carry, XOR each operand bit.
            flip = int(end["end_direction"]) ^ int(sign == "fall")
            lanes[j // 32].add((2 * k, k - 1 + k * flip))

    def count(residues):
        return sum(
            not any(d > m and s % m == r for d, s in residues) for m, r in residues
        )

    n = max(map(count, lanes))
    b = count(lanes[0] | lanes[1])
    return n, b


def decode(op, index, carry, bypass, policy):
    """Replay writes in bus order and construct the reply from the stored bytes."""
    require(
        op["index"] == index
        and op["policy"] == policy
        and op["bypass"] is bypass
        and op["sign"] == ("fall" if carry else "rise"),
        "operation order",
    )
    body = bytes.fromhex(op["bytes"])
    flags = 143 if bypass else 15
    token = (index % 256) ^ 193
    suffix = bytes([152, carry] + [192, flags] * 2 + [193, token] * 4)
    require(
        body.endswith(suffix) and 30 <= len(body) <= 38 and len(body) % 2 == 0, "timing"
    )
    bank = {}
    for reg, value in zip(body[:-14:2], body[1:-14:2], strict=True):
        if 144 <= reg < 148:
            require(policy != "private", "private broadcast")
            dests = (reg - 16, reg - 12)
        else:
            require(128 <= reg < 136 or 148 <= reg < 152, "unknown address")
            dests = (reg,)
        for dest in dests:
            require(dest not in bank, "byte overwritten")
            bank[dest] = value
    require(len(bank) == 12, "uninitialized byte")
    q, r, a = [
        sum(bank[start + i] << (8 * i) for i in range(4)) for start in (128, 132, 148)
    ]
    require(a == 0x35AC9E71, "common word")
    v = 1 - carry
    words = [v * FULL] * 2 if bypass else [(a + x + v) & FULL for x in (q, r)]
    data = b"".join(w.to_bytes(4, "little") for w in (*words, a))
    data += bytes([165 + carry, flags, v * 255, v * 255, token, 2, 212])
    clocks = 22 + len(body) // 2
    require(clocks == op["edges"], "edge cost")
    return (a + q, a + r), data.hex(), clocks


def replies(case, banks, sample, targets, totals):
    answers = {model: banks["replies"][model] for model in ("alias", "routed")}
    require(
        case["read"] == [*range(8), *range(16, 27)]
        and all(len(a) == len(case["transactions"]) for a in answers.values()),
        "reply count",
    )
    index = 0
    groups = {}
    for sign in ("rise", "fall"):
        n, b = floor(sample, sign)
        panel = {}
        costs = {}
        for policy in POLICIES:
            words = []
            edges = 0
            for word in range(b if policy == "broadcast" else n):
                for bypass in (False, True):
                    op = case["transactions"][index]
                    sums, result, ticks = decode(
                        op, index, int(sign == "fall"), bypass, policy
                    )
                    require(
                        op["word"] == word
                        and all(a[index] == [index, result] for a in answers.values()),
                        "bank response",
                    )
                    if not bypass:
                        words.append(sums)
                    else:
                        require(sums == words[-1], "unpaired transaction")
                    edges += ticks
                    index += 1
            panel[policy] = words
            costs[policy] = edges
            totals[policy] += edges
        require(
            costs["assignment"] == 2 * (36 * n + b)
            and costs["broadcast"] == 74 * b
            and costs["private"] == 82 * n,
            "minimum",
        )
        require(
            {**costs, "joint": b, "needed": n, "unavoidable": b - n} == targets[sign],
            "panel commitments",
        )
        costs["best_baseline"] = min(costs[k] for k in POLICIES[:3])
        totals["best_baseline"] += costs["best_baseline"]
        groups[sign] = (panel, costs, n, b)
    require(index == len(case["transactions"]), "unused transaction")
    return groups


def prediction(panel, j, direction, carry):
    # Compare both complete additions. No direction clauses or path model.
    words = [w[j // 32] for batch in panel.values() for w in batch]
    k = 1 << (j % 32)
    return sum(
        1 << i
        for i, v in enumerate(words)
        if bool((v + carry) & k) == bool(direction)
        and bool((v + 1 - carry) & k) != bool(direction)
    )


def inspect_pins(group, doc, sample, sign, data, panel, metrics, by_policy, exceptions):
    t = data["timing"]
    fields = (t["rows"], data["support"]["rows"], data["probes"])
    require(all(len(x) == 64 for x in fields), "missing endpoint")
    carry = int(sign == "fall")
    width = sum(map(len, panel.values()))
    for j, (row, counts, hit) in enumerate(zip(*fields, strict=True)):
        a = sample["arithmetic"][sign][j]
        b = sample["bypass"][sign][j]
        require(
            a["end"] == b["end"] == j
            and int(a["end_direction"]) == row["end"]
            and int(b["end_direction"]) == row["copy_end"] == carry
            and row["arithmetic_fs"] == a["period_fs"]
            and row["bypass_fs"] == b["period_fs"]
            and row["method"] == doc["methods"][j // 32]
            and (row["lane"], row["bit"]) == divmod(j, 32),
            "endpoint",
        )
        expect = 1 << (63 - j % 32)
        values = {}
        for name in ("arithmetic", "bypass", "paired"):
            direction, strict, masked = map(int, counts[name])
            require(
                0 <= strict <= masked <= direction <= 2**64
                and strict == int(row[name]["population"]),
                "support nesting",
            )
            values[name] = (direction, strict, masked)
        pred, observed, held, cof = (int(v, 16) for v in hit)
        require(
            all(0 <= v < 1 << width for v in (pred, observed, held, cof))
            and not (held & ~cof or cof & ~observed),
            "pin nesting",
        )
        require(
            pred == prediction(panel, j, row["end"], carry), "bus direction prediction"
        )
        equal = counts["equal"] is True and values["paired"][2] == expect
        stable = values["bypass"][1] == 2**64
        missing = not values["arithmetic"][1]
        metrics.update(
            endpoints=1,
            exact_formula=int(equal),
            stable_bypass=int(stable),
            no_stable_arithmetic=int(missing),
            probes=width,
            predicted=pred.bit_count(),
            direction_errors=(observed ^ pred).bit_count(),
            stable_misses=(pred & ~held).bit_count(),
            stable_extras=(held & ~pred).bit_count(),
            cofactor_errors=(cof ^ pred).bit_count(),
        )
        if not (equal and stable and not missing and pred == observed == held == cof):
            exceptions.append([*group, sign, j, row["method"], *hit])
        pos = 0
        for name, batch in panel.items():
            mask = ((1 << len(batch)) - 1) << pos
            by_policy[name].update(
                probes=len(batch),
                predicted=(pred & mask).bit_count(),
                directed=(observed & mask).bit_count(),
                strict=(held & mask).bit_count(),
                cofactor=(cof & mask).bit_count(),
                strict_covered=int(bool(held & mask)),
                cofactor_covered=int(bool(cof & mask)),
                input_covered=int(bool(pred & mask)),
            )
            pos += len(batch)


def intervals(doc, sample, sign, data):
    taps = data["timing"]["taps"]
    times = sample["arithmetic"][sign][64:]
    require(
        times == sample["bypass"][sign][64:]
        and len(times) == len(taps) == 16
        and [r["stage"] for r in taps] == doc["registers"]["tap_indices"],
        "tap correspondence",
    )
    result = []
    for i, (row, t) in enumerate(zip(times, taps, strict=True)):
        require(t["period_fs"] == row["period_fs"] and row["end"] == 106 + i, "tap pin")
        if not i:
            continue
        prev = taps[i - 1]
        lo, hi = t["sdf_ps"]
        a, b = prev["sdf_ps"]
        x, y = t["shared_ps"]
        require(
            t["step_fs"] == t["period_fs"] - prev["period_fs"]
            and t["separate_ps"] == [lo - b, hi - a]
            and lo - b <= x <= y <= hi - a,
            "tap difference",
        )
        result.append([t["step_fs"], lo - b, x])
    return result


def analyze():
    selection = read(ROOT / "packets/selection.json", LOCK)
    totals, metrics = Counter(), Counter()
    by_policy = {k: Counter() for k in POLICIES}
    gaps, exceptions, groups = [], [], []
    for group in MANIFESTS:
        get = archive(group)
        for mode in (group, group.replace("carry", "carryflip")):
            case = read(
                ROOT / "packets" / (mode + ".json"), selection["descriptions"][mode]
            )
            doc = json.loads((ROOT / (mode + ".json")).read_bytes())
            sample = {
                c: read(
                    ROOT / "timing" / group / (mode + "-" + c + ".rpt.gz"),
                    case["timing"][c],
                )
                for c in CORNERS
            }
            banks = get(mode + "-banks")
            require(
                banks["mode"] == case["mode"] == doc["mode"] == mode
                and doc["net_sha256"] == banks["routed"],
                "bank layout",
            )
            work = replies(case, banks, sample, selection["groups"][mode], totals)
            metrics["transactions"] += len(case["transactions"])
            for sign, (_, costs, n, b) in work.items():
                groups.append(
                    {"mode": mode, "sign": sign, "clocks": costs, "n": n, "b": b}
                )
            for c in CORNERS:
                src = get(mode + "-" + c + "-support")
                require(
                    src["order"] == list(POLICIES)
                    and src["net"] == banks["routed"]
                    and src["sdf"] == doc["sdf_sha256"][c]
                    and (src["mode"], src["corner"]) == (mode, c),
                    "source layout",
                )
                for sign, (panel, *_) in work.items():
                    data = src["signs"][sign]
                    inspect_pins(
                        (mode, c),
                        doc,
                        sample[c],
                        sign,
                        data,
                        panel,
                        metrics,
                        by_policy,
                        exceptions,
                    )
                    gaps.extend(intervals(doc, sample[c], sign, data))
    require(len(gaps) == 540 and totals == selection["totals"], "incomplete study")
    savings = [x["clocks"]["best_baseline"] - x["clocks"]["assignment"] for x in groups]
    metrics.update(
        wins=sum(x > 0 for x in savings),
        ties=savings.count(0),
        losses=sum(x < 0 for x in savings),
        saved=sum(savings),
        bytes_per_model=19 * metrics["transactions"],
        intervals=len(gaps),
        shared_positive=sum(x[2] > 0 for x in gaps),
        separate_positive=sum(x[1] > 0 for x in gaps),
        min_step_fs=min(x[0] for x in gaps),
        min_separate_ps=min(x[1] for x in gaps),
        min_shared_ps=min(x[2] for x in gaps),
    )
    return {
        "schema": "sv-tile-observations-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "selection": LOCK,
        "metrics": dict(metrics),
        "policies": by_policy,
        "totals": dict(totals),
        "groups": groups,
        "exceptions": exceptions,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    target = ROOT / "pins" / "findings.json"
    findings = analyze()
    if parser.parse_args().record:
        with target.open("xb") as f:
            f.write(encoded(findings))
    require(target.read_bytes() == encoded(findings), "different observations")
    print("Exposure", findings["metrics"])
    print("Clocks", findings["totals"])
    for p, v in findings["policies"].items():
        print(p, dict(v))
