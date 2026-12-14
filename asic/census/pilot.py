"""Independently reconstruct the 27 preselected outcomes from the signed CSV."""

import csv
from collections import Counter, defaultdict
from io import StringIO

from asic.deployment import conditional as timing
from asic.deployment import panel, targets
from asic.recurrence import replay
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, require


def reconstruct(text, book, answer):
    tasks = targets.selected(book)
    expected = {}
    for name, trial in tasks.items():
        for side in panel.SIDES:
            for corner in CORNERS:
                for path in trial["paths"][side]:
                    expected[name, side, corner, path["lane"]] = path
    periods = {}
    samples = {}
    for row in csv.DictReader(StringIO(text)):
        side, c = row["assignment"], row["corner"]
        key = (row["entry"], side, c, int(row["lane"]))
        require(key in expected, "unexpected or duplicate probe")
        chain = expected.pop(key)
        clk = book["controls_fs"][side][c]
        period = int(row["required_fs"])
        require(
            0 < period < 20000000
            and row["status"] == "exact"
            and int(row["control_fs"]) == clk,
            "missing pilot",
        )
        script = digest(replay.command(chain, c).encode())
        require(row["request"] == script, "input mismatch")
        value = (c, chain, period, row["reply"])
        require(
            samples.setdefault((side, script), value) == value,
            "different answer for repeated input",
        )
        periods[key] = period
    require(
        not expected and len(periods) == 648 and len(samples) == 600, "pilot inventory"
    )
    census = defaultdict(Counter)
    totals = Counter()
    for name, r in tasks.items():
        prior = answer["cases"][name]
        kind = "target" if name.endswith("target") else "draw"
        count = census[kind]
        gaps, headroom = [], []
        for side in panel.SIDES:
            for c in CORNERS:
                x, y, z, w = (periods[name, side, c, j] for j in r["lanes"][side])
                gaps.extend((z - x, w - y))
                headroom.append(min(x, y, z, w) - book["controls_fs"][side][c])
                drivers = [max(x, y), max(z, w)]
                a, b = drivers
                require(
                    prior["worst"][side][c]
                    == {
                        "periods_fs": drivers,
                        "difference_fs": a - b,
                        "excess_fs": drivers[r["winner"]] - min(drivers),
                    },
                    "worst replica mismatch",
                )
        orientation = 0 if min(gaps) > 0 else 1 if max(gaps) < 0 else None
        forecast = r["winner"]
        lead = min(g * (-1 if forecast else 1) for g in gaps)
        margin = min(lead, min(headroom))
        clear = margin > 50000
        joint = clear and r["score_fs"] > 50000
        require(
            prior["winner"] == orientation
            and prior["gaps_fs"] == gaps
            and prior["prediction"] == forecast
            and prior["predicted_gap_fs"] == lead
            and prior["overhead_fs"] == min(headroom)
            and prior["margin_fs"] == margin
            and prior["clear"] is clear
            and prior["joint"] is joint
            and prior["sdf_fs"] == r["score_fs"],
            "changed margins",
        )
        count.update(
            n=1,
            complete=1,
            consistent_order=int(orientation is not None),
            as_predicted=int(orientation == forecast),
            positive=int(margin > 0),
            clear=int(clear),
            any_clear=int(min(max(min(gaps), -max(gaps)), *headroom) > 50000),
            joint=int(joint),
        )
        totals[("control" if min(headroom) < lead else "gap")] += 1
    require(dict(census) == answer["groups"], "different precision")
    return samples, dict(totals)


def read():
    answer = timing.check()
    book = targets.check()
    text = (timing.ROOT / "rows.csv").read_text()
    pilot, counts = reconstruct(text, book, answer)
    print("Validated", len(pilot), "distinct pilot settings", counts)
    return book, pilot


if __name__ == "__main__":
    read()
