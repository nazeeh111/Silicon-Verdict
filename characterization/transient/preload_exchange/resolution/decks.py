"""Build the precommitted 31-bit slow-view load and integration sensitivity panel."""

import argparse
from collections import Counter
from decimal import Decimal as D
from pathlib import Path

from bench.carrytile import protocol
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from ... import integrity
from ... import reduce as rc
from .. import circuit, evidence, monitor, retained

ROOT = Path(__file__).resolve().parent
PLAN = "197756466e89974dc0f745e9f84150e8353dba2c748a932b7182e201c6416100"
REGISTERED = "65da76aeb74d638c39eed14c3089d61e17dab1f1"
MODE, CORNER, K = "carryfliptile", "ss", 31
GRIDS = {"one": ("1", "1.25e-5"), "half": ("0.5", "3.125e-6")}
LOADS = {"light": "0.8", "nominal": "1", "heavy": "1.2"}
POLICIES = ("original", "applied")
PAIRS = {"fixed": (61, 31), "slow": (61, 30)}
PRIOR = {
    "original": "79799bc13e6bc57ad43408a5ee9155099cbb95d5da626c4c8b504386d0825803",
    "applied": "ebeb86805801e6efac519600315ce3767806f040d77cec52b85b42d517fdcac3",
}


def cases(name):
    require(name in LOADS, "unknown boundary intervention")
    return {
        f"resolution-{name}-{variant}-{grid}": (K, variant, grid)
        for grid in GRIDS
        for variant in POLICIES
    }


def reference():
    require(digest((ROOT / "plan.md").read_bytes()) == PLAN, "changed registration")
    fixed = evidence.assignment(MODE)["cases"]["253"]
    slow = protocol.estimates(MODE, CORNER, [253])["cases"]["253"]
    for label, rec in (("fixed", fixed), ("slow", slow)):
        pins = {
            l["method"]: 32 * l["lane"] + l["target_bits"][0]
            for l in rec["lanes"]
            if len(l["target_bits"]) == 1
        }
        require(
            (pins["default"], pins["neural"]) == PAIRS[label], "destination selection"
        )
    require(slow["gap_fs"] == 13756 and slow["ordinal"] == 0, "changed slow estimate")
    known = {}
    for policy, reader in zip(POLICIES, (evidence, monitor), strict=True):
        parent = reader.load(MODE, CORNER)
        require(digest(formatted(parent)) == PRIOR[policy], "changed parent simulation")
        trace = parent["observations"][f"operands-{MODE}-{CORNER}-31-{policy}-fine"]
        known[policy] = trace["input_sha256"]
    return known


def capacitors(cut):
    """Independently enumerate (terminal, pF) pairs from the two cut sets."""
    out = {"omitted_pin": Counter(), "cut_to_ground": Counter()}
    for wire in cut.kept:
        for node, inst, pin, role, model in cut.nets[wire][2]:
            if inst is not None and inst not in cut.gates:
                require(role == "I", "unmodeled driver")
                cap = rc.load(CORNER, model, pin)
                if cap > 0:
                    out["omitted_pin"][cut.node[node], cap] += 1
    for a, b, cap in cut.coupling:
        if (a in cut.node) != (b in cut.node) and D(cap) > 0:
            kept = a if a in cut.node else b
            out["cut_to_ground"][cut.node[kept], D(cap)] += 1
    return out


def audit(before, after, scale, parts, old, new):
    """All other lines, including internal coupling and ground loads, must be identical."""
    scale = D(scale)
    require(
        new == {**old, "cap_pf": new["cap_pf"], "boundary_scale": str(scale)},
        "different circuit",
    )
    totals = {key: D(value) for key, value in old["cap_pf"].items()}
    for group, items in parts.items():
        require(
            items.total() == old["counts"][group] and items.total() > 0,
            "component count",
        )
        require(
            sum(cap * n for (_, cap), n in items.items()) == totals[group],
            "wrong original capacitance",
        )
        totals[group] *= scale
    require(
        totals == {k: D(v) for k, v in new["cap_pf"].items()},
        "scaled capacitance totals",
    )
    found = Counter()
    for a, b in zip(before.splitlines(), after.splitlines(), strict=True):
        if a == b:
            continue
        first, second = a.split(), b.split()
        require(
            len(first) == len(second) == 4
            and first[:3] == second[:3]
            and first[0].startswith("C")
            and first[2] == "0"
            and first[3].endswith("p")
            and second[3].endswith("p"),
            "rewired boundary",
        )
        value = D(first[3][:-1])
        require(D(second[3][:-1]) == scale * value, "incorrect scale factor")
        found[first[1], value] += 1
    want = parts["omitted_pin"] + parts["cut_to_ground"] if scale != 1 else Counter()
    require(found == want, "changed component outside the two cut sets")


def change(text, src, dst):
    require(text.count(src) == 1, "unexpected reference deck")
    return text.replace(src, dst)


def prepare(name, fetch=False):
    tasks = cases(name)
    prior = reference()
    verify(fetch)
    cut = circuit.Cut(MODE, circuit.files(MODE, fetch))
    body, base = cut.wires(CORNER)
    scale = LOADS[name]
    varied, stats = rc.Circuit.wires(cut, CORNER, scale)
    audit(body, varied, scale, capacitors(cut), base, stats)
    parents = {
        "original": circuit.configure(cut, CORNER, K, "original", "fine"),
        "applied": retained.variant(cut, CORNER, K, "fine"),
    }
    jobs = {}
    for tag, (_, policy, grid) in tasks.items():
        deck, cols, settings = parents[policy]
        require(
            digest(deck.encode()) == prior[policy] and settings["schematic"] == base,
            "different original deck",
        )
        parent_header = deck.splitlines()[0]
        step, tol = GRIDS[grid]
        deck = change(deck, parent_header, "Silicon Verdict " + tag)
        deck = change(deck, body, varied)
        deck = change(deck, "reltol=5e-5 ", "reltol=" + tol + " ")
        deck = change(deck, "tran 2p 25000p 0 2p", f"tran {step}p 25000p 0 {step}p")
        jobs[tag] = (
            deck,
            cols,
            {
                **settings,
                "schematic": stats,
                "solver": grid,
                "parent_input": prior[policy],
                "sensitivity_plan": PLAN,
                "sensitivity_registration": REGISTERED,
            },
        )
    require(len({digest(x[0].encode()) for x in jobs.values()}) == 4, "nonunique decks")
    return jobs


def request(name, hashes):
    require(set(hashes) == set(cases(name)), "request coverage")
    return {
        **evidence.FLAGS,
        "schema": "sv-resolution-decks-1",
        "load": name,
        "mode": MODE,
        "corner": CORNER,
        "scale": LOADS[name],
        "registration": REGISTERED,
        "plan": PLAN,
        "controls": PRIOR,
        "pilot": integrity.PILOT,
        "decks": hashes,
        "tools": {key: integrity.VERSIONS[key] for key in integrity.CODE},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    for name in LOADS:
        jobs = prepare(name, args.fetch)
        for tag, (deck, _, meta) in jobs.items():
            print(tag, digest(deck.encode()), meta["schematic"]["cap_pf"], flush=True)
