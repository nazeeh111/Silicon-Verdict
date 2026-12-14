"""Run both frozen subtraction stimuli in one corner and one numerical condition."""

import argparse
from concurrent.futures import ThreadPoolExecutor

from characterization.library import verify
from characterization.transient import simulator
from manufacturing.records import require

from ..aperture import simulate
from ..capture import run as original
from . import protocol as p

OUTPUT = simulator.OUT / "spacing"


def build_inputs(c, mode, fetch=False):
    verify()
    doc = p.fixed()
    layout, files = p.source(fetch)
    require(p.limits(files) == doc["widths"], "pulse widths drifted")
    cases = {}
    for label, pins in p.STIMULI.items():
        case = doc["cases"][label]
        net = p.capture.closed(layout, case)
        deck, meta, item = p.prepare(net, case, c, mode)
        key = f"{label}/{c}/{mode}"
        require(doc["decks"][key] == item, "input or pulse mismatch")
        require(
            meta["program"] == label
            and meta["condition"] == mode
            and meta["plan"] == p.PLAN
            and meta["design"] == case["gds_sha256"]
            and meta["stimulus"] == pins
            and all(
                original.expected(w, pins, new) == case["new" if new else "old"]
                for w in meta["targets"]
                for new in (True, False)
            ),
            "unmatched target",
        )
        print(key, item["deck"], item["period_ps"], "ps", flush=True)
        cases[label] = deck, meta
    return cases


def run(c, mode, fetch=False, check=False):
    cases = build_inputs(c, mode, fetch)
    if check:
        return
    tools = simulator.tools()
    OUTPUT.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(
                simulate.solve,
                f"spacing-{name}-{c}-{mode}",
                txt,
                meta,
                name,
                tools,
                truth=original.expected,
                output=OUTPUT,
            )
            for name, (txt, meta) in cases.items()
        ]
        for future in jobs:
            future.result()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("corner", choices=p.VIEWS)
    ap.add_argument("mode", choices=p.CONDITIONS)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--check", action="store_true")
    opts = ap.parse_args()
    run(opts.corner, opts.mode, opts.fetch, opts.check)
