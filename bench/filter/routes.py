"""One immutable report for each requested FPGA routing job."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction as Q

import design as d


def parse(raw):
    doc = json.loads(raw, parse_float=Q)
    need = d.need
    need(len(doc["fmax"]) == 1, "clock domain count")
    clk, row = next(iter(doc["fmax"].items()))
    need(
        clk.startswith("CLK") and row["constraint"] == 12 and row["achieved"] > 0,
        "invalid clock",
    )
    main = [
        p for p in doc["critical_paths"] if p["from"] == p["to"] == "posedge " + clk
    ]
    need(len(main) == 1, "clocked path count")
    path = main[0]["path"]
    need(
        path[0]["type"] == "clk-to-q" and path[-1]["type"] == "setup", "path endpoints"
    )
    ps = Q(1_000_000) / row["achieved"]
    summed = sum(segment["delay"] * 1000 for segment in path)
    need(abs(ps - summed) < 1, "path sum disagrees with fmax by a picosecond")
    return ps, path[0]["from"]["cell"], path[-1]["to"]["cell"]


def run(job):
    a, b, m, seed = job
    folder = d.WORK / d.code(a, b, m)
    need = d.need
    need(
        (folder / "top.v").read_text() == d.rtl(a, b, m)
        and (folder / "pins.pcf").read_text() == d.pcf(),
        "design or pin drift",
    )
    receipt = folder / f"seed-{seed}.json"
    duration = folder / f"seed-{seed}.ms"
    if not receipt.exists():
        elapsed = d.route(folder, seed)
        duration.write_text(str(elapsed))
    need(duration.exists() and duration.read_text().isdigit(), "missing timing receipt")
    need(
        b"Program finished normally" in receipt.with_suffix(".log").read_bytes(),
        "incomplete tool run",
    )
    cost, start, end = parse(receipt.read_bytes())
    return (
        folder.name,
        seed,
        round(float(cost), 4),
        start,
        end,
        d.sha(receipt.read_bytes()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["development", "assessment"])
    parser.add_argument("--jobs", type=int, choices=[1, 2, 3, 4], default=1)
    args = parser.parse_args()
    if args.stage == "development":
        cases = d.draw()[:6]
    else:
        from freeze import approved

        cases = approved()
    jobs = [(a, b, m, seed) for a, b in cases for m in d.METHODS for seed in d.SEEDS]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for index, record in enumerate(pool.map(run, jobs), 1):
            print(index, *record, flush=True)
