"""Compare frozen logical translations with fresh native intervention tables."""

import argparse
import json
from collections import Counter
from pathlib import Path

from .....check import MODES, formatted, need, sha
from .. import columns, guards, hosts, model, native, record, score, sequence, synthesis
from . import check, match

PREDICTION = "ecb270b3d413dbf940dbff93b643fd58837a2cae"
SITE_MAP = "c587b9085d81abc61f490b7237df07604ed47b3f"
FIFTH = (*guards.FIRST, 266)


def translate(pair, perm):
    a, b = pair
    if b:
        return tuple(sorted((perm[a], perm[b])))
    return perm[a], 0


def coordinates(mode):
    first, second, cert = check.read(mode)
    proof = check.verify(first, second, cert)
    sources = match.inputs(mode)
    graphs = [
        match.Graph(mode, f, origin)
        for f, origin in zip(sources, ("macos", "linux"), strict=True)
    ]
    mapping = cert["mapping"]
    old, new = graphs
    perm = cert["perm"]
    groups = {}
    for name in ("LUT", "CLK", "BURST", "arithmetic", "shared"):

        def cells(g, name=name):
            if name == "LUT":
                return {q: gate.site for q, gate in g.net.gates.items()}
            if name == "shared":
                return {r["q"]: tuple(r["location"][1:]) for r in g.panel}
            if name == "arithmetic":
                return {r["q"]: g.net.regs[r["q"]].site for r in g.index}
            return {q: r.site for q, r in g.net.regs.items() if r.clock == name}

        left, right = map(cells, graphs)
        need(set(right) == {mapping[q] for q in left}, "changed primitive class")
        same = sum(right[mapping[q]] == coords for q, coords in left.items())
        overlap = len(set(left.values()) & set(right.values()))
        groups[name] = {
            "count": len(left),
            "same_owner": same,
            "same_location_occupied": overlap,
        }
    at = {tuple(r["location"]): k for k, r in enumerate(new.panel, 1)}
    rows = [
        {
            "macos": j,
            "linux": perm[j],
            "macos_cell": e["location"][1:],
            "linux_cell": new.panel[perm[j] - 1]["location"][1:],
            "linux_at_macos_cell": at.get(tuple(e["location"])),
            "addresses": e["addresses"],
        }
        for j, e in enumerate(old.panel, 1)
    ]
    need(
        all(
            old.panel[j - 1]["addresses"] == new.panel[perm[j] - 1]["addresses"]
            for j in range(1, len(perm))
        ),
        "fanout address",
    )
    return perm, {
        "verified": proof,
        "layout": groups,
        "wire_names_equal": sum(k == v for k, v in mapping.items()),
        "passive_serial_equal": sources[0]["serial.bin"] == sources[1]["serial.bin"],
        "sites": rows,
    }


def table(mode, folder, origin):
    # Rebind each passive experiment, replay the SAT records, check every
    # column with bit-sliced evaluation, and regenerate the strategy scores.
    manifest = record.verify(mode, folder, origin=origin)
    packet = record.read((folder / "experiment.tar.gz").read_bytes())
    if origin == "linux":
        raw = match.inputs(mode)[1]
        need(all(packet[k] == v for k, v in raw.items()), "unregistered observation")
    header = json.loads((folder / "index.json").read_bytes())
    fields = columns.archive.expand(
        (folder / "columns.bin.gz").read_bytes(), header["columns"]
    )
    rows = {(a, b): tuple(fields[k] for k in ids) for a, b, *ids in header["rows"]}
    need(list(rows) == model.population(len(header["sites"])), "incomplete label list")
    groups = {}
    for key, v in rows.items():
        groups.setdefault(v[:8], []).append(key)
    strategies = score.evaluate(mode, list(groups), list(groups.values()))
    need(
        formatted(strategies) == (folder / "score.json").read_bytes(),
        "new transfer calculation",
    )
    summaries = {k: v["at_budget"] for k, v in strategies["strategies"].items()}
    return (
        rows,
        groups,
        summaries,
        {
            "classes": len(groups),
            "labels": len(rows),
            "ten_field_classes": len(set(rows.values())),
            "multiplicity_histogram": {
                str(k): n for k, n in sorted(Counter(map(len, groups.values())).items())
            },
            "image": manifest["image"],
            "logic": manifest["logic"],
            "wire": manifest["members"]["serial.bin"],
            "raw": header["receipt"]["outputs"]["samples.bin"],
            "timing": manifest["timing"],
        },
    )


def check_labels(before, after, perm):
    need({translate(pair, perm) for pair in before} == set(after), "label coverage")
    reports = {}
    for kind, size in (("healthy", 0), ("single", 1), ("pair", 2)):
        pairs = [p for p in before if sum(bool(i) for i in p) == size]
        direct = [p for p in pairs if before[p] == after[p]]
        renumbered = [p for p in pairs if translate(p, perm) != p]
        success = [p for p in pairs if before[p] == after[translate(p, perm)]]
        reports[kind] = {
            "labels": len(pairs),
            "different_index": len(renumbered),
            "equal_without_translation": len(direct),
            "coincident_equal": len(set(renumbered) & set(direct)),
            "equal_with_translation": len(success),
            "first_discrepancy": next(
                (list(p) for p in pairs if p not in success), None
            ),
        }
    return reports


class Calibrated(sequence.Dictionary):
    def __init__(self, groups):
        self.codes = [
            tuple(sequence.observed(row, x) for x in sequence.INPUTS) for row in groups
        ]
        self.groups = list(groups.values())
        self.decisions = sequence.table(row[:6] for row in self.codes)
        self.loss = [
            sequence.table(sequence.skip(row[:8], k) for row in self.codes)
            for k in range(8)
        ]
        self.wrong = [
            sequence.table(sequence.skip(row, k) for row in self.codes)
            for k in range(12)
        ]


def test_sequence(mode, groups):
    ref = json.loads((synthesis.HERE / "sequence.json").read_bytes())
    need(
        list(sequence.INPUTS) == ref["inputs"]
        and sha(sequence.schedule()) == ref["schedule_sha256"],
        "changed order",
    )
    result = sequence.cases(Calibrated(groups))
    wanted = ref["results"]["remap" if mode == "four" else "remap_exchange"]
    same = all(
        result[k] == wanted[k]
        for k in ("distances", "healthy_distances", "classes", "labels")
    )
    minimum = [next(j for j, n in enumerate(row) if n) for row in result["distances"]]
    healthy = [
        next(j for j, n in enumerate(row) if n) for row in result["healthy_distances"]
    ]
    return {
        "histograms_equal": same,
        "minimum_distance": minimum,
        "minimum_healthy_distance": healthy,
        "trials": result["trials"],
    }


def cross(mode, folder):
    perm, structure = coordinates(mode)
    a, base, old, original = table(mode, record.BASE / mode, "macos")
    b, groups, new, reroute = table(mode, folder, "linux")
    need(len(a) == len(b), "different label inventory")
    # Equality of tuples of byte strings visits the entire functions and
    # preserves multiplicity. No digest comparison decides equality.
    arithmetic_equal = Counter(c[:8] for c in a.values()) == Counter(
        c[:8] for c in b.values()
    )
    ten_equal = Counter(a.values()) == Counter(b.values())
    agreement = check_labels(a, b, perm)
    complete = all(
        row["equal_with_translation"] == row["labels"] for row in agreement.values()
    )
    need(
        sum(len(t) for row in a.values() for t in row) == len(a) * 655360,
        "return sizes",
    )
    group_mapping = all(
        {translate(key, perm) for key in labels} == set(groups.get(sig, ()))
        for sig, labels in base.items()
    )
    challenged, masks = guards.identify(list(b.items()))
    recorded = json.loads(guards.OUTPUT.read_bytes())["images"][mode]["challengers"]
    expected = sorted(translate(tuple(c["pair"]), perm) for c in recorded)
    observed = sorted(tuple(c["pair"]) for c in challenged["challengers"])
    probes = []
    for pair in expected:
        same = [guards.at(b[pair], x) == guards.at(b[0, 0], x) for x in FIFTH]
        probes.append(
            {
                "pair": list(pair),
                "same_ten": same,
                "fifth": guards.at(b[pair], 266).hex(),
            }
        )
    results = {
        "mode": mode,
        "macos": original,
        "linux": reroute,
        "structure": structure,
        "arithmetic_inventory": arithmetic_equal,
        "ten_field_inventory": ten_equal,
        "translated_aliases": group_mapping,
        "translated_rows": agreement,
        "all_ten_agree": complete,
        "bytes": len(a) * 655360,
        "label_weight_and_class_scores": {k: old[k] == new[k] for k in old},
        "budgets_compared": sum(len(v) for v in old.values()),
        "challenges_translated": expected == observed,
        "challengers": challenged["challengers"],
        "minimum_extra": guards.minimum(masks),
        "same_at_fifth": probes,
        "sequence": test_sequence(mode, groups),
    }
    return results


def study(root):
    result = {mode: cross(mode, root / mode) for mode in MODES}
    passed = all(
        d["all_ten_agree"]
        and d["ten_field_inventory"]
        and d["arithmetic_inventory"]
        and d["translated_aliases"]
        and d["challenges_translated"]
        and all(p["same_ten"] == [True] * 4 + [False] for p in d["same_at_fifth"])
        and d["sequence"]["histograms_equal"]
        and all(d["label_weight_and_class_scores"].values())
        for d in result.values()
    )
    return {
        "host_plan": hosts.PLAN,
        "matching_plan": SITE_MAP,
        "prediction": PREDICTION,
        "observations": native.FIRST,
        "images": result,
        "predictions_hold": passed,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=native.ROOT)
    parser.add_argument("--record", action="store_true")
    opt = parser.parse_args()
    results = study(opt.root)
    name = "comparison.json"
    raw = formatted(results)
    if opt.record:
        synthesis.put(match.HERE, name, raw)
    need(raw == (match.HERE / name).read_bytes(), "changed cross-platform comparison")
    for mode, d in results["images"].items():
        print(
            mode,
            d["bytes"],
            "bytes, translated",
            d["all_ten_agree"],
            "unchanged inventory",
            d["ten_field_inventory"],
        )
        for key, line in d["translated_rows"].items():
            print(key, line)
    print("Claims met", results["predictions_hold"], sha(raw), "Digital only. HOLD.")
