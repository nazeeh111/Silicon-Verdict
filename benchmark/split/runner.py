"""Reuse the validated 44-task harness in a separate output directory."""

import argparse
import json
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

import issuance as book

BUDGET = Path(__file__).resolve().parents[1] / "budget"
sys.path.insert(0, str(BUDGET))
import acquisition as act
import control
import judgment
import study
from acquisition import issue
from issuance import c, encoded, hashfile, r, require

INDEX = book.DATA / "receipts.json"
POLICIES = (
    "learned",
    "analytic",
    "corrected",
    "prior",
    "conventional",
    "split",
    "anchor",
    "adaptive",
)


def files():
    """Pin the model, generation, validators and previous training observations."""
    yield from issue.FILES
    yield from (
        book.HERE / k
        for k in (
            "issuance.py",
            "plan.md",
            "runner.py",
            "policy_cost.py",
            "run.sh",
            "test_split.py",
        )
    )
    yield from (
        BUDGET / k
        for k in (
            "generate.py",
            "control.py",
            "acquisition.py",
            "budget_metrics.py",
            "study.py",
        )
    )
    yield from (r.HOME / k for k in ("evidence.py", "responses.py", "recipe_guard.py"))
    yield from (
        book.TRAIN,
        book.SHEET,
        c.HERE / "compiler.py",
        c.HERE / "plan.md",
        c.PROGRAMS,
        c.TRAINING,
        r.TRAINING,
    )
    for f, _, csv, _ in c.TRAIN:
        yield c.HERE.parent / f
        yield c.HERE.parent / csv


def decisions(ledger, before):
    items = {}
    for task, row in before["choices"].items():
        ideal = row["cost"]["mapped_fs"]
        choices = ledger["choices"][task]["pairs"]
        require(
            set(choices) == set(POLICIES) and set(ideal) == set(c.METHODS),
            "missing policy or estimate",
        )
        items[task] = {}
        for label in POLICIES:
            pair = choices[label]
            src = ledger["programs"][task]
            require(
                len(pair) == 2
                and src[pair[0]]["source"] != src[pair[1]]["source"]
                and all(type(ideal[k]) is int and ideal[k] > 0 for k in pair),
                "invalid pair",
            )
            items[task][label] = {
                "partners": pair,
                "mapped_fs": [ideal[k] for k in pair],
                "select": min(pair, key=ideal.get),
            }
    return {
        "schema": "sv-split-routed-lock-1",
        "physical": False,
        "approved": False,
        "ledger": hashfile(book.LOCK),
        "before": r.sha(encoded(before)),
        "cases": items,
    }


def planned(ledger, p):
    original = act.original.baseline(ledger, p)
    return original, decisions(ledger, original)


@contextmanager
def context(ledger):
    cohorts = book.frames()
    require(
        cohorts == ledger["cohorts"] and act.ITEMS == 396 and control.r is r,
        "batch or program source",
    )
    frames = {k: {"sample": values, "stress": []} for k, values in cohorts.items()}
    # Only the stage inputs, method identities and budget rules differ. The
    # existing recipe, proof, archive, cell and connectivity readers stay in use.
    with ExitStack() as stack:
        for module, name, value in (
            (control.g, "SLABS", book.SIDES),
            (control.g, "TARGET", book.DATA),
            (control, "ISSUED", book.LOCK),
            (control, "paths", files),
            (r, "FRAME", c.FRAME),
            (r, "METHODS", c.METHODS),
            (act.original, "OPT", c.METHODS),
            (judgment, "METHODS", c.METHODS),
            (act, "planned", planned),
            (study, "REGISTRY", INDEX),
        ):
            stack.enter_context(patch.object(module, name, value))
        yield frames


def run(side, phase):
    ledger = book.verify()
    with context(ledger) as frames, act.linked(side, frames, ledger) as p:
        if phase == "check":
            for task, method in p.JOBS:
                model = p.Graph(*p.TASKS[task], method)
                require(
                    p.flow.Graph(*p.TASKS[task], method).render() == model.render()
                    and r.sha(model.render().encode())
                    == ledger["programs"][task][method]["source"],
                    "unexpected EDA program",
                )
            print("PROGRAMS", side, len(p.JOBS), flush=True)
        elif phase == "fpga":
            act.original.fpga(ledger, p)
        elif phase == "verify":
            act.verify_prior(ledger, p)
        else:
            if phase != "prepare":
                act.verify_prior(ledger, p)
            act.original.physical(phase, ledger, p)
            for task, method in p.JOBS:
                act.recipe(
                    (issue.OUT / (task + "_" + method + ".json")).read_bytes(),
                    task,
                    method,
                    phase,
                )


def inspect(side, raw=False, fetch=False, admit=False, prepare=False, write=False):
    require(not (write or admit) or raw or fetch, "native report verification required")
    ledger = book.verify()
    phases = ("prepare",) if prepare else ("prepare", "left", "right")
    with context(ledger) as frames:
        rows, picks, reports, aliases = study.inspect(
            side,
            frames,
            ledger,
            phases,
            raw or fetch,
            fetch,
            admit,
            write=write and prepare,
        )
        if not prepare:
            require(
                picks
                == json.loads((act.directory(side) / "partners.json").read_bytes())[
                    "cases"
                ],
                "unsealed choices",
            )
    return rows, picks, reports, aliases


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("side", choices=book.SIDES)
    cli.add_argument("phase", choices=(*act.original.STAGES, "fpga", "verify", "check"))
    a = cli.parse_args()
    run(a.side, a.phase)
