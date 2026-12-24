"""Create the legal single-bit exchanges and matched A1 clamp experiments."""

import argparse
import hashlib
import json
from pathlib import Path

from bench.carrytile.targets import stimulus
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from ... import integrity
from .. import circuit, evidence, monitor, panel
from . import conditioned

HERE = Path(__file__).resolve().parent
FORECAST = HERE / "forecast.json"
PLAN = "0340f3fd73112c28da454fc0cc9866757eb69a9e65cb074dae9d4ab1d5c5425e"
LOCK = "e7e21135cf7e2b216ce53a956dff5a1d1f8317ac"
MODE = "carryfliptile"
SITE = "_1894_"
TAG = "sv-side-input-1"
JOBS = {"natural": "tt", "clamp": "tt", "typical": "tt", "fast": "ff", "slow": "ss"}
DIAG = {"byte": 0x0F0F0F0F, "modular": 0xE10F0F0F}
PINS = {
    "A1": "n2263",
    "A2": "n2264",
    "B1": "n2265",
    "B2": "n2266",
    "C1": "n2267",
    "Y": "n2268",
    "nor_A": "n2269",
    "nor_B": "n2270",
    "nor_Y": "n2271",
    "stored": "n2263",
}
SLOT = 1 << 29
FROZEN = "8ae968b439b35cbcf0ce00004f66db9811df16b2f4e19d2ed8e3300f08d17903"


def pair(group, name, level):
    require(
        group in JOBS and type(level) is int and level in (0, 1), "invalid pin setting"
    )
    if group in ("natural", "clamp"):
        k = 31
        base = DIAG[name]
    else:
        k = int(name)
        require(k in (31, 32) and str(k) == name, "unknown new case")
        block = hashlib.sha256(f"{TAG}/{JOBS[group]}/{k}".encode("ascii")).digest()
        base = int.from_bytes(block[:4], "little")
    a = base if group == "clamp" else (base & ~SLOT) | ((1 - level) << 29)
    q = a ^ ((1 << k) - 1)
    require(
        (a + q) % 2**32 == (1 << k) - 1 and (group == "clamp" or q >> 29 & 1 == level),
        "arithmetic invariant or polarity",
    )
    return k, a, q


def entries(group):
    names = DIAG if group in ("natural", "clamp") else ("31", "32")
    cases = {}
    for grid in ("coarse", "fine"):
        for name in names:
            for level in (0, 1):
                k, a, q = pair(group, name, level)
                cases[f"side-{group}-{name}-{level}-{grid}"] = {
                    "set": group,
                    "class": name,
                    "level": level,
                    "corner": JOBS[group],
                    "grid": grid,
                    "a": a,
                    "q": q,
                    "ones": k,
                }
    return cases


def verify_graph(net, cut):
    g, _ = circuit.complete_graph(net)
    require(
        g.kind[SITE] == conditioned.FIRST
        and g.kind["_1895_"] == conditioned.NEXT
        and g.kind["_2403_"] == conditioned.DFF,
        "unexpected cell",
    )
    require(
        g.pins[SITE]
        == {
            "A1": "net426",
            "A2": "_1001_",
            "B1": "_1043_",
            "B2": "net54",
            "C1": "_1044_",
            "Y": "_1045_",
        }
        and g.pins["_1895_"] == {"A": "net98", "B": "_1045_", "Y": "_0099_"}
        and g.pins["_2403_"]["D"] == "_0099_"
        and g.state[29] == "_2403_"
        and g.pins["hold426"] == {"A": g.pins["_2403_"]["Q"], "X": "net426"}
        and g.kind["hold426"] == "sg13cmos5l_dlygate4sd3_1",
        "logic at destination",
    )
    r = {k: cut.pin[SITE, k] for k in g.pins[SITE]}
    r.update({"nor_" + k: cut.pin["_1895_", k] for k in g.pins["_1895_"]})
    require(
        {**r, "stored": r["A1"]} == PINS and cut.targets[29] == "n2972", "voltage nodes"
    )
    require(
        {(cell, pin) for _, cell, pin, role, _ in cut.nets["net426"][2] if role == "I"}
        == {(SITE, "A1"), ("_1887_", "B")},
        "different receiver set",
    )
    at = sorted(cut.gates).index(SITE)
    require(
        at == 174
        and cut.logic[at]
        == "Xg174 n2268 n2263 n2264 n2265 n2266 n2267 rail 0 sg13cmos5l_a221oi_1",
        "subcircuit terminals",
    )


def parent():
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN
        and digest(panel.OUT.read_bytes()) == FROZEN,
        "different study",
    )
    first = evidence.load(MODE, "tt")
    require(
        digest(formatted(first)) == panel.BASE[MODE + "-tt"],
        "different base observations",
    )
    second = monitor.load(MODE, "tt")
    return {
        (name, grid): record["observations"][f"operands-{MODE}-tt-31-{key}-{grid}"]
        for name, key, record in (
            ("byte", "coupled", first),
            ("modular", "applied", second),
        )
        for grid in circuit.SOLVERS
    }


def replace(txt, left, right):
    require(txt.count(left) == 1, "nonunique deck entry")
    return txt.replace(left, right)


def source(cut, case, parents):
    c, k, grid = case["corner"], case["ones"], case["grid"]
    a, q, level = case["a"], case["q"], case["level"]
    ref, cols, info = circuit.configure(cut, c, k, "original", grid)
    settings, zero = circuit.sim.VIEWS[c][0], "0"
    lines = ref.splitlines(keepends=True)
    index = {
        line.split()[0]: i for i, line in enumerate(lines) if line.startswith("Vin")
    }
    changed = []
    for j, (net, node) in enumerate(sorted(cut.sources.items())):
        if net == "branch":
            continue
        pos = index[f"Vin{j}"]
        idx = cut.inputs[net][2]
        before = circuit.value(net, idx, info["a"], info["q"])
        final = circuit.value(net, idx, a, q)
        stem = f"Vin{j} {node} 0 "
        require(
            lines[pos] == stem + (settings if before else zero) + "\n", "parent source"
        )
        if before != final:
            require(
                idx is not None and idx in (*range(64), *range(256, 288)),
                "control changed",
            )
            lines[pos] = stem + (settings if final else zero) + "\n"
            changed.append(idx)
    want = sorted(i + o for i in range(32) if a >> i & 1 for o in (0, 32, 256))
    require(sorted(changed) == want, "source mask")
    group, name = case["set"], case["class"]
    parent_key = ""
    if group in ("natural", "clamp") and a == DIAG[name]:
        kind = "coupled" if name == "byte" else "applied"
        lines[0] = f"Silicon Verdict branch transfer {MODE} tt 31 {kind} {grid}\n"
        parent_key = digest("".join(lines).encode())
        require(
            parent_key == parents[name, grid]["input_sha256"],
            "different diagonal input",
        )
    else:
        lines[0] = f"Silicon Verdict side {group} {name} {level} {grid}\n"
    deck = "".join(lines)
    pins = PINS.copy()
    if group == "clamp":
        require(
            parent_key
            and "vforced" not in deck.lower()
            and "nforced" not in deck.lower(),
            "clamp collision",
        )
        gate = cut.logic[174]
        forced = gate.replace(" n2263 ", " nforced ")
        supply = "Vforced nforced 0 " + (settings if level else zero)
        deck = replace(deck, gate + "\n", forced + "\n" + supply + "\n")
        require(
            replace(deck, forced + "\n" + supply + "\n", gate + "\n") == "".join(lines),
            "changed external network",
        )
        pins["A1"] = "nforced"
    # Duplicating a node twice in wrdata can be collapsed by the simulator.
    # The physical A1 and stored pin coincide in the natural experiments.
    columns = list(pins) if group == "clamp" else list(pins)[:-1]
    probes = "wrdata taps.dat " + " ".join(f"v({pins[p]})" for p in columns)
    deck = replace(
        deck, "echo SV_TRANSIENT_COMPLETE", probes + "\necho SV_TRANSIENT_COMPLETE"
    )
    return (
        deck,
        cols,
        {
            **info,
            "a": a,
            "q": q,
            "variant": "side",
            "case": case,
            "taps": columns,
            "parent": parent_key,
            "placement": MODE,
            "plan_side": PLAN,
            "registered_side": LOCK,
        },
    )


def setup(fetch=False):
    parents = parent()
    verify(fetch)
    batch = circuit.files(MODE, fetch)
    cut = circuit.Cut(MODE, batch)
    verify_graph(batch[1], cut)
    return cut, parents


def prepare(group, cut, parents):
    return {tag: source(cut, case, parents) for tag, case in entries(group).items()}


def empirical(corner):
    obs = panel.load(MODE, corner)
    shifts = []
    for k in (31, 32):

        def at(name, k=k):
            return obs[k, name, "fine"]["summary"]["endpoints"]["29"]["last_delay_fs"]

        shifts.append(at("applied") - at("coupled"))
    return shifts


def compute(fetch=False):
    cut, parents = setup(fetch)
    overlap = {stimulus.operands(i, p) for i in range(792) for p in stimulus.POLICIES}
    predictions = {}
    for c in ("tt", "ff", "ss"):
        tab = conditioned.lookup(cut, c)
        old = empirical(c)
        predictions[c] = {
            "delta_fs": {
                "constant": 0,
                "prior": sum(old) / 2,
                "liberty": tab["difference_fs"],
            },
            "known_fs": old,
            "lookup": tab,
        }
    records = {}
    for group in JOBS:
        cases = entries(group)
        jobs = prepare(group, cut, parents)
        for tag, (deck, _, info) in jobs.items():
            row = cases[tag]
            records[tag] = {
                **row,
                "overlap": (row["a"], row["q"]) in overlap,
                "input_sha256": digest(deck.encode()),
                "diagonal": info["parent"],
            }
    require(
        len({v["input_sha256"] for v in records.values()}) == len(records) == 40,
        "nonunique input",
    )
    return {
        **evidence.FLAGS,
        "schema": "sv-pin-forecast-1",
        "registration": LOCK,
        "plan": PLAN,
        "prior": FROZEN,
        "pilot": integrity.PILOT,
        "cases": records,
        "predictions": predictions,
    }


def load():
    buf = FORECAST.read_bytes()
    doc = json.loads(buf)
    require(
        buf == formatted(doc) and doc["plan"] == PLAN and doc["registration"] == LOCK,
        "forecast mismatch",
    )
    return doc


def check_group(group, jobs):
    frozen = load()["cases"]
    require(set(jobs) == set(entries(group)), "missing simulation")
    for tag, (body, _, meta) in jobs.items():
        want = frozen[tag]
        require(
            digest(body.encode()) == want["input_sha256"]
            and {k: want[k] for k in meta["case"]} == meta["case"]
            and want["diagonal"] == meta["parent"],
            "simulation changed",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    response = compute(args.fetch)
    if args.record:
        with FORECAST.open("xb") as out:
            out.write(formatted(response))
    require(load() == response, "different forecast")
    for c, row in response["predictions"].items():
        print(c, row["delta_fs"])
    print("Frozen", len(response["cases"]), digest(formatted(response)))
