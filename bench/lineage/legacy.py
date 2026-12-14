"""Compare the new witness inventory against the fully scored earlier plain control."""

from collections import defaultdict
import csv
import json

from characterization.exercise import polarity, gates, model, symbolic
from manufacturing.records import require
from . import stimuli


def cases(name, sheet):
    with (polarity.HERE / sheet).open(newline="") as stream:
        rows = [
            item
            for item in csv.DictReader(stream)
            if item["layout"] == name and item["limiting"] == "1"
        ]
    result = {(r["corner"], r["endpoint"]): r for r in rows}
    require(len(result) == len(rows) == 36, "missing historical control")
    return result


def check_plain():
    key = "plain"
    data, signed = polarity.mounts()
    raw, gates_by_group, views, _ = polarity.inputs(key, data[key], signed)
    marked = json.loads((polarity.HERE / "polarity.json").read_bytes())["cases"][key]
    device = model.Net(raw, data[key]["registers"])
    recorded = cases(key, "all-pairs.csv")
    paths = cases(key, "paths.csv")
    active = stimuli.limits(views, gates_by_group, marked, device)
    scenes = defaultdict(list)
    logic, requests = {}, {}
    for lane in range(2, 14):
        pair = (1, 1) if lane < 8 else (3, 5)
        logic[lane], requests[lane] = stimuli.single(
            lane, pair, device, active[lane], scenes
        )
        for item, _ in active[lane]:
            row = recorded.pop((item["corner"], item["endpoint"]))
            original = paths.pop((item["corner"], item["endpoint"]))
            require(
                all(int(row[prop]) == item[prop] for prop in symbolic.LEVELS)
                and int(original["single_robust"]) == item["single_count"]
                and int(original["common_robust"]) == item["workload_count"]
                and original["pin_record_sha256"] == item["path_sha256"],
                "different path outcome",
            )
        print("Verified existing limiting paths", lane, flush=True)
    require(not recorded and not paths, "incomplete control")
    shared = stimuli.joint(logic, requests, scenes)
    print(
        "Same input jointly feasible",
        sum(row["same_pair"] for row in shared),
        "of",
        len(shared),
    )
    report = gates.execute("paired_positive_control", raw, device, scenes, False, True)
    print("Checked prior control, 36 reported limiting paths;", report)


if __name__ == "__main__":
    check_plain()
