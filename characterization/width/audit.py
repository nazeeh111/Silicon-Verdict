"""Reconstruct the paired width test from original input and readout records."""

import argparse
import json
import subprocess
from functools import lru_cache

from asic.recurrence import archives
from characterization.carrier import composite, pad_audit, startup
from characterization.transient import integrity, sampling
from characterization.transient import simulator as sim
from characterization.words import evaluate, prior
from characterization.words import verify as control
from manufacturing.records import digest, formatted, require

from . import decision, reference
from . import inputs as i
from . import measure as m

FREEZE = "eaa899379f14789252162f508ad5b9406ec3e897"
STORE = i.HERE / "records"
SUMMARY = STORE / "result.json"
INDEX = STORE / "receipts.json"
PIN = "858a63fc6c9b26bd312fe641e2149bae98fe3d6747c8b453981dbd9ff246842c"


@lru_cache(maxsize=32)
def revision(commit):
    control.revision(commit)
    names = [
        "characterization/width/" + k
        for k in (
            "plan.md",
            "inputs.py",
            "inputs.json",
            "reference.py",
            "decision.py",
            "measure.py",
            "test_width.py",
        )
    ]

    def tree(rev):
        return subprocess.check_output(
            ["git", "ls-tree", "-r", rev, "--", *names], cwd=i.HERE.parents[1]
        )

    registered = tree(FREEZE)
    require(
        len(registered.splitlines()) == len(names) and tree(commit) == registered,
        "changed registry or scorer",
    )


def validate(record, row):
    p = record["checkpoints"]
    require(
        record["source"] == row
        and record["grid_policy"] == sampling.PROTOCOL
        and record["decision"] == m.decision(p, row)
        and record["clock_errors"] == composite.correlate(p)
        and record["bytes"] == prior.words(p["states"])
        and p["window_ps"] == [i.joint.BEGIN - 500, i.joint.BEGIN + row["ps"] + 6300]
        and record["sensitivity"]["checked"] + record["sensitivity"]["unavailable"]
        == 496
        and type(record["rows"]) is int
        and record["rows"] > 0,
        "different bank observation",
    )
    startup.checked(record["diagnostics"])
    # Second arithmetic calculation. Every compared byte is reconstructed by
    # concatenating individual bits, independently of the simulation's packing.
    for k in ("10", "11", "12", "13"):
        for j, expected in enumerate((2, 3, *record["bytes"][k])):
            bits = [p["states"][str(bit + 8 * int(k))][j] for bit in reversed(range(8))]
            measured = None if None in bits else int("".join(map(str, bits)), 2)
            if j >= 2 or record["decision"]["qualified"]:
                require(measured == expected, "inconsistent byte")


def inspect(policy, key, raw=False, fetch=False):
    root = STORE / policy / key
    book = i.locked()
    files, receipt = archives.read(
        i.STUDY, [m.REPORT], prefix=integrity.PREFIX, root=root
    )
    inventory = integrity.bind(receipt)
    labels = {mode: i.name(policy, key, mode) for mode in i.MODES}
    require(
        set(inventory)
        == {"pilot.json", m.REPORT} | {q + ".json" for q in labels.values()},
        "report coverage",
    )
    summary = files[m.REPORT]
    integrity.versions(summary["tools"])
    models = pad_audit.load()["extra_models"]
    require(
        summary
        == {
            **m.header(policy, key, summary["tools"], models),
            "outcomes": summary["outcomes"],
        }
        and set(summary["outcomes"]) == set(i.MODES),
        "unexpected solver or header",
    )
    material = None
    if raw or fetch:
        revision(receipt["manifest"]["head_sha"])
        material = archives.raw(receipt, i.STUDY, fetch)
    for mode, label in labels.items():
        row = book[label]
        rec = summary["outcomes"][mode]
        require(rec["raw_sha256"] == inventory[label + ".json"], "unexpected trace")
        validate(rec, row)
        if material is not None:
            deck, cols, meta, reconstructed = i.construct(policy, key, mode, fetch)
            require(
                row == reconstructed and digest(deck.encode()) == row["input"],
                "different simulation input",
            )
            blob = material[integrity.PREFIX + label + ".json"]
            trace = json.loads(blob)
            require(
                trace["columns"] == cols and formatted(trace) == blob, "wrong raw trace"
            )
            samples = sim.parse(sim.unpack(trace["trace"]), cols)
            require(
                formatted(m.score(samples, trace, meta, row)) == formatted(rec),
                "waveform mismatch",
            )
            del samples, trace
    result = evaluate.point(summary["outcomes"])
    return {
        **result,
        "ps": i.LEVELS[key],
        "high_fs": i.high(policy, i.LEVELS[key]) * 1000,
        "all_bits": all(
            r["decision"]["all_bits"] for r in summary["outcomes"].values()
        ),
        "receipt": digest((root / (i.STUDY + ".json")).read_bytes()),
        "run": receipt["pin"]["run"],
        "sha": receipt["pin"]["commit"],
    }


def combine(tables, original):
    grid = {policy: {} for policy in i.SETS}
    for a, data in tables.items():
        for k, record in data.items():
            if k != "g":
                grid[a][i.LEVELS[k]] = record
    for points in grid.values():
        points[1700] = original["points"]["b"]
    for k in "ac":
        old = original["points"][k]
        grid["half"][old["ps"]] = old
    extra = tables["fixed"]["g"]
    old = prior.locked()["comparisons"]["tt"]["coupled"]["guard"]
    guards = {
        "fixed": not extra["flags"] and extra["all_bits"],
        "half": not old["errors"],
    }
    result = decision.assess(
        grid, guards, original["comparison"]["decision"] == "binary"
    )
    return result


def summary(raw=False, fetch=False, record=False):
    require(not record or (raw or fetch) and PIN is None, "raw review first")
    # Recheck all seven original points using the independent, registered reader.
    prior_tt = control.one_corner("tt", raw, fetch)
    reference.check(raw, fetch)
    trials = {k: {} for k in i.SETS}
    inventory = {}
    ids = {v["run"] for v in prior_tt["points"].values()}
    for a, b in i.jobs():
        item = inspect(a, b, raw, fetch)
        require(item["run"] not in ids, "reused run")
        ids.add(item["run"])
        trials[a][b] = item
        inventory[a + "-" + b] = item["receipt"]
        print(a, b, item["run"], item["flags"], decision.read(item), flush=True)
    data = formatted(inventory)
    result = {
        "schema": "sv-width-analysis-1",
        "approved": False,
        "physical": False,
        "evidence": "simulated_full_bank",
        "freeze": FREEZE,
        "inputs": i.LOCK,
        "plan": i.PLAN,
        "inventory": digest(data),
        "original": digest(formatted(prior_tt)),
        "new": trials,
        "comparison": combine(trials, prior_tt),
    }
    if record:
        require(not INDEX.exists() and not SUMMARY.exists(), "existing result")
        for path, body in ((INDEX, data), (SUMMARY, formatted(result))):
            with path.open("xb") as f:
                f.write(body)
    require(
        (record or PIN == digest(data))
        and data == INDEX.read_bytes()
        and SUMMARY.read_bytes() == formatted(result),
        "different outcome",
    )
    print("VERIFIED", digest(data), result["comparison"]["primary"])
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for option in ("raw", "fetch", "record"):
        cli.add_argument("--" + option, action="store_true")
    cli.add_argument("--case", choices=[a + "-" + b for a, b in i.jobs()])
    args = cli.parse_args()
    if args.case:
        require(not args.record, "aggregate records only")
        x = inspect(*args.case.split("-"), args.raw, args.fetch)
        print(args.case, x["flags"], decision.read(x), x["all_bits"])
    else:
        summary(args.raw, args.fetch, args.record)
