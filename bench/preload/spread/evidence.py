"""Read back successful Swapped gate simulations at the preselected extremes."""

import argparse
import json
from pathlib import Path

from .. import evidence, simulate
from . import certificate as c

SOURCE = "b73442945c04050240dbedcb52c22195aeee5502"
RUN = 50608658973
JOB = 156159777398
DIGESTS = {
    "fewest": "4f70023fa3a89902ca120547d12441ccadd3b59a4833c191c366b86e750db7c0",
    "most": "93c1a6e7097768ce485c083dbfc9f4b865d8a4827c5c4746b88799a64313e6e9",
}


def capture(jobs, annotations):
    selected = [item for item in jobs["jobs"] if item["id"] == JOB]
    c.check(len(selected) == 1, "job uniqueness")
    item = selected[0]
    c.check(
        item["head_sha"] == SOURCE
        and item["run_id"] == RUN
        and item["status"] == "completed"
        and item["name"] == "preload (swapped)"
        and item["conclusion"] == "success",
        "different job",
    )
    found = {}
    for row in annotations:
        if row["title"] != "Dispersed launch order":
            continue
        payload = c.parent.package(json.loads(row["message"]))
        name = [key for key, h in DIGESTS.items() if c.parent.digest(payload) == h]
        c.check(
            len(name) == 1 and name[0] not in found,
            "unexpected or duplicate annotation",
        )
        found[name[0]] = payload
    c.check(found.keys() == DIGESTS.keys(), "missing gate run")
    return found


def compare(name, result, stream):
    for k in (
        "approved",
        "decision",
        "physical",
        "source",
        "records",
        "ordered_words",
        "edges",
        "n_launches",
        "read_bytes",
        "proof",
        "protocol",
        "command_bytes",
        "reply_bytes",
    ):
        c.check(result[k] == stream[k], "different pin program " + k)
    c.check(
        result["readback"] == stream["reply_bytes"]
        and result["study"] == stream["precommit"] == c.ISSUE
        and result["assignment"] == "swapped"
        and result["implementation"] == "gates"
        and result["repeated"] == stream["extra_word"]
        and result["extra"] == stream["extra"]
        and name in stream["criteria"]
        and result["physical"] is result["approved"] is False
        and result["decision"] == "HOLD",
        "wrong experiment",
    )
    c.check(
        result["models"] == simulate.LIB
        and result["chip_sha256"] == simulate.GATE["swapped"]
        and result["bench_sha256"]
        == c.parent.digest((c.HERE.parent / "scan.sv").read_bytes()),
        "different netlist",
    )
    for i, (msg, offset) in enumerate(
        zip(result["injected"], (64, 32, 23, 79), strict=True), 1
    ):
        c.check(
            msg.startswith(
                f"MISMATCH fault={i} planted=1 read={offset} slot={offset % 16} "
            )
            and msg[-2:] != msg.split("expected=")[1][:2],
            "missing fault response",
        )


def verify(remote=None):
    frames = json.loads((c.HERE / "streams.json").read_bytes())
    c.check(len(frames) == 2, "two extremes")
    total = 0
    for name, pin in DIGESTS.items():
        payload = c.parent.pinned(c.HERE / (name + "-gate.json"), pin)
        if remote is not None:
            c.check(remote[name] == payload, "different archive")
        item = json.loads(payload)
        key = str(item["repeated"]) + "+" + str(item["extra"])
        compare(name, item, frames[key])
        print(name, key, item["read_bytes"], item["readback"])
        total += item["read_bytes"]
    c.check(total == 10007616, "total changed")
    print(
        total,
        "stopped gate-model bytes and eight injected faults. No board or die. HOLD",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument("--fetch", action="store_true")
    choice.add_argument("--read", type=Path)
    args = cli.parse_args()
    data = None
    if args.fetch:
        data = capture(
            evidence.fetch(f"actions/runs/{RUN}/jobs"),
            evidence.fetch(f"check-runs/{JOB}/annotations"),
        )
    if args.read:
        data = capture(
            json.loads((args.read / f"jobs-{RUN}.json").read_bytes()),
            json.loads((args.read / f"notations-{JOB}.json").read_bytes()),
        )
        for key, blob in data.items():
            path = c.HERE / (key + "-gate.json")
            if not path.exists():
                with path.open("xb") as out:
                    out.write(blob)
    verify(data)
