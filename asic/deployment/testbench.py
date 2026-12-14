"""Simulate and certify an integrated assignment. No design or tool selection."""

import argparse
from pathlib import Path

from asic.accumulator import proof as maps
from asic.accumulator.study import pack, unpack
from asic.recurrence import gates, held, proof
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import confirm, delivery, forecast, history, stage, witness
from . import panel as p

HOLD = "SAT proof finished - no model found: SUCCESS!"
BREAK = "SAT proof finished - model found: FAIL!"
FLOW_FILES = (
    "src/project.v",
    "test/tb.sv",
    "src/config.json",
    "test/xunit.py",
    "info.yaml",
    "docs/info.md",
)
DEF = "final/def/" + stage.TOP + ".def"
OUT = stage.OUT / "verification"


def proof_check(arms, net, summary, logs):
    source = proof.partition(
        net.decode(), expression=lambda lane, q: stage.oracle(arms, lane, q)
    )
    expected = {
        **{f"check_{i}": "proved" for i in range(16)},
        "joint": "proved",
        **{"corrupt_" + k: "counterexample" for k in maps.FAULTS},
    }
    require(
        summary["net"] == digest(net)
        and summary["miter"] == digest(source.encode())
        and summary["property"] == expected
        and summary["library"] == digest(maps.LIB.read_bytes())
        and summary["physical"] is False
        and summary["arbitrary_state_bits"] == 124,
        "state or pin proof mismatch",
    )
    require(set(logs) == set(expected), "SAT transcript coverage")
    for key, value in expected.items():
        lines = [s.strip() for s in logs[key].splitlines() if "SAT proof finished" in s]
        require(
            lines == [HOLD if value == "proved" else BREAK]
            and "End of script." in logs[key]
            and "ERROR:" not in logs[key],
            "solver output " + key,
        )


def transcripts(root):
    return {file.stem: file.read_text() for file in sorted(root.glob("*.log"))}


def recover(arms, side, reference, raw):
    net = reference[1]
    hdl = stage.rtl(arms, raw["programs"], side)
    require(
        digest(hdl.encode()) == reference[0]["rtl_sha256"] == raw["map"]["source"],
        "wrong RTL",
    )
    proof_check(arms, raw["mapped"].encode(), raw["map"], raw["mapping_logs"])
    proof_check(arms, net, raw["route"], raw["route_logs"])
    views = raw["timing"]
    require(
        all(
            digest(held.library(c).read_bytes()) == v["library"]
            for c, v in views.items()
        ),
        "liberty views",
    )
    record, probes = witness.audit(net, raw["def"], arms, side, views)
    body, counts = gates.build(
        {"arms": {}, "panel": "assignment"},
        {"arms": {}},
        extra=probes,
        words=lambda a, b, n: stage.closed(arms, a, b, n),
    )
    sim = raw["simulation"]
    require(
        all(sim[k] == v for k, v in counts.items())
        and sim["device_tested"] is False
        and digest(body.encode()) == sim["testbench"]
        and sim["netlist"] == digest(net)
        and sim["directed_snapshots"] == 2 * record["certified"],
        "wrong pin regression",
    )
    logs = raw["pin_logs"]
    require(
        set(logs) == {"reference", "bad_data", "extra_pulse"}
        and set(sim["mutations"]) == {"bad_data", "extra_pulse"}
        and f"PASS trials={counts['trials']} checks={counts['bus_reads']}"
        in logs["reference"].splitlines()
        and all(what in logs[k] for k, what in sim["mutations"].items()),
        "negative controls",
    )
    miter, stats = confirm.model(net, record["rows"])
    sat = raw["predicates"]
    require(
        sat["netlist"] == digest(net)
        and sat["model"] == digest(miter.encode())
        and sat["physical"] is False
        and sat["library"] == digest(maps.LIB.read_bytes())
        and sat["proof"] == [HOLD, BREAK]
        and all(sat[k] == v for k, v in stats.items())
        and [s for s in raw["predicate_log"].splitlines() if "SAT proof finished" in s]
        == sat["proof"],
        "path predicate SAT controls",
    )
    require(
        raw["exercise"]
        == {"inputs": 65536, "individual": 4, "guards": 37, "checks": 48 * 65540},
        "incomplete RTL set",
    )
    return record


def reduced(arms, side, reference, record, raw):
    report = reference[0]
    labels = {str(k): v for k, v in p.assignments(arms, side).items()}
    corners = {
        c: {
            k: v["summary"][k]
            for k in ("bank_fs", "reference_fs", "ceiling_fs", "unused_clock_loads")
        }
        for c, v in raw["timing"].items()
    }
    return {
        "schema": "sv-assignment-verification-1",
        "side": side,
        "approved": False,
        "physical": False,
        "evidence": "integrated_setup_estimates",
        "plan": p.PLAN,
        "freeze": p.hashfile(forecast.FORECAST),
        "gds": report["gds_sha256"],
        "spef": report["spef_sha256"],
        "sdc": report["sdc_sha256"],
        "layout_data": digest(formatted(report)),
        "assembly": labels,
        "exercise": raw["exercise"],
        "paths": record,
        "corners": corners,
        "coverage": history.summary(record),
        **{name: raw[name] for name in ("map", "route", "predicates", "simulation")},
    }


def generate(side, sta, fetch):
    verify(fetch)
    doc, kits = stage.designs()
    arms = doc["arms"]
    forecast.check()
    dest = stage.emit(stage.OUT / side, kits[side])
    require(
        all((dest / k).read_bytes() == kits[side][k] for k in FLOW_FILES),
        "staging mismatch",
    )
    raw = {"exercise": stage.previous.exercise(dest, 65536)}
    print("RTL", raw["exercise"], flush=True)
    raw["map"] = maps.mapping(
        dest, checker=lambda text, folder: stage.check_net(arms, text, folder)
    )
    raw.update(
        mapped=(dest / "mapped.v").read_text(),
        mapping_logs=transcripts(dest / "map-proof"),
    )
    print("Mapped proof", raw["map"]["net"], flush=True)
    reference = delivery.record(side, fetch)
    raw["route"] = stage.check_net(arms, reference[1].decode(), dest / "proof")
    raw["route_logs"] = transcripts(dest / "proof")
    print("Routed proof", raw["route"]["net"], flush=True)
    layout = delivery.inputs(side)[2][DEF]
    raw["timing"] = held.run(sta, reference, dest / "timing")
    print("Corner timing checks", sorted(raw["timing"]), flush=True)
    record, probes = witness.audit(reference[1], layout, arms, side, raw["timing"])
    raw["predicates"] = confirm.run(reference[1], record["rows"], dest / "predicates")
    raw["predicate_log"] = (dest / "predicates/query.log").read_text()
    raw["simulation"] = witness.exercise(reference[1], arms, probes, dest / "gates")
    raw["pin_logs"] = transcripts(dest / "gates")
    archive = pack(raw)
    out = unpack(archive)
    programs = p.check()[1]
    checked = recover(
        arms, side, reference, {**out, "def": layout, "programs": programs}
    )
    require(record == checked and raw == out, "unstable path archive")
    result = reduced(arms, side, reference, record, raw)
    print("Stable input coverage", result["coverage"], flush=True)
    OUT.mkdir(exist_ok=False, parents=True)
    for name, contents in {
        "views.json": formatted(archive),
        "study.json": formatted(result),
        "paths.csv": history.products(record, p.assignments(arms, side)),
    }.items():
        with (OUT / name).open("xb") as f:
            f.write(contents)
        print(name, digest(contents), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("side", choices=p.SIDES)
    cli.add_argument("--sta", type=Path, required=True)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    generate(args.side, args.sta.resolve(), args.fetch)
