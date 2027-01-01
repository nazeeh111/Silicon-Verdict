"""Freeze mapped designs before the live queue. Replay logic with no router."""

import argparse
import re
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "rtl")]

import catalog as cat
import decision
import formal
import held
import prepare
import proof
import switch
import verify

need = cat.need
FROZEN = HERE / "queue.json"
OBLIGATIONS = HERE / "switch.json.z"
INFO = "35753dc55d65a78591fdd767e1cea95c94cc52020c7d5377e85e4084ef9ecf50"


def ordered():
    reserve, phase = switch.sets()
    return [("reserve", pair) for pair in reserve] + [("phase", pair) for pair in phase]


def settings(name, order, seeds, policy, maps, tools, origin):
    need(all(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,38}", m) for m in order), "name")
    return {
        "task": name,
        "order": list(order),
        "seeds": list(seeds),
        "policy": policy.fields(),
        "map": maps,
        "pins": cat.digest(cat.pins()),
        "device": "iCE40 UP5K SG48",
        "command": "nextpnr-ice40",
        "clock_mhz": 12,
        "threads": 1,
        "version": tools["nextpnr-ice40"],
        "origin": origin,
    }


def tables(snapshot):
    plans = {}
    for group, pair in ordered():
        source = snapshot[group][pair]
        if group == "reserve":
            mapping = {m: row["map"] for m, row in source.items()}
        else:
            mapping = {m: row["map_sha256"] for m, row in source["designs"].items()}
        name = group + "-" + pair
        plans[name] = settings(
            name,
            cat.FILTERS,
            cat.SEEDS,
            decision.DEFAULT,
            mapping,
            snapshot["tools"],
            cat.digest(cat.encode(source)),
        )
    return plans


def collect(base, old):
    need(
        not list(base.rglob("*.sdf")) and not list(base.rglob("timing.json")),
        "place and route already seen",
    )
    tasks = switch.sets()[1]
    tools, _ = prepare.tools()
    prev = cat.readback.public_file("frozen.json")
    need(prev["freeze"]["complex"]["plan"]["tools"] == tools, "different tools")
    rows = {}
    obligations = {}
    totals = {}
    for task in tasks:
        source = base / task
        target = source / "maps"
        doc = prepare.confirm(target)
        need(
            doc["plan"]["tools"] == tools and doc["plan"]["order"] == list(cat.FILTERS),
            "order or version",
        )
        rows[task] = doc
        outcomes = switch.truth(task, base)
        totals[task] = outcomes
        bundle = {}
        for name in cat.FILTERS:
            folder = target / name
            expected = switch.source(task, name).encode("ascii")
            need(prepare.read(folder / "source.sv") == expected, "source substitution")
            row = doc["designs"][name]
            entry = {"graph": prepare.trim(prepare.manifest(folder / "map.json"))}
            for stage, key in [
                ("compare", "source_proof"),
                ("mapped_check", "mapped_proof"),
            ]:
                aig = prepare.read(folder / (stage + ".aag"))
                need(cat.digest(aig) == row[key]["aig_sha256"], "changed miter")
                entry[stage] = held.portable(aig)
            bundle[name] = entry
        obligations[task] = bundle
    body = {
        "protocol": switch.PLAN,
        "rule": switch.HASH,
        "details": INFO,
        "reserve": switch.old(old),
        "phase": rows,
        "proof_sha256": cat.digest(cat.encode(obligations)),
        "truth": totals,
        "tools": tools,
        "route_reports": 0,
        "board_or_chip_measurements": 0,
    }
    body["plans"] = tables(body)
    return body, obligations


def check(record, data):
    need(
        record["protocol"] == switch.PLAN
        and record["rule"] == switch.HASH
        and record["details"] == cat.digest((HERE / "details.md").read_bytes()) == INFO,
        "protocol",
    )
    need(record["proof_sha256"] == cat.digest(cat.encode(data)), "proof identity")
    need(
        record["plans"] == tables(record)
        and record["route_reports"] == record["board_or_chip_measurements"] == 0,
        "scope",
    )
    a, b = switch.sets()
    need(
        set(record["reserve"]) == set(a)
        and set(record["phase"]) == set(data) == set(record["truth"]) == set(b),
        "design families",
    )
    originals = verify.read("mapped.json.z")
    cones = 0
    for group, task in ordered():
        if group == "reserve":
            rows = record[group][task]
            for m in cat.FILTERS:
                graph = originals[task + "-" + m]
                info = rows[m]
                need(
                    cat.digest(graph["logic"].encode()) == info["logic"]
                    and graph["map_sha256"] == info["map"],
                    "reserve map",
                )
                need(
                    formal.verify(graph["graph"], *switch.numbers(task))
                    == info["metrics"],
                    "reserve logic",
                )
            continue
        doc = record[group][task]
        plan = doc["plan"]
        need(
            plan["tools"] == record["tools"]
            and plan["order"] == list(cat.FILTERS)
            and plan["seeds"] == list(cat.SEEDS)
            and plan["pins_sha256"] == cat.digest(cat.pins()),
            "plan",
        )
        sample = record["truth"][task]
        need(
            sample["inputs"] == 2**21
            and sample["bench_sha256"] == cat.digest(switch.bench(task).encode()),
            "integer receipt",
        )
        for name in cat.FILTERS:
            row = doc["designs"][name]
            entry = data[task][name]
            need(
                cat.digest(switch.source(task, name).encode("ascii"))
                == plan["sources"][name],
                "source",
            )
            need(
                cat.digest(cat.encode(entry["graph"])) == row["portable_map_sha256"]
                and row["serial_cycles"] == 1024,
                "map or serial proof",
            )
            for part, ref, size in [
                ("compare", "source_proof", 1),
                ("mapped_check", "mapped_proof", 4),
            ]:
                checked = proof.prove(entry[part].encode("ascii"), size)
                need(checked["cones"] == row[ref]["cones"], "cone list")
                cones += size
        print(
            task, "all mapped transitions and source comparisons verified", flush=True
        )
    need(cones == 120, "proof count")
    print(
        "Verified 16 reserve maps, 24 new maps and",
        cones,
        "miter bits.",
        cat.digest(cat.encode(record)),
    )


def seal(raw, path):
    need(
        not re.search(rb"/Users/|/home/|/private/|\.work/|ghp_|github_pat_", raw),
        "private metadata",
    )
    if path.suffix == ".z":
        if not path.exists():
            prepare.seal(path, zlib.compress(raw, 9))
        need(cat.encode(cat.archive(path)) == raw, "portable archive drift")
    else:
        prepare.seal(path, raw)


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--phase", type=Path)
    p.add_argument("--reserve", type=Path)
    p.add_argument(
        "--register",
        action="store_true",
        help="one-time registration before any placement",
    )
    opt = p.parse_args()
    if opt.register:
        need(
            opt.phase
            and opt.reserve
            and not FROZEN.exists()
            and not (HERE / "first.json.z").exists(),
            "preparation required",
        )
        record, data = collect(opt.phase, opt.reserve)
        check(record, data)
        seal(cat.encode(data), OBLIGATIONS)
        seal(cat.encode(record), FROZEN)
        need(prepare.manifest(FROZEN) == record, "freeze readback")
    else:
        need(not opt.phase and not opt.reserve, "check only reads the release")
        check(prepare.manifest(FROZEN), cat.archive(OBLIGATIONS))


if __name__ == "__main__":
    main()
