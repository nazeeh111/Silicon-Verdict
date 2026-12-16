"""Validate above-rail, clock, byte and provenance checks from each retained trace."""

import argparse
import json
import subprocess
from functools import lru_cache

from asic.recurrence import archives
from characterization.carrier import console, pad_audit, startup
from characterization.transient import integrity, simulator
from manufacturing.records import digest, formatted, require

from . import decks as d
from . import readout, run

BASE = d.HERE / "records"
NAME = "alias-summary.json"
PIN = "d5eaab7227460ba3d7a3b7f8d57a9fccb739ec02316c7b5b08de62818432fa33"
INDEX = BASE / "index.json"
FREEZE = "a1d5281d272eb2c2333ef185f251980d56dc9aa1"


@lru_cache(maxsize=64)
def revision(commit):
    source = [
        "characterization/" + s + ".py"
        for s in (
            "aliases/decks",
            "aliases/run",
            "aliases/readout",
            "carrier/console",
            "carrier/matrix",
            "carrier/startup",
            "transient/cone",
            "transient/simulator",
            "transient/reduce",
            "transient/sampling",
            "transient/integrity",
        )
    ]
    source.extend(
        [
            "characterization/aliases/plan.md",
            "characterization/aliases/schedule.json",
            "asic/fourway/logic.py",
            "asic/fourway/delivery.py",
        ]
    )

    def tree(sha):
        return subprocess.check_output(
            ["git", "ls-tree", "-r", sha, "--", *source], cwd=d.HERE.parents[1]
        )

    first = tree(FREEZE)
    require(
        len(first.splitlines()) == len(source) and tree(commit) == first,
        "different acquisition program",
    )
    subprocess.run(
        ["git", "merge-base", "--is-ancestor", FREEZE, commit],
        cwd=d.HERE.parents[1],
        check=True,
    )


def decide(values):
    """Independent classification of the printed, rail-normalized voltages.

    At a rounding boundary the compact record alone cannot prove a bin.
    Require the trace if the inferred interval straddles a decision boundary.
    """
    require(len(values) == 3 and all(type(z) is int for z in values), "rounded rails")
    if any(z in (-100000, 200000, 800000, 1100000) for z in values):
        return "boundary"
    if all(-100000 < z < 200000 for z in values):
        return 0
    if all(800000 < z < 1100000 for z in values):
        return 1
    return None


def clock(item, row):
    # Count ordered edges per source interval directly from integer femtoseconds.
    ts = [
        1500000,
        5500000,
        9250000,
        14500000,
        14500000 + row["period_ps"] * 1000,
        row["end_ps"] * 1000,
    ]
    rises, falls = item["up_fs"], item["down_fs"]
    present = len(rises) == len(falls) == 5 and all(
        ts[i] - 1000 <= rises[i] < falls[i] < ts[i + 1] for i in range(5)
    )
    require(item["valid"] is present, "wrong clock decision")
    return present


def compact(entry, packet):
    require(
        entry == packet["source"]
        and type(packet["rows"]) is int
        and packet["rows"] > 0,
        "row or provenance mismatch",
    )
    startup.checked(packet["diagnostics"])
    gates = packet["edges"]
    require(
        set(gates) == {"clk", *(f"{i}_CLK" for i in range(124))}
        and packet["clocks_sha256"] == digest(formatted(gates)),
        "clock inventory",
    )
    irregular = {k for k, v in gates.items() if not clock(v, entry)}
    t = 14500 + entry["period_ps"]
    half = min(entry["period_ps"] * 500, 1000000)
    require(
        gates["clk"]["up_fs"] == [1500000, 5500000, 9250000, 14500000, t * 1000]
        and gates["clk"]["down_fs"]
        == [2500000, 6500000, 10250000, 14500000 + half, t * 1000 + half],
        "changed waveform",
    )
    reads = packet["samples"]
    unclassified = 0
    for time, block in zip(
        [14000, t - 100, t + 2500, t + 2750, t + 3000], reads, strict=True
    ):
        left, right = block["neighbors_fs"]
        require(
            time == block["t_ps"]
            and left <= time * 1000 <= right
            and right - left <= 10000
            and len(block["states"]) == len(block["samples_ppm"]) == 124,
            "sample grid",
        )
        for value, bits in zip(block["states"], block["samples_ppm"], strict=True):
            answer = decide(bits)
            if answer == "boundary":
                unclassified += 1
            else:
                require(value == answer, "threshold changed")
    late = [z["states"] for z in reads[2:]]
    final = [b if a == b == c else None for a, b, c in zip(*late, strict=True)]
    misses = {}
    for role, n, states in (
        ("preload", 0, reads[0]["states"]),
        ("launch", 1, reads[1]["states"]),
        ("controls", 2, final),
    ):
        target = readout.oracle(entry, n)
        misses[role] = [
            i
            for i in range(124)
            if states[i] != target[i] and (n != 2 or not 48 <= i < 112)
        ]
    valid = not any(misses.values()) and not irregular
    require(
        all(packet["veto"][k] == v for k, v in misses.items())
        and set(packet["veto"]["clock"]) == irregular
        and packet["valid"] is valid
        and packet["settled"] == final
        and packet["observed"] == readout.fields(final)
        and packet["expected"] == readout.fields(target)
        and packet["verdict"] == (readout.classify(final, target) if valid else None)
        and type(packet["rail_aJ"]) is int,
        "wrong byte or veto",
    )
    return unclassified


def point(mode, label, level, raw=False, fetch=False):
    book = d.read()
    d.trial(label, level)
    folder = BASE / mode / label / level
    data, receipt = archives.read(d.STAGE, [NAME], root=folder, prefix=integrity.PREFIX)
    report = data[NAME]
    files = integrity.bind(receipt)
    jobs = {q: d.schedule_name(mode, label, level, q) for q in d.QUALITY}
    integrity.versions(report["tools"])
    require(
        set(files) == {"pilot.json", NAME, *[name + ".json" for name in jobs.values()]}
        and report["schema"] == "sv-conditional-alias-1"
        and report["schedule"] == d.LOCK
        and report["console"] == console.policy()
        and report["extra_models"] == pad_audit.load()["extra_models"]
        and report["timeout"] == run.LIMIT
        and report["evidence"] == "simulated_sequential_closure"
        and report["mode"] == mode
        and report["case"] == label
        and report["level"] == level
        and report["physical"] is report["approved"] is False
        and set(report["results"]) == set(d.QUALITY),
        "record provenance",
    )
    material = None
    if raw or fetch:
        revision(receipt["manifest"]["head_sha"])
        material = archives.raw(receipt, d.STAGE, fetch)
    total = 0
    for quality, name in jobs.items():
        row = book["jobs"][name]
        obs = report["results"][quality]
        require(obs["waveform_sha256"] == files[name + ".json"], "missing waveform")
        total += compact(row, obs)
        if material is not None:
            body = material[integrity.PREFIX + name + ".json"]
            trace = json.loads(body)
            deck, cols, metadata = d.program(mode, label, level, quality, fetch)
            require(
                metadata == row
                and digest(deck.encode()) == row["input"]
                and cols == trace["columns"]
                and body == formatted(trace),
                "different inputs",
            )
            samples = simulator.parse(simulator.unpack(trace["trace"]), cols)
            require(
                formatted(run.outcome(samples, trace, row)) == formatted(obs),
                "waveform disagreement",
            )
            del trace, samples
    choice = readout.combine(report["results"], book["jobs"][jobs["base"]])
    require(choice == report["decision"], "published verdict drift")
    return {
        "key": f"{mode}-{label}-{level}",
        "receipt": digest((folder / (d.STAGE + ".json")).read_bytes()),
        "run": receipt["pin"]["run"],
        "sha": receipt["pin"]["commit"],
        "source": receipt["manifest"]["head_sha"],
        "near_threshold": total,
        "evidence": "simulated_sequential_closure",
        "physical": False,
        "approved": False,
        **choice,
    }


def panel(mode, raw=False, fetch=False):
    require(mode in d.MODES, "layout")
    selected = {}
    for label, level in d.cases():
        item = point(mode, label, level, raw, fetch)
        print(
            item["key"],
            item["observed"]["bytes"],
            item["valid"],
            item["differences"],
            flush=True,
        )
        selected[label + "-" + level] = item
    require(
        len(selected) == len({r["run"] for r in selected.values()}) == 17,
        "incomplete condition set",
    )
    return selected


def matrix(raw=False, fetch=False, record=False):
    conditions = {m: panel(m, raw, fetch) for m in d.MODES}
    require(
        len({r["run"] for table in conditions.values() for r in table.values()}) == 34,
        "duplicate or incomplete runs",
    )
    data = formatted(conditions)
    if record:
        require(PIN is None, "observations fixed")
        with INDEX.open("xb") as f:
            f.write(data)
    else:
        require(digest(data) == PIN, "unknown receipt set")
    require(data == INDEX.read_bytes(), "unrepeatable readout")
    print("VERIFIED", digest(data))
    return conditions


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--record", action="store_true")
    p.add_argument("--panel", choices=d.MODES)
    p.add_argument("--point", nargs=3)
    args = p.parse_args()
    if args.point:
        print(point(*args.point, raw=args.raw, fetch=args.fetch))
    elif args.panel:
        print(
            "PANEL",
            args.panel,
            digest(formatted(panel(args.panel, args.raw, args.fetch))),
        )
    else:
        matrix(args.raw, args.fetch, args.record)
