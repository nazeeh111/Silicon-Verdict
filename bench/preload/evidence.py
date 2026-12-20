"""Check four Linux observations of one command stream, without loading the simulator."""

import argparse
import json
import subprocess
from pathlib import Path

from . import program, simulate
from . import verify as v

SOURCE = "2f143c3cb029ffaea00d0ddbb41c3f5e7d420c84"
RUN = 50604663665
JOBS = {"mixed": 156147202812, "swapped": 156147202427}
RESULTS = {
    "mixed-rtl": "c6cb15e340a0ae77755ca77e64435a20837aefe32f361c8969b94a04ee8e0104",
    "mixed-gates": "2415f1a3399fb7d579db8c7ef49349fb40d439e274fb5a54d95f5e1d7becadb2",
    "swapped-rtl": "eaef9dda8fa436e61a3aa794d2d94fe6dfc9c447dd8024cf73b97b745a997b86",
    "swapped-gates": "9616a4bded6b6a412fdeae37dd30ce5cc1403b6dd56ea91b917560ce43e985f1",
}


def fetch(url):
    return json.loads(
        subprocess.check_output(
            ["gh", "api", "repos/nazeeh111/Silicon-Verdict/" + url], timeout=120
        )
    )


def capture(jobdoc, read):
    records = {}
    for mode, job in JOBS.items():
        found = [p for p in jobdoc["jobs"] if p["id"] == job]
        v.require(len(found) == 1, "missing job")
        item = found[0]
        v.require(
            item["head_sha"] == SOURCE
            and item["run_id"] == RUN
            and item["name"] == f"preload ({mode})"
            and item["status"] == "completed"
            and item["conclusion"] == "success",
            "different simulation",
        )
        for row in read(job):
            if row["title"] != "Stopped mixed cycle":
                continue
            r = json.loads(row["message"])
            key = mode + "-" + r["implementation"]
            blob = v.package(r)
            v.require(
                key not in records
                and key in RESULTS
                and v.digest(blob) == RESULTS[key],
                "unexpected outcome",
            )
            records[key] = blob
    v.require(records.keys() == RESULTS.keys(), "absent implementation")
    return records


def verify():
    base = json.loads((v.HERE / "uniform.json").read_bytes())
    order, data = v.audit()
    v.require(
        base["ordered_words"] == v.digest(v.encode(order))
        and base["proof"] == data["proof_sha256"]
        and base["read_bytes"] == data["uniform"]["stopped_bytes"]
        and base["edges"] == data["uniform"]["cyclic_edges"] + 4
        and base["source"] == program.SOURCE,
        "uniform stream",
    )
    for key, pin in RESULTS.items():
        mode, kind = key.split("-")
        c = json.loads(v.pinned(v.HERE / (key + ".json"), pin))
        v.require(
            {k: c[k] for k in base} == base
            and c["assignment"] == mode
            and c["implementation"] == kind
            and c["chip_sha256"]
            == (program.SOURCE if kind == "rtl" else simulate.GATE)[mode]
            and c["readback"] == base["reply_bytes"]
            and c["models"] == simulate.LIB
            and c["physical"] is False
            and c["approved"] is False
            and c["bench_sha256"] == v.digest((v.HERE / "scan.sv").read_bytes()),
            "unbound simulation",
        )
        v.require(len(c["injected"]) == 4, "missing control")
        for k, (msg, offset) in enumerate(
            zip(c["injected"], [64, 32, 23, 79], strict=True), 1
        ):
            v.require(
                msg.startswith(
                    f"MISMATCH fault={k} planted=1 read={offset} slot={offset % 16} "
                ),
                "wrong control",
            )
        print(key, base["read_bytes"], c["readback"], "4 faults rejected")
    print("One uniform workload, four simulated traces, no devices. HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    query = cli.add_mutually_exclusive_group()
    query.add_argument("--fetch", action="store_true")
    query.add_argument("--read", type=Path)
    args = cli.parse_args()
    if args.fetch:
        rows = capture(
            fetch(f"actions/runs/{RUN}/jobs"),
            lambda j: fetch(f"check-runs/{j}/annotations"),
        )
        for key, blob in rows.items():
            v.require(
                (v.HERE / (key + ".json")).read_bytes() == blob,
                "different public record",
            )
    if args.read:
        root = args.read
        rows = capture(
            json.loads((root / f"completed-{RUN}.json").read_bytes()),
            lambda j: json.loads((root / f"notations-{j}.json").read_bytes()),
        )
        for key, blob in rows.items():
            path = v.HERE / (key + ".json")
            if not path.exists():
                with path.open("xb") as stream:
                    stream.write(blob)
            v.require(path.read_bytes() == blob, "stored outcome differs")
    verify()
