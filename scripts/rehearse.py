"""Rehearse a submission, instrument readout and prospective scoring offline.

A fresh directory is mandatory. No network, programming, approval or device API.
The check uses the same command line programs an independent operator receives.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSIGNMENTS = ("four", "exchange4")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def write(path, obj):
    with path.open("xb") as f:
        f.write((json.dumps(obj, indent=2, sort_keys=True) + "\n").encode())


def run(*args):
    cmd = [sys.executable, "-B", "-s", "-E", *map(str, args)]
    return subprocess.check_output(cmd, cwd=ROOT, stdin=subprocess.DEVNULL)


def output(*args):
    return json.loads(run(*args))


def pinned(file):
    text = file.read_text().strip()
    require(len(text) == 64 and set(text) <= set("0123456789abcdef"), "bad digest")
    return text


def challenge(out):
    entry = "benchmark/example/entry.json"
    data = output("benchmark/entry.py", entry)
    require(
        data["evidence"] == "functional_enumeration"
        and data["checked_inputs"] == 65536
        and data["payload_sha256"] == sha(ROOT / entry),
        "benchmark admission",
    )
    write(out / "entry.json", data)
    return data


def stopped(out, layout):
    script = ["-m", "fpga.stopped.driver"]
    demo = output(*script, "--layout", layout)
    require(
        demo["physical"] is False
        and demo["evidence"] == "decoded_bitstream_replay"
        and demo["layout"] == layout
        and demo["frames"] == 18
        and [r["case"] for r in demo["results"]] == ["uart-6", "uart-40"]
        and all(r["wrong_bytes"] == r["wrong_bits"] == [] for r in demo["results"]),
        "decoded bitstream",
    )
    write(out / f"decoded-{layout}.json", demo)
    folder = out / f"injected-{layout}"
    fixture = output("-m", "fpga.stopped.fixture", folder, "--layout", layout)
    pin = fixture.pop("plan_sha256")
    result = output(
        *script,
        "--replay",
        folder,
        "--published",
        pin,
        "--terminal",
        fixture["terminal"],
    )
    require(
        result == fixture
        and result["evidence"] == "synthetic_fpga_burst"
        and result["hardware_authenticated"] is False
        and result["physical_admission"] is False
        and result["wrong_bits"] == [7]
        and result["wrong_bytes"] == [6, 7],
        "bit and byte error controls",
    )
    receipt = {"plan_sha256": pin, **result}
    write(folder / "replayed.json", receipt)
    return {
        "decoded": {k: demo[k] for k in ("image", "frames", "evidence")},
        "injected": {
            k: receipt[k]
            for k in (
                "evidence",
                "plan_sha256",
                "terminal",
                "wrong_bits",
                "wrong_bytes",
            )
        },
    }


def acquisition(out, layout):
    script = ["-m", "bench.fourway"]
    folder = out / f"fourway-{layout}"
    opts = [] if layout == "four" else ["--timing-only"]
    generated = output(*script, "exercise", layout, folder, *opts)
    lock = folder / "plan.json"
    procedure = folder / "procedure.txt"
    pin, end = pinned(folder / "pin.txt"), pinned(folder / "digest.txt")
    require(pin == sha(lock), "fixture plan")
    expected = 116 if layout == "four" else 71
    compiled = run(*script, "compile", lock, procedure, pin)
    require(
        compiled.splitlines() == (folder / "commands.jsonl").read_bytes().splitlines()
        and len(compiled.splitlines()) == expected
        and all(
            json.loads(s)["authorizes_operation"] is False
            for s in compiled.splitlines()
        ),
        "fixture recipes",
    )
    result = output(*script, "replay", lock, procedure, pin, folder / "raw", end)
    require(
        generated["events"] == len(result["events"]) == expected
        and generated["final_digest"] == result["final_digest"] == end
        and generated["source"] == result["source"] == "offline_fixture"
        and result == json.loads((folder / "analysis.json").read_bytes()),
        "fixture acquisition",
    )
    return {"plan_sha256": pin, "timing_only": bool(opts), **generated}


def prospective(out):
    script = ["-m", "bench.lineage"]
    folder = out / "prospective-fixture"
    run(*script, "demo", folder)
    sample = ROOT / "bench/lineage/implementation/fixture/exact-clock"
    record = folder / "example-hashes.json"
    keys = json.loads(record.read_bytes())
    require(
        keys["kind"] == "fixture" and sha(record) == sha(sample / record.name),
        "cohorts",
    )
    args = [
        folder / "calibration",
        folder / "prospective",
        folder / "replayed",
        "--calibration-sha256",
        keys["calibration"],
        "--target-sha256",
        keys["target"],
    ]
    digest = run(*script, "freeze", *args).decode().strip()
    require(digest == keys["frozen"], "published example")
    for item in ("model.json", "prediction.json"):
        require(
            sha(folder / "sealed" / item)
            == sha(folder / "replayed" / item)
            == sha(sample / "sealed" / item),
            item,
        )
    score = folder / "score.json"
    run(*script, "score", *args, "--published", digest, "--out", score)
    result = json.loads(score.read_bytes())
    require(
        sha(score) == sha(folder / "result.json") == sha(sample / "result.json")
        and result["authorizes_testing"] is False
        and result["independent_origin_verified"] is False
        and result["evidence"] == "fixture"
        and result["published_sha256"] == digest,
        "held-out replay",
    )
    return {**keys, "score_sha256": sha(score), "absent": result["absent"]}


def reviews(out):
    folder = out / "review"
    run("-m", "manufacturing.fourway", "--out", folder)
    kits = {}
    for path in sorted(folder.glob("*.zip")):
        with zipfile.ZipFile(path) as f:
            row = json.loads(f.read("review.json"))
        mode = row["layout"]
        require(
            mode in ASSIGNMENTS
            and mode not in kits
            and row["schema"] == "sv-four-kit-1"
            and row["decision"] == "HOLD"
            and row["evidence"] == "pre_silicon"
            and row["approval_required"] is True
            and row["approved_for_submission"] is False
            and row["operator_authorized"] is False
            and row["diagnostic_fabrication_eligible"] is False
            and row["physical_observations"] == 0
            and row["block_drc_markers"] == 4
            and row["diagnostic_block_drc_markers"] == 0,
            "review status",
        )
        kits[mode] = {
            "zip_sha256": sha(path),
            **{
                k: row[k]
                for k in (
                    "decision",
                    "gds_sha256",
                    "diagnostic_gds_sha256",
                    "block_drc_markers",
                    "diagnostic_block_drc_markers",
                    "approved_for_submission",
                )
            },
        }
    require(set(kits) == set(ASSIGNMENTS), "missing review")
    return kits


def rehearse(out):
    require(sys.version_info >= (3, 12), "Python 3.12 or later required")
    out.mkdir(exist_ok=False, parents=True)
    results = {
        "schema": "silicon-verdict-rehearsal-1",
        "evidence": "offline_rehearsal",
        "device_tested": False,
        "physical_observations": 0,
        "authorizes_operation": False,
        "approves_fabrication": False,
    }
    for name, check in (
        ("entry", challenge),
        ("stopped", lambda d: {m: stopped(d, m) for m in ASSIGNMENTS}),
        ("acquisition", lambda d: {m: acquisition(d, m) for m in ASSIGNMENTS}),
        ("prospective", prospective),
        ("review", reviews),
    ):
        results[name] = check(out)
        print("Verified", name, flush=True)
    write(out / "receipt.json", results)
    print("Offline only. Two kits on HOLD. No physical observations.")
    print("Receipt SHA-256", sha(out / "receipt.json"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True, help="new directory")
    rehearse(cli.parse_args().out.absolute())
