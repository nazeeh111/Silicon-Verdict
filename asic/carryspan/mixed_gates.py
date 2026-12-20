"""Apply the exact minimum-clock schedules at all six timing conditions."""

import argparse
import json
from pathlib import Path

from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import assay, hybrid, path, schedule, scheduled, stage, stimulus, timing
from .verify_mixed import MIXED


def run(out, base, fetch=False, one=False):
    verify(fetch)
    proposals = hybrid.read()["layouts"]
    require(digest(hybrid.OUTPUT.read_bytes()) == MIXED, "trial-book pin")
    frozen = stimulus.trials()
    for group, modes in schedule.GROUPS.items():
        raw = stimulus.timings(group, fetch)
        for mode in modes:
            case = proposals[mode]
            reference = frozen[mode]
            doc, net, *_ = stimulus.read_chip(group, mode, fetch)
            require(
                case["electrical_exclusion"] is doc["electrical_exception"]
                and case["group"] == group,
                "scope",
            )
            scheduled.run(mode, case, base / mode, out, fetch, lock=MIXED, routed=net)
            width = 32 * len(doc["methods"])
            topology = path.Network(net, width)
            screens = {
                k: stimulus.probe(topology, width, k, v)
                for k, v in case["signs"].items()
            }
            results = {}
            for corner in CORNERS:
                key = mode + "-" + corner
                binary = raw[assay.PREFIX + key + ".json"]
                data = json.loads(binary)
                require(
                    data["mode"] == mode
                    and data["corner"] == corner
                    and data["report_sha256"] == digest(formatted(doc))
                    and doc["net_sha256"] == digest(net),
                    "gate or path mismatch",
                )
                signs = {}
                for sign, probe in screens.items():
                    classes = reference["signs"][sign]["classes"][corner]
                    links = stimulus.paths_for(
                        topology, doc["registers"], data, sign, classes, width
                    )
                    signs[sign] = probe(links, classes)
                results[corner] = {"source": digest(binary), "signs": signs}
            record = {
                "mode": mode,
                "schema": "sv-signed-mixed-paths-1",
                "physical": False,
                "approved": False,
                "electrical_exception": case["electrical_exclusion"],
                "gate": digest(net),
                "schedule": MIXED,
                "results": results,
            }
            with (out / (mode + "-checks.json")).open("xb") as handle:
                handle.write(formatted(record))
            print(mode, "verified", width * 6, "paired endpoint routes", flush=True)
            if one:
                return


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=timing.REPORTS)
    p.add_argument("--base", type=Path, default=stage.ROOT / "build/hybrid-gates")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--one", action="store_true")
    try:
        run(**vars(p.parse_args()))
    except Exception as err:
        print(
            "::error title=Mixed sign replay::",
            type(err).__name__,
            " ".join(str(err).split())[-500:],
            flush=True,
        )
        raise
