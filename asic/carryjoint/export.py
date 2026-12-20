"""Generate the compact browser dataset from authenticated local observations."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, require

from . import certify, score, trials

SITE = Path(__file__).resolve().parents[2] / "docs/carryspan"
REVISION = "a40b5be8f81ecdf13b841e15b6a620ae401e6b9a"


def package(density):
    folder = trials.ROOT / density
    verdict = json.loads((folder / "assessment.json").read_bytes())
    lock = certify.LOCKS[density]
    frozen = json.loads(certify.reader.fixed(folder / certify.filename(density), lock))
    require(verdict["input_lock"] == lock and not verdict["physical"], "unfrozen data")
    records = score.reports(density)
    layouts = []
    rows = covered = missed = 0
    for mode in trials.modes(density):
        doc = trials.doc(mode)
        plan = frozen["layouts"][mode]
        layout = verdict["layouts"][mode]
        place = doc["placement"]
        nodes = place["calibration_origins_nm"]
        delays = [nodes[k][:2] for k in doc["registers"]["ordered_cells"]]
        require(len(delays) == 140 and doc["methods"] == layout["methods"], "placement")
        command = records[mode + "-banks.json"]
        require(
            command["alias_replies"] == command["routed_replies"]
            and command["scheduled"] == lock,
            "functional run",
        )
        cases = records[mode + "-checks.json"]
        waves = {}
        for sign in ("rise", "fall"):
            table = plan["signs"][sign]
            writes = table["broadcast"]["q"] + table["private"]["q"]
            indices = [
                i for i, op in enumerate(plan["transactions"]) if op["launch"] == sign
            ]
            commands = []
            for j, word in enumerate(writes):
                pair = []
                for setting, i in zip(
                    (15, 143), indices[2 * j : 2 * j + 2], strict=True
                ):
                    op = plan["transactions"][i]
                    seq, payload = command["routed_replies"][i]
                    require(
                        op["setting"] == setting
                        and seq == i == op["index"]
                        and word == table[op["policy"]]["q"][op["trial"]],
                        "program order",
                    )
                    pair.append([i, op["command_data"], payload])
                commands.append([op["policy"], word, pair])
            waves[sign] = commands
        profiles = {}
        for c, obs in layout["corners"].items():
            profiles[c] = {"periods": obs["rank"]["cost_fs"], "paths": {}}
            measurements = records[mode + "-" + c + "-support.json"]
            for sign, report in measurements["signs"].items():
                collected = []
                observed = cases["results"][c]["signs"][sign]
                for idx, (t, s, flags) in enumerate(
                    zip(
                        report["timing"]["rows"],
                        report["support"]["rows"],
                        observed,
                        strict=True,
                    )
                ):
                    require(
                        idx == 32 * t["lane"] + t["bit"]
                        and t["method"] == doc["methods"][t["lane"]]
                        and flags[0] == flags[3]
                        and s["paired"][1] == t["paired"]["population"]
                        and int(s["paired"][2]) == 1 << (63 - idx % 32),
                        "inconsistent pin",
                    )
                    rows += 1
                    covered += int(flags[3], 16).bit_count()
                    missed += int(not int(flags[2], 16))
                    # Store 64-bit counts as decimal text and command masks as hexadecimal.
                    collected.append(
                        [
                            t["arithmetic_fs"],
                            t["bypass_fs"],
                            t["end"],
                            s["paired"][1],
                            flags[2],
                            flags[3],
                            t["paired"]["panel"],
                        ]
                    )
                require(
                    len(collected) == 256
                    and [
                        max(r[0] for r in collected[j : j + 32])
                        for j in range(0, 256, 32)
                    ]
                    == obs["views"][sign]["lane_fs"],
                    "lane reduction",
                )
                profiles[c]["paths"][sign] = {
                    "rows": collected,
                    "taps": [v["period_fs"] for v in report["timing"]["taps"]],
                }
        layouts.append(
            {
                "mode": mode,
                "programs": doc["methods"],
                "run": doc["run"],
                "exception": doc["electrical_exception"],
                "positions": [r[:2] for r in place["state_origins_nm"][:256]],
                "line": delays,
                "taps": doc["registers"]["tap_indices"],
                "size": place["extent_nm"],
                "views": profiles,
                "commands": waves,
            }
        )
    stats = verdict["summary"]
    require(
        [rows, covered, missed]
        == [stats["bus"][key] for key in ("pairs", "expected_hits", "no_strict")],
        "population",
    )
    return {
        "layouts": layouts,
        "totals": stats["bus"],
        "lock": lock,
        "certificates": frozen["cost"],
        "assay": score.RUNS[density]["run"],
        "digest": digest((folder / "assessment.json").read_bytes()),
    }


def content():
    data = {
        "revision": REVISION,
        "physical": False,
        "approved": False,
        "experiments": {d: package(d) for d in ("60", "64")},
    }
    return (
        "window.placementData="
        + json.dumps(data, separators=(",", ":"), sort_keys=True, allow_nan=False)
        + ";\n"
    ).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="regenerate the browser data file"
    )
    args = parser.parse_args()
    generated = content()
    dest = SITE / "study.js"
    if args.write:
        SITE.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(generated)
    require(dest.read_bytes() == generated, "stale site export")
    print("Verified 6144 endpoint pairs", len(generated), "bytes", digest(generated))
