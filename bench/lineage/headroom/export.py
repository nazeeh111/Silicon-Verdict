"""Export the six pulse decisions with numerical disagreements left visible."""

import argparse
import csv
import io
import json
from decimal import Decimal

from manufacturing.records import digest, formatted, require

from ..outline.response import study
from ..outline.response.history import transfer
from . import assess, records
from . import protocol as p

OUT = p.HERE.parents[2] / "docs" / "headroom"
RESULTS = "7e51226a83133e01567942198d8826058566867eb608a870d012136f523e6084"
ORDER = ("nominal", "default", "scaled")
PRECISIONS = ("central", "fine")


def word(bits):
    require(
        len(bits) == 4 and all(type(b) is int and b in (0, 1) for b in bits),
        "bit order",
    )
    return "".join(map(str, bits))


def include(code, c, trial):
    traces = {}
    for setting, suffix in zip(PRECISIONS, ("", "-fine"), strict=True):
        root = records.DEST / c / (trial + suffix)
        pin = json.loads((root / (p.STAGE + ".json")).read_bytes())["pin"]
        obs = json.loads((root / (code + ".json")).read_bytes())["observations"]
        traces[setting] = {
            "bits": word(obs["bits"]),
            "lead": [-q["D_minus_capture_ps"] for q in obs["signals"]],
            "run": pin["run"],
            "source": pin["commit"],
        }
    return traces


def capture(w, code, c, times, view, model, low, high, hold, mid, endpoint, source):
    loss = min(mid - 2 * low, 2 * high - mid, 2 * hold)
    require(
        endpoint["margin_twice_fs"] == loss
        and (loss > 0) == endpoint["pass"]
        and Decimal(view["reference_ps"]) * 2000 == mid,
        "reference timing mismatch",
    )
    require(model not in times, "duplicate clock comparison")
    times[model] = [2 * low, 2 * high, 2 * hold]
    w.writerow(
        [
            code,
            c,
            model,
            Decimal(mid) / 2000,
            Decimal(low) / 1000,
            Decimal(high) / 1000,
            Decimal(hold) / 1000,
            Decimal(loss) / 2000,
            str(loss > 0).lower(),
            "static_timing_model",
            "HOLD",
            source,
        ]
    )


def export():
    observations = assess.assess()
    physical = study.replay()
    require(
        digest(formatted(observations)) == RESULTS
        and assess.DEST.read_bytes() == formatted(observations)
        and observations["complete"]
        and not observations["missing"]
        and not observations["physical"]
        and not observations["approved"]
        and observations["decision"] == physical["decision"] == "HOLD",
        "not the verified simulated trials",
    )
    table = physical["decisions"]
    cross = transfer.replay()
    require(
        cross["physical"] is cross["approved"] is False and cross["decision"] == "HOLD",
        "different evidence class",
    )
    registry = p.fixed()
    rows, raw = [], io.StringIO()
    w = csv.writer(raw, lineterminator="\n")
    w.writerow(
        [
            "input",
            "corner",
            "model",
            "period_ps",
            "lower_ps",
            "upper_ps",
            "same_edge_margin_ps",
            "fixed_margin_ps",
            "fixed_pass",
            "circuit_context",
            "decision",
            "source_sha256",
        ]
    )
    pulses = io.StringIO()
    u = csv.writer(pulses, lineterminator="\n")
    u.writerow(
        [
            "input",
            "corner",
            "extra_ps",
            "period_ps",
            "solver",
            "lane",
            "common",
            "scaled",
            "target",
            "stored",
            "input_lead_ps",
            "eligible_pair",
            "reason",
            "digital_guard",
            "raw_commit",
            "source_sha256",
        ]
    )
    for code, definition in registry["cases"].items():
        for c in ("ff", "tt", "ss"):
            cell = code + "/" + c
            view = definition["corner"][c]
            times = {}
            for model in (*ORDER, "common"):
                s = table[model]
                interval = s["selections"]["sub_conventional/" + code]["interval"][c]
                endpoint = s["fixed"][cell]
                low, high, hold = (
                    interval[k] for k in ("lower_fs", "upper_fs", "hold_fs")
                )
                mid = endpoint["period_twice_fs"]
                require(s["qualified"], "unqualified network")
                capture(
                    w,
                    code,
                    c,
                    times,
                    view,
                    model,
                    low,
                    high,
                    hold,
                    mid,
                    endpoint,
                    study.SHA,
                )
            for key, group in cross["decisions"].items():
                endpoint = group["fixed"][cell]
                require(endpoint["period_twice_fs"] == mid, "unmatched period")
                capture(
                    w,
                    code,
                    c,
                    times,
                    view,
                    "paired-" + key,
                    endpoint["lower_fs"],
                    endpoint["upper_fs"],
                    endpoint["hold_fs"],
                    mid,
                    endpoint,
                    transfer.HASH,
                )
            target = word(view["bits"]["target"])
            choices = []
            for key in p.HEADROOM:
                q = observations["cases"][cell + "/" + key]
                observed = include(code, c, key)
                qualified = q["qualification"]["eligible"]
                a = observed["central"]["bits"]
                b = observed["fine"]["bits"]
                forecast = q["predicted"]
                reason = q["qualification"].get("reason", "")
                require(
                    (a == b) == qualified
                    and (
                        q["actual"] is None if not qualified else word(q["actual"]) == a
                    )
                    and word(forecast["target"]) == word(forecast["zero"]) == target
                    and forecast == view["forecasts"][key]
                    and q["failed_digital"],
                    "qualification or assignment mismatch",
                )
                choices.append(
                    {
                        "extra": p.HEADROOM[key] // 1000,
                        "spacing": q["spacing_ps"],
                        "common": word(forecast["common"]),
                        "scaled": word(forecast["scaled"]),
                        "waves": observed,
                        "eligible": qualified,
                        "reason": reason,
                    }
                )
                for setting, run in observed.items():
                    for j, lane in enumerate(definition["lanes"]):
                        u.writerow(
                            [
                                code,
                                c,
                                p.HEADROOM[key] // 1000,
                                q["spacing_ps"],
                                setting,
                                lane,
                                forecast["common"][j],
                                forecast["scaled"][j],
                                target[j],
                                run["bits"][j],
                                run["lead"][j],
                                str(qualified).lower(),
                                reason,
                                "false",
                                run["source"],
                                RESULTS,
                            ]
                        )
            rows.append(
                {
                    "code": code,
                    "corner": c,
                    "fixed": mid,
                    "times": times,
                    "target": target,
                    "stimulus": definition["stimulus"],
                    "tests": choices,
                }
            )
    require(len(rows) == 6, "missing input")
    body = {
        "digital": study.SHA,
        "paired": transfer.HASH,
        "electrical": RESULTS,
        "physical": False,
        "decision": "HOLD",
        "rows": rows,
    }
    js = (
        "window.svWindowStudy = "
        + json.dumps(body, sort_keys=True, allow_nan=False, separators=(",", ":"))
        + ";\n"
    )
    return {
        "study.js": js.encode(),
        "windows.csv": raw.getvalue().encode(),
        "readings.csv": pulses.getvalue().encode(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for name, buf in export().items():
        f = OUT / name
        if args.write:
            OUT.mkdir(exist_ok=True)
            f.write_bytes(buf)
        require(f.read_bytes() == buf, "stale export " + name)
        print(name, digest(buf))


if __name__ == "__main__":
    main()
