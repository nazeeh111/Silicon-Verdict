"""Replay the registered carry trials from immutable OpenSTA archives.

Keep the four-program isolated pair separate from the eight-lane placement
sensitivity check. All files describe simulation or physical design.
"""

import argparse
import json
from pathlib import Path

from asic.carryline import repaired
from asic.carryline import timing as large
from asic.recurrence import archives
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from . import delivery, path, stage, timing
from .stage import digest, require

ROOT = stage.HERE / "records/timing"
DATA = {
    "span": ("50575231221", "fdbeef67d0320468e2ec7ecf2c412108cf7269ee"),
    "space": ("50575248973", "3d551bee856c2055dc9495f4b846fe50bc215e84"),
}
SOURCE = "c28dfcd32095e4bb12a0bad5b4fed17ed37bdbf5"
PREFIX = "audit/carryline-reports/"
LAYOUTS = {"span": tuple(delivery.RUNS), "space": tuple(repaired.PAIRS["space"][1])}


def names(group):
    return [f"{m}-{c}.rpt" for m in LAYOUTS[group] for c in CORNERS]


def notice(group, receipt):
    run, sha = DATA[group]
    m = archives.check(receipt, "feedback-carry-" + group)
    require(
        receipt["pin"]["run"] == run
        and receipt["pin"]["commit"] == sha
        and m["head_sha"] == SOURCE
        and set(m["files"])
        == {
            PREFIX + key[:-4] + ext for key in names(group) for ext in (".json", ".rpt")
        },
        "timing evidence",
    )


def receipt(group, capture=False):
    job = "feedback-carry-" + group
    if capture:
        pin, raw = archives.seal(*DATA[group], job)
        notice(group, pin)
        archives.retain(pin, job, raw, names(group), prefix=PREFIX, root=ROOT)
    reduced, pin = archives.read(job, names(group), prefix=PREFIX, root=ROOT)
    notice(group, pin)
    return reduced, pin


def document(group, mode):
    require(mode in LAYOUTS[group], "layout")
    root = delivery.RECORDS if group == "span" else repaired.RECORDS
    info = json.loads((root / (mode + ".json")).read_bytes())
    require(
        info["decision"] == "HOLD"
        and not info["physical"]
        and not info["electrical_exception"]
        and info["relation"]["registers"] == (206 if group == "span" else 334)
        and info["relation"]["net"] == info["net_sha256"]
        and info["pin"]["mode"] == mode,
        "unqualified entry",
    )
    return info


def detail(group, mode, corner, bundle, documents, raw, net):
    doc, _, _, _, sdf = bundle
    stem = f"{mode}-{corner}"
    full = json.loads(raw[PREFIX + stem + ".json"])
    model = timing if group == "span" else large
    summary = model.decode(full, mode, corner, doc)
    require(
        summary == documents[stem + ".rpt"]
        and formatted(summary) == raw[PREFIX + stem + ".rpt"],
        "different interpreted paths",
    )
    delays = path.Delays(mode, net, sdf[corner])
    result = {
        k: path.decode(net, model, doc, delays, k, full, summary)
        for k in timing.DIRECTIONS
    }
    report = {
        "schema": "sv-carry-observation-1",
        "approved": False,
        "physical": False,
        "group": group,
        "mode": mode,
        "corner": corner,
        "plan": stage.PLAN if group == "span" else repaired.PLAN,
        "model": DATA[group][1],
        "summary_sha256": digest(formatted(summary)),
        "net_sha256": doc["net_sha256"],
        "sdf_sha256": doc["sdf_sha256"][corner],
        "state": summary["unrestricted"],
        "signs": result,
    }
    return report


def run(group, folder, fetch=False, example=False):
    verify(fetch)
    summaries, pin = receipt(group)
    raw = archives.raw(pin, "feedback-carry-" + group, fetch)
    for mode in LAYOUTS[group]:
        inputs = (
            delivery.read(mode, fetch)
            if group == "span"
            else repaired.read(group, mode, fetch)
        )
        doc = inputs[0]
        require(doc == document(group, mode), "layout record")
        net = path.Network(inputs[1], len(doc["methods"]) * 32)
        for corner in ["tt"] if example else CORNERS:
            report = detail(group, mode, corner, inputs, summaries, raw, net)
            name = mode + "-" + corner + "-paths.json"
            folder.mkdir(exist_ok=True, parents=True)
            b = formatted(report)
            with (folder / name).open("xb") as handle:
                handle.write(b)
            for edge, v in report["signs"].items():
                top = v["rows"][31::32]
                print(
                    mode,
                    corner,
                    edge,
                    "top",
                    sum(x["covers_all_A"] for x in top),
                    "paired",
                    sum(x["paired_all_A"] for x in top),
                    "universal bypass",
                    sum(
                        x["bypass"]["population"] == str(path.TOTAL) for x in v["rows"]
                    ),
                    "shared",
                    v["joint_bit31"]["population"],
                    "last",
                    v["taps"][-1]["period_fs"],
                    "max",
                    max(x["arithmetic_fs"] for x in v["rows"]),
                    flush=True,
                )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("group", choices=DATA)
    cli.add_argument("--out", type=Path, default=timing.REPORTS)
    cli.add_argument("--example", action="store_true")
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--fetch", action="store_true")
    action.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.capture:
        results, identity = receipt(args.group, True)
        print(args.group, len(results), identity["pin"])
    else:
        try:
            run(args.group, args.out, args.fetch, args.example)
        except Exception as error:
            print(
                "::error title=Carry isolated replay::"
                + " ".join(str(error).split())[-650:]
            )
            raise
