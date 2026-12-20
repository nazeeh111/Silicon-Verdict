"""Evaluate frozen commands, path support and absolute SDF intervals on each placement."""

import argparse
import json
import subprocess
from pathlib import Path

from asic.carryline import timing as wide
from asic.carryspan import cover, path, scheduled, stimulus, timing
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import certify, delivery, stage, trials


class DelayFile(path.Timing):
    def __init__(self, graph, info, corner, body):
        require(digest(body) == info["sdf_sha256"][corner], "SDF identity")
        self.read_tables(body.decode(), graph, tuple(info["sdf_records"][corner]))


def emit(out, key, doc):
    with (out / (key + ".json")).open("xb") as f:
        f.write(formatted(doc))


def check_corner(mode, corner, bundle, graph, sample, case, frame, probes, lock):
    """Use exactly the same endpoints for the three Boolean screens."""
    doc, net, _, _, sdf = bundle
    delay = DelayFile(graph, doc, corner, sdf[corner])
    trace = json.loads(frame)
    require(
        trace["report_sha256"] == digest(formatted(doc))
        and doc["net_sha256"] == digest(net)
        and case["timing"][corner] == digest(formatted(sample)),
        "path identity",
    )
    signs = {}
    pairs = {}
    for sign, probe in probes.items():
        # The first reader follows the selected arc and propagates SDF rounding terms.
        observation = path.decode(graph, wide, doc, delay, sign, trace, sample)
        # The second reader derives cofactor constraints and exhausts all broadcast inputs.
        needs = cover.signed(
            {v: sample[v][sign][:256] for v in wide.OBSERVATIONS}, cover.SIGNS[sign]
        )
        paths = stimulus.paths_for(graph, doc["registers"], trace, sign, needs, 256)
        truth = stimulus.exact(graph, paths, sign, needs)
        for endpoint, (first, second) in enumerate(
            zip(observation["rows"], truth["rows"], strict=True)
        ):
            for which in ("arithmetic", "bypass", "paired"):
                require(
                    first[which]["population"] == second[which][1],
                    "inconsistent stable input count " + str(endpoint),
                )
        signs[sign] = {"timing": observation, "support": truth}
        pairs[sign] = probe(paths, needs)
    report = {
        "mode": mode,
        "corner": corner,
        "schema": "sv-joint-support-1",
        "approved": False,
        "physical": False,
        "trace": digest(frame),
        "net": digest(net),
        "sdf": digest(sdf[corner]),
        "scheduled": lock,
        "signs": signs,
    }
    return report, {"source": digest(frame), "signs": pairs}


def run(density, out, base, fetch):
    verify(fetch)
    certify.verify(density)
    lock = certify.LOCKS[density]
    frozen = json.loads(
        certify.reader.fixed(trials.ROOT / density / certify.filename(density), lock)
    )
    tables, source = trials.summaries(density, record=False, raw=True, fetch=fetch)
    out.mkdir(exist_ok=False, parents=True)
    for mode in trials.modes(density):
        bundle = delivery.read(mode, fetch)
        doc, net = bundle[:2]
        case = frozen["layouts"][mode]
        require(
            case["group"] == "joint"
            and case["electrical_exclusion"] is doc["electrical_exception"],
            "eligibility change",
        )
        scheduled.run(mode, case, base / mode, out, fetch, lock=lock, routed=net)
        graph = path.Network(net, 256)
        probes = {
            sign: stimulus.probe(graph, 256, sign, cmd)
            for sign, cmd in case["signs"].items()
        }
        results = {}
        for c in CORNERS:
            key = mode + "-" + c
            frame = source[trials.PREFIX + key + ".json"]
            report, results[c] = check_corner(
                mode, c, bundle, graph, tables[mode][c], case, frame, probes, lock
            )
            emit(out, key + "-support", report)
            print("Checked", key, "512 signal pairs", flush=True)
        emit(
            out,
            mode + "-checks",
            {
                "mode": mode,
                "schema": "sv-signed-mixed-paths-1",
                "physical": False,
                "approved": False,
                "electrical_exception": doc["electrical_exception"],
                "gate": digest(net),
                "schedule": lock,
                "results": results,
            },
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("density", choices=certify.LOCKS)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--out", type=Path, default=timing.REPORTS)
    cli.add_argument("--base", type=Path, default=stage.ROOT / "build/joint-signed")
    try:
        run(**vars(cli.parse_args()))
    except (
        ValueError,
        KeyError,
        IndexError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        print(
            "::error title=Repeated layout replay::",
            type(exc).__name__,
            " ".join(str(exc).split())[-450:],
            flush=True,
        )
        raise
