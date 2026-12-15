"""Link the six four-tile pulse trials to outcomes, crossings and raw archives."""

import argparse
import csv
import io
import json
import math
from decimal import Decimal

from manufacturing.records import digest, formatted, require

from . import assess, records
from . import protocol as p

OUT = p.HERE.parents[2] / "docs" / "spacing"
SEALED = "e5de91fa583adb379c8b57c80107b85503edbc3d1e3612d6c8639be1524ba67c"


def pin(view, mode):
    path = records.DEST / view / mode / (p.STAGE + ".json")
    return json.loads(path.read_bytes())["pin"]["commit"]


def produce():
    book = p.fixed()
    outcome = assess.score(records.replay(), book)
    require(
        digest(formatted(outcome)) == SEALED
        and outcome["complete"]
        and outcome["physical"] is outcome["approved"] is False,
        "unverified simulation",
    )
    rows = []
    output = io.StringIO()
    table = csv.writer(output, lineterminator="\n")
    table.writerow(
        (
            "evidence",
            "input",
            "corner",
            "rule",
            "solver",
            "period_ps",
            "lane",
            "expected_bit",
            "stored_bit",
            "arrival_ps",
            "minimum_slack_ps",
            "failed_guards",
            "raw_commit",
            "result_sha256",
        )
    )
    for example, pins in p.STIMULI.items():
        item = book["cases"][example]
        require(
            item["lanes"] == [2, 7, 3, 6]
            and item["stimulus"] == pins
            and item["output"] == 7,
            "assignment",
        )
        for view in ("ff", "tt", "ss"):
            spec = item["corner"][view]
            target = spec["bits"]["target"]
            bounds = [spec["window"][k + "_fs"] for k in ("lower", "upper")]
            settings = {}
            for method in p.POLICIES:
                case = outcome["cases"][method][example + "/" + view]
                expect = spec["conditions"][method]
                pulse = Decimal(expect["period_ps"])
                slack = min(expect["slack_twice_fs"].values())
                lost = expect["failed"]
                require(
                    (slack > 0) == (not lost) == (bounds[0] < pulse * 1000 < bounds[1]),
                    "digital guards",
                )
                require(
                    case["target"] == target
                    and case["eligible"]
                    and case["prediction"] == expect,
                    "mismatched assignment",
                )
                captured = case["bits"]
                runs = {}
                for q, mode in (("center", method), ("fine", method + "-fine")):
                    trace = case["controls_and_probe"][q]
                    arrive = trace["arrival_relative_ps"]
                    require(
                        trace["strict"]["passes"]
                        and trace["bits"] == captured
                        and len(arrive) == 4
                        and all(math.isfinite(z) for z in arrive),
                        "readout drift",
                    )
                    runs[q] = {
                        "fs": [round(t * 1000) for t in arrive],
                        "raw": pin(view, mode),
                    }
                    for i, lane in enumerate(item["lanes"]):
                        table.writerow(
                            (
                                "reduced_circuit_simulation",
                                example,
                                view,
                                method,
                                q,
                                str(pulse),
                                lane,
                                target[i],
                                captured[i],
                                arrive[i],
                                slack / 2000,
                                "|".join(lost),
                                runs[q]["raw"],
                                SEALED,
                            )
                        )
                settings[method] = {
                    "captured": captured,
                    "slack2": slack,
                    "ps": str(pulse),
                    "failed": lost,
                    "crossings": runs,
                    "category": case["category"],
                    "movement_fs": round(
                        1000 * max(case["integration"]["movement_ps"])
                    ),
                }
            rows.append(
                {
                    "input": example,
                    "pins": pins,
                    "view": view,
                    "target": target,
                    "old": item["old"],
                    "new": item["new"],
                    "window_fs": bounds,
                    "cases": settings,
                }
            )
    require(len(rows) == 6 and len(output.getvalue().splitlines()) == 145, "coverage")
    doc = {"evidence": outcome["evidence"], "result": SEALED, "rows": rows}
    js = (
        b"const pulseTrials = "
        + json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
        + b";\n"
    )
    return {"probes.js": js, "crossings.csv": output.getvalue().encode()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    for name, buf in produce().items():
        target = OUT / name
        if args.write:
            with target.open("xb") as f:
                f.write(buf)
        require(target.read_bytes() == buf, "export drift " + name)
        print(name, digest(buf))


if __name__ == "__main__":
    main()
