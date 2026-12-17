"""Check thirteen pitch implications with two solvers and four satisfiable controls."""

import argparse
import subprocess
from pathlib import Path

from manufacturing.records import digest, require

PATH = Path(__file__).resolve().with_name("lattice.smt2")
SHA = "6f6743c1fcd7b34c3b1bd75983ab971f04e0aa871775e9544dfe0075b9942124"
CLAIMS = (
    "lower infimum",
    "lower attained",
    "upper supremum",
    "upper attained",
    "minimum closed sample count",
    "closed minimum witness",
    "lower strict endpoint",
    "upper strict endpoint",
    "plateau endpoint",
    "at most one ambiguous",
    "two ambiguous possible",
    "minimum arbitrary-phase span",
    "minimum aligned span",
)
CONTROLS = (
    "equal band endpoints",
    "lower relaxed",
    "upper relaxed",
    "sharp three-pitch witness",
)


def check(solve=False):
    raw = PATH.read_bytes()
    expected = ["unsat"] * len(CLAIMS) + ["sat"] * len(CONTROLS)
    require(
        digest(raw) == SHA and raw.count(b"(check-sat)") == len(expected),
        "pitch formula drift",
    )
    if not solve:
        print("Formula integrity", SHA)
        return
    for command in (["z3", "-T:120"], ["cvc5", "--incremental", "--tlimit=115000"]):
        response = subprocess.run(
            [*command, str(PATH)],
            timeout=180,
            check=True,
            capture_output=True,
            text=True,
        )
        require(
            response.stdout.split() == expected and not response.stderr.strip(),
            f"Unexpected solver result {command} {response.stdout} {response.stderr}",
        )
        print(
            command[0],
            len(CLAIMS),
            "infeasible counterexamples",
            len(CONTROLS),
            "satisfiable controls",
            SHA,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--solve", action="store_true")
    check(cli.parse_args().solve)
