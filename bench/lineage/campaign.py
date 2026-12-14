"""Bind a later prediction to the complete earlier calibration and its declared domain."""

import math

from .. import study
from ..model import digest, dumps, require, screened_lanes, sha
from .decision import validate_periods
from .reader import CONDITION, FOLDER, design, one, read


def encode(v):
    return (dumps(v) + "\n").encode()


def traceable():
    files = [
        "lineage/" + name
        for name in ("campaign.py", "reader.py", "decision.py", "__main__.py")
    ]
    return {"scripts/designs.py": sha(FOLDER.parents[1] / "scripts/designs.py")} | {
        name: sha(FOLDER.parent / name)
        for name in files
        + ["study.py", "model.py", "trace.py", "archive.py", "reduce.py"]
    }


def block(root, f, p, tasks, file, anchor):
    require(sha(file) == anchor and read(file) == f, "wrong prediction digest")
    runs = root / "runs"
    require(runs.is_dir() and not runs.is_symlink(), "missing run inventory")
    enrolled = set(f["enrolled"])
    require(
        all(
            d.name in enrolled and d.is_dir() and not d.is_symlink()
            for d in runs.iterdir()
        ),
        "unregistered device",
    )
    records = []
    absent = []
    for die in f["enrolled"]:
        path = runs / die
        if not path.exists():
            absent.append(die)
            continue
        records.append(one(path, die, file, f, p, tasks))
    require(
        sha(file) == anchor and len({r["run_sha256"] for r in records}) == len(records),
        "prediction drift or replay",
    )
    return records, absent


def learning_certificate(f, samples, model):
    """Strong convexity bounds the distance from the full-data solution."""
    points = {}
    for r in samples:
        group = []
        for bank in study.BANKS:
            lanes = [lane for pair in bank for lane in pair]
            if any(
                r["status"][i] != "bracketed" or i in screened_lanes(f) for i in lanes
            ):
                continue
            for i in lanes:
                lo, hi = r["observed"][i]
                prior = f["periods_ps"][str(i)]
                group.append(
                    (study.vector(f, i), math.log(lo / prior), math.log(hi / prior))
                )
        if group:
            points[r["die_id"]] = group
    require(
        {k: len(v) for k, v in points.items()} == model["included_by_die"],
        "wrong calibration sample",
    )
    w = model["weights"]
    lam = model["regularization"]
    require(lam == 0.01 and len(points) >= 3, "insufficient calibration")
    grad = []
    for i, value in enumerate(w):
        per_device = []
        for group in points.values():
            terms = []
            for x, lo, hi in group:
                d = math.fsum(a * b for a, b in zip(x, w, strict=True))
                excess = d - lo if d < lo else d - hi if d > hi else 0
                terms.append(x[i] * excess)
            per_device.append(math.fsum(terms) / len(group))
        grad.append(lam * value + math.fsum(per_device) / len(points))
    norm = math.hypot(*grad)
    require(max(map(abs, grad)) < 1.01e-9 and math.isfinite(norm), "fit residual")
    return {
        "gradient_norm": norm,
        "coefficient_distance_estimate": norm / lam,
        "interpretation": "Numerical convergence diagnostic, without a floating-point error allowance.",
    }


def preview(training, target, train_hash, target_hash):
    """These inputs exclude target measurements, setup files and even their run directory."""
    f, p, t = design(training, "calibration")
    layout, plan, new = design(target, "prospective")
    require(
        f["evidence"] == layout["evidence"] and f["process"] == layout["process"],
        "different process or evidence",
    )
    require(all(p[k] == plan[k] for k in CONDITION), "mixed conditions")
    require(
        layout["clock_threshold_mv"] == f["clock_threshold_mv"],
        "different clock thresholds",
    )
    require(
        not {n.casefold() for n in f["enrolled"]}.intersection(
            n.casefold() for n in layout["enrolled"]
        ),
        "device overlap",
    )
    require(
        f["vehicle_sha256"] != layout["vehicle_sha256"]
        and f["rtl_sha256"] != layout["rtl_sha256"]
        and not set(t).intersection(new),
        "vehicle or task overlap",
    )
    require(sha(target / "layout.json") == target_hash, "changed target specification")
    records, absent = block(training, f, p, t, training / "layout.json", train_hash)
    model = study.train(f, records)
    diagnostic = learning_certificate(f, records, model)
    try:
        forecast = study.apply(model, layout)
    except OverflowError as exc:
        raise ValueError("period overflow") from exc
    validate_periods(forecast)
    witness = {
        "schema": "sv-two-vehicle-1",
        "evidence": f["evidence"],
        "calibration_sha256": train_hash,
        "target_sha256": target_hash,
        "condition": {k: plan[k] for k in CONDITION},
        "clock_threshold_mv": layout["clock_threshold_mv"],
        "fit": model,
        "numerics": diagnostic,
        "reader": traceable(),
        "absent": absent,
        "subjects": [{k: v for k, v in r.items() if k != "observed"} for r in records],
        "independent_origin_verified": False,
        "authorizes_testing": False,
    }
    forecast.update(
        model_sha256=digest(encode(witness)),
        target_layout_record_sha256=target_hash,
        transfer={"training": train_hash, "schema": "sv-two-vehicle-1"},
    )
    require(
        sha(training / "layout.json") == train_hash
        and sha(target / "layout.json") == target_hash,
        "input changed",
    )
    return witness, forecast


def freeze(training, target, train_hash, target_hash, dest):
    model, output = preview(training, target, train_hash, target_hash)
    require(not dest.exists(), "use a fresh forecast path")
    dest.mkdir(parents=True)
    for name, data in (("model.json", model), ("prediction.json", output)):
        with (dest / name).open("xb") as stream:
            stream.write(encode(data))
    return sha(dest / "prediction.json")


def replay(training, target, train_hash, target_hash, seal, published):
    from .decision import report

    model, forecast = preview(training, target, train_hash, target_hash)
    file = seal / "prediction.json"
    require(
        sha(seal / "model.json") == forecast["model_sha256"]
        and (seal / "model.json").read_bytes() == encode(model)
        and sha(file) == published
        and file.read_bytes() == encode(forecast),
        "different fit or frozen prediction",
    )
    layout, p, tasks = design(target, "prospective")
    require(
        sha(target / "layout.json") == target_hash
        and all(forecast[k] == v for k, v in layout.items()),
        "wrong target",
    )
    records, absent = block(target, forecast, p, tasks, file, published)
    require(
        not set(model["fit"]["runs"]).intersection(r["run_sha256"] for r in records),
        "reused runs",
    )
    return report(forecast, records, absent, published)
