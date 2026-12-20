"""Read the separate predictions and check either the evaluator or observed bytes."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from ..check import MODES, formatted, need, sha
from . import oracle
from . import simulate as s

ROOT = s.HERE / "predictions"
PINS = {
    "exchange4": "6e72fba5515c9b13f8a984673099c20a08163d3a465ca7d314abdb1e68cd8c28",
    "four": "4cce09aecf8886c2cf6b6286c854377e24e34e66f4470e5e1147f2c803207e40",
}


def parse(mode, data):
    need(sha(data) == PINS[mode], "changed prediction file")
    r = json.loads(data)
    need(
        r["mode"] == mode
        and r["physical"] is False
        and r["decision"] == "HOLD"
        and r["total"] == 565575680
        and len(r["checks"]) == 863
        and all(
            re.fullmatch(r"[a-f0-9]{64}", v) for v in [*r["checks"], r["concatenated"]]
        )
        and r["checks"][43] != r["checks"][1],
        "prediction contract",
    )
    return r


def read(mode):
    return parse(mode, (ROOT / (mode + ".json")).read_bytes())


def compare(mode, cols, rows):
    expected = read(mode)
    joined = hashlib.sha256()
    for i, (item, target) in enumerate(zip(rows, expected["checks"], strict=True)):
        need(item[:2] == list(s.CASES[i]), "row identity")
        raw = oracle.interleave([cols[k] for k in item[2:]])
        need(sha(raw) == target, "prediction disagreement " + str(i))
        joined.update(raw)
    need(joined.hexdigest() == expected["concatenated"], "concatenated samples")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument(
        "--repeat", action="store_true", help="compute the decoded expressions again"
    )
    group.add_argument(
        "--observed",
        action="store_true",
        help="compare with the finished Verilator recordings",
    )
    cli.add_argument("--mode", choices=MODES, help="verify one known configuration")
    cli.add_argument(
        "--root", type=Path, help="separate acquisition folder with --observed"
    )
    args = cli.parse_args()
    need(not args.root or args.observed, "choose --observed for a recording root")
    for mode in [args.mode] if args.mode else MODES:
        r = read(mode)
        if args.repeat:
            need(
                formatted(r) == formatted(oracle.run(mode, verbose=True)),
                "different oracle",
            )
        if args.observed:
            from . import archive

            cols, rows, _, _ = archive.inputs(mode, args.root or archive.FOLDER)
            compare(mode, cols, rows)
            print(mode, len(rows), "Verilator blocks match the predicted digests")
        print(mode, "predicted", r["concatenated"], r["total"], "digital bytes. HOLD")
