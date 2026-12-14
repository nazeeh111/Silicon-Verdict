"""Verify the pulse search against the recorded pin samples and bus oracle."""

import json
from collections import Counter

from asic.recurrence import stage
from manufacturing.records import require

from . import capture, cone
from .integrity import protocol, versions

BITS = sorted(capture.ALL + capture.SOURCES)
ARITH = set(cone.TARGET + capture.SOURCES)
REFERENCE = set(BITS) - ARITH


def check_row(row, launch, p, *, declared_highs=None):
    """Recompute each label from digital levels without the search's oracle."""
    require(
        set(row["states"]) == set(map(str, BITS))
        and row["window_ps"] == [launch - 500, (launch + p + 3500) - 200]
        and type(row["rail_aj"]) is int
        and row["rail_aj"] > 0,
        "checkpoint coverage",
    )
    timings = row["clock"]
    require(set(timings) == {"clk"} | {f"{b}_CLK" for b in BITS}, "clock coverage")
    malformed = set()
    for k, edges in timings.items():
        rises, falls = edges["rises_fs"], edges["falls_fs"]
        sequence = [x for pair in zip(rises, falls) for x in pair]
        ok = len(rises) == len(falls) == 5 and sequence == sorted(set(sequence))
        require(ok is edges["ordered"], "incorrect clock classification")
        if not ok:
            malformed.add(k)
    target = cone.preparation(launch)[0] + [launch, launch + p]
    width = [1000] * 3 + [min(1000, p / 2)] * 2
    if declared_highs is not None:
        require(len(declared_highs) == 2, "missing replay widths")
        width[3:] = declared_highs
    top = timings["clk"]
    top_ok = top["ordered"] and all(
        abs(y * 1000 - x) < 100
        for a, b in (
            (top["rises_fs"], target),
            (top["falls_fs"], [x + w for x, w in zip(target, width)]),
        )
        for x, y in zip(a, b, strict=True)
    )
    require(
        top_ok is row["top_ok"] and sorted(malformed) == sorted(row["malformed"]),
        "clock status",
    )
    expected = [stage.words(205, 2, n) for n in range(3)]
    first = []
    control = []
    final = {}
    for i in BITS:
        levels = row["states"][str(i)]
        require(
            len(levels) == 4
            and all(x is None or (type(x) is int and x in (0, 1)) for x in levels),
            "checkpoint level",
        )
        before, after, goal = [(word[i // 8] >> (i % 8)) & 1 for word in expected]
        if levels[:2] != [before, after]:
            first.append(i)
        if i in REFERENCE:
            if levels[2:] != [goal, goal]:
                control.append(i)
        elif levels[2] is None or levels[2] != levels[3]:
            final[i] = "ambiguous"
        else:
            final[i] = "good" if goal == levels[2] else "wrong"
    valid = top_ok and not (first or control or malformed)
    require(
        first == row["initial_errors"]
        and control == row["control_errors"]
        and valid is row["qualified"],
        "qualification from bus and clock",
    )
    labels = {}
    for lane in cone.LANES:
        a, b = [final[8 * lane + j] if valid else "invalid" for j in (0, 1)]
        labels[str(lane)] = {"target": b, "low": a, "both": a == b == "good"}
    require(labels == row["observed"], "wrong or censored Q")
    return labels


def verify_bounds(result):
    """Verify interval extrema and tighter endpoint repeats from every request."""
    observations = result["observations"]
    judgments = result["verdict"]
    for lane, v in judgments["lanes"].items():
        samples = {
            int(k[5:]): s["observed"][lane]["target"]
            for k, s in observations.items()
            if k.startswith("base-")
        }
        if samples[capture.GUARD] != "good":
            require(
                v
                == {
                    "status": "bad_guard",
                    "last_failure_ps": None,
                    "first_pass_ps": None,
                },
                "failed guard",
            )
            continue
        first = min(p for p, k in samples.items() if k == "good")
        last = max((p for p, k in samples.items() if k == "wrong"), default=None)
        require(
            (first, last) == (v["first_pass_ps"], v["last_failure_ps"]), "moved bracket"
        )
        if v["status"] == "resolved":
            require(
                last is not None
                and 0 < first - last <= 20
                and not any(last < p < first for p in samples),
                "unresolved interior",
            )
            for point in (last, first):
                other = observations[capture.tag("fine", point)]
                require(
                    other["observed"][lane]["target"] == samples[point],
                    "unrepeated endpoint",
                )


def replay(r, corner, patient, observe=None):
    method = "transient-capture" if patient else "transient-sweep"
    folder = corner + ("-capture" if patient else "")
    launch = cone.PATIENT if patient else cone.FIRST
    name = corner + "-boundaries.json"
    record, expected, blobs = r.files(method, folder, name)
    versions(record["tools"])
    require(
        record["physical"] is record["approved"] is False
        and record["evidence"] == "reduced_circuit_simulation"
        and record["corner"] == corner
        and record["schema"] == "sv5-transistor-boundary-1"
        and record["prior"] == protocol("capture-plan")
        and record.get("preparation") == (protocol("preflight") if patient else None),
        "sweep plan",
    )
    files = record["traces"]
    require(
        set(expected) == set(files) | {name, "pilot.json"}
        and all(expected[k] == v for k, v in files.items()),
        "unbound waveform file",
    )
    counts = Counter()
    reads = {}

    def group(q, points):
        batch = {}
        for p in points:
            key = capture.tag(q, p)
            path = corner + "-" + key + ".json"
            require(path in files and key in record["observations"], "skipped pulse")
            saved = record["observations"][key]
            if r.raw:
                case = json.loads(blobs[path])
                data = r.recover(
                    case,
                    folder + "/" + key,
                    "capture",
                    corner,
                    q,
                    clock=250,
                    period=p,
                    launch=launch,
                )
                require(saved == capture.sample(*data), "voltage replay " + path)
                if observe:
                    observe(folder + "/" + key, case, *data)
            labels = check_row(saved, launch, p)
            counts.update(e["target"] for e in labels.values())
            reads[key] = {
                "period_ps": p,
                "quality": q,
                "qualified": saved["qualified"],
                "rail_aj": saved["rail_aj"],
                "window_ps": saved["window_ps"],
                "outcomes": labels,
                "preload_or_launch": saved["initial_errors"],
                "controls": saved["control_errors"],
                "malformed": saved["malformed"],
            }
            batch[p] = saved
        return batch

    replayed = capture.experiment(corner, group)
    require(
        all(record[k] == v for k, v in replayed.items())
        and set(files) == {corner + "-" + key + ".json" for key in reads},
        "search, evidence or verdict mismatch",
    )
    verify_bounds(replayed)
    return {
        "verdict": replayed["verdict"],
        "request_count": len(reads),
        "qualified": sum(row["qualified"] for row in reads.values()),
        "targets": dict(counts),
        "readings": reads,
    }
