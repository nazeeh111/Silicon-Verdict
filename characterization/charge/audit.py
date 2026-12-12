"""Independent re-count by lane, without constructing a per-window power vector."""

import base64
import csv
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import zlib

BASE = Path(__file__).resolve().parent
RECEIPT = "7d64afafb750c5d6fe8e8573cacba50c7870e1f195cbc54360f68645cae77f1a"
LAYOUTS = ("reference", "counter_two", "dual", "toggle_area")
N = 383
LANES = range(2, 14)
COUNT = 2 * N * len(LANES)
PAIRS = {
    "add_draw": ((2, 3), (7, 6)),
    "add_search": ((2, 4), (7, 5)),
    "fir_draw": ((8, 9), (13, 12)),
    "fir_search": ((8, 10), (13, 11)),
}


def need(ok, what):
    if not ok:
        raise ValueError(what)


def check_files(base=BASE):
    receipt = (base / "receipt.json").read_bytes()
    need(sha256(receipt).hexdigest() == RECEIPT, "charging receipt")
    doc = json.loads(receipt)
    inventory = {
        "audit/charge/records/" + filename: sha256(
            (base / "data" / filename).read_bytes()
        ).hexdigest()
        for filename in [
            *(s + ".json" for s in LAYOUTS),
            "summary.json",
            "contrasts.csv",
        ]
    }
    need(
        doc["files"] == inventory and doc["conclusion"] == "success",
        "altered charging archive",
    )


def equal(given, value):
    # Stored decimals are rounded once at 10^-9 fJ.
    need(
        type(given) is D and abs(given - value) <= D("5.001e-10"),
        "inconsistent charging score",
    )


def count(info):
    """Sum rises directly by population via bit counts and exact decimal scaling."""
    rows = info["net_loads"]
    width = COUNT // 8
    masks = zlib.decompress(base64.b64decode(info["rises_zlib_base64"], validate=True))
    need(len(masks) == 4 * len(rows) * width and COUNT % 8 == 0, "mask dimensions")
    need(sha256(masks).hexdigest() == info["rises_sha256"], "mask identity")
    need(info["units_per_pf"] == 10**15, "load units")
    selectors = [
        sum(1 << (2 * (N * j + k) + t) for k in range(N))
        for j in range(len(LANES))
        for t in range(2)
    ]
    combined = [0] * len(selectors)
    grounded = combined.copy()
    for i in range(0, len(masks), width):
        mask = int.from_bytes(masks[i : i + width], "little")
        if mask:
            _, total, ground, pin = rows[(i // width) % len(rows)]
            for j, s in enumerate(selectors):
                hits = (s & mask).bit_count()
                combined[j] += (total + pin) * hits
                grounded[j] += (ground + pin) * hits
    coef = D("1.2") ** 2 * 1000 / (N * 10**15)
    for j, lane in enumerate(LANES):
        a, q = combined[2 * j : 2 * j + 2]
        g, h = grounded[2 * j : 2 * j + 2]
        yield lane, (a * coef, q * coef, (a - q) * coef, (g - h) * coef)


def pair_check(gaps, reported):
    answer = (
        "direct" if min(gaps) > 0 else "alternative" if max(gaps) < 0 else "unresolved"
    )
    need(reported["lower"] == answer, "replica disagreement")
    need(len(reported["alternative_minus_direct_fj"]) == 2, "pair coverage")
    for v, nominal in zip(gaps, reported["alternative_minus_direct_fj"]):
        equal(nominal, v)
    limit = reported["exclusive_per_window_limit_fj"]
    if answer == "unresolved":
        need(limit is None, "unsupported resolution limit")
    else:
        equal(limit, min(map(abs, gaps)) / 4)


def recompute():
    check_files()
    spec = json.loads((BASE.parent / "cmos5l.json").read_bytes())
    h = spec["files"]["lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"]
    summary = json.loads((BASE / "data/summary.json").read_bytes(), parse_float=D)
    fractions = []
    other = []
    zeros = negative = 0
    with (BASE / "data/contrasts.csv").open(newline="") as stream:
        csv_rows = csv.DictReader(stream)
        for name in LAYOUTS:
            record = json.loads((BASE / "data" / (name + ".json")).read_bytes())
            need(record["liberty_sha256"] == h, "library version")
            r = summary[name]
            means = dict(count(record))
            for n, (a, q, d, g) in means.items():
                line = r["lanes"][str(n)]
                for fld, value in zip(
                    ("active_fj", "quiet_fj", "contrast_fj", "ground_contrast_fj"),
                    (a, q, d, g),
                ):
                    equal(line[fld], value)
                outside = line["outside_contrast_fj"]
                fractions.append(100 * r["clock_network_fj"] / a)
                other.append(100 * outside / d)
                z = neg = 0
                active = quiet = ground = cone = D(0)
                for i in range(N):
                    row = next(csv_rows)
                    need(
                        (row["layout"], int(row["lane"]), int(row["vector"]))
                        == (name, n, i),
                        "raw index",
                    )
                    va, vq, delta, vc, vg = map(
                        D,
                        (
                            row[f]
                            for f in (
                                "active_fj",
                                "quiet_fj",
                                "contrast_fj",
                                "capture_cone_contrast_fj",
                                "grounded_contrast_fj",
                            )
                        ),
                    )
                    need(abs(delta - (va - vq)) <= D("1.5e-9"), "window subtraction")
                    active += va
                    quiet += vq
                    cone += vc
                    ground += vg
                    neg += int(delta < 0)
                    z += int(delta == 0)
                for got, want in ((active, a), (quiet, q), (ground, g)):
                    equal(got / N, want)
                need(
                    abs(outside + cone / N - d) <= D("1.001e-9"), "outside contribution"
                )
                need(
                    (neg, z) == (line["negative_contrasts"], line["zero_contrasts"]),
                    "contrast count",
                )
                zeros += z
                negative += neg
            for key, copies in PAIRS.items():
                for idx, rule in ((2, "reported"), (3, "grounded")):
                    pair_check(
                        [means[c][idx] - means[b][idx] for b, c in copies],
                        r["comparisons"][key][rule],
                    )
        need(next(csv_rows, None) is None, "extra raw row")
    for label, vec in (("clock / active", fractions), ("outside / contrast", other)):
        print(label, f"{min(vec):.6f}% to {max(vec):.6f}%")
    print(
        f"Checked {COUNT * len(LAYOUTS)} windows, {zeros} zero contrasts, {negative} negative. Modeled only."
    )


if __name__ == "__main__":
    recompute()
