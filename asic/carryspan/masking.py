"""Side-pin masking on fixed paths, scored separately from the registered rule.

This diagnostic makes an ideal Boolean gate assumption. It never treats the
unconstrained value of a changing side pin as held at its preferred value.
"""

import argparse
import json
from functools import lru_cache
from itertools import product
from pathlib import Path

from asic.carryline import assess as baseline
from asic.carryline import delivery as first
from asic.carryline import proof, repaired, verify_support
from asic.carryline import symbolic as sy
from asic.carryline import timing as large
from asic.recurrence import archives
from characterization.exercise.model import FULL, Signal, expression, logic
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from . import assay, delivery, path, score, stage, timing
from .stage import digest, require

PLAN = "2df60c959ad67ee642345d1a25765ae9e88c5533b7e964b92fdb08ea1d933dbd"
FIRST = "original"
GROUPS = {FIRST: tuple(first.RUNS), **assay.LAYOUTS}


class Bits:
    """Single-bit interpretation of a standard-cell sum of products."""

    @staticmethod
    def gate(op, a, b):
        require(a in (0, 1) and b in (0, 1), "nonbinary signal")
        return {"&": a * b, "|": max(a, b), "^": int(a != b)}[op]


@lru_cache(None)
def rejected(kind, out, path_pin, sides, before, required):
    """Off-path words for which the requested Boolean cofactor does not hold."""
    func = expression(kind, out)
    bad = []
    for word in product((0, 1), repeat=len(sides)):
        outputs = []
        for x in (before, 1 - before):
            pins = dict(zip(sides, word, strict=True))
            pins[path_pin] = x
            value = proof.formula(Bits, func, pins)
            packed = logic(func, {k: Signal(FULL * v, FULL) for k, v in pins.items()})
            require(
                packed.value == FULL * value and packed.stable == FULL,
                "inconsistent truth table",
            )
            outputs.append(value)
        if outputs != [required, 1 - required]:
            bad.append(word)
    return tuple(bad)


def accept(space, side_signals, bad_words):
    """An unstable side input is universally quantified, even if it settles back."""
    good = 1
    for word in bad_words:
        possible = 1
        for value, signal in zip(word, side_signals, strict=True):
            mismatch = signal.initial if value == 0 else space.neg(signal.initial)
            possible = space.both(
                possible, space.neg(space.both(signal.stable, mismatch))
            )
        good = space.both(good, space.neg(possible))
    return good


def certificate(space, net, signals, trace, hops):
    _, directed, strict = trace
    permissive = directed
    reasons = []
    if directed != strict:
        for node, pin, initial, desired in hops:
            kind, out, ports = net.cells[node]
            side = tuple(sorted(k for k in ports if k not in (pin, out)))
            levels = [signals[ports[k]] for k in side]
            unknown = space.both(
                directed, space.neg(space.both(*(v.stable for v in levels)))
            )
            if not unknown:
                continue
            bad = rejected(kind, out, pin, side, initial, desired)
            allowed = accept(space, levels, bad)
            permissive = space.both(permissive, allowed)
            reasons.append(
                (node, pin, kind, initial, desired, side, levels, bad, unknown, allowed)
            )
    require(
        space.both(permissive, strict) == strict
        and space.both(permissive, directed) == permissive,
        "bad nesting",
    )
    return permissive, reasons


def reason_at(space, assignment, reason):
    node, pin, kind, before, after, side, levels, bad, unknown, allowed = reason
    if not space.evaluate(unknown, assignment):
        return None
    fixed = {}
    for k, v in zip(side, levels, strict=True):
        fixed[k] = (
            space.evaluate(v.initial, assignment)
            if space.evaluate(v.stable, assignment)
            else None
        )
    possible = [
        a
        for a in bad
        if all(fixed[k] in (None, e) for e, k in zip(a, side, strict=True))
    ]
    require(bool(possible) != space.evaluate(allowed, assignment), "pin check")
    return {
        "instance": node,
        "on_pin": pin,
        "kind": kind,
        "input_initial": before,
        "output_initial": after,
        "side": fixed,
        "compatible_rejects": len(possible),
    }


def explain(space, root, reasons):
    if not root:
        return None
    v = space.witness(root)
    require(space.evaluate(root, v), "empty example")
    return {
        "operands": sy.pair(v),
        "arcs": [a for q in reasons if (a := reason_at(space, v, q)) is not None],
    }


def inputs(group, fetch=False):
    if group == FIRST:
        p = json.loads((baseline.PANEL / (baseline.JOB + ".json")).read_bytes())
        require(
            p["pin"]["commit"] == baseline.ARCHIVE and p["pin"]["run"] == baseline.RUN,
            "first archive",
        )
        job = baseline.JOB
    else:
        _, p = assay.receipt(group)
        job = "feedback-carry-" + group
    return archives.raw(p, job, fetch)


def audit_view(group, net, doc, known, raw, edge):
    space = path.Space()
    width = 32 * len(doc["methods"])
    roots = {}
    model = timing if group == "span" else large
    explanations = []
    for view in ("arithmetic", "bypass"):
        signals = net.evaluate(space, edge, view == "bypass", width=width)
        roots[view] = []
        for name, indices in model.groups()[:-1]:
            stream = raw["views"][view]["files"][f"{name}_{edge}.json"]
            paths = model.rows(model.unpack(stream), doc["registers"])
            require(set(paths) == set(indices), "wrong endpoints")
            for j in indices:
                _, period, row = paths[j]
                trace, hops = net.trace(space, row, j, edge, signals)
                if group == FIRST:
                    ref = known["conditions"][view + "-" + edge]["rows"][j]
                    require(
                        ref["fs"] == period
                        and space.describe(trace[-1]) == ref["robust"],
                        "first baseline",
                    )
                else:
                    ref = known["signs"][edge]["rows"][j]
                    require(
                        ref[view + "_fs"] == period
                        and space.population(trace[-1]) == ref[view],
                        "compact baseline",
                    )
                relaxed, why = certificate(space, net, signals, trace, hops)
                _, directions, strict = trace
                if directions != strict:
                    recovered = space.both(relaxed, space.neg(strict))
                    unresolved = space.both(directions, space.neg(relaxed))
                    explanations.append(
                        {
                            "index": j,
                            "view": view,
                            "new": explain(space, recovered, why),
                            "excluded": explain(space, unresolved, why),
                        }
                    )
                roots[view].append((directions, strict, relaxed))

    def counts(one):
        return [str(space.count(z)) for z in one]

    samples = []
    joint = []
    for j, (a, b) in enumerate(zip(roots["arithmetic"], roots["bypass"], strict=True)):
        both = tuple(space.both(x, y) for x, y in zip(a, b, strict=True))
        if j % 32 == 31:
            joint.append(both)
        samples.append([counts(a), counts(b), counts(both)])
    return {
        "rows": samples,
        "joint": counts([space.both(*column) for column in zip(*joint, strict=True)]),
        "details": explanations,
    }


def run(group, out, fetch=False, example=False):
    verify(fetch)
    require(
        digest((stage.HERE / "masking.md").read_bytes()) == PLAN, "changed question"
    )
    raw = inputs(group, fetch)
    if group == FIRST:
        verify_support.inspect()
    else:
        score.reports("paths")
    out.mkdir(exist_ok=True, parents=True)
    for mode in GROUPS[group]:
        if group == FIRST:
            doc, body, *_ = first.read(mode, fetch)
        elif group == "span":
            doc, body, *_ = delivery.read(mode, fetch)
        else:
            doc, body, *_ = repaired.read(group, mode, fetch)
        net = path.Network(body, len(doc["methods"]) * 32)
        for c in ["tt"] if example else CORNERS:
            k = mode + "-" + c
            src = (
                verify_support.BASE / (k + "-support.json")
                if group == FIRST
                else delivery.RECORDS / "paths" / (k + "-paths.json")
            )
            known = json.loads(src.read_bytes())
            packet = raw[assay.PREFIX + k + ".json"]
            context = json.loads(packet)
            require(
                digest(formatted(doc)) == context["report_sha256"]
                and context["corner"] == c
                and context["mode"] == mode,
                "path identity",
            )
            report = {
                "schema": "sv-carry-cofactor-1",
                "plan": PLAN,
                "physical": False,
                "approved": False,
                "registered_rule": False,
                "group": group,
                "layout": mode,
                "corner": c,
                "data": digest(packet),
                "gate_sha256": digest(body),
                "prior": digest(src.read_bytes()),
                "signs": {},
            }
            for sign in timing.DIRECTIONS:
                r = audit_view(group, net, doc, known, context, sign)
                report["signs"][sign] = r
                print(
                    k,
                    sign,
                    "paired top intersection",
                    r["joint"],
                    "affected rows",
                    len(r["details"]),
                    flush=True,
                )
            with (out / (k + "-cofactors.json")).open("xb") as port:
                port.write(formatted(report))
            if example:
                return


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("group", choices=GROUPS)
    cli.add_argument("--out", type=Path, default=timing.REPORTS)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--example", action="store_true")
    opts = cli.parse_args()
    run(opts.group, opts.out, opts.fetch, opts.example)
