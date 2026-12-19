"""Verify the complete pin census, including the independent Icarus stream digest."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import gates
from . import activity as act
from . import geometry as g

FOLDER = g.HERE.parent / "records"
PARTS = ("four", "exchange4", *g.LAYOUTS)
PROOF = FOLDER / "gate-replay.json"
RUN = 50516015448
SOURCE = "5f7b77418f2bbca9921e1eb01a97692effd05db0"


def seal(root):
    jobs = json.loads((root / "gate-status.json").read_bytes())
    require(len(jobs) == len(PARTS), "unexpected number of jobs")
    records = {}
    for job in jobs:
        idx = job["id"]
        require(
            job["status"] == "completed"
            and job["conclusion"] == "success"
            and job["head_sha"] == SOURCE
            and job["html_url"]
            == f"https://github.com/nazeeh111/Silicon-Verdict/actions/runs/{RUN}/job/{idx}",
            "unverified job",
        )
        (item,) = json.loads((root / f"activities-{idx}.json").read_bytes())
        name = item["mode"]
        require(
            name in PARTS
            and name not in records
            and job["name"] == f"census ({name})"
            and item["captures"] == 65536
            and item["physical"] is False,
            "unexpected activity class",
        )
        records[name] = {"job": job, "report": item}
    return {
        "source": SOURCE,
        "run": RUN,
        "physical": False,
        "approved": False,
        "records": records,
    }


def hash_text(planes):
    """Transpose little-endian truth columns into the bytes written by Verilog.

    Process 4096 inputs at once. Each format operation extracts exactly 4096
    bits in descending order, so reverse once per column to restore time.
    """
    h = sha256()
    width = len(planes)
    batch = 4096
    mask = (1 << batch) - 1
    for start in range(0, 65536, batch):
        output = bytearray(b"\n" * (2 * batch * (width + 1)))
        for j, key in enumerate(sorted(planes)):
            for phase, v in enumerate(planes[key]):
                output[j + phase * (width + 1) :: 2 * (width + 1)] = (
                    f"{(v >> start) & mask:04096b}"[::-1].encode("ascii")
                )
        h.update(output)
    return h.hexdigest()


def read():
    source = PROOF.read_bytes()
    require(
        digest(source)
        == "dc539b17fb7d2a031c802428514111ca48797a0f42ac606d69d633af78159ad1",
        "altered gate evidence",
    )
    doc = json.loads(source)
    require(
        doc["run"] == RUN
        and doc["source"] == SOURCE
        and set(doc["records"]) == set(PARTS)
        and doc["physical"] is doc["approved"] is False,
        "wrong run",
    )
    return doc


def verify(doc, name, fetch=False, transposed=True):
    row = doc["records"][name]["report"]
    if name in g.LAYOUTS:
        planes, probes, data, net, models = act.terminal(name, fetch)
        test = act.bench(name, probes)
        expected = {
            **data,
            "captures": 65536,
            "output": row["output"],
            "bench": digest(test),
            "pin_bits": 2 * 65536 * len(planes),
            "guard_reads": 64 * 65536,
            "rejected_wrong_pin": True,
            "models": {n: digest(v) for n, v in models.items()},
        }
        pin = row["output"]
    else:
        if fetch:
            gates.verify_logic(True)
        net, _, models = gates.inputs(name)
        planes, probes, owners = gates.terminal_data(name, net)
        pin = row["output_sha256"]
        expected = {
            "mode": name,
            "net_sha256": digest(net),
            "plan_sha256": gates.PLAN,
            "plan_revision": gates.REVISION,
            "models": {k: digest(v) for k, v in models.items()},
            "bench_sha256": digest(gates.bench(probes).encode()),
            "planes_sha256": gates.key(planes),
            "drivers_sha256": digest(formatted(probes)),
            "owners_sha256": digest(formatted(owners)),
            "method": "settled_gate_simulation",
            "captures": 65536,
            "terminals": len(planes),
            "checked_states": 2 * len(planes) * 65536,
            "directed_read_error_rejected": True,
            "guard_reads": 9 * 65536,
            "output_sha256": pin,
            "physical": False,
            "approval": False,
        }
    require(formatted(expected) == formatted(row), "different activity or run " + name)
    if transposed:
        require(hash_text(planes) == pin, "different simulation output " + name)
    print("Checked", name, len(planes), str(transposed), pin, flush=True)
    return planes, probes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--mode", choices=PARTS)
    p.add_argument("--import-checks", type=Path)
    opt = p.parse_args()
    doc = seal(opt.import_checks) if opt.import_checks else read()
    if opt.import_checks:
        require(
            opt.mode is None and not PROOF.exists(), "choose all for a fresh record"
        )
    for name in [opt.mode] if opt.mode else PARTS:
        verify(doc, name, opt.fetch)
    if opt.import_checks:
        with PROOF.open("xb") as f:
            f.write(formatted(doc))
    require(read() == doc, "changed evidence")
    print("Complete gate evidence", digest(PROOF.read_bytes()), "simulated only")


if __name__ == "__main__":
    main()
