"""Execute checked macro decks. No physical devices or measurements are involved."""

import argparse
import re
from concurrent.futures import ThreadPoolExecutor

from characterization.library import verify
from characterization.transient import simulator
from manufacturing.records import require

from ..aperture import simulate
from . import protocol as p

OUTPUT = simulator.OUT / "stored"


def expected(wire, stimulus, final):
    """Recover the expected state on both banks and the three reference lanes."""
    matching = re.fullmatch(r"lane_([0-9]+)\.sampled\[([0-7])\]", wire)
    if matching is None:
        return simulate.expected(wire, stimulus, final)
    a, b = stimulus[2:] if final else stimulus[:2]
    lane, index = map(int, matching.groups())
    require(0 <= lane <= 14, "unknown lane")
    if lane == 0:
        value = a
    elif lane in (1, 14):
        value = a ^ b
    else:
        value = p.function("sub" if lane < 8 else "fir35", a, b)
    return (value >> index) & 1


def rehearse(task, corner, which, fetch=False):
    verify()
    doc = p.fixed()
    src = p.source(task, fetch)
    prepared = {}
    for arm in p.ARMS:
        key = task + "_" + arm
        case = doc["forecasts"][key]
        net = p.closed(src, case)
        text, meta, record = p.prepare(net, case, corner, which)
        require(
            doc["inputs"][f"{key}/{corner}/{which}"] == record,
            "simulator inputs drifted",
        )
        require(
            all(
                expected(w, case["stimulus"], False) == case["old"]
                and expected(w, case["stimulus"], True) == case["new"]
                for w in meta["targets"]
            ),
            "wrong target bits",
        )
        require(
            all(
                expected(w, case["stimulus"], False)
                != expected(w, case["stimulus"], True)
                for w in meta["references"]
            ),
            "inactive reference",
        )
        prepared[arm] = (text, meta)
    return prepared


def execute(task, c, s, fetch, check):
    cases = rehearse(task, c, s, fetch)
    if check:
        return
    tool = simulator.tools()
    OUTPUT.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [
            pool.submit(
                simulate.solve,
                "stored-" + task + "-" + arm + "-" + c + "-" + s,
                text,
                meta,
                arm,
                tool,
                truth=expected,
                output=OUTPUT,
            )
            for arm, (text, meta) in cases.items()
        ]
        for item in results:
            item.result()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("task", choices=p.LAYOUTS)
    ap.add_argument("corner", choices=p.VIEWS)
    ap.add_argument("condition", choices=p.CONDITIONS)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    execute(args.task, args.corner, args.condition, args.fetch, args.check)
