"""Standalone second reader of the common interval data, using only Python 3."""

import argparse
import gzip
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent / "records"
DEST = HERE / "queries"
INPUTS = {
    "queries/four/four-result.json": "5c2b74cd437163ada58650706a4deb82caba8645d8e8fcf7f54b6f1495c74e32",
    "queries/exchange4/exchange4-result.json": "fca9f0ac1ff64621b64fc78c7887e8f82083da79d2f7b3c301794b115cb2cefa",
    "queries/summary.json": "39b0918c88c359504057bebdaea9c7d0683c2c28d9e2612c1c8d80c113d4d5da",
    "support.json.gz": "ba39ac111643d8fa506edf74c676d9ba23b579b6d9ec2a9d9a42d31bc41b06db",
    "outcome.json": "ecba27246e96ea1f6d4554d6f8b8f7260710d81d07a31aa35df4bdae3d40303d",
}
LAYOUTS = {
    "four": [
        "direct",
        "signed",
        "signed",
        "direct",
        "binary",
        "skew",
        "skew",
        "binary",
    ],
    "exchange4": [
        "signed",
        "direct",
        "direct",
        "signed",
        "skew",
        "binary",
        "binary",
        "skew",
    ],
}
CORNERS = ("tt", "ss", "ff")
ARMS = (("signed", "direct"), ("binary", "skew"))


def check(v, why):
    if not v:
        raise ValueError(why)


def read(files, name):
    b = files[name]
    if name.endswith(".gz"):
        b = gzip.decompress(b)
    check(hashlib.sha256(b).hexdigest() == INPUTS[name], "digest " + name)
    return json.loads(b)


def window(values, controls, x, y):
    # Write all cross-inequalities for the four proposed fast samples and four
    # slower ones. Avoid calling the primary scorer or reusing its classification.
    corner_data = {}
    for k in CORNERS:
        a, b = values[x][k], values[y][k]
        caps = controls[k]
        check(len(a) == len(b) == 4 and len(caps) == 2, "layout coverage")
        distance = min(q - p for p, q in itertools.product(a + caps, b))
        stricter = min([distance] + [a[n] - caps[n // 2] for n in range(4)])
        bottom = max(a + caps)
        top = min(b)
        check(top - bottom == distance, "empty or different intersection")
        corner_data[k] = {
            "low_fs": bottom,
            "high_fs": top,
            "width_fs": distance,
            "strict_fs": stricter,
            "center_fs": (bottom + top) // 2 if distance > 0 else None,
            "control_sets_low": bottom in caps,
        }
    return {
        "first": x,
        "width_fs": min(v["width_fs"] for v in corner_data.values()),
        "strict_fs": min(v["strict_fs"] for v in corner_data.values()),
        "corners": corner_data,
    }


def examine(files):
    locked = read(files, "support.json.gz")
    observed = read(files, "queries/summary.json")
    costs = read(files, "outcome.json")
    checks = {
        m: read(files, f"queries/{m}/{m}-result.json")["answers"] for m in LAYOUTS
    }
    controls = {
        k: [costs["layouts"][m]["static"][k]["ceiling_fs"] for m in LAYOUTS]
        for k in CORNERS
    }
    tables = {x: [] for x, _ in ARMS}
    keys = set()
    seen = {m: set() for m in LAYOUTS}
    for row in locked["rows"]:
        word, j = row["word"], row["bit"]
        a, b = word % 256, word // 256
        q = (a * 21 + b * 25) % 256
        r = (a * 21 + q * 25) % 256
        check(
            row["states"] == [b, q, r]
            and row["a"] == a
            and (b ^ q).bit_count() == 1
            and (q ^ r) & (1 << j)
            and (word, j) not in keys,
            "wrong stimulus",
        )
        keys.add((word, j))
        values = {name: {k: [] for k in CORNERS} for name in set(LAYOUTS["four"])}
        labels = {name: [] for name in values}
        for m, names in LAYOUTS.items():
            for lane, label in enumerate(names, 6):
                path = locked["paths"][m][row["links"][m][lane - 6]]
                check(path["lane"] == lane and path["output"] == j, "wrong lane")
                for k in CORNERS:
                    uid = path["scripts"][k]
                    seen[m].add(uid)
                    p = checks[m][uid]
                    check(
                        p["status"] == "exact" and type(p["period_fs"]) is int,
                        "omitted query",
                    )
                    values[label][k].append(p["period_fs"])
                    labels[label].append(uid)
        for x, y in ARMS:
            both = [window(values, controls, x, y), window(values, controls, y, x)]
            static = {
                m: list(map(tuple, [values[x][m], values[y][m]])) for m in CORNERS
            }
            totals = tuple(v for k in CORNERS for p in static[k] for v in p)
            script = tuple(labels[x] + labels[y])
            tables[x].append((word, j, both, totals, script))
    check(
        all(seen[m] == set(checks[m]) for m in LAYOUTS)
        and len(keys) == 818
        and len({w for w, _ in keys}) == 626,
        "omitted case or query",
    )
    report = {
        "physical": False,
        "approved": False,
        "evidence": "conditional_asic_simulation",
        "selection": "retrospective_maximum_common_interval",
        "comparisons": {},
    }
    for x, y in ARMS:
        items = tables[x]
        summary = observed["results"]["all"][x]
        targets = {}
        for key, f in [("width_fs", "interval_fs"), ("strict_fs", "strict_fs")]:
            for tolerance in (0, 50000, 100000, 200000):
                bins = Counter()
                for _, _, d, _, _ in items:
                    good = [test["first"] for test in d if test[key] > tolerance]
                    check(len(good) <= 1, "two directions")
                    bins[good[0] if good else "no"] += 1
                check(
                    bins == summary["screen"][f][str(tolerance)],
                    "failed independent decision",
                )
            # The highest margin, ties resolved by the lowest word, bit and direction index.
            maximum, w, b, i = max(
                (z[key], -w, -b, -i) for w, b, d, _, _ in items for i, z in enumerate(d)
            )
            samples = [
                (w, b, d[i], t, q)
                for w, b, d, t, q in items
                for i in (0, 1)
                if d[i][key] > 50000
            ]
            check(
                min(a[key] for _, _, a, _, _ in samples) > 50000 if samples else True,
                "threshold error",
            )
            val = next(d[-i] for v, k, d, _, _ in items if v == -w and k == -b)
            targets[key] = {
                "word": -w,
                "bit": -b,
                "a": (-w) % 256,
                "preload": (-w) // 256,
                "best": maximum,
                "first": val["first"],
                "diagnostic": val,
                "passes": len(samples),
                "passing_words": len({v for v, _, _, _, _ in samples}),
                "passing_script_groups": len({q for _, _, _, _, q in samples}),
                "passing_vectors": len({t for _, _, _, t, _ in samples}),
                "control_binding_all": sum(
                    all(p["control_sets_low"] for p in d["corners"].values())
                    for _, _, d, _, _ in samples
                ),
            }
        report["comparisons"][x] = {
            "unique_script_groups": len({q for *_, q in items}),
            "unique_vectors": len({t for _, _, _, t, _ in items}),
            **targets,
        }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    answer = examine({name: (HERE / name).read_bytes() for name in INPUTS})
    packed = (
        json.dumps(answer, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()
    out = DEST / "independent.json"
    if args.record:
        with out.open("xb") as file:
            file.write(packed)
    check(out.read_bytes() == packed, "different independent result")
    for name, data in answer["comparisons"].items():
        print(
            name, data["unique_script_groups"], data["unique_vectors"], data["width_fs"]
        )
