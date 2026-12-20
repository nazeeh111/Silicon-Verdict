"""Apply the frozen addresses to the original panel and a separate four-tile carrier."""

import argparse
import json
from collections import defaultdict
from dataclasses import replace

from manufacturing.records import digest, formatted, require

from .. import layout as grid
from ..writes import design as d
from . import minimum, search

FROZEN = "6be5d6c62df1904c10ceb0f363bc39f61258ce40"
LOCK = "49c5bc0c5163736f2e5ea9d0a913019a93e02d0508d532926d35b96d1af7f0d4"
PANEL = ("selected", "selected_swap")
STRIPS = ("initial", "initial_swap", "selected", "selected_swap")
STUDIES = {"panel": PANEL, "strips": STRIPS}
NAMES = ("carryspan", "carryflipspan")
ROLES = ((0, 1, 2, 3), (3, 2, 1, 0))
ADDRESS = (289, 353)
PREDICTIONS = search.ROOT / "transfer.json"


def strip_sites():
    page, table = grid.read()
    allowed = grid.fits({p for p, code in table.items() if code == "F"}, "1x2")
    first = grid.reflected(allowed)[0]
    require(
        tuple(map(grid.address, first)) == ADDRESS
        and not allowed[first[0]] & allowed[first[1]],
        "not first strip pair",
    )
    require(
        page["assigned"] is False
        and grid.verify_example({"1x2": allowed}, [("1x2", ADDRESS)]) == 4,
        "wrong assignment or area",
    )
    return allowed[first[0]] | allowed[first[1]]


def selection():
    blob = search.OUTPUT.read_bytes()
    require(digest(blob) == LOCK, "schedule changed")
    result = json.loads(blob)
    require(minimum.check(result) == 20, "different eight-block solution")
    return result


def transfer():
    strip_sites()
    # All control and operand bytes are shared across widths.
    # Keep the 0x90 broadcast and read base 0x10 for four physical lanes.
    small = d.cases()[:48]
    rows = []
    for i, addr in enumerate(ADDRESS):
        for x in small:
            r = replace(x, roles=ROLES[i], index=i, address=addr, prior=x.prior * 2)
            require(len(r.prior) == 16 and len(r.truth) == 54, "strip byte count")
            rows.append(r)
    return tuple(rows)


def run_group(study, tag, order):
    shots = []
    raw = bytearray()
    seen = defaultdict(set)
    counts = defaultdict(int)
    errors = []
    swap = tag.endswith("_swap")
    group = STUDIES[study].index(tag)
    series = d.cases() if study == "panel" else transfer()
    for r in series:
        if study == "panel" and swap and r.index < 6:
            continue
        size = len(r.prior)
        src = order[r.trial] % size
        dest = {4: 10, 10: 4}.get(src, src) if swap else src
        shots.append((group, r.index, r.trial, 0))
        for j, entry in enumerate(r.actions):
            op, rst, cmd, v = entry[:4]
            if j == 6:
                require((op, rst, v) == (1, 1, r.value), "private command form")
                cmd = 128 + src
            shots.append((op, rst, cmd, v))
        good = r.final({src})
        result = r.final({dest})
        if swap:
            for j, (a, b) in enumerate(zip(good, result, strict=True)):
                if a != b:
                    counts[r.address] += 1
                    errors.append([r.address, r.trial, j, a, b])
        else:
            for byte in range(size):
                if r.final({src} ^ {byte}) != good:
                    seen[r.address].add((src, byte))
        raw.extend([128 + dest, 208, 209, 212])
        raw.extend(result)
    group_rows = {r.address: len(r.prior) ** 2 for r in series}
    label = {"bytes": len(raw), "sha256": digest(bytes(raw))}
    if swap:
        label.update(
            first_errors={
                str(addr): next((e[1:] for e in errors if e[0] == addr), None)
                for addr in (ADDRESS if study == "strips" else (291, 355))
            },
            changed_bytes=dict(sorted((str(a), n) for a, n in counts.items())),
        )
    else:
        label["missed"] = {str(a): n - len(seen[a]) for a, n in group_rows.items()}
    return shots, bytes(raw), label


def derive(study):
    frozen = selection()
    raw = bytearray()
    lines = []
    passes = {}
    for tag in STUDIES[study]:
        order = frozen["initial" if tag.startswith("initial") else "solution"]["index"]
        steps, out, label = run_group(study, tag, order)
        if study == "panel":
            key = "exchange" if tag.endswith("_swap") else "healthy"
            original = frozen["panel_predictions"][key]
            require(
                label["sha256"] == original["sha256"]
                and label["bytes"] == original["bytes"],
                "different predicted bytes",
            )
        raw.extend(out)
        lines.extend(" ".join(map(str, row)) + "\n" for row in steps)
        passes[tag] = label
    shots = "".join(lines).encode()
    return (
        shots,
        bytes(raw),
        {"program": digest(shots), "response": digest(bytes(raw)), "passes": passes},
    )


def report():
    return formatted(
        {
            "selection": LOCK,
            "freeze": FROZEN,
            "studies": {k: derive(k)[2] for k in STUDIES},
            "physical": False,
            "approved": False,
            "assigned": False,
            "decision": "HOLD",
        }
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    raw = report()
    if args.record:
        with PREDICTIONS.open("xb") as f:
            f.write(raw)
    require(PREDICTIONS.read_bytes() == raw, "different transfer result")
    print(sorted(strip_sites()))
    for name, study in json.loads(raw)["studies"].items():
        for k, out in study["passes"].items():
            print(
                name,
                k,
                out.get("missed", out.get("changed_bytes")),
                out.get("first_errors", ""),
            )
    print(digest(raw), "HOLD")
