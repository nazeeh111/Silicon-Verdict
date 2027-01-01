"""Generate the 37 public examples or a verified, private local comparison."""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
import catalog
import check_decisions as judge
import lane
import read_queue
import timing

CAPS = (500000, 500000, 1000000)
SEEDS = list(catalog.SEEDS)
GROUPS = {
    "reserve": "Reserve",
    "phase": "Switchable",
    "smoothing": "Smoothing",
    "rtl": "Other logic",
    "panel": "Earlier filters",
}
LABELS = {"clamp": "Signed clamp", "mask": "Flags", "complex": "Complex multiply"}
FILENAME = HERE.parents[3] / "docs/margins/index.html"
need = judge.check


def safe(doc):
    check = need
    check(
        type(doc) is list and len(doc) == 6 and doc[0] == "wire-1",
        "unsupported input type",
    )
    _, names, seeds, points, history, limits = doc
    check(
        type(names) is list
        and 2 <= len(names) <= 10
        and all(
            type(s) is str and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,38}", s)
            for s in names
        )
        and len({s.lower() for s in names}) == len(names),
        "design labels",
    )
    check(
        type(seeds) is list
        and 1 <= len(seeds) <= 8
        and len(set(seeds)) == len(seeds)
        and all(type(x) is int and 0 < x < 2**31 for x in seeds),
        "seed list",
    )
    check(
        len(points) == len(names) * len(seeds) and type(points) is list,
        "incomplete table",
    )
    for v in points:
        check(
            type(v) is list
            and len(v) <= 16
            and all(
                type(s) is list
                and len(s) == 2
                and all(type(t) is int and 0 <= t <= 100_000_000 for t in s)
                and s[0]
                for s in v
            ),
            "path format",
        )
    reads, stop = history
    check(
        type(reads) is list
        and all(type(i) is int for i in reads)
        and sorted(reads) == [i for i, v in enumerate(points) if v]
        and type(stop) is int
        and 0 <= stop <= len(reads),
        "stage inventory",
    )
    check(
        type(limits) is list
        and len(limits) == 3
        and all(
            type(i) is int and 0 <= i <= limit
            for i, limit in zip(limits, CAPS, strict=True)
        ),
        "slider range",
    )
    return doc


def sample(group, name, data, order):
    labels = list(catalog.order(group, name))
    cells = [(m, str(s)) for m in labels for s in SEEDS]
    read = [cells.index(tuple(map(str, q))) for q in order]
    points = [data[m][s]["segments"] for m, s in cells]
    flags = [data[m][s]["initial"] for m, s in cells]
    check = [i for i, x in enumerate(flags) if x]
    if group == "panel":
        need(not read and not check, "earlier cohort has no live stop")
        read = list(range(len(cells)))
    else:
        need(sorted(read) == check, "first reports")
    later = [i for i in range(len(cells)) if i not in read]
    seq = [read + later, len(read)]
    return safe(["wire-1", labels, SEEDS, points, seq, [200000, 10000, 0]])


def public():
    main = judge.load(BASE / "paths.json")
    main.update(judge.load(BASE / "live-paths.json"))
    orders = {}
    actual = judge.load(BASE / "first.json")
    for tag, info in actual["summaries"].items():
        group, _, number = tag.partition("-")
        orders[group, number] = [v["query"] for v in info["trace"]]
    for name, row in judge.load(BASE.parent / "rtl/comparison.json")["tasks"].items():
        orders["rtl", name] = row["policies"]["actual"]["requested"]
    for name, entry in judge.load(BASE.parent / "stops.json")["tasks"].items():
        steps = []
        for node in entry["jobs"]:
            steps.append(node[:2])
        orders["smoothing", name] = steps
    out = {}
    for group, cohort in GROUPS.items():
        for name, data in main[group].items():
            obj = sample(group, name, data, orders.get((group, name), []))
            label = LABELS.get(
                name,
                " / ".join(str(int(z)) for z in name.split("-"))
                if group != "rtl"
                else name,
            )
            out[group + "-" + name] = [cohort, label, obj]
    need(len(out) == 37, "case count")
    return out


def own(directory, audit, expect):
    args = argparse.Namespace(action="check", directory=directory, expect=expect)
    root, plan, source = timing.settings(args)
    first = lane.execute(root, plan, source, "select", read_only=True)
    need(first is not None, "complete the selection before export")
    extra = lane.execute(root, plan, source, "audit", read_only=True) if audit else None
    need(not audit or extra, "complete the audit before export")
    table, _ = read_queue.replay(plan, first, extra)
    order = plan["order"]
    seeds = plan["seeds"]
    seq = [(m, str(s)) for m in order for s in seeds]
    reads = [
        seq.index(tuple(item["query"]))
        for stage in (first, extra)
        if stage
        for item in stage["summary"]["trace"]
    ]
    p = lane.policy(plan)
    need(p.lo + p.hi == 2, "viewer requires a range symmetric about 1")
    values = [(p.hi - 1) * 10**6, p.local * 10**6, p.excess * 10**6]
    need(
        all(x.denominator == 1 for x in values), "viewer uses integer parts per million"
    )
    return safe(
        [
            "wire-1",
            order,
            seeds,
            [table[m][s] for m, s in seq],
            [reads, first["summary"]["count"]],
            list(map(int, values)),
        ]
    )


def make():
    text = (HERE / "layout.html").read_text()
    parts = {
        "CSS": (HERE / "page.css").read_text(),
        "MATH": (HERE / "model.cjs").read_text(),
        "UI": (HERE / "page.js").read_text(),
        "DATA": json.dumps(public(), separators=(",", ":")),
    }
    for k, v in parts.items():
        mark = "@@" + k + "@@"
        need(text.count(mark) == 1, "template")
        text = text.replace(mark, v)
    need("@@" not in text and "/Users/" not in text, "template residue")
    return text.encode("utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--build", action="store_true")
    parser.add_argument(
        "--from-run", type=Path, help="private comparison from timing.py"
    )
    parser.add_argument("--expect")
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.from_run:
        need(args.out is not None and not args.build, "choose a new output file")
        obj = own(args.from_run, args.audit, args.expect)
        with args.out.open("xb") as file:
            file.write(catalog.encode(obj))
        print(
            "Verified comparison saved locally. Includes design names, seeds and path coefficients."
        )
        return
    need(not args.audit and not args.out and not args.expect, "local run required")
    raw = make()
    if args.build:
        FILENAME.parent.mkdir(exist_ok=True, parents=True)
        FILENAME.write_bytes(raw)
    need(FILENAME.read_bytes() == raw, "published page changed")
    print("Checked 37 menus in a self-contained viewer", catalog.digest(raw))


if __name__ == "__main__":
    main()
