"""Reopen a complete four-way roster. No device connection or physical admission."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from ...fourway import plan
from ...model import digest, dumps, loads, require, sha
from ...recording import line
from .. import evidence, exercise, roster
from . import loss, sampling

HERE = Path(__file__).resolve().parent
REGISTRATION = "9eb3d8674da17b8e1296c45a702a3f3edff393e5"
PLAN = "c8fd0c48e530f4a6fb4f4736b38e638fdb441a3bad73c0b2bd4a7964bb5b9134"
FAMILIES = {1: (loss.SKEW,), 4: loss.FIXED, 16: tuple(range(16))}
REGISTRY = "pilot.json"


def rules():
    require(sha(HERE / "plan.md") == PLAN, "changed analysis plan")
    return {
        "plan_revision": REGISTRATION,
        "plan_sha256": PLAN,
        "contexts": "every selected input, environment and both assignments",
        "endpoint": "byte",
        "diagnostic": "bit",
        "maximum_excess_fs": loss.LIMIT,
        "policies": [loss.label(p) for p in FAMILIES[16]],
        "primary": loss.SKEW,
        "primary_content_percent": 90,
        "selection_family_sizes": list(FAMILIES),
        "confidence_percent": 95,
        "source_sha256": {
            n: sha(roster.regular(HERE / n))
            for n in ("loss.py", "sampling.py", "trial.py")
        },
        "physical_admission": False,
        "authorizes_operation": False,
        "eligible_for_training": False,
        "fabrication_approval": False,
    }


def commit(pin, enrolled):
    return {
        "schema": "sv-pilot-freeze-1",
        "roster": pin,
        "devices": enrolled["devices"],
        "source": enrolled["source"],
        "analysis": rules(),
    }


def freeze(root, pin):
    require(
        all(
            roster.absent(root / n)
            for n in (REGISTRY, "raw", "outcomes.json", "exceptions.json", "score.json")
        ),
        "freeze before any result files exist",
    )
    enrolled, _ = roster.reopen(root, pin)
    return roster.write(root / REGISTRY, commit(pin, enrolled))


def reopen(root, pin, trial_pin):
    frozen = roster.pinned(root / REGISTRY, trial_pin)
    enrolled, _ = roster.reopen(root, pin)
    require(
        line(frozen) == line(commit(pin, enrolled)), "changed population or analysis"
    )
    return enrolled


def device(rows, endpoint):
    require(rows and endpoint in plan.ENDPOINTS, "missing conditions or endpoint")
    boxes = []
    counts = Counter()
    for record in rows:
        value = record[endpoint]
        status = value["status"]
        require(
            status in ("bounded", "screened", "unpaired", "unresolved"),
            "unknown paired row",
        )
        counts[status] += 1
        if status == "bounded":
            pair = value["method_boxes_fs"]
            require(len(pair) == 2, "a paired row has two assignments")
            boxes.extend(enumerate(pair))
    complete = counts["bounded"] == len(rows)
    ans = {"paired_rows": len(rows), "states": dict(counts), "complete": complete}
    if boxes:
        active, upper = loss.differences(boxes)
    else:
        active = [(0, 0)] * 16
    if complete:
        ans["joint_upper_fs"] = [[value for value, _ in r] for r in upper]
    bounds = [[lo, hi if complete else None] for lo, hi in active]
    ans["worst_excess_fs"] = bounds
    ans["decision"] = [
        "fails"
        if lo > loss.LIMIT
        else "meets"
        if hi is not None and hi <= loss.LIMIT
        else "unknown"
        for lo, hi in bounds
    ]
    return ans


def cluster(units, primary):
    """One maximum per device or conservative lot-level maximum, never one per row."""
    maximum = {}
    for key in units:
        maximum[key] = []
        for j in FAMILIES[16]:
            values = [primary[i]["worst_excess_fs"][j][1] for i in units[key]]
            maximum[key].append(None if None in values else max(values))
    result = {}
    for m, policies in FAMILIES.items():
        current = []
        for j in policies:
            upper = [x[j] for x in maximum.values()]
            entry = sampling.evaluate(upper, 90, m)
            entry["policy"] = j
            entry["if_iid_meets_threshold"] = (
                entry["upper_fs"] <= loss.LIMIT
                if entry["upper_fs"] is not None
                else None
            )
            current.append(entry)
        result[str(m)] = current
    return result


def reduction(enrolled, report):
    require(
        report["devices"] == enrolled["devices"]
        and report["source"] == enrolled["source"] in (plan.EXAMPLE, plan.EXPERIMENT)
        and tuple(report["layouts"]) == loss.LAYOUTS
        and report["eligible_for_training"] is False
        and report["physical_admission"] is False
        and report["origin_verified"] is False,
        "source or evidence status",
    )
    inventory = {}
    for block in enrolled["blocks"]:
        for key in enrolled["selected"]:
            index = (block["lot"], block["die"], block["condition"], key)
            require(index not in inventory, "repeated exposure")
            inventory[index] = (block["lab"], [block["runs"][m] for m in loss.LAYOUTS])
    by_device = defaultdict(list)
    for row in report["rows"]:
        index = tuple(row[k] for k in ("lot", "device", "condition", "key"))
        require(
            inventory.pop(index, None) == (row["lab"], row["runs"]),
            "unexpected, repeated or swapped pair",
        )
        by_device[index[:2]].append(row)
    count = enrolled["devices"]
    require(
        not inventory
        and len(by_device) == count > 0
        and all(
            len(items) == len(enrolled["conditions"]) * len(enrolled["selected"])
            for items in by_device.values()
        ),
        "every enrolled device, condition and probe must remain",
    )
    groups = defaultdict(list)
    primary = []
    diagnostic = []
    for i, (lot, _die) in enumerate(sorted(by_device)):
        rows = by_device[lot, _die]
        primary.append(device(rows, "byte"))
        diagnostic.append(device(rows, "bit"))
        groups[lot].append(i)
    # Roster order is recoverable locally. No raw identifiers need be repeated.
    counts = [dict(Counter(d["decision"][j] for d in primary)) for j in FAMILIES[16]]
    return {
        "devices": count,
        "lots": len(groups),
        "lot_members": list(groups.values()),
        "probes": len(enrolled["selected"]),
        "conditions": len(enrolled["conditions"]),
        "full_byte": primary,
        "selected_bit": diagnostic,
        "full_byte_counts": counts,
        "assumptions_verified": False,
        "population_claim": "withheld",
        "conditional_90pct_design": {
            "independent_devices_if_justified": cluster(
                {i: [i] for i in range(count)}, primary
            ),
            "independent_like_sampled_lots_if_justified": cluster(groups, primary),
        },
    }


def score(root, pin, trial_pin, end):
    enrolled = reopen(root, pin, trial_pin)
    report = evidence.score(root, pin, end)
    require(report["roster"] == pin and report["outcomes"] == end, "different campaign")
    body = reduction(enrolled, report)
    require(reopen(root, pin, trial_pin) == enrolled, "changed inputs during reduction")
    return {
        "schema": "sv-four-pilot-score-1",
        "source": report["source"],
        "roster": pin,
        "trial": trial_pin,
        "outcomes": end,
        "paired_score": digest(line(report)),
        "run_status": report["run_status"],
        "verified_origin": False,
        "decision": "HOLD",
        "analysis": rules(),
        "cohort": body,
    }


def rehearse(root):
    exercise.prepare(root)
    pin = roster.freeze(root, 197)
    trial_pin = freeze(root, pin)
    exercise.acquire(root, pin)
    end = evidence.close(root, pin)
    result = score(root, pin, trial_pin, end)
    reference = (HERE.parent / "example.json").read_bytes()
    require(
        digest(reference)
        == "680bdb613db63006e439b79d786854dd0d0eb44452c327b2a03488b49e6f6b34",
        "changed legacy receipt",
    )
    previous = loads(reference)
    require(
        previous
        == {
            "source": result["source"],
            "roster": pin,
            "outcomes": end,
            "score": result["paired_score"],
        }
        and result["source"] == plan.EXAMPLE,
        "not the original synthetic experiment",
    )
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest="action", required=True)
    demo = cmd.add_parser("exercise")
    demo.add_argument(
        "root", type=Path, nargs="?", help="optional new rehearsal directory"
    )
    for mode in ("freeze", "inspect", "score"):
        parser = cmd.add_parser(mode)
        parser.add_argument("root", type=Path)
        parser.add_argument("--roster", required=True)
        if mode != "freeze":
            parser.add_argument("--trial", required=True)
        if mode == "score":
            parser.add_argument("--outcomes", required=True)
    args = cli.parse_args()
    if args.action == "exercise":
        if args.root is None:
            with TemporaryDirectory() as tmp:
                output = rehearse(Path(tmp) / "demo")
        else:
            output = rehearse(args.root)
    elif args.action == "freeze":
        print(freeze(args.root, args.roster))
        return
    elif args.action == "inspect":
        enrolled = reopen(args.root, args.roster, args.trial)
        output = commit(args.roster, enrolled)
    else:
        output = score(args.root, args.roster, args.trial, args.outcomes)
    print(dumps(output))


if __name__ == "__main__":
    main()
