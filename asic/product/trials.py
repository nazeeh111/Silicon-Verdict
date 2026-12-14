"""Trace all reported data maxima, certify exact witness counts and issue common tests."""

import argparse
import csv
import io
import json
from pathlib import Path

from asic.accumulator.study import pack, unpack
from asic.deployment import witness
from asic.recurrence import archives
from benchmark.product.sources import dump, need, put, sha
from characterization.library import FIVE
from manufacturing.comparison import CORNERS

from . import (
    budget,
    caseview,
    chains,
    coverage,
    delivery,
    derates,
    device,
    escaped,
    feasibility,
    forecast,
    integrated,
    panel,
    projection,
    proof,
    sampler,
    verify,
)

WORK = device.BUILD / "analysis"
KEY = "feedback-mask"
PREFIX = "audit/masked/analysis/"
MATERIAL = ["study.json", "selected.json", "projection.json", "timing.csv"]
EXTRAS = ["gates.json", *(f"views-{k}.json" for k in CORNERS)]
PINS = {
    "mask": "1088b6531f0ba5b094d996b75c63bb23f53756d2d7cfa440bced94bf8cfaf9ed",
}
TESTS = (
    "programmable_direction",
    "programmable_equal",
    "single_direction",
    "single_equal",
    "single_stable",
)


def formal(job, net, proofs):
    expected = {
        **dict.fromkeys(proof.PARTS, "proved"),
        **dict.fromkeys(proof.NEGATIVE, "counterexample"),
    }
    miter = proof.miter(net.decode())
    need(
        job
        == {
            "gates": sha(net),
            "inputs": 124,
            "claims": expected,
            "miter": sha(miter.encode()),
            "liberty": FIVE["files"]["lib/" + proof.LIB.name],
            "physical": False,
            "approved": False,
        },
        "routed proof identity",
    )
    need(
        proofs["miter.v"] == miter and len(proofs) == 2 * len(expected) + 1,
        "miter inventory",
    )
    for name, status in expected.items():
        bad = status == "counterexample"
        match = "model found: FAIL!" if bad else "no model found: SUCCESS!"
        log = proofs[name + ".log"]
        script = proofs[name + ".ys"].splitlines()
        cmd = "-falsify" if bad else "-verify"
        need(
            [l.strip() for l in log.splitlines() if "SAT proof finished" in l]
            == ["SAT proof finished - " + match]
            and "ERROR:" not in log
            and "End of script." in log
            and script[0].startswith("read_liberty -ignore_miss_func ")
            and script[0].endswith("/.work/cmos/lib/" + proof.LIB.name)
            and script[1:]
            == [
                "read_verilog -sv miter.v",
                "prep -flatten -top " + device.TOP,
                "check -assert",
                f"delete -output o:* w:{name} %d",
                "opt_clean -purge",
                f"sat {cmd} -prove {name} 0 -show-inputs",
            ],
            "routed proof " + name,
        )


def simulate(job, net, logs):
    need(
        job["approved"] is job["physical"] is False
        and job["cases"] == 256
        and job["sentinels"] == 32
        and job["reads"] == 18432
        and job["guards"] == 18
        and job["bench"] == sha((device.BASE / "tb.sv").read_bytes())
        and job["chip"] == sha(net)
        and job["models"]
        == {k: FIVE["files"]["verilog/" + k] for k in verify.LIBRARIES}
        and job["evidence"] == "functional_cell_simulation"
        and set(logs) == set(job["tests"]) == set(verify.BAD) | {"reference"},
        "gate cases",
    )
    for name, expected in job["tests"].items():
        if name == "reference":
            need(
                expected == "PASS trials=288 checks=18432 guards=18"
                and logs[name].splitlines().count(expected) == 1
                and "FATAL" not in logs[name],
                "gate exercise",
            )
        else:
            addr, actual, want = verify.BAD[name]
            need(
                expected == f"address {addr:x} got {actual:02x} expected {want:02x}"
                and "FATAL:" in logs[name]
                and expected in logs[name]
                and "PASS" not in logs[name],
                "wrong response " + name,
            )


def bounds(raw, views):
    end = {}
    for corner in CORNERS:
        v = views[corner]
        summary = caseview.inspect(raw, v["reports"])
        need(
            summary == v["summary"]
            and FIVE["files"]["lib/" + caseview.library(corner).name] == v["library"]
            and "PRODUCT_DONE" in v["console"]
            and "Error:" not in v["console"]
            and "Warning:" not in v["console"],
            "different clock assumptions",
        )
        end[corner] = summary
    return end


def measured(c, tables, views, checks):
    rows = {}
    for corner in CORNERS:
        reported = caseview.parse(views[corner]["reports"]["data_max.json"])
        v = checks[corner]
        for entry in reported:
            source = c.io.registers[entry["startpoint"][:-2]][0]
            n = c.io.registers[entry["endpoint"][:-2]][0]
            expected = v["all_registers"]["data_max"][str(n)]
            req = expected["fs"]
            item = budget.data_chain(c, entry, req, tables[corner])
            observed = derates.observe(item, tables[corner])
            observed.update(start=source, end=n, path=sha(dump(item["condition"])))
            idx = (n, corner)
            need(idx not in rows and expected["start"] == source, "wrong launch")
            rows[idx] = {
                **item,
                "corner": corner,
                "data_index": n,
                "limiting": req == v["data_fs"][str(n // 16)],
                "recovered": observed,
            }
    need(len(rows) == 288, "data endpoint coverage")
    # Each row has one fixed launch bit. Evaluate full stationary masks jointly
    # for all rows with the same launch rather than every possible pair.
    for word in c.words:
        fixed = [word.fixed_mask(x) for x in (0, 1)]
        active = [item for (i, _k), item in rows.items() if i // 16 == word.i]
        for launch in sorted({r["condition"]["launch"] for r in active}):
            values = word.changes(launch)
            for item in active:
                condition = item["condition"]
                if condition["launch"] != launch:
                    continue
                counts, support = feasibility.solve(word, condition, fixed, values)
                if support:
                    checks = chains.exact(word, values, condition["bit"], launch)[2]
                    need(
                        sum(1 for p in checks if p.mask == support) == 1,
                        "unmatched stable trial",
                    )
                item["counts"] = counts
        print("Checked data bank", word.i, len(active), flush=True)
    return [rows[k] for k in sorted(rows)]


def digest_rows(entries):
    def counts(rows):
        return {
            "n": len(rows),
            **{k: sum(row["counts"][k]["count"] > 0 for row in rows) for k in TESTS},
        }

    out = {}
    for corner in CORNERS:
        rows = [item for item in entries if item["corner"] == corner]
        limits = [r for r in rows if r["limiting"]]
        need(
            len(rows) == 96
            and {q["data_index"] // 16 for q in limits} == set(range(6)),
            "limits",
        )
        out[corner] = {
            "all": counts(rows),
            "maxima": counts(limits),
            "reconstruction": derates.describe([r["recovered"] for r in rows]),
            "dedicated_xor": sum(x["components"]["separate_xor"] for x in rows),
        }
    return out


# The producing STA decomposition defines the public CSV order. Canonical JSON
# sorts object keys, so hashing a CSV must not depend on in-memory insertion order.
TERMS = (
    "clock_skew",
    "clock_to_q",
    "data",
    "uncertainty",
    "margin",
    "remove_pessimism",
)


def table(entries):
    data = []
    for r in entries:
        need(r["terms_fs"].keys() == set(TERMS), "STA terms")
        state = r["condition"]
        v = r["components"]
        data.append(
            {
                "bank": state["bank"],
                "bit": state["bit"],
                "launch": state["launch"],
                "view": r["corner"],
                "period_fs": r["period_fs"],
                "limiting": r["limiting"],
                **{k: r["terms_fs"][k] for k in TERMS},
                "arithmetic_cell_fs": v["product"]["gate_fs"],
                "arithmetic_wire_fs": v["product"]["wire_fs"],
                "interface_cell_fs": v["interface"]["gate_fs"],
                "interface_wire_fs": v["interface"]["wire_fs"],
                "xor_boundary": v["separate_xor"],
                **{k: r["counts"][k]["count"] for k in TESTS},
            }
        )
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(data[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(data)
    return out.getvalue().encode()


def inspect(mode, reference, design, views, raw, projected):
    from asic.product import cost, fit

    book, _ = forecast.check()
    derates.validate(reference[2])
    report, net = reference[:2]
    formal(raw["proof"], net, raw["proofs"])
    simulate(raw["exercise"], net, raw["logs"])
    circuit = integrated.Circuit(net.decode())
    locations = witness.position(design, circuit.io)
    checks = bounds(net, views)
    delays = escaped.tables(circuit, reference)
    data = measured(circuit, delays, views, checks)
    choices = sampler.select(circuit, projected, delays, checks)
    grid = digest_rows(data)
    weights = fit.run()
    need(sha(dump(weights)) == cost.COEFFICIENTS, "different clock model")
    estimated = {
        k: cost.score(
            mode,
            [r["recovered"] for r in data if r["corner"] == k],
            cost.populations(mode),
            weights["weights"][k],
        )
        for k in CORNERS
    }
    study = {
        "schema": "sv-masked-study-1",
        "layout": mode,
        "release": report,
        "forecast": forecast.PIN,
        "protocol": forecast.ACTIVATION,
        "qualified_for_hardware": False,
        "physical": False,
        "approved": False,
        "proof": raw["proof"],
        "functional": raw["exercise"],
        "positions": locations,
        "placement": sha(design),
        "limits": checks,
        "endpoints": data,
        "coverage": grid,
        "comparisons": panel.compare(book, checks),
        "sdf": estimated,
        "book": sha(dump(choices)),
        "projection": sha(dump(projected)),
    }
    return {
        "study.json": dump(study),
        "selected.json": dump(choices),
        "projection.json": dump(projected),
        "timing.csv": table(data),
    }


def definition(mode):
    return delivery.inputs(mode)[2]["final/def/" + device.TOP + ".def"]


def acquire(mode, sta, fetch):
    from benchmark.product import asic

    asic.flow.pdk(fetch)
    reference = delivery.record(mode, fetch)
    dest = device.BUILD / "study" / mode
    analysis = dest / "certificates"
    net = reference[1]
    job = proof.verify(net.decode(), analysis)
    archive = {
        k.name: k.read_text()
        for k in analysis.iterdir()
        if k.suffix in (".ys", ".log", ".v")
    }
    formal(job, net, archive)
    print("Universal gate relation", job["gates"], flush=True)
    gates = dest / "gates"
    trials = verify.exercise(gates, net, 256)
    logs = {k.stem: k.read_text() for k in gates.glob("*.rpt")}
    simulate(trials, net, logs)
    raw = {"proof": job, "proofs": archive, "exercise": trials, "logs": logs}
    put(WORK / "gates.json", dump(pack(raw)))
    try:
        views = caseview.run(sta, reference, dest / "timing")
    except (ValueError, KeyError, IndexError):
        # Preserve the exact incomplete report set under a name the study
        # reader rejects. Never score these partial views or rerank a design.
        partial = {
            k: {
                p.name: p.read_text()
                for p in (dest / "timing" / k).glob("*")
                if p.suffix in (".rpt", ".json") or p.name in ("trace.log", "query.tcl")
            }
            for k in CORNERS
        }
        put(
            WORK / "withheld.json",
            dump(
                pack(
                    {
                        "reports": partial,
                        "physical": False,
                        "approved": False,
                        "decision": "withheld",
                        "net": sha(net),
                    }
                )
            ),
        )
        raise
    for corner, content in views.items():
        put(WORK / ("views-" + corner + ".json"), dump(pack(content)))
    print("Full clock and data reports", sorted(views), flush=True)
    projected = projection.measure(net.decode())
    out = inspect(mode, reference, definition(mode), views, raw, projected)
    for name, buf in out.items():
        put(WORK / name, buf)
        print(name, sha(buf), flush=True)
    print("Counts", json.loads(out["study.json"])["coverage"], flush=True)


def read(mode, raw=False, fetch=False, admit=False):
    root = coverage.OUTPUT / mode
    body = (root / (KEY + ".json")).read_bytes()
    need(
        sha(body) == PINS.get(mode) or (admit and raw and mode not in PINS),
        "unbound integrated macro",
    )
    receipt = json.loads(body)
    m = archives.check(receipt, KEY)
    need(
        set(m["files"]) == {PREFIX + k for k in MATERIAL + EXTRAS},
        "incomplete timing package",
    )
    data = {k: (root / k).read_bytes() for k in MATERIAL}
    need(
        all(sha(v) == m["files"][PREFIX + k] for k, v in data.items()),
        "different retained trial results",
    )
    result = json.loads(data["study.json"])
    selected = json.loads(data["selected.json"])
    graph = json.loads(data["projection.json"])
    book, _ = forecast.check()
    ref = json.loads((delivery.PINS / (mode + "-report.json")).read_bytes())
    need(
        result["release"] == ref
        and result["layout"] == mode
        and result["forecast"] == forecast.PIN
        and result["protocol"] == forecast.ACTIVATION
        and result["physical"]
        is result["approved"]
        is result["qualified_for_hardware"]
        is False
        and result["coverage"] == digest_rows(result["endpoints"])
        and result["comparisons"] == panel.compare(book, result["limits"])
        and table(result["endpoints"]) == data["timing.csv"]
        and sha(data["selected.json"]) == result["book"]
        and sha(data["projection.json"])
        == selected["projected"]
        == result["projection"]
        and graph["net"] == ref["netlist"]
        and selected["physical"] is selected["approved"] is False,
        "trial record changed",
    )
    if raw:
        from benchmark.product import asic

        asic.flow.pdk(fetch)
        original = archives.raw(receipt, KEY, fetch)
        raw_proof = unpack(json.loads(original[PREFIX + "gates.json"]))
        views = {
            k: unpack(json.loads(original[PREFIX + "views-" + k + ".json"]))
            for k in CORNERS
        }
        inputs = delivery.record(mode, fetch)
        fresh = inspect(
            mode,
            inputs,
            definition(mode),
            views,
            raw_proof,
            projection.measure(inputs[1].decode()),
        )
        need(fresh == data, "raw reconstruction drift")
    print("INTEGRATION", mode, sha(body), flush=True)
    return result, selected, graph


def delay_inputs(mode, raw=False, fetch=False):
    out = read(mode, raw, fetch)[0]
    report = {
        c: {"rows": [r["recovered"] for r in out["endpoints"] if r["corner"] == c]}
        for c in CORNERS
    }
    return {
        "trials": {mode: {"views": report}},
        "source": out["release"]["netlist"],
        "physical": False,
        "approved": False,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=forecast.stage.TARGETS)
    cli.add_argument("--sta", type=Path)
    for name in ("fetch", "admit", "raw"):
        cli.add_argument("--" + name, action="store_true")
    a = cli.parse_args()
    if a.sta:
        acquire(a.mode, a.sta.resolve(), a.fetch)
    else:
        read(a.mode, a.fetch or a.raw, a.fetch, a.admit)
