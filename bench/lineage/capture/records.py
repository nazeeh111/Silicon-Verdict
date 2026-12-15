"""Authenticate and independently reduce each scheduled transistor waveform."""

import argparse
import json

from asic.recurrence import archives
from characterization.transient import integrity, simulator
from manufacturing.records import digest, formatted, require

from ..aperture import independent, simulate, waveform
from ..aperture import records as common
from . import feedback, run, truth
from . import protocol as p

PREFIX = integrity.PREFIX + "stored/"
DEST = p.HERE / "records"
INDEX = "8ea671e09edc0158616a548d3a4f81d03e945e5e23d7a32db20f98a7789953a6"
FILES = [arm + ".json" for arm in p.ARMS]


def raw_check(files, doc, arm, case, widths, prefix=PREFIX):
    _, s = common.unpack_traces(files, doc, arm, prefix)
    points = simulator.parse(s, doc["record"]["columns"])
    require(
        simulate.review(points, doc["model"], truth=run.expected)
        == doc["observations"],
        "different voltage replay",
    )
    audit = waveform.inspect(points, doc, case, widths, truth=truth.states)
    del points
    independent.verify(s, doc, case, truth=truth.states, size=case["registers"])
    return audit


def accept(
    data,
    case,
    check,
    arm,
    c,
    s,
    files,
    reference,
    widths,
    *,
    plan=p.PLAN,
    prefix=PREFIX,
    channel=None,
):
    n = case["registers"]
    evidence = common.checked_fields(data, case, arm, c, s, reference, n)
    model = data["model"]
    require(
        model["task"] == case["task"]
        and model["stimulus"] == case["stimulus"]
        and model["plan"] == plan
        and model["output"] == case["output"]
        and model["design"] == case["gds_sha256"]
        and model["preparation_high_ps"] == 1000
        and (model["targets"], model["references"], model["count"]) == p.labels(case)
        and len(model["registers"]) == n
        and len(model["columns"]) == 5 + 2 * n
        and digest(formatted(model["registers"])) == reference["state"],
        "incorrect reduction",
    )
    if files is not None:
        actual = raw_check(files, data, channel or arm, case, widths, prefix)
        require(check is None or check == actual, "diagnostic disagreement")
        check = actual
    require(
        check is not None
        and check["clocks"] == n
        and check["level_wires"] == n + 4
        and check["passes"] == (not check["issues"])
        and [q["wire"] for q in check["targets"]] == model["targets"]
        and [q["bit"] for q in check["targets"]] == evidence["bits"],
        "mispaired waveform",
    )
    if check["passes"]:
        require(
            evidence["state"] == "qualified"
            and check["width_violations"] == check["bad_clocks"] == 0
            and check["pulse_intervals"] == 17 * n
            and min(
                check["tail_rail_margin"],
                check["preload_rail_margin"],
                check["smallest_width_margin_ps"],
            )
            >= 0
            and check["tail_points"] >= 125
            and all(q["clean"] for q in check["targets"]),
            "invalid stable-state assessment",
        )
    return {
        "rows": data["record"]["rows"],
        "clocks": n,
        "state": evidence["state"],
        "bits": evidence["bits"],
        "faults": evidence["wrong"],
        "delay_ps": [q["D_minus_first_ps"] for q in evidence["signals"]],
        "arrival_relative_ps": [q["D_minus_capture_ps"] for q in evidence["signals"]],
        "strict": check,
    }


def qualify(tag, receipt, summaries, frozen, files=None, extra=None):
    ref = feedback.launches()[tag]
    job = archives.check(receipt, p.STAGE)
    require(
        receipt["pin"]["run"] == ref["run"] and job["head_sha"] == ref["head"],
        "unscheduled solve",
    )
    inventory = integrity.bind(receipt)
    task, c, s = tag.split("/")
    expected = {"pilot.json"}
    output = {}
    for arm in p.ARMS:
        key = task + "_" + arm
        case = frozen["forecasts"][key]
        data = summaries[arm + ".json"]
        expected.add("stored/" + arm + ".json")
        expected.update(f"stored/{arm}-{i:03}.json" for i in range(data["chunks"]))
        entry = frozen["inputs"][key + "/" + c + "/" + s]
        output[arm] = accept(
            data,
            case,
            None if extra is None else extra[arm],
            arm,
            c,
            s,
            files,
            entry,
            frozen["limits"][task][c]["pulse_width_ps"],
        )
        print(
            tag,
            arm,
            output[arm]["state"],
            output[arm]["bits"],
            len(output[arm]["faults"]),
            "issues",
            flush=True,
        )
    require(
        set(inventory) == expected and (extra is None or extra.keys() == output.keys()),
        "unknown or missing study files",
    )
    return output


def retain(tag, sha):
    registered = feedback.launches()[tag]
    dest = DEST / tag
    receipt, files = archives.seal(registered["run"], sha, p.STAGE)
    table = {k: json.loads(files[PREFIX + k]) for k in FILES}
    results = qualify(tag, receipt, table, p.fixed(), files=files)
    waveform = formatted({k: v["strict"] for k, v in results.items()})
    audit = dest / "waveform.json"
    if not (dest / (p.STAGE + ".json")).exists():
        archives.retain(receipt, p.STAGE, files, FILES, root=dest, prefix=PREFIX)
    else:
        require(
            archives.read(p.STAGE, FILES, root=dest, prefix=PREFIX) == (table, receipt),
            "existing archive differs",
        )
    if not audit.exists():
        with audit.open("xb") as f:
            f.write(waveform)
    require(audit.read_bytes() == waveform, "different replay")


def identities():
    return {
        tag: [
            digest((DEST / tag / k).read_bytes())
            for k in (p.STAGE + ".json", "waveform.json")
        ]
        for tag in feedback.launches()
    }


def replay(raw=False, fetch=False):
    meta = (DEST / "index.json").read_bytes()
    require(
        digest(meta) == INDEX and meta == formatted(identities()),
        "incomplete receipt table",
    )
    frozen = p.fixed()
    groups = {}
    for tag in feedback.launches():
        rows, pin = archives.read(p.STAGE, FILES, root=DEST / tag, prefix=PREFIX)
        values = json.loads((DEST / tag / "waveform.json").read_bytes())
        files = archives.raw(pin, p.STAGE, fetch) if raw or fetch else None
        groups[tag] = qualify(tag, pin, rows, frozen, files, values)
        del files
    return groups


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--retain", nargs=2, metavar=("TAG", "COMMIT"))
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    if args.retain:
        retain(*args.retain)
    else:
        replay(args.raw, args.fetch)
