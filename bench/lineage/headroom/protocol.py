"""Freeze three prospective spacing choices using the earlier electrical panel."""

import argparse
from fractions import Fraction as F
from pathlib import Path

from characterization.library import verify
from manufacturing.records import digest, formatted, require

from ..spacing import assess as previous
from ..spacing import protocol as src
from ..spacing import records as prior

HERE = Path(__file__).resolve().parent
PLAN = "ba567ee027d5e04db198ea7ec649587b4c0a2c5f87bd66d4cd26db4fc4356c05"
DEVELOPMENT = "e5de91fa583adb379c8b57c80107b85503edbc3d1e3612d6c8639be1524ba67c"
FROZEN = HERE / "frozen.json"
LOCK = "0d564134af0f35d9b91feb9badee72053871f856ead538271ba7b936b68d0665"
HEADROOM = {"h50": 50000, "h100": 100000, "h175": 175000}
CONDITIONS = tuple(h + end for h in HEADROOM for end in ("", "-fine"))
LEARNED = ("zero", "common", "scaled")
RULES = (*LEARNED, "target", "all_old", "all_new")
STAGE = "transient-headroom"
VIEWS = src.VIEWS
STIMULI = src.STIMULI


def rational(f):
    return [f.numerator, f.denominator]


def calibration():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "trial drift")
    old = src.fixed()
    development = previous.score(prior.replay(), old)
    require(
        digest(formatted(development)) == DEVELOPMENT
        and development["complete"]
        and development["scores"]["summary"]["midpoint"]["cells_of_6"] == 6,
        "unverified development set",
    )
    return old, development["cases"]


def allowance(table, case):
    data = table["subtract"]["stored/tt"]
    chosen = data["controls_and_probe"]["center"]
    head = [-round(1000 * t) for t in chosen["arrival_relative_ps"][2:]]
    require(
        data["eligible"]
        and chosen["bits"][2:] == [case["new"], case["old"]]
        and head[0] > head[1] > 0,
        "missing calibration split",
    )
    return F(sum(head), 2)


def predict(arrivals, period, guard, old, new):
    require(
        len(arrivals) == 4 and guard >= 0 and old in (0, 1) and new == 1 - old,
        "invalid clock problem",
    )
    return [new if t + guard <= period else old for t in arrivals]


def calculate(inputs):
    old, rows = inputs
    guard = allowance(rows, old["cases"]["stored"])
    sta = src.check.document(src.stage.ROOT / "result.json", src.RESULT)
    sdf = src.check.document(src.check.DEST / "prediction.json", src.check.FORECAST)
    impl = src.check.document(src.check.DEST / "implementation.json", src.IMPL)
    src.check.caps("2x2", sdf, impl)
    floors = sdf["duty_floor_fs"]
    result = {}
    for example, case in old["cases"].items():
        frame = sta["shapes"]["2x2"]["comparisons"][src.READOUT][example]["stored"]
        predicted = sdf["comparisons"][src.READOUT]["evaluations"][example]
        corners = {}
        for c in VIEWS:
            old_case = rows["midpoint"][example + "/" + c]
            observed = old_case["controls_and_probe"]["center"]
            target = old_case["target"]
            require(
                old_case["eligible"] and old_case["bits"] == target, "earlier midpoint"
            )
            base = 1000 * F(old_case["prediction"]["period_ps"])
            arrivals = [base + round(1000 * t) for t in observed["arrival_relative_ps"]]
            margins = {
                "zero": F(0),
                "common": guard,
                "scaled": guard * floors[c] / floors["tt"],
            }
            seen = {
                F(q["period_ps"]) * 1000
                for q in case["corner"][c]["conditions"].values()
            }
            controls = {
                k: old["decks"][f"{example}/{c}/{k}"] for k in ("wide", "initial")
            }
            specs = {}
            forecasts = {}
            for key, h in HEADROOM.items():
                t = max(arrivals[2:]) + h
                require(
                    t not in seen and 800000 < t < 8000000,
                    "duplicate or excessive spacing",
                )
                seen.add(t)
                limits = src.margins(
                    t,
                    floors[c],
                    sdf["hold_fs"][c],
                    predicted["sdf"][c],
                    frame["limits_fs"][c],
                )
                expect = {
                    rule: predict(arrivals, t, m, case["old"], case["new"])
                    for rule, m in margins.items()
                }
                expect.update(
                    target=target, all_old=[case["old"]] * 4, all_new=[case["new"]] * 4
                )
                forecasts[key] = expect
                for mode in (key, key + "-fine"):
                    specs[mode] = {"period_ps": src.decimal_ps(t), **limits}
            picks = {
                rule: next((k for k in HEADROOM if forecasts[k][rule] == target), None)
                for rule in LEARNED
            }
            corners[c] = {
                "conditions": specs,
                "bits": {"target": target},
                "guards_fs": {r: rational(z) for r, z in margins.items()},
                "arrival_fs": [rational(z) for z in arrivals],
                "forecasts": forecasts,
                "choices": picks,
                "controls": controls,
                "reference_ps": src.decimal_ps(base),
            }
        result[example] = {**case, "corner": corners}
    return result


def prepare(net, case, c, mode):
    require(mode in CONDITIONS, "unknown spacing")
    txt, meta, record = src.prepare(net, case, c, mode)
    meta.update(plan=PLAN)
    record["model"] = digest(formatted(meta))
    return txt, meta, record


def build(fetch=False):
    verify()
    baseline = calibration()
    cases = calculate(baseline)
    layout, files = src.source(fetch)
    widths = src.limits(files)
    require(widths == baseline[0]["widths"], "clock width model")
    decks = {}
    for key, case in cases.items():
        net = src.capture.closed(layout, case)
        for c in VIEWS:
            view = case["corner"][c]
            for control, assigned in view["controls"].items():
                _, _, fresh = src.prepare(net, baseline[0]["cases"][key], c, control)
                require(fresh == assigned, "changed shared control")
            for mode in CONDITIONS:
                _, _, d = prepare(net, case, c, mode)
                decks[f"{key}/{c}/{mode}"] = d
            print(
                key,
                c,
                [
                    (k, v["period_ps"])
                    for k, v in view["conditions"].items()
                    if k in HEADROOM
                ],
                view["choices"],
                flush=True,
            )
    require(
        len(decks) == len({v["deck"] for v in decks.values()}) == 36,
        "missing waveform or repeated input",
    )
    return {
        "evidence": "simulation_forecast",
        "decision": "HOLD",
        "approved": False,
        "physical": False,
        "plan": PLAN,
        "previous_lock": src.LOCK,
        "development": DEVELOPMENT,
        "cases": cases,
        "decks": decks,
        "widths": widths,
    }


def fixed():
    old = calibration()
    d = src.check.document(FROZEN, LOCK)
    require(
        d["physical"] is d["approved"] is False
        and d["plan"] == PLAN
        and d["decision"] == "HOLD"
        and d["development"] == DEVELOPMENT
        and d["previous_lock"] == src.LOCK
        and d["widths"] == old[0]["widths"]
        and d["cases"] == calculate(old)
        and set(d["decks"])
        == {f"{k}/{c}/{s}" for k in STIMULI for c in VIEWS for s in CONDITIONS},
        "forecast drift",
    )
    return d


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    opts = ap.parse_args()
    buf = formatted(fixed() if opts.check else build(opts.fetch))
    if opts.write:
        with FROZEN.open("xb") as out:
            out.write(buf)
    require(
        buf == FROZEN.read_bytes() and (opts.write or digest(buf) == LOCK),
        "frozen content",
    )
    print("36 frozen circuit inputs", digest(buf))
