"""Authenticate each archived solver input and reconstruct reads from the external clock."""

import argparse
import json
import subprocess
from functools import lru_cache

from asic.recurrence import archives, stage
from characterization.carrier import composite, joint, pad_audit, startup
from characterization.transient import integrity, sampling
from characterization.transient import simulator as sim
from manufacturing.records import digest, formatted, require

from . import evaluate, prior
from . import experiment as e

STORE = e.BASE / "records"
INVENTORY = STORE / "receipts.json"
SUMMARY = STORE / "result.json"
REPORT = "word-summary.json"
PIN = "216d2c94628d5ebe77038ec4926102b88c16d25e8a769f362292f6863b76385e"
FREEZE = "c64d9d42f47abdbf6980d776592f44fab259f4b5"


@lru_cache(maxsize=32)
def revision(commit):
    """Accept later commits only with unchanged registered simulation code."""

    def snapshot(rev):
        return subprocess.check_output(
            [
                "git",
                "ls-tree",
                "-r",
                rev,
                "--",
                "characterization/words/plan.md",
                "characterization/words/evaluate.py",
                "characterization/words/experiment.py",
                "characterization/words/schedule.json",
                "characterization/words/prior.py",
                "characterization/words/prior.json",
                "characterization/carrier/console.py",
                "characterization/carrier/startup.py",
                "characterization/carrier/joint.py",
                "characterization/transient/cone.py",
                "characterization/transient/simulator.py",
                "characterization/transient/sampling.py",
            ],
            cwd=e.BASE.parents[1],
        )

    left = snapshot(FREEZE)
    require(
        len(left.splitlines()) == 12 and snapshot(commit) == left, "solver revision"
    )


def independent(row, data):
    p = data["checkpoints"]
    n = data["source"]
    states = p["states"]
    clocks = p["nets"]
    require(
        data["source"] == row
        and data["grid_policy"] == sampling.PROTOCOL
        and p["path"]["clk"] == p["terminal"]
        and p["period_ps"] == row["ps"]
        and set(states) == set(map(str, range(124)))
        and data["bytes"] == prior.words(states)
        and data["decision"] == joint.decision(p, list(range(124)))
        and data["clock_errors"] == composite.correlate(p)
        and set(clocks) == set(states) | {"clk", "pad"}
        and set(p["idle"]) == {"idle_half", "idle_project"}
        and all(composite.order(z) is z["ordered"] for z in clocks.values()),
        "different targets or timing",
    )
    require(
        type(data["rows"]) is int
        and data["rows"] > 0
        and data["sensitivity"]["checked"] + data["sensitivity"]["unavailable"] == 496
        and n["name"] == e.name(n["corner"], n["key"], n["mode"]),
        "coverage",
    )
    startup.checked(data["diagnostics"])
    # Compute the preloaded, launched and captured words from the reference
    # firmware, independently of the circuit solver's per-bit oracle.
    oracle = [stage.words(205, 2, k) for k in range(3)]
    wrong = []
    uncertain = []
    initial = []
    control = []
    for j in range(124):
        sample = states[str(j)]
        require(
            len(sample) == 4
            and all(v is None or type(v) is int and v in (0, 1) for v in sample),
            "invalid bit",
        )
        want = [(word[j // 8] >> (j % 8)) & 1 for word in oracle]
        if sample[:2] != want[:2]:
            initial.append(j)
        if sample[2] != sample[3] or sample[2] is None:
            uncertain.append(j)
        elif sample[2] != want[2]:
            wrong.append(j)
        if (j < 16 or j > 111) and sample[2:] != [want[2], want[2]]:
            control.append(j)
    desc = data["decision"]
    require(
        [initial, control, wrong, uncertain]
        == [
            desc[k] for k in ("initial_errors", "control_errors", "wrong", "ambiguous")
        ],
        "state summary",
    )
    if desc["qualified"]:
        terminal = clocks["clk"]
        require(
            not initial
            and not control
            and all(
                terminal[k][-2:] == p["terminal"][k] for k in ("rises_fs", "falls_fs")
            )
            and terminal["rises_fs"][-1] + 3300000 < (p["window_ps"][1] + 200) * 1000,
            "missing preparation or insufficient post-capture time",
        )


def inspect_one(c, k, raw=False, fetch=False):
    book = e.locked()
    folder = STORE / c / k
    local, receipt = archives.read(
        e.STUDY, [REPORT], prefix=integrity.PREFIX, root=folder
    )
    summary = local[REPORT]
    inventory = integrity.bind(receipt)
    names = {e.name(c, k, m): m for m in e.MODES}
    require(
        set(inventory) == {"pilot.json", REPORT} | {tag + ".json" for tag in names},
        "report set",
    )
    integrity.versions(summary["tools"])
    extras = pad_audit.load()["extra_models"]
    require(
        summary
        == dict(e.header(c, k, summary["tools"], extras), outcomes=summary["outcomes"])
        and set(summary["outcomes"]) == set(e.MODES),
        "wrong clock model or evidence",
    )
    material = None
    if raw or fetch:
        revision(receipt["manifest"]["head_sha"])
        material = archives.raw(receipt, e.STUDY, fetch)
    for label, mode in names.items():
        payload = summary["outcomes"][mode]
        row = book[label]
        require(
            payload["raw_sha256"] == inventory[label + ".json"], "wrong raw signal file"
        )
        independent(row, payload)
        if material is not None:
            deck, cols, meta, actual = e.program(c, k, mode, fetch)
            require(
                row == actual and digest(deck.encode()) == actual["input"],
                "different solver input file",
            )
            saved = material[integrity.PREFIX + label + ".json"]
            trace = json.loads(saved)
            require(
                trace["columns"] == cols and formatted(trace) == saved,
                "ambiguous raw file",
            )
            data = sim.parse(sim.unpack(trace["trace"]), cols)
            require(
                formatted(e.score(data, trace, meta, row)) == formatted(payload),
                "different reconstructed capture",
            )
            del data, trace
    result = evaluate.point(summary["outcomes"])
    result.update(
        run=receipt["pin"]["run"],
        sha=receipt["pin"]["commit"],
        receipt=digest((folder / (e.STUDY + ".json")).read_bytes()),
        ps=book[next(iter(names))]["ps"],
    )
    return result


def one_corner(c, raw=False, fetch=False):
    require(prior.verify() == prior.locked(), "new prior")
    index = {}
    for k in e.CASES:
        point = inspect_one(c, k, raw, fetch)
        require(point["run"] not in {v["run"] for v in index.values()}, "same run")
        print(c, k, point["run"], point["flags"], point["score"], flush=True)
        index[k] = point
    return {
        "points": index,
        "comparison": evaluate.compare(c, {k: v["score"] for k, v in index.items()}),
    }


def grid(raw=False, fetch=False, record=False):
    require(
        not record or (raw or fetch) and PIN is None, "raw validation before issuing"
    )
    results = {}
    index = {}
    seen = set()
    for c in e.LEVELS:
        results[c] = one_corner(c, raw, fetch)
        for k, point in results[c]["points"].items():
            require(point["run"] not in seen, "same run")
            seen.add(point["run"])
            index[c + "-" + k] = point["receipt"]
    body = formatted(index)
    output = {
        "schema": "sv-word-bank-1",
        "physical": False,
        "approved": False,
        "evidence": e.EVIDENCE,
        "controls": e.KNOWN,
        "registration": e.PLAN,
        "schedule": e.LOCK,
        "archive": digest(body),
        "results": results,
    }
    if record:
        with INVENTORY.open("xb") as f:
            f.write(body)
        with SUMMARY.open("xb") as f:
            f.write(formatted(output))
    require(
        (record or digest(body) == PIN)
        and INVENTORY.read_bytes() == body
        and SUMMARY.read_bytes() == formatted(output),
        "different aggregate",
    )
    print("VERIFIED", digest(body))
    return output


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--corner", choices=list(e.LEVELS))
    group.add_argument(
        "--case", choices=[c + "-" + k for c in e.LEVELS for k in e.CASES]
    )
    for flag in ("raw", "fetch", "record"):
        cli.add_argument("--" + flag, action="store_true")
    args = cli.parse_args()
    if args.corner:
        require(not args.record, "record a complete grid")
        answer = one_corner(args.corner, args.raw, args.fetch)
        if PIN:
            require(digest(INVENTORY.read_bytes()) == PIN, "untrusted inventory")
            stored = json.loads(INVENTORY.read_bytes())
            require(
                all(
                    stored[args.corner + "-" + k] == v["receipt"]
                    for k, v in answer["points"].items()
                ),
                "changed input",
            )
            require(
                answer == json.loads(SUMMARY.read_bytes())["results"][args.corner],
                "different result",
            )
        print(args.corner, answer["comparison"])
    elif args.case:
        require(not args.record, "record a complete grid")
        result = inspect_one(*args.case.split("-"), args.raw, args.fetch)
        print(
            "REPLAY",
            args.case,
            result["receipt"],
            result["ps"],
            result["flags"],
            result["score"],
        )
    else:
        out = grid(args.raw, args.fetch, args.record)
        for view, group in out["results"].items():
            print(view, group["comparison"])
