"""Regenerate the matched study from the actual route, complete transcripts and controls."""

import argparse
import gzip
import json
from pathlib import Path

from asic.accumulator.study import pack, unpack
from asic.deployment import witness
from asic.recurrence import archives, replay
from characterization.library import verify
from manufacturing.comparison import CORNERS

from . import delivery, design, exercise, graph, partitions, probes, timing, transfer
from .design import digest, formatted, require, write

OUT = design.BUILD / "reports"
ROOT = design.HERE / "records"
PREFIX = "audit/mixed/reports/"
PINS = {
    "swapped": "c63bd09b5ddbe185d5191030ba2b294fef5d6d8d082064ba540a26e66b5a7097",
    "mixed": "b44ccca72e026e834266810f3cb94d48840d9cf4384807a15cc60e5ec4683b40",
}
KEEP = ("result.json", "chains.json", "exercise.json", "pins.json")
RAW = ("proof.json", "conditional.json", *(f"reports-{c}.json" for c in CORNERS))


def execute(mode, sta, fetch):
    verify(fetch)
    parts = delivery.record(mode, fetch)
    job, net = parts[:2]
    place = design.BUILD / ("study-" + mode)
    place.mkdir(parents=True, exist_ok=False)
    graph_data = graph.verify(net)
    write(OUT / "chains.json", formatted(graph_data))
    bus = exercise.exercise(mode, "routed", net, place / "bus", 256)
    write(OUT / "exercise.json", formatted(bus))
    pin = probes.simulate(mode, net, graph_data, place / "probes")
    write(OUT / "pins.json", formatted(pin))
    print("Routed gate model", mode, job["netlist"], pin["pins"], flush=True)
    views = timing.run(sta, parts, place / "clock")
    for c, v in views.items():
        write(OUT / ("reports-" + c + ".json"), formatted(pack(v)))
    view = timing.replay(net, views)
    print("Unconditional", {c: v["period_fs"] for c, v in view.items()}, flush=True)
    requests = transfer.requests(graph_data)
    answers = (
        replay.run(sta, place / "questions", parts, requests, 3) if requests else {}
    )
    write(OUT / "conditional.json", formatted(pack(answers)))
    print("Probe count", len(requests), flush=True)
    partitions.run(mode, net, place / "proof")
    body = json.loads(gzip.decompress((place / "proof/proof.json.gz").read_bytes()))
    write(OUT / "proof.json", formatted(pack(body)))
    output = assess(mode, parts, view, graph_data, bus, pin, answers, body)
    write(OUT / "result.json", formatted(output))
    print(mode, digest(formatted(output)), flush=True)


def assess(mode, parts, summary, graph_data, bus, pin, answers, body):
    job, net = parts[:2]
    require(digest(net) == job["netlist"] == graph_data["source"], "gate identity")
    require(
        bus["view"] == "routed"
        and bus["mode"] == mode
        and bus["input"] == digest(net)
        and bus["bench"] == digest(design.bench(mode))
        and bus["n"] == 256
        and bus["approved"] is bus["physical"] is False
        and bus["models"] == pin["models"]
        and bus["checked"] == exercise.check(mode, bus["logs"], 256),
        "bus trial",
    )
    require(
        probes.validate(mode, net, graph_data, pin["logs"]) == pin, "internal probes"
    )
    asset = delivery.inputs(mode)[2]
    coords = witness.position(
        asset["final/def/" + design.TOP + ".def"], graph.Network(net.decode()).io
    )
    return {
        "schema": "sv-mixed-response-1",
        "physical": False,
        "approved": False,
        "evidence": "asic_simulation",
        "timing": summary,
        "release": job,
        "design": design.PIN,
        "placement": coords,
        "formal": partitions.inspect(mode, net, body),
        "probes": digest(formatted(pin)),
        "bus": digest(formatted(bus)),
        "graph": digest(formatted(graph_data)),
        "study": transfer.evaluate(mode, graph_data, summary, answers),
        "decision": "HOLD",
    }


def score(mode, raw=False, fetch=False, admit=False):
    stage = "feedback-" + mode
    directory = ROOT / mode
    h = digest((directory / (stage + ".json")).read_bytes())
    require(
        h == PINS.get(mode) or (admit and mode not in PINS and raw), "missing receipt"
    )
    docs, receipt = archives.read(stage, KEEP, prefix=PREFIX, root=directory)
    require(
        set(receipt["manifest"]["files"]) == {PREFIX + f for f in [*KEEP, *RAW]},
        "unverified file set",
    )
    result = docs["result.json"]
    require(
        result["design"] == design.PIN
        and result["decision"] == "HOLD"
        and result["release"]
        == json.loads((delivery.PINS / (mode + "-report.json")).read_bytes())
        and result["study"]["plan"] == design.PLAN
        and result["physical"]
        is result["approved"]
        is result["study"]["physical"]
        is result["study"]["approved"]
        is False,
        "changed assessment",
    )
    if raw or fetch:
        files = archives.raw(receipt, stage, fetch)
        verify(fetch)
        parts = delivery.record(mode, fetch)
        net = parts[1]
        graphs = graph.verify(net)
        require(graphs == docs["chains.json"], "wrong transferred path")

        def original(name):
            return unpack(json.loads(files[PREFIX + name + ".json"]))

        summary = timing.replay(net, {c: original("reports-" + c) for c in CORNERS})
        rebuilt = assess(
            mode,
            parts,
            summary,
            graphs,
            docs["exercise.json"],
            docs["pins.json"],
            original("conditional"),
            original("proof"),
        )
        require(
            formatted(rebuilt) == (directory / "result.json").read_bytes(),
            "timing reconstruction",
        )
    print(
        "CHECKED",
        mode,
        h,
        [
            (k, v["two_orders"], v["target_screen"])
            for k, v in result["study"]["families"].items()
        ],
    )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=design.MODES)
    cli.add_argument("--sta", type=Path)
    for flag in ("fetch", "admit", "raw"):
        cli.add_argument("--" + flag, action="store_true")
    a = cli.parse_args()
    if a.sta:
        execute(a.mode, a.sta.resolve(), a.fetch)
    else:
        score(a.mode, a.raw or a.fetch, a.fetch, a.admit)
