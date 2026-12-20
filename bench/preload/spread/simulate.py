"""Follow-up. Check variable-order boundary commands at the Swapped gate pins."""

import argparse
import json
from pathlib import Path

from .. import oracle, simulate
from . import certificate as c


def replay(target, folder):
    rows = json.loads((c.HERE / "streams.json").read_bytes())
    names = [k for k, item in rows.items() if target in item["criteria"]]
    c.check(len(names) == 1, "extremal workload")
    item = rows[names[0]]
    w, k = item["extra_word"], item["extra"]
    order, counts = c.materialize(w, k)
    result = simulate.run(folder, "swapped", "gates", order, counts)
    c.check(
        all(
            result[x] == item[x]
            for x in (
                "n_launches",
                "read_bytes",
                "records",
                "edges",
                "ordered_words",
                "reply_bytes",
                "command_bytes",
            )
        ),
        "stream changed",
    )
    cmd = (folder / "commands.bin").read_bytes()
    reply = (folder / "observed.bin").read_bytes()
    check = oracle.run(cmd, order, reply)
    c.check(all(result[x] == y for x, y in check.items()), "different replay")
    return {**result, "repeated": w, "extra": k, "study": c.ISSUE}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("target", choices=("fewest", "most"))
    cli.add_argument("folder", type=Path)
    cli.add_argument("--attest", action="store_true")
    args = cli.parse_args()
    doc = replay(args.target, args.folder)
    body = c.parent.package(doc)
    (args.folder / "result.json").write_bytes(body)
    report = c.HERE / (args.target + "-gate.json")
    if not args.attest or report.exists():
        c.check(body == report.read_bytes(), "changed simulator observation")
    if args.attest:
        print(
            "::notice title=Dispersed launch order::"
            + json.dumps(doc, sort_keys=True, separators=(",", ":"))
        )
    print("Matched", doc["read_bytes"], "stopped bytes on the Swapped gate model. HOLD")


if __name__ == "__main__":
    main()
