"""Compare a matched solver pair and withhold incomplete load contrasts."""

import argparse
from itertools import product

from manufacturing.records import formatted, require

from . import audit, console, joint, matrix, recording, startup
from . import composite as c

PINS = {
    "tt-slice-guard": (
        "74d6d35be5041fed75188f9c20fc6e1ed8f4f5d8f428410998f1fe2059edbd54",
        "f7aa0a5590406ce144b1f1eeba30e95a7587320bf01920f522e768378eeb912e",
    ),
    "tt-slice-probe": (
        "c5c02328b0624c6a739e4f587bf90bc6fc986076907e2f690e6fd62c1f43ebb6",
        "b8b0a241319b0dbe8e950ed208859071c320711463470630ceb3087870d6142b",
    ),
}
OUT = c.HOME.parent / "gmin" / "contrast.json"
LABELS = ("period", "first_high", "second_high", "gap")


def delta(a, b):
    """Report changes from Sparse to KLU for the same vector and corner only."""
    require(
        a["name"] == b["name"] and a["registers"] == b["registers"] == 36,
        "unmatched solver control",
    )
    name = a["name"].removesuffix(".json")
    baseline = recording.table()[name]
    require(
        a["report"]["deck"]
        in {baseline["selective_sha256"], baseline["original_sha256"]}
        and "initialization" not in a["report"]
        and b["report"]["initialization"]["selective"] == baseline["selective_sha256"]
        and a["run"]["run"] != b["run"]["run"],
        "unmatched deck or reused run",
    )
    flags = []
    states = []
    require(
        set(a["states"])
        == set(b["states"])
        == set(map(str, joint.TARGETS + joint.REFS)),
        "matched state vector",
    )
    for bit in sorted(a["states"], key=int):
        require(len(a["states"][bit]) == len(b["states"][bit]) == 4, "missing state")
        for i, (x, y) in enumerate(
            zip(a["states"][bit], b["states"][bit], strict=True)
        ):
            if x != y:
                states.append([int(bit), i, x, y])
    if states:
        flags.append("sample_change")
    if a["score"] != b["score"]:
        flags.append("decision_change")
    if any(x["timing"] or not x["score"]["qualified"] for x in [a, b]):
        flags.append("invalid_control")
    if any(not x["report"]["sensitivity"]["stable"] for x in [a, b]):
        flags.append("grid")
    terminal = None
    if a["terminal"]["status"] == b["terminal"]["status"] == "pair":
        changes = [
            y - x
            for x, y in zip(
                *(audit.measurements(t["terminal"]) for t in [a, b]), strict=True
            )
        ]
        terminal = dict(zip(LABELS, changes, strict=True))
        if any(abs(v) > 10_000 for v in changes):
            flags.append("delivered_change")
    else:
        flags.append("missing_pair")
    require(
        a["clocks"].keys() == b["clocks"].keys() == set(a["states"]) | {"clk", "pad"},
        "sink identity",
    )
    edges = []
    malformed = []
    for node in sorted(a["clocks"]):
        first, last = (z["clocks"][node] for z in (a, b))
        if not all(v["ordered"] and c.order(v) for v in [first, last]):
            malformed.append(node)
            continue
        for direction in ("rises_fs", "falls_fs"):
            for i, (x, y) in enumerate(
                zip(first[direction], last[direction], strict=True)
            ):
                edges.append([node, direction, i, y - x])
    if malformed:
        flags.append("clock_order")
    sinks = [e for e in edges if e[0].isdigit()]
    peak = max(sinks, key=lambda e: abs(e[3]), default=None)
    if peak is not None and abs(peak[3]) > 10_000:
        flags.append("local_change")
    return {
        "modes": ["sparse", "direct-gmin"],
        "runs": [a["run"]["run"], b["run"]["run"]],
        "classifications": [a["score"]["classification"], b["score"]["classification"]],
        "samples": 144,
        "changes": states,
        "signed_terminal_delta_fs": terminal,
        "local_edges": len(sinks),
        "local_peak": peak,
        "max_local_delta_fs": abs(peak[3]) if peak is not None else None,
        "malformed": malformed,
        "flags": flags,
    }


def read(key, raw=False, fetch=False, create=False, cache=None):
    return c.layout(
        *key.split("-"),
        raw or fetch or create,
        fetch,
        create,
        cache,
        gmin_pins=PINS,
        clocks=True,
    )


def verify(raw=False, fetch=False):
    table = recording.table()
    require(
        {k for k in c.COMBINATIONS if "slice" in k} == set(c.PINS)
        and set(PINS) <= set(c.COMBINATIONS),
        "wrong scope",
    )
    cache = {}
    data = {k: read(k, raw, fetch, cache=cache) for k in sorted(PINS)}
    sparse = {
        k: c.layout(*k.split("-"), raw or fetch, fetch, cache=cache, clocks=True)
        for k in c.PINS
    }
    all_jobs = [x["run"]["run"] for x in [*data.values(), *sparse.values()]]
    require(len(set(all_jobs)) == len(all_jobs), "reused solver run")
    matches = {k: delta(a, data[k]) for k, a in sparse.items() if k in data}
    results = {}
    for corner in c.sim.VIEWS:
        panels = {size: {} for size in joint.SIZES}
        controls = []
        for size, m in product(joint.SIZES, c.MODES):
            k = f"{corner}-{size}-{m}"
            require("joint-" + k in table, "unexpected combination")
            if k in data:
                panels[size][m] = data[k]
            if size == "slice" and (k not in matches or matches[k]["flags"]):
                controls.append(k)
        result = c.compare(corner, {}, panels)
        results[corner] = {
            "nominal_ps": result["input_ps"],
            "solver_controls_withheld": controls,
            "within_klu": result["groups"],
            "within_klu_agreement": result["closure"],
            "load_contrast": "withheld" if controls else result["closure"],
        }
    return {
        "schema": "sv-direct-gmin-control-1",
        "matrix": matrix.PLAN,
        "start": startup.PIN,
        "console": console.policy(),
        "physical": False,
        "approved": False,
        "evidence": joint.LABEL,
        "missing": sorted(set(c.COMBINATIONS) - data.keys()),
        "paired_controls": matches,
        "results": results,
        "records": {
            k: {
                "run": r["run"]["run"],
                "rows": r["rows"],
                "decision": r["score"],
                "checked_states": r["report"]["sensitivity"]["checked"],
                "grid": r["report"]["sensitivity"]["stable"],
                "timing": r["timing"],
                "terminal": r["terminal"],
            }
            for k, r in data.items()
        },
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--create", action="append", choices=c.COMBINATIONS)
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    if a.create:
        cache = {}
        for k in a.create:
            require(k not in PINS, "already pinned")
            read(k, True, a.fetch, True, cache)
        return
    summary = verify(a.raw, a.fetch)
    blob = formatted(summary)
    if a.record:
        require(PINS and (a.raw or a.fetch), "nothing to retain")
        with OUT.open("xb") as f:
            f.write(blob)
    if OUT.exists() or PINS:
        require(blob == OUT.read_bytes(), "different solver check")
    print(len(PINS), "admitted of", len(c.COMBINATIONS), "scheduled")
    for key, row in summary["paired_controls"].items():
        print(key, row)
    for key, row in summary["results"].items():
        print(key, row)


if __name__ == "__main__":
    main()
