"""Bind predeclared transitions to actual Q-to-D paths in each delivered netlist."""

import argparse
import json
from functools import reduce
from operator import and_, or_

from asic.accumulator.proof import FAULTS, canonical
from asic.recurrence import archives, gates, paths
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import delivery, logic
from . import stage as s

ROOT = s.HERE / "records"
PROOF = "bcaf8186324d89fbfd08a4f05f06543187bfc273701bff54259df6e67b9164e8"
PAIRS = ("four", "exchange4")
LANES = tuple(range(6, 14))
SCREEN = 50000


def check_proof(report, expected):
    claims = {"check_" + str(i): "proved" for i in range(16)}
    claims["joint"] = "proved"
    claims.update({"corrupt_" + k: "counterexample" for k in FAULTS})
    require(
        report["property"] == claims
        and report["physical"] is False
        and report["arbitrary_state_bits"] == 124
        and report["net"] == expected
        and report["schema"] == "sv5-partition-v1",
        "unequal state proof or missing negative control",
    )


def original(raw=False, fetch=False):
    folder = ROOT / "logic"
    file = "fourway-logic"
    require(
        digest((folder / (file + ".json")).read_bytes()) == PROOF, "source proof pin"
    )
    names = [
        x + "/" + name
        for x in PAIRS
        for name in ("logic.json", "map-proof/result.json")
    ]
    rows, receipt = archives.read(file, names, root=folder, prefix="audit/fourway/")
    if raw or fetch:
        archives.raw(receipt, file, fetch)
    require(
        set(receipt["manifest"]["files"]) == {"audit/fourway/" + k for k in names},
        "proof inventory",
    )
    require(
        s.INPUTS.read_bytes() == formatted(s.registration())
        and digest(s.INPUTS.read_bytes()) == delivery.INPUT,
        "source declaration",
    )
    for mode in PAIRS:
        row = rows[mode + "/logic.json"]
        meta = row["combination"]
        proof = rows[mode + "/map-proof/result.json"]
        check_proof(proof, meta["net"])
        require(
            row["mode"] == mode
            and row["physical"] is row["approved"] is False
            and row["programs"] == delivery.INPUT
            and row["monitors"] == logic.monitor_test()
            and row["example"] == [logic.answer(mode, *s.TARGET, i) for i in range(4)]
            and row["simulated"]
            == {
                "checks": 8456704,
                "guards": 37,
                "trials": 66068,
                "wrong_controls": [1, 2, 3],
            }
            and all(meta[k] == v for k, v in proof.items())
            and meta["source"] == digest(s.rtl(mode).encode())
            and meta["area_um2"] > 0,
            "wrong simulation or controls",
        )
    return rows


def sampled():
    for i, (a, b) in enumerate((s.TARGET, *s.draws())):
        q = (a * 21 + 25 * b) % 256
        r = (21 * a + 25 * q) % 256
        word = a + (b << 8)
        bits = (b ^ q).bit_count()
        yield {
            "name": "target" if i == 0 else f"draw{i - 1}",
            "a": a,
            "word": word,
            "states": [b, q, r],
            "launch_bits": bits,
            "bit1_change": bool((q ^ r) & 2),
            "input_eligible": bits == 1 and bool((q ^ r) & 2),
        }


def census(mode, files):
    """Only bit 1 is the confirmatory endpoint. Keep all word masks for diagnostics."""
    report, net, _, _, sdf = files
    require(
        report["stage"] == mode and report["source_lock"] == delivery.INPUT,
        "wrong launch",
    )
    graph = paths.Network(net)
    overlap = graph.overlap()
    tables = {k: paths.Delays(graph, sdf[k]) for k in CORNERS}
    inputs = list(sampled())
    for item in inputs:
        item["paths"] = {}
    frame, _, single = paths.census(21, 25)
    masks = {}
    rows = []
    for lane in LANES:
        bank = paths.bank(graph, tables, lane, (21, 25))
        for bit, (options, changed) in enumerate(bank):
            supported = reduce(or_, (o[0].mask for o in options), 0)
            require(
                supported & changed == supported
                and sum(o[0].mask.bit_count() for o in options)
                == supported.bit_count(),
                "overlapping paths or unchanged output",
            )
            masks[lane, bit] = supported
            rows.append(
                {
                    "lane": lane,
                    "output": bit,
                    "changes": changed.bit_count(),
                    "supported": supported.bit_count(),
                    "chains": len(options),
                    "words_sha256": digest(supported.to_bytes(8192, "little")),
                }
            )
            if bit != 1:
                continue
            for item in inputs:
                word = item["word"]
                require(bool(changed >> word & 1) == item["input_eligible"], "stimulus")
                chosen = [o for o in options if o[0].mask >> word & 1]
                if not chosen:
                    continue
                path = paths.describe(graph, lane, bit, word, chosen[0])
                _, q, r = item["states"]
                b = item["states"][0]
                launch = (q ^ b).bit_length() - 1
                require(
                    len(chosen) == 1
                    and bool(single[launch] >> word & 1)
                    and canonical(path["path"][0][0]) == f"q{lane}[{launch}]"
                    and path["path"][-1][1] == (q >> bit & 1)
                    and ((q ^ r) >> bit) & 1,
                    "edge direction",
                )
                item["paths"][str(lane)] = path
    common = {}
    for label, lanes in {
        "all": LANES,
        "binary_skew": LANES[4:],
        "direct_signed": LANES[:4],
    }.items():
        common[label] = [
            reduce(and_, (masks[lane, k] for lane in lanes)).bit_count()
            for k in range(8)
        ]
    for entry in inputs:
        entry["unresolved"] = [k for k in LANES if str(k) not in entry["paths"]]
    return {
        "mode": mode,
        "source": delivery.INPUT,
        "plan": s.PLAN,
        "schema": "sv-four-chains-1",
        "physical": False,
        "approved": False,
        "net": digest(net),
        "gds": report["gds_sha256"],
        "sdf": {k: digest(v) for k, v in sdf.items()},
        "overlap": overlap,
        "census": frame,
        "per_lane": rows,
        "common_by_bit": common,
        "trials": inputs,
    }


def operands(graph):
    points = {}
    for item in graph["trials"]:
        key = (item["a"], item["states"][0])
        require(key not in points, "repeated input")
        points[key] = [item["paths"][str(k)] for k in LANES if str(k) in item["paths"]]
    require(len(points) == 33, "missing retained draw")
    return points


def arguments(graph):
    # Reuse the intact gate-level monitor harness, with the new closed-form oracle.
    case = {"arms": {}, "panel": "dsp", "net": graph["net"]}
    return (case, case), {
        "extra": operands(graph),
        "words": lambda a, b, k: logic.answer(graph["mode"], a, b, k),
    }


def read(mode):
    path = ROOT / mode / "chains.json"
    x = json.loads(path.read_bytes())
    info = json.loads((delivery.PINS / (mode + "-report.json")).read_bytes())
    require(
        x["mode"] == mode
        and info["netlist"] == x["net"]
        and x["gds"] == info["gds_sha256"]
        and x["sdf"] == info["sdf_sha256"]
        and x["source"] == info["source_lock"] == delivery.INPUT
        and x["plan"] == s.PLAN
        and x["physical"] is x["approved"] is False,
        "different net, prediction or claim",
    )
    for trial, row in zip(x["trials"], sampled(), strict=True):
        require(all(trial[k] == v for k, v in row.items()), "changed trial")
        require(
            set(trial["paths"])
            == set(map(str, LANES)) - set(map(str, trial["unresolved"])),
            "wrong support",
        )
        require(not trial["paths"] or trial["input_eligible"], "inadmissible path")
        for key, link in trial["paths"].items():
            require(
                link["lane"] == int(key)
                and link["output"] == 1
                and link["path"][0][2] == link["launch_q"]
                and link["path"][-1][3] == link["capture_d"]
                and set(link["timing"]) == set(CORNERS),
                "wrong endpoints",
            )
    return x


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    opt = cli.parse_args()
    original(opt.raw, opt.fetch)
    for mode in PAIRS:
        if opt.record or opt.raw or opt.fetch:
            graph = census(mode, delivery.record(mode, opt.fetch))
            delivery.save(ROOT / mode / "chains.json", formatted(graph), opt.record)
        graph = read(mode)
        args, kwargs = arguments(graph)
        _, stats = gates.build(*args, **kwargs)
        print(
            mode,
            digest(formatted(graph)),
            stats,
            "missing",
            graph["trials"][0]["unresolved"],
            "common",
            graph["common_by_bit"],
        )
