"""Compare Linux simulation receipts against the stored macOS cycle traces."""

import argparse
import json
import subprocess

import audit

from asic.recurrence import archives
from bench.model import digest, loads, require, sha
from bench.panels import readback
from manufacturing.records import formatted

PATH = audit.STORE / "linux.json"
PIN = "effdd31b0c21606a3721b72085cf361e24806f0b971d3eb4e5322b4f06bbe60b"
STAGE = "registered-uart"


def check(blob, details, source):
    manifest = archives.check(details, STAGE)
    require(
        manifest["files"]
        == {
            "audit/" + key: digest(formatted_value)
            for key, formatted_value in source.items()
        },
        "manifest coverage",
    )
    require(sha(audit.STORE / "index.json") == audit.PIN, "prior index")
    local = loads((audit.STORE / "index.json").read_bytes())
    all_files = set()
    count = 0
    for key, item in local.items():
        trace, counts = audit.sample(key, local)
        for s, earlier in item["receipts"].items():
            file = "registered-uart/" + key + "-" + s + "/receipt.json"
            all_files.add(file)
            response = loads(source[file])
            audit.verify_subject(key, s, response, trace, digest(audit.p.commands(key)))
            require(
                {
                    k
                    for k in set(response) | set(earlier)
                    if response.get(k) != earlier.get(k)
                }
                == {"tools"}
                and "Ubuntu" in response["tools"]["cxx"],
                "different image, stimulus, receipt, or trace",
            )
            count += counts["requests"]
        file = "registered-pins/" + key + "/result.json"
        all_files.add(file)
        old = (readback.STORE / key / "result.json").read_bytes()
        require(
            digest(old) == readback.PINS[key] and source[file] == old,
            "ASIC pin evidence differs",
        )
    require(
        all_files == source.keys() and len(all_files) == 12 and count == 10836,
        "unexpected run coverage",
    )
    require(
        blob["physical"] is blob["approved"] is False
        and blob["cycle_trace_repository"] == audit.PIN,
        "scope",
    )
    print(
        "Linux and macOS",
        count,
        "simulated requests,",
        count * 16,
        "state bytes. Board observations 0.",
        digest(formatted(blob)),
    )


def collect(run):
    require(PIN is None and run.isdigit(), "receipt locked")
    ref = subprocess.check_output(
        ["git", "rev-parse", "origin/codex/evidence-" + run], text=True
    ).strip()
    meta, files = archives.seal(run, ref, STAGE)
    source = {k.removeprefix("audit/"): v for k, v in files.items()}
    record = {
        "receipt": meta,
        "files": {k: v.decode("ascii") for k, v in source.items()},
        "physical": False,
        "approved": False,
        "cycle_trace_repository": audit.PIN,
    }
    check(record, meta, source)
    with PATH.open("xb") as f:
        f.write(formatted(record))


def replay(raw=False, fetch=False):
    require(sha(PATH) == PIN, "unrecognized host")
    blob = json.loads(PATH.read_bytes())
    record = blob["receipt"]
    source = {k: v.encode("ascii") for k, v in blob["files"].items()}
    check(blob, record, source)
    if raw or fetch:
        require(
            archives.raw(record, STAGE, fetch)
            == {"audit/" + k: v for k, v in source.items()},
            "remote archive changed",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--issue")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    opts = p.parse_args()
    if opts.issue:
        collect(opts.issue)
    else:
        replay(opts.raw, opts.fetch)
