"""Compare a matched solver pair and withhold incomplete load contrasts."""

import argparse
from itertools import product

from manufacturing.records import formatted, require

from . import audit, console, joint, matrix, recording, startup
from . import composite as c

PINS = {
    "ff-bank-guard": (
        "2ba5b98707da5ecb599cfe809bc0af5457fd1b54b64718a24b855f88659aa0bf",
        "3a0782868d05abe6d02798a902c380fa7c07cd7614a155f611e3b922541cf39e",
    ),
    "ff-bank-probe": (
        "23ffa884caebe4f16745821b375ecfe2461c107bc30ac650e10eaaee83cfc832",
        "7e008733a0bb26d71fd479f42cb8687d2d25ff9c6cbb93aac566f8ca30226991",
    ),
    "ff-bank-refined": (
        "2d7a5f026084be77010fc83a12b258d1953f5b2e410b89801874228a095611dd",
        "28096d2795d2492257c517fa3e0740c8ccbe90b8084806c831d33444b4b699d9",
    ),
    "ff-slice-guard": (
        "f741447d0f87ba8cc4a2420dcec86c5606410960b07857f45e04f13e44aa5892",
        "dee54ab36e5317a8c6d70fc159c09ee31cbb096720a5998e3d0131d6b9b42cc3",
    ),
    "ff-slice-probe": (
        "68f212305c0955872802e9dbdc7bef68add15f5c934eea61b3fc120ad534641d",
        "17314ac6300c930e0545d16565ec5c7a8046d0eadcc7c90649b3dc2efeb252c5",
    ),
    "ff-slice-refined": (
        "269a641d4b862da4d3dd0c5bfb3296bc82e400a89c2455821d091fe014beb566",
        "75dc43327bb6a1945dc5cd7cdc955889c762c49475db06305556931d48fbccc7",
    ),
    "ss-bank-guard": (
        "312ae39ee16ad0e0c3120ca0f21343f1d5631220911583c83a0eb68896033bf6",
        "5110a59b3d7e79a2554cd73d0dc2590ac90aecf4a8e09e9d9cfa175b9ab7a9ed",
    ),
    "ss-bank-probe": (
        "35becfdac54ab50dae2dcdc93024cf4789499fe09c49137e2ef54571456fc77c",
        "b4ef6d1b75635911fd8a6b82de9237fdf004214e9ea2071fe1aa354448588c9d",
    ),
    "ss-bank-refined": (
        "8da724ea1870752463ca98253c9d0768baece8808b824a9dfb69bd44431662da",
        "eb30973af65b6a460c8b3e8e2435319834364e5a52adc72a26bb48398e9605f6",
    ),
    "ss-slice-guard": (
        "69c586993d21a97adcac295074247b8e680c0f3957c903f934e495a68deb0c2e",
        "c0ec5dddb4578ed03d01264f74d2322ec392dab5ba03c783363e673275de51bf",
    ),
    "ss-slice-probe": (
        "e641e32cd32cf7c89aa12e3304cc2931b277bd86bf01d420a9fe37bda05740f8",
        "b0b8f35bc480cfe27b45ffc54e7410430dffc43cd0680d6fa2a5c93a637c1a88",
    ),
    "ss-slice-refined": (
        "29ff2301b4b0a2be3e1301d7463f65d0f7a26da7774289697c24a12649c7fe09",
        "385aeb13059802cfd994db52d4c137912243df7cc5f3790ae00d8e7c22d02b90",
    ),
    "tt-bank-guard": (
        "c6011e2ee7968569014e1e55d5a66ca0e4938102e510ca609ebed364fa4d1477",
        "3adf17dee5b16a67d3890dc985a35ed2b17556c828dd18482d6cc412ee96a736",
    ),
    "tt-bank-probe": (
        "2f13f9c8ddcd6372f1c589fdbdb8288d4c0ca48cbd64a7d63e06247761dcc25d",
        "dba23fbbe114e1e7cf7059d8de9ae66b8334795400da00722699816feb466d08",
    ),
    "tt-bank-refined": (
        "60bfda2be025a8e69b90eebdad437e004a60959f50b0bc91132b63e5be42118b",
        "4f0001bfb68a3dc6de50d03c3e30f3b7c34e8280ae571df8ae23d62005584651",
    ),
    "tt-slice-guard": (
        "74d6d35be5041fed75188f9c20fc6e1ed8f4f5d8f428410998f1fe2059edbd54",
        "f7aa0a5590406ce144b1f1eeba30e95a7587320bf01920f522e768378eeb912e",
    ),
    "tt-slice-probe": (
        "c5c02328b0624c6a739e4f587bf90bc6fc986076907e2f690e6fd62c1f43ebb6",
        "b8b0a241319b0dbe8e950ed208859071c320711463470630ceb3087870d6142b",
    ),
    "tt-slice-refined": (
        "596a696c890bb1869c7221b77cffd790ba5a950d7f042cebcbfdbe3e8bfdbdfa",
        "5daf624a717a04321a6c807eb1355fac7ac4087c63f91090e483425849235960",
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
