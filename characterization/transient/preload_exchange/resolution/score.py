"""Apply the signed sample-interval rule to both registered endpoint pairs."""

import argparse
import csv
import io
from decimal import Decimal as D

from manufacturing.records import digest, formatted, require

from .. import evidence, followup, monitor
from . import decision, decks, restart

RESULT = decks.ROOT / "results.json"
CSV = decks.ROOT / "intervals.csv"
# Nominal values from the 1 ps input files. The reconstruction checks each
# occurrence in both capacitor families, as well as the unvaried parasitics.
CAPS = {"cut_to_ground": (3167, "1.02034426296"), "omitted_pin": (699, "1.85491996")}


def loads(group, raw=False, fetch=False):
    scale = D(decks.LOADS[group])
    out = {
        k: {"n": n, "pF": str((D(v) * scale).normalize())} for k, (n, v) in CAPS.items()
    }
    if raw:
        for _, _, record in decks.prepare(group, fetch).values():
            stats = record["schematic"]
            require(
                stats["boundary_scale"] == str(scale)
                and all(
                    stats["counts"][k] == v["n"] and D(stats["cap_pf"][k]) == D(v["pF"])
                    for k, v in out.items()
                ),
                "load reconstruction",
            )
    return out


def table(tr):
    result = {}
    ref = tr["summary"]["trigger_fs"]
    for bit, entry in tr["summary"]["endpoints"].items():
        lo, hi = tr["brackets_fs"][bit][-1]
        result[bit] = {
            "last_fs": entry["last_delay_fs"],
            "samples_fs": [lo - ref, hi - ref],
            "crossings": len(entry["directions"]),
        }
    return result


def shift(a, b):
    lo, hi = a["samples_fs"]
    x, y = b["samples_fs"]
    return {"change_fs": a["last_fs"] - b["last_fs"], "samples_fs": [lo - y, hi - x]}


def block(group, doc):
    require(group == doc["set"], "incorrect load")
    cases = decks.cases(group)
    obs = doc["observations"]
    require(set(obs) == set(cases), "incomplete numerical panel")
    first = restart.original(group)
    resume = restart.request(group)
    require(
        first["receipt"]["pin"] == doc["interrupted"]
        and doc["receipt"]["manifest"]["conclusion"] == "success",
        "interruption provenance",
    )
    waves = {(policy, grid): obs[tag] for tag, (_, policy, grid) in cases.items()}
    endpoints = {
        p: {s: table(waves[p, s]) for s in decks.GRIDS} for p in decks.POLICIES
    }
    diffs = {}
    contrasts = {}
    for grid in decks.GRIDS:
        base, trial = (endpoints[p][grid] for p in decks.POLICIES)
        diffs[grid] = {k: shift(trial[k], base[k]) for k in base}
    for label, pair in decks.PAIRS.items():
        values = {}
        for policy in decks.POLICIES:
            gaps = {s: decision.contrast(waves[policy, s], pair) for s in decks.GRIDS}
            values[policy] = {
                **gaps,
                "rule": decision.resolve(gaps["one"], gaps["half"]),
            }
        change = {
            s: values["applied"][s]["gap_fs"] - values["original"][s]["gap_fs"]
            for s in decks.GRIDS
        }
        for s, dx in change.items():
            a, b = pair
            require(
                dx == diffs[s][str(a)]["change_fs"] - diffs[s][str(b)]["change_fs"],
                "paired arithmetic",
            )
        contrasts[label] = {**values, "gap_change_fs": change}
    return {
        "retained": digest(formatted(doc)),
        "initial_run": doc["interrupted"]["run"],
        "recovery_run": doc["receipt"]["pin"]["run"],
        "repeated": sorted(resume["decks"]),
        "scale": decks.LOADS[group],
        "time_rows": sum(t["summary"]["rows"] for t in obs.values()),
        "fallbacks": sum(bool(t["solver_messages"]) for t in obs.values()),
        "endpoints": endpoints,
        "modular_minus_original": diffs,
        "contrasts": contrasts,
    }


def summary(raw=False, fetch=False):
    require(not fetch or raw, "use --raw with --fetch")
    decks.reference()
    prior = {}
    for p, loader in zip(decks.POLICIES, (evidence, monitor), strict=True):
        parent = loader.load(decks.MODE, decks.CORNER)
        w = parent["observations"][
            f"operands-{decks.MODE}-{decks.CORNER}-{decks.K}-{p}-fine"
        ]
        prior[p] = {
            name: decision.contrast(w, pair) for name, pair in decks.PAIRS.items()
        }
    rows = {}
    for g in decks.LOADS:
        item = followup.read(g, raw=raw, fetch=fetch)
        rows[g] = {**block(g, item), "capacitors": loads(g, raw)}
    orders = {}
    for label in decks.PAIRS:
        orders[label] = {}
        for policy in decks.POLICIES:
            items = [row["contrasts"][label][policy] for row in rows.values()]
            signs = [e["rule"]["sign"] for e in items]
            orders[label][policy] = {
                "outcome": decision.classify(signs),
                "signs": dict(zip(decks.LOADS, signs, strict=True)),
            }
    return {
        **evidence.FLAGS,
        "schema": "sv-branch-loads-1",
        "selection": decks.REGISTERED,
        "plan": decks.PLAN,
        "pairs": decks.PAIRS,
        "prior": prior,
        "load_groups": rows,
        "order": orders,
    }


def export(report):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "load",
            "scale",
            "step_ps",
            "physical_bit",
            "original_fs",
            "original_lo_fs",
            "original_hi_fs",
            "modular_fs",
            "modular_lo_fs",
            "modular_hi_fs",
            "change_fs",
            "change_lo_fs",
            "change_hi_fs",
        ]
    )
    for name, row in report["load_groups"].items():
        for s, (dt, _) in decks.GRIDS.items():
            a, b = [row["endpoints"][p][s] for p in decks.POLICIES]
            for bit in sorted(a):
                dx = row["modular_minus_original"][s][bit]
                writer.writerow(
                    [
                        name,
                        row["scale"],
                        dt,
                        bit,
                        a[bit]["last_fs"],
                        *a[bit]["samples_fs"],
                        b[bit]["last_fs"],
                        *b[bit]["samples_fs"],
                        dx["change_fs"],
                        *dx["samples_fs"],
                    ]
                )
    return buf.getvalue().encode()


def check(raw=False, fetch=False, save=False):
    doc = summary(raw, fetch)
    data = {RESULT: formatted(doc), CSV: export(doc)}
    if save:
        require(not any(p.exists() for p in data), "existing analysis")
        for p, s in data.items():
            with p.open("xb") as f:
                f.write(s)
    require(all(p.read_bytes() == s for p, s in data.items()), "load result drift")
    return doc


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--raw", action="store_true")
    cmd.add_argument("--fetch", action="store_true")
    cmd.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = cmd.parse_args()
    doc = check(args.raw, args.fetch, args.record)
    for g, b in doc["load_groups"].items():
        print(
            g,
            b["time_rows"],
            b["fallbacks"],
            "fallbacks",
            len(b["repeated"]),
            "recovered",
        )
        for k, item in b["contrasts"].items():
            for p in decks.POLICIES:
                x = item[p]
                print(
                    k,
                    p,
                    x["one"]["gap_fs"],
                    x["half"]["gap_fs"],
                    x["half"]["bracket_fs"],
                    x["rule"],
                )
    print(doc["order"])
    print("Reduced branch model. HOLD", digest(formatted(doc)))
