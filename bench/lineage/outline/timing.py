"""Prove and time the registered practice variants and their original inputs."""

from argparse import ArgumentParser
from pathlib import Path

from characterization.library import CMOS, verify
from manufacturing import contest, monitor
from manufacturing.prove import prove
from manufacturing.records import TOP, digest, formatted, require

from .. import endpoints, screen
from ..period import replay as engine
from ..stored import replay as stored
from . import predict, sources, stage


def validate_impl(shape, origin, data):
    require(
        all(data[k] == v for k, v in origin.items())
        and data["monitor"] == "johnson"
        and data["gate_checks"] == 16717
        and data["transition"]["registers"] == 400
        and data["firmware_model_reads"] == 14688,
        "not the signed routed netlist",
    )
    return screen.outline(data, shape=shape)


def execute(shape, sta=None, fetch=False, jobs=1):
    verify()
    label = "outline_" + shape
    origin, files = sources.inspect(shape, fetch)
    data = predict.build(shape)
    seal = digest(formatted(data))
    if shape != "1x2":
        require(seal == predict.registered(shape)[1], "different SDF forecast")
    raw = files["submission/" + TOP + ".v"]
    work = sources.WORK / shape
    work.mkdir(parents=True, exist_ok=True)
    block = work / "reports"
    block.mkdir(exist_ok=True)

    def emit(folder):
        if shape == "1x2":
            return stage.monitor.create("later", folder / "chip")
        return stage.stage(folder / "chip", shape)

    if sta:
        require(shape != "1x2", "the reference already has an archived timing report")
        contest.analyze_vehicle(
            sta,
            origin,
            files,
            contest.PAIR,
            work,
            label,
            emit,
            sources.BASE / shape / "implementation.json",
            johnson=True,
        )
        validate_impl(shape, sources.inspect(shape)[0], origin)
        steps = engine.setup(label, data, files, origin)
        reports = {}
        for c in screen.CORNERS:
            for p in (sources.ROOT / "build/experiments" / label / c).iterdir():
                if p.suffix in (".rpt", ".json"):
                    reports[c + "/" + p.name] = p.read_bytes()
        endpoints.recount(origin, files, reports, "", shape=shape)
    else:
        steps = work
        transition, groups = prove(
            work / "proof",
            raw.decode(),
            CMOS / "lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib",
            True,
            False,
            coefficients=contest.PAIR,
        )
        require(
            len(groups) == 400 and transition["one_transition"] == "equivalent",
            "incomplete state proof",
        )
        (block / "proof.json").write_bytes(formatted(transition))
        if shape == "1x2":
            require(
                transition == monitor.validated()["later"]["transition"],
                "reference gate proof changed",
            )
    scenes, links, queries = stored.requests(data)
    engine.BUILD.mkdir(exist_ok=True, parents=True)
    gate = engine.exercise("later", raw, scenes, prefix=label + "_")
    require(
        gate
        and gate["netlist_sha256"] == data["netlist_sha256"]
        and gate["deliberate_polarity_fault"] == "detected",
        "gate check",
    )
    common = {
        "label": shape,
        "lock": seal,
        "approved": False,
        "physical": False,
        "gate": gate,
        "links": links,
    }
    print(
        shape,
        len(links),
        "pairs",
        len(queries),
        "independent reports",
        gate,
        digest(formatted(common)),
        flush=True,
    )
    if sta:
        paths, common["results"] = engine.timing(
            sta.resolve(), steps, queries, jobs, classify=stored.classify
        )
        (block / "paths.json").write_bytes(formatted(paths))
    (block / "timing.json").write_bytes(formatted(common))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("shapes", nargs="+", choices=stage.SIZES)
    p.add_argument("--sta", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    for k in args.shapes:
        execute(k, args.sta, args.fetch, args.jobs)
