"""Exercise every two-lane transaction and follow the selected pins on both paths."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.carryjoint.assay import DelayFile, emit
from asic.carryspan import path, scheduled, stimulus, timing
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import audit, delivery, packet_check, packets, stage


def pattern(case):
    lines, expected = [], []
    for i, op in enumerate(case["transactions"]):
        sign, policy = op["sign"], op["policy"]
        q = case["signs"][sign][policy]["q"][op["word"]]
        reply = packet_check.decode(op, i, sign, q, policy == "private")
        data = op["bytes"]
        lines.append(f"{i} {len(data) // 4} {data} {reply.hex()}\n")
        expected.append([i, reply.hex()])
    return "".join(lines).encode(), expected


def banks(case, net, folder):
    mode = case["mode"]
    cmd, wanted = pattern(case)
    rtl = stage.rtl(mode).encode()
    bench = (stage.HERE / "paired.sv").read_bytes()
    for name, content in (
        ("commands.txt", cmd),
        ("alias.v", rtl),
        ("routed.v", net),
        ("test.sv", bench),
    ):
        with (folder / name).open("xb") as f:
            f.write(content)
    replies = {
        model: scheduled.simulate(folder, model, 2, wanted)
        for model in ("alias", "routed")
    }
    return {
        "schema": "sv-tile-banks-1",
        "mode": mode,
        "physical": False,
        "approved": False,
        "scheduled": packets.LOCK,
        "commands": digest(cmd),
        "test": digest(bench),
        "logic": digest(rtl),
        "routed": digest(net),
        "replies": replies,
    }


def corner_report(case, corner, bundle, graph, probes, sample, frame):
    doc, net, _, _, sdf = bundle
    delay = DelayFile(graph, doc, corner, sdf[corner])
    trace = json.loads(frame)
    require(
        doc["mode"] == trace["mode"] == case["mode"]
        and corner == trace["corner"]
        and trace["report_sha256"] == digest(formatted(doc))
        and doc["net_sha256"] == digest(net)
        and case["timing"][corner] == digest(formatted(sample)),
        "path identity",
    )
    signs = {}
    for sign, probe in probes.items():
        detail = path.decode(graph, timing, doc, delay, sign, trace, sample)
        rules = case["signs"][sign]["classes"][corner]
        paths = stimulus.paths_for(graph, doc["registers"], trace, sign, rules, 64)
        truth = stimulus.exact(graph, paths, sign, rules)
        for a, b in zip(detail["rows"], truth["rows"], strict=True):
            for view in ("arithmetic", "bypass", "paired"):
                require(a[view]["population"] == b[view][1], "strict support differs")
        signs[sign] = {
            "timing": detail,
            "support": truth,
            "probes": probe(paths, rules),
        }
    return {
        "schema": "sv-tile-support-1",
        "mode": case["mode"],
        "corner": corner,
        "physical": False,
        "approved": False,
        "scheduled": packets.LOCK,
        "order": packets.POLICIES,
        "trace": digest(frame),
        "net": digest(net),
        "sdf": digest(sdf[corner]),
        "signs": signs,
    }


def run(pair, out, fetch):
    verify(fetch)
    tables, raw = audit.summaries(pair, raw=True, fetch=fetch)
    out.mkdir(exist_ok=False, parents=True)
    for mode, sample in tables.items():
        case = packets.load(mode)
        packet_check.verify(case, sample)
        bundle = delivery.read(mode, fetch)
        net = bundle[1]
        # Some project sandboxes permit file cleanup but keep empty directories.
        with TemporaryDirectory(dir=out.parent, ignore_cleanup_errors=True) as folder:
            replies = banks(case, net, Path(folder))
        emit(out, mode + "-banks", replies)
        print(mode, len(case["transactions"]), "replies per model", flush=True)
        graph = path.Network(net, 64)
        probes = {
            s: stimulus.probe(graph, 64, s, rules, policies=packets.POLICIES)
            for s, rules in case["signs"].items()
        }
        for c in CORNERS:
            stem = mode + "-" + c
            frame = raw[audit.PREFIX + stem + ".json"]
            result = corner_report(case, c, bundle, graph, probes, sample[c], frame)
            emit(out, stem + "-support", result)
            print(stem, "128 endpoint pairs, two tap series", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pair", choices=tuple(audit.PAIRS))
    cli.add_argument("--out", type=Path, default=timing.REPORTS)
    cli.add_argument("--fetch", action="store_true")
    run(**vars(cli.parse_args()))
