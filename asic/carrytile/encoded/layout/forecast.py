"""Train a layout-transfer rule on four published E geometries, without any F outcome."""

import argparse
import csv
import json
import zlib
from collections import defaultdict
from fractions import Fraction
from itertools import product
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..design import MODES as ORDERS
from ..design import TABLE, TABLE_SHA, WIDTHS

HERE = Path(__file__).resolve().parent
OUT = HERE / "forecast.json"
SLOTS = TABLE.with_name("slots.csv.z")
SLOT_HASH = "b3479999fc9d973020a91026cb5386c00d87e8a930ea12739484df5bb2ad2327"
VARIANTS = ("matched", "tagged")
CORNERS = ("ff", "tt", "ss")
CLASSES = tuple(product(range(2), range(33)))
METHODS = ("matched", "same", "pool", "calibrated")
T = 1 << 65


def weight(k):
    require(type(k) is int and 0 <= k <= 32, "invalid class")
    return 1 << (64 - min(32, k + 1))


def blend(x, y, coefficient):
    return coefficient * x + (1 - coefficient) * y


def fit(examples):
    # Minimize sum_i p_i |z_i - y_i - t(x_i-y_i)|. Constant terms drop out.
    # A weighted median of (z_i-y_i)/(x_i-y_i) is a minimizer on the line.
    knots = defaultdict(int)
    for x, y, z, p in examples:
        require(p > 0, "weight")
        if x != y:
            knots[Fraction(z - y, x - y)] += p * abs(x - y)
    if not knots:
        return Fraction(0)
    mass = sum(knots.values())
    at = 0
    for point, value in sorted(knots.items()):
        at += value
        if 2 * at >= mass:
            return max(Fraction(0), min(Fraction(1), point))
    raise ValueError("no minimizer")


def inputs():
    rows = TABLE.read_bytes()
    raw = zlib.decompress(SLOTS.read_bytes())
    require(
        digest(rows) == TABLE_SHA and digest(raw) == SLOT_HASH,
        "changed historical table",
    )
    classes = {}
    slots = {}
    for r in csv.DictReader(raw.decode("ascii").splitlines()):
        if r["mask"] != "0":
            continue
        order, control = r["layout"].split("-")
        key = (
            order,
            control,
            r["corner"],
            *(int(r[f]) for f in ("carry", "lane", "bit", "initial")),
        )
        require(key not in slots, "duplicate historical endpoint")
        slots[key] = int(r["period_fs"])
    require(
        set(slots)
        == set(
            product(ORDERS, VARIANTS, CORNERS, range(2), range(2), range(32), range(2))
        ),
        "incomplete E endpoints",
    )
    for r in csv.DictReader(rows.decode("ascii").splitlines()):
        order, control = r["layout"].split("-")
        corner = r["corner"]
        c, k = int(r["carry"]), int(r["k"])
        key = order, control, corner, c, k
        require(key not in classes and int(r["total"]) == weight(k), "bad carry mass")
        values = []
        for lane in (0, 1):
            value, bit = max(
                (slots[order, control, corner, c, lane, b, c ^ int(b < k)], b)
                for b in range(min(32, k + 1))
            )
            require(
                value == int(r[f"period{lane}_fs"]) and bit == int(r[f"bit{lane}"]),
                "E endpoint discrepancy",
            )
            values.append(value)
        if order == ORDERS[1]:
            values.reverse()
        classes[key] = values[0] - values[1]
        require(classes[key] == int(r["gap_fs"]), "E direction")
    require(len(classes) == 4 * 3 * 66, "E classes")
    return classes, slots


def opposite(order):
    return ORDERS[1 - ORDERS.index(order)]


def average(a, b):
    return Fraction(a + b, 2)


def mean_control(values, order, t, c, k):
    return average(*(values[order, v, t, c, k] for v in VARIANTS))


def training(values):
    for order, variant, (c, k) in product(ORDERS, VARIANTS, CLASSES):
        other = VARIANTS[1 - VARIANTS.index(variant)]
        yield (
            values[order, other, "tt", c, k],
            mean_control(values, opposite(order), "tt", c, k),
            values[order, variant, "tt", c, k],
            weight(k),
        )


def predict(values, coef, order, t, c, k):
    x = mean_control(values, order, t, c, k)
    y = mean_control(values, opposite(order), t, c, k)
    return {
        "matched": Fraction(values[order, "matched", t, c, k]),
        "same": x,
        "pool": average(x, y),
        "calibrated": blend(x, y, coef),
    }


def peak(slots, order, t):
    mx = [
        max(
            slots[order, "matched", t, c, lane, b, e]
            for c, b, e in product(range(2), range(32), range(2))
        )
        for lane in range(2)
    ]
    if order == ORDERS[1]:
        mx.reverse()
    return mx[0] - mx[1]


def manifest():
    values, slots = inputs()
    sample = list(training(values))
    coef = fit(sample)
    verdict = {}
    for order, t in product(ORDERS, CORNERS):
        pred = {
            f"{c}/{k}": {
                method: str(gap)
                for method, gap in predict(values, coef, order, t, c, k).items()
            }
            for c, k in CLASSES
        }
        expect = {
            method: str(
                sum(weight(k) * Fraction(pred[f"{c}/{k}"][method]) for c, k in CLASSES)
                / T
            )
            for method in METHODS
        }
        verdict[f"{order}/{t}"] = {
            "class_forecasts_sha256": digest(formatted(pred)),
            "population_gap_fs": expect,
            "matched_peak_gap_fs": peak(slots, order, t),
            "products": [f"{order}-f{w}" for w in WIDTHS],
        }
    risk = {}
    for coeff in (Fraction(0), Fraction(1, 2), Fraction(1), coef):
        risk[str(coeff)] = str(
            sum(p * abs(z - blend(x, y, coeff)) for x, y, z, p in sample) / (4 * T)
        )
    require(
        all(Fraction(v) >= Fraction(risk[str(coef)]) for v in risk.values()),
        "loss minimum",
    )
    return formatted(
        {
            "schema": "sv-f-route-prediction-1",
            "training": "four E layouts at 82 percent requested density",
            "training_classes": TABLE_SHA,
            "training_slots": SLOT_HASH,
            "fit_corner": "tt",
            "training_leave_one_layout_out_mae_fs": risk,
            "coefficient": str(coef),
            "model_code": digest(Path(__file__).read_bytes()),
            "predictions": verdict,
            "sign": "Direct minus Neural. Zero selects Direct.",
            "evidence": "prospective_model_forecast",
            "physical": False,
            "approved": False,
            "decision": "HOLD",
        }
    )


def recorded():
    raw = OUT.read_bytes()
    require(raw == manifest(), "forecast mismatch")
    return json.loads(raw)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--register", action="store_true")
    args = cli.parse_args()
    if args.register:
        raw = manifest()
        with OUT.open("xb") as f:
            f.write(raw)
    doc = recorded()
    print(
        "Forecast",
        digest(OUT.read_bytes()),
        "coefficient",
        doc["coefficient"],
        doc["training_leave_one_layout_out_mae_fs"],
    )
    for key, row in doc["predictions"].items():
        print(
            key,
            "mean ps",
            {
                m: round(float(Fraction(z) / 1000), 3)
                for m, z in row["population_gap_fs"].items()
            },
            "peak ps",
            row["matched_peak_gap_fs"] / 1000,
        )
