"""Independent bus simulation of all previously undecided inputs."""

import argparse
import gzip
import json

from .check import EXPECTED, N
from .edges import HERE, MODES, SHIFT, require, sha

REFINE = "11641c11c534722d978c8c74cb62041b45a160be"
RULES = "18a6ecc2063f00d4ecb819778f76fb3373cf58ef4f2910da4995aabeebef8f24"


def subset(mode):
    require(sha((HERE / "refinement.md").read_bytes()) == RULES, "method change")
    require(mode in MODES, "assignment")
    doc = json.loads((HERE / (mode + "-report.json")).read_bytes())
    packed = gzip.decompress((HERE / (mode + "-status.bin.gz")).read_bytes())
    require(
        doc["source"] == EXPECTED[mode]
        and doc["status_sha256"] == sha(packed)
        and doc["ppb_grid"][-1] == 10000000
        and len(packed) == 8 * N,
        "unknown population",
    )
    words = [k for k in range(N) if packed[8 * k + 7] == 0]
    require(
        len(words)
        == doc["counts"]["10000000"]["open"]
        == {"mixed": 18, "swapped": 25}[mode],
        "changed selection",
    )
    return words


def read(mode, simulate=False, record=False):
    words = subset(mode)
    path = HERE / (mode + "-signals.json")
    source = json.loads((SHIFT / mode / "witness.json").read_bytes())
    if simulate:
        from ..shift.witness import capture

        traces = capture(mode, words)
    else:
        require(not record, "must simulate to save traces")
        traces = json.loads(path.read_bytes())["signals"]
    closed = json.loads((HERE / (mode + "-direct.json")).read_bytes())["traces"]
    n = {"mixed": 2277, "swapped": 2261}[mode]
    require(set(traces) == {str(k) for k in words}, "word list")
    for k, (a, b) in traces.items():
        require(
            len(a) == len(b) == n and not set(a + b) - {"0", "1"} and a != b, "pin bit"
        )
        for other in (closed, source["traces"]):
            if k in other:
                require(other[k] == [a, b], "prior signal changed")
    data = {
        "assignment": mode,
        "rules": RULES,
        "revision": REFINE,
        "physical": False,
        "approved": False,
        "class": "settled gate simulation",
        "order": words,
        "signals": traces,
        "projection": source["projected"],
        "bus_checks": 16 * len(words),
        "signal_bits": 2 * n * len(words),
    }
    if record:
        with path.open("x") as f:
            f.write(json.dumps(data, sort_keys=True, indent=2) + "\n")
    require(json.loads(path.read_bytes()) == data, "changed traces")
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=MODES)
    cli.add_argument("--simulate", action="store_true")
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    for tag in (args.mode,) if args.mode else MODES:
        doc = read(tag, args.simulate, args.record)
        print(tag, doc["order"], doc["signal_bits"], doc["bus_checks"], flush=True)
