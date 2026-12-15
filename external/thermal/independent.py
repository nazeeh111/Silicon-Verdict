"""Second reader of the published HDF5 files, independent of the issuing and scoring code."""

import argparse
import hashlib
import json
from collections import Counter
from decimal import Decimal, localcontext
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPS = [5, 15, 35, 45, 55]
SEED = b"sv-temperature-v1/"
CATALOG = "ef175331a58f0991c50af19143d1995e5ffbbb79c53c7e38c33056d15a38090f"
ISSUE = "c27e75f917f113c6a55c78ac745be196e90869bbc905b59be5773d1c7e06e9f1"
RESULT = "4df9c43de43138a429ad39a007df75db708c1a8cf3e26fb41fca9152b4e701bb"


def need(condition, where):
    if not condition:
        raise ValueError(where)


def read(name, expected):
    raw = (HERE / name).read_bytes()
    need(hashlib.sha256(raw).hexdigest() == expected, name)
    return json.loads(raw)


def digest(label):
    return hashlib.sha256(SEED + label.encode("ascii")).hexdigest()


def training(target, local):
    import numpy as np

    # All raw products are uint32 by uint32. uint64 holds each exact result.
    # Determine the central ratio via the full matrix of pairwise signs.
    n = target.astype(np.uint64)
    d = local.astype(np.uint64)
    xy = n[None, :, :] * d[:, None, :]
    yx = xy.swapaxes(0, 1)
    center = ((xy > yx).sum(axis=0) <= 12) & ((xy < yx).sum(axis=0) <= 12)
    need(center.any(axis=0).all(), "unranked donor")
    rows = center.argmax(axis=0)
    cols = np.arange(target.shape[1])
    return np.partition(n, 12, axis=0)[12], n[rows, cols], d[rows, cols]


def rank(products):
    # Index of the lowest fraction in each pair, with a rational comparison.
    a, b, c, d = products
    first = a if a[0] * b[1] < b[0] * a[1] else b
    last = c if c[0] * d[1] < d[0] * c[1] else d
    return sign(last[0] * first[1] - first[0] * last[1])


def sign(x):
    return int(x > 0) - int(x < 0)


def choose(row):
    a, b, c, d = row
    return sign(min(c, d) - min(a, b))


def replicate(t, quartets, local, target, near, donor, up, down):
    import numpy as np

    corrected = local.astype(np.uint64) * up
    # All subsequent operations use arbitrary-precision integers.
    n = 5 if t == 55 else 4
    packed = bytearray()
    summary = []
    for i in range(25):
        table = [[0 for _ in range(8)] for _ in range(n)]
        ties = 0
        for members in quartets:
            g = list(members)
            a, b, c, d = target[i, g].tolist()
            ca, cb = min(a, b), min(c, d)
            win = sign(cb - ca)
            ties += int(win == 0)
            predicted = [
                -1,
                choose(local[i, g].tolist()),
                choose(donor[g].tolist()),
                rank(zip(corrected[i, g].tolist(), down[g].tolist(), strict=True)),
            ]
            packed.extend(v + 1 for v in predicted)
            if t == 55:
                predicted.append(choose(near[i, g].tolist()))
            baseline = 1 if predicted[1] > 0 else 0
            for idx, forecast in enumerate(predicted):
                pick = int(forecast > 0)
                count = (ca, cb)[pick]
                reference = (ca, cb)[baseline]
                cost = 100000000000 * max(ca, cb) // count - 100000000000
                cols = (
                    cost,
                    int(count < max(ca, cb)),
                    int(forecast == 0),
                    int(win != 0 and forecast != 0),
                    int(win == -forecast and win != 0),
                    int(pick != baseline),
                    int(count > reference),
                    int(count < reference),
                )
                table[idx] = [x + y for x, y in zip(table[idx], cols, strict=True)]
        summary.append([ties, table])
    return hashlib.sha256(packed).hexdigest(), summary


def raw(paths, issued, assessment):
    import h5py
    import numpy as np

    # Validation only. Issuance and the original assessment are already public.
    roster = None
    total = 0
    extrema = Counter()
    for name, path in sorted(paths.items()):
        with h5py.File(path, "r") as f:
            v = f["data/ro_counts"]
            ids = [
                digest("board/" + str(int(k))) for k in f["axis/board_serialnumbers"][:]
            ]
            axes = f["axis/temperatures"][:].tolist()
            need(axes == [5, 15, 25, 35, 45, 55] and len(set(ids)) == 50, "metadata")
            need(
                list(v.shape)
                == [1, 50, 6, 1600 if name.startswith("LEFT") else 1696, 101]
                and v.dtype == np.uint32,
                "shape",
            )
            if roster is None:
                roster = sorted(ids)
            need(sorted(ids) == roster, "different panels")
            # Use the middle order statistic via a histogram rank test.
            # Scan a single temperature at a time to limit memory use.
            order = sorted(range(50), key=ids.__getitem__)
            values = {}
            for j, temp in enumerate(axes):
                data = v[0, :, j, :, :]
                total += data.size
                extrema[0] += int(np.count_nonzero(data == 0))
                extrema[1] += int(np.count_nonzero(data == 4294967295))
                mid = np.median(data, axis=2).astype(np.uint32)
                need(
                    ((data > mid[:, :, None]).sum(axis=2) <= 50).all()
                    and ((data < mid[:, :, None]).sum(axis=2) <= 50).all(),
                    "invalid middle order statistic",
                )
                values[int(temp)] = mid[order]
        columns = sorted(
            range(values[25].shape[1]), key=lambda idx: digest(name + "/" + str(idx))
        )
        groups = [columns[i : i + 4] for i in range(0, len(columns), 4)]
        for t in TEMPS:
            standard, num, den = training(values[t][:25], values[25][:25])
            commitment, rows = replicate(
                t,
                groups,
                values[25][25:],
                values[t][25:],
                values[45][25:],
                standard,
                num,
                den,
            )
            need(
                commitment == issued["commitments"][name][str(t)],
                "different predictions",
            )
            need(rows == assessment["records"][str(t)][name], "observed table mismatch")
            print(name, t, "exact issue and 25 aggregate records", flush=True)
    need(total == 199737600 and not sum(extrema.values()), "raw count eligibility")
    return total


def offline(d):
    # Alternate arithmetic on released aggregates. No calls to the original reporter.
    with localcontext() as ctx:
        ctx.prec = 60
        for t in TEMPS:
            k = str(t)
            rows = d["records"][k]
            need(
                sorted(rows)
                == ["LEFT-LOWER", "LEFT-UPPER", "RIGHT-LOWER", "RIGHT-UPPER"],
                "bitstreams",
            )
            labels = ["always_a", "local", "donor", "scaled"] + (
                ["nearer"] if t == 55 else []
            )
            out = d["summary"][k]
            need(
                sum(ties for series in rows.values() for ties, _ in series)
                == out["observed_ties"],
                "ties",
            )
            for idx, label in enumerate(labels):
                totals = [
                    sum(rec[idx][col] for series in rows.values() for _, rec in series)
                    for col in range(1, 8)
                ]
                result = out["rules"][label]
                need(
                    [result[key] for key in d["counts_order"][1:]] == totals,
                    "rule tallies",
                )
                # Match equal bitstream and board weighting even though widths differ.
                avgs = []
                for i in range(25):
                    loss = (
                        sum(
                            Decimal(series[i][1][idx][0])
                            / (400 if name[:4] == "LEFT" else 424)
                            for name, series in rows.items()
                        )
                        / 4
                    )
                    base = (
                        sum(
                            Decimal(series[i][1][1][0])
                            / (400 if name[:4] == "LEFT" else 424)
                            for name, series in rows.items()
                        )
                        / 4
                    )
                    avgs.append((loss, loss - base))
                need(
                    round(sum(x for x, _ in avgs) / 25)
                    == Decimal(result["regret_pct"]) * 10**9,
                    "mean",
                )
                delta = result["versus_local"]
                net = sum(x for _, x in avgs)
                need(round(net / 25) == Decimal(delta["mean_pp"]) * 10**9, "difference")
                limits = sorted(round((net - v) / 24) for _, v in avgs)
                need(
                    [limits[0], limits[-1]]
                    == [Decimal(u) * 10**9 for u in delta["omit_one_pp"]],
                    "influence",
                )
                need(
                    [sum(sign(v) == s for _, v in avgs) for s in (-1, 0, 1)]
                    == delta["board_better_equal_worse"],
                    "direction",
                )
    print(
        "Verified 525 receiver-level rule means, 5 temperatures and all omission limits."
    )


def test_numeric():
    # Exhaust all four-way placements of small rational factors.
    from fractions import Fraction
    from itertools import product

    rates = (
        (0xFFFFFFFF, 0xFFFFFFFE),
        (0xFFFFFFFE, 0xFFFFFFFD),
        (7, 5),
        (14, 10),
        (13, 2),
    )
    for vals in product(rates, repeat=4):
        x, y, z, w = [Fraction(p, q) for p, q in vals]
        need(rank(vals) == sign(min(z, w) - min(x, y)), "rational comparison")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    test_numeric()
    catalog = read("catalog.json", CATALOG)
    issued = read("issue.json", ISSUE)
    assessment = read("assessment.json", RESULT)
    need(assessment["forecast_receipt"] == ISSUE, "receipt")
    if args.fetch:
        from .source import BASE, retrieve

        args.data = args.data or BASE / "data"
        _, missing = retrieve(args.data, True)
        need(not missing, "archive missing")
    if args.data:
        roots = {}
        for name, row in catalog["files"].items():
            p = args.data / (name + ".hdf5")
            with p.open("rb") as f:
                need(
                    hashlib.file_digest(f, "sha256").hexdigest() == row["sha256"],
                    "source data",
                )
            roots[name] = p
        print("Validated", raw(roots, issued, assessment), "external observations")
    offline(assessment)
