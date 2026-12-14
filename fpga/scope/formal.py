"""Audit the SAT transcript and its negative control. No serial port use."""

import argparse
import gzip
import hashlib
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE = {
    BASE.parent
    / "uart.v": "166ed9b530ff2323af9e2449ddfb6f6fbd4a7a665f04eb296861d5e52b7e3e50",
    BASE
    / "pair.sv": "395df322a1f94d65191ff44cc80e42089e2e9e44504b9ad704ecde1e7c98d54f",
    BASE
    / "proof.ys": "ccd62c074b69b4a8b279faf479b982f1683d9c0a30544e3b843c7791b687bb34",
}
LOG = "4f60d5443b953d1c89bb8026b5724466cf3192bf3a5195e85bbb4c347f564f57"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(text):
    require(
        "ERROR:" not in text and text.count("End of script.") == 1, "interrupted proof"
    )
    parts = re.split(r"(?m)^\d+\. Executing SAT pass ", text)
    require(
        len(parts) == 3 and "Found and reported 0 problems." in parts[0], "proof setup"
    )
    stats = []
    for bit, group in enumerate(parts[1:]):
        steps = re.findall(r"(?m)^Setting up time step (\d+):$", group)
        require(list(map(int, steps)) == list(range(1, 1989)), "wrong unrolling")
        assumptions = re.findall(r"(?m)^Import set-constraint: (.*)$", group)
        properties = re.findall(r"(?m)^Import proof-constraint: (.*)$", group)
        require(
            assumptions == [rf"\mutation = 1'{bit}"] * 1988, "unexpected constraints"
        )
        require(properties == [r"\violation = 1'0"] * 1988, "different proof objective")
        size = re.findall(
            r"Solving problem with (\d+) variables and (\d+) clauses", group
        )
        require(len(size) == 1 and min(map(int, size[0])) > 0, "empty problem")
        stats.append(tuple(map(int, size[0])))
        outcome = "model found: FAIL!" if bit else "no model found: SUCCESS!"
        require(
            re.findall(r"(?m)^SAT proof finished - (.*)$", group) == [outcome],
            "SAT result",
        )
    require(stats[0] == stats[1], "different problem sizes")
    witness = re.findall(r"(?m)^ *(\d+) +\\violation +([01]) +\2 +\2 *$", parts[-1])
    require(
        witness == [(str(i), str(int(i == 1986))) for i in range(1, 1989)],
        "false or incomplete witness",
    )
    return stats[0]


def replay(report=None):
    for f, target in SOURCE.items():
        require(
            hashlib.sha256(f.read_bytes()).hexdigest() == target, "changed " + f.name
        )
    if report is None:
        raw = gzip.decompress((BASE / "proof.log.gz").read_bytes())
        require(hashlib.sha256(raw).hexdigest() == LOG, "changed transcript")
    else:
        raw = report.read_bytes()
    variables, clauses = check(raw.decode("utf8"))
    print(
        hashlib.sha256(raw).hexdigest(),
        variables,
        "variables,",
        clauses,
        "clauses per run",
    )
    print("Two arbitrary bytes, 1988 steps. Bad second stop flagged at step 1986.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--new", type=Path)
    replay(parser.parse_args().new)
