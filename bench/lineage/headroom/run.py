"""Execute the paired four-tile decks at one preregistered additional spacing."""

import argparse
from concurrent.futures import ThreadPoolExecutor

from characterization.library import verify
from characterization.transient import simulator
from manufacturing.records import require

from ..aperture import simulate
from ..capture.run import expected
from . import protocol as p


def inputs(c, mode, fetch):
    require(c in p.VIEWS and mode in p.CONDITIONS, "unassigned job")
    verify()
    book = p.fixed()
    layout, files = p.src.source(fetch)
    require(p.src.limits(files) == book["widths"], "width drift")
    pairs = {}
    for code, pins in p.STIMULI.items():
        case = book["cases"][code]
        net = p.src.capture.closed(layout, case)
        txt, meta, record = p.prepare(net, case, c, mode)
        key = f"{code}/{c}/{mode}"
        require(
            record == book["decks"][key]
            and meta["program"] == code
            and meta["condition"] == mode
            and meta["plan"] == p.PLAN
            and meta["stimulus"] == pins
            and meta["design"] == case["gds_sha256"]
            and all(
                expected(target, pins, new) == case["new" if new else "old"]
                for new in (True, False)
                for target in meta["targets"]
            ),
            "scope or deck drift",
        )
        print(key, record["deck"], record["period_ps"], flush=True)
        pairs[code] = (txt, meta)
    return pairs


def execute(c, mode, fetch, check):
    items = inputs(c, mode, fetch)
    if check:
        return
    tools = simulator.tools()
    path = simulator.OUT / "headroom"
    path.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(
                simulate.solve,
                f"headroom-{t}-{c}-{mode}",
                txt,
                meta,
                t,
                tools,
                truth=expected,
                output=path,
            )
            for t, (txt, meta) in items.items()
        ]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("corner", choices=p.VIEWS)
    cli.add_argument("condition", choices=p.CONDITIONS)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    opts = cli.parse_args()
    execute(opts.corner, opts.condition, opts.fetch, opts.check)
