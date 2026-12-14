"""Freeze an equal-allocation comparison of three periods on each of two stimuli."""

import argparse
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path

from characterization.library import verify
from manufacturing.records import TOP, digest, formatted, require

from ..aperture import circuit, prime
from ..capture import feedback
from ..capture import protocol as capture
from ..outline import check, sources, stage

HERE = Path(__file__).resolve().parent
PLAN = "c789cf4ae9785a999583662e493a66202fce6f2331ab3a2fb8accd42e0c55c41"
RESULT = "32e0b0221be1c91359c646efc7a8162e820d32b15532b67bb36cc3b9e465fd84"
IMPL = "7d11bbdbc2dc8cae329c068688259ba60ba4a51adaae1aad9992d6ab08777324"
LOCK = "35c167fce7713e65e375cc2b40873e9a3d78cffb9ea344eb3708a0034c97c1d3"
FROZEN = HERE / "frozen.json"
POLICIES = ("midpoint", "scale", "subtract")
STIMULI = {"executed": [0, 0, 0, 2], "stored": [128, 0, 128, 4]}
VIEWS = capture.VIEWS
CONDITIONS = (
    "wide",
    "initial",
    *(p + suffix for p in POLICIES for suffix in ("", "-fine")),
)
STAGE = "transient-spacing"
READOUT = "sub_conventional"


def period(choice, twice, scale):
    require(
        choice in CONDITIONS and type(twice) is int and 0 < scale < 1,
        "unregistered policy",
    )
    middle = F(twice, 2)
    if choice in ("wide", "initial"):
        return F(8000000)
    return {
        "midpoint": middle,
        "scale": F(round(scale * middle)),
        "subtract": middle - 250000,
    }[choice.removesuffix("-fine")]


def solver_mode(s):
    return (
        "fine" if s.endswith("-fine") else (s if s in ("wide", "initial") else "center")
    )


def decimal_ps(fs):
    require((2 * fs).denominator == 1, "fractional midpoint")
    return str(Decimal(fs.numerator) / Decimal(1000 * fs.denominator))


def margins(t, floor, hold, sdf, sta):
    """Each strictly positive slack is a pass. Evaluate both copies and both views."""
    limits = {"duty": t - floor, "same_edge": F(hold)}
    for k, z in (("sdf", sdf), ("sta", sta)):
        require(len(z) == 5 and all(0 < a <= b for a, b in z), "constraint dimensions")
        for (early, _), lane in zip(z[:2], (2, 7), strict=True):
            limits[k + "_old_" + str(lane)] = early - t
        for (_, late), lane in zip(z[2:], ("3", "6", "control"), strict=True):
            limits[k + "_new_" + lane] = t - late
    values = {k: v - 25000 for k, v in limits.items()}
    return {
        "failed": [k for k, v in values.items() if v <= 0],
        "slack_twice_fs": {k: int(2 * v) for k, v in values.items()},
    }


def trials():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "protocol drift")
    out = check.document(stage.ROOT / "result.json", RESULT)
    pred = check.document(check.DEST / "prediction.json", check.FORECAST)
    impl = check.document(check.DEST / "implementation.json", IMPL)
    check.caps("2x2", pred, impl)
    frame = out["shapes"]["2x2"]["comparisons"]
    controls = stage.locked()["cases"][READOUT]
    scales = feedback.read()["scales"]
    rows = {}
    for program, pins in STIMULI.items():
        rec = frame[READOUT][program]["stored"]
        joint = rec["joint"]["0"]["uncertainty"]["25"]
        original = pred["comparisons"][READOUT]["evaluations"][program]
        selected = controls[program]
        lanes = [2, 7, 3, 6]
        require(
            selected["stimulus"] == pins
            and selected["lanes"] == lanes
            and original["order"] == rec["order"] == selected["order"] == "alternative"
            and selected["output"] == 7
            and joint["passes"],
            "wrong trial",
        )
        a, b, x, y = pins
        old, new = [((u - v) % 256) >> 7 for u, v in ((a, b), (x, y))]
        require(
            old == original["before"]
            and new == 1 - old
            and a == x
            and (b ^ y) << 8 == 1 << selected["flipped"],
            "input flip",
        )
        view = {}
        for c in VIEWS:
            w = joint["open_fs"][c]
            two = w["lower_fs"] + w["upper_fs"]
            require(w["midpoint_twice_fs"] == two, "center drift")
            periods = {}
            for mode in CONDITIONS:
                t = period(mode, two, F(*scales[c]))
                m = margins(
                    t,
                    pred["duty_floor_fs"][c],
                    pred["hold_fs"][c],
                    original["sdf"][c],
                    rec["limits_fs"][c],
                )
                require(
                    bool(m["failed"]) == (not (w["lower_fs"] < t < w["upper_fs"])),
                    "joint interval",
                )
                require(800000 < t <= 8000000, "outside simulated range")
                periods[mode] = {"period_ps": decimal_ps(t), **m}
            view[c] = {
                "window": w,
                "conditions": periods,
                "bits": {"target": [old, old, new, new]},
            }
        rows[program] = {
            "stimulus": pins,
            "order": "alternative",
            "output": 7,
            "lanes": lanes,
            "task": "sub",
            "arm": "conventional",
            "program": program,
            "registers": 122,
            "gds_sha256": pred["gds_sha256"],
            "old": old,
            "new": new,
            "flipped": selected["flipped"],
            "corner": view,
        }
    return rows


def source(fetch=False):
    summary, files = sources.inspect("2x2", fetch)
    impl = check.document(check.DEST / "implementation.json", IMPL)
    require(all(impl[k] == v for k, v in summary.items()), "wrong layout")
    gate = files["submission/" + TOP + ".v"]
    rc = files["submission/" + TOP + ".nom.spef"]
    return circuit.inputs(summary, gate, rc, impl), files


def limits(files):
    pred = check.document(check.DEST / "prediction.json", check.FORECAST)
    wires = prime.backwards.design(files["submission/" + TOP + ".v"])
    result = {}
    for c, seal in pred["sdf_sha256"].items():
        (raw,) = [
            v for k, v in files.items() if k.endswith(".sdf") and digest(v) == seal
        ]
        db = prime.delay.View(raw, wires)
        floor = db.widths()["worst"]["period_fs"]
        require(
            floor == pred["duty_floor_fs"][c] and len(db.storage) == 400, "duty floor"
        )
        result[c] = {
            w: [max(db.width[cell, i]) for i in (0, 1)]
            for w, (_, cell, pin, _) in wires.items()
            if pin == "Q"
        }
        require(len(result[c]) == 400, "pulse limits")
    return result


def prepare(net, case, c, s):
    view = case["corner"][c]
    choice = view["conditions"][s]
    trial = {**case, "corner": {c: {"period_ps": choice["period_ps"]}}}
    txt, meta, row = capture.prepare(net, trial, c, solver_mode(s))
    require(row["period_ps"] == choice["period_ps"], "wrong pulse")
    meta.update(plan=PLAN, program=case["program"], condition=s)
    row["model"] = digest(formatted(meta))
    return txt, meta, row


def build(fetch=False):
    verify()
    cases = trials()
    layout, files = source(fetch)
    widths = limits(files)
    records = {}
    for key, case in cases.items():
        network = capture.closed(layout, case)
        for c in VIEWS:
            require(set(network.state) <= widths[c].keys(), "missing timing")
            for s in CONDITIONS:
                _, _, row = prepare(network, case, c, s)
                records[f"{key}/{c}/{s}"] = row
                if s in POLICIES:
                    print(
                        key,
                        c,
                        s,
                        row["period_ps"],
                        len(network.state),
                        case["corner"][c]["conditions"][s]["failed"],
                        flush=True,
                    )
    require(
        len(records) == len({q["deck"] for q in records.values()}) == 48,
        "missing trial",
    )
    return {
        "evidence": "timing_forecast",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "plan": PLAN,
        "four_tile": RESULT,
        "scales": feedback.LOCK,
        "cases": cases,
        "decks": records,
        "widths": widths,
    }


def fixed():
    doc = check.document(FROZEN, LOCK)
    require(
        doc["plan"] == PLAN
        and doc["four_tile"] == RESULT
        and doc["scales"] == feedback.LOCK
        and doc["physical"] is doc["approved"] is False
        and doc["cases"] == trials()
        and doc["decision"] == "HOLD"
        and set(doc["decks"])
        == {f"{key}/{c}/{s}" for key in STIMULI for c in VIEWS for s in CONDITIONS},
        "wrong schedule",
    )
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    data = formatted(fixed() if args.check else build(args.fetch))
    if args.write:
        with FROZEN.open("xb") as f:
            f.write(data)
    require(
        data == FROZEN.read_bytes() and (args.write or digest(data) == LOCK),
        "wrong deck registry",
    )
    print("48 circuit inputs", digest(data))
