"""Replay sharp bounds for both observation budgets without the optimizer."""

import csv
import io
from dataclasses import dataclass
from fractions import Fraction
from importlib.resources import files
from math import ceil, comb

from .. import audit
from ..audit import must
from .proof import threshold

ROOT = files(__package__.rsplit(".", 1)[0])
HERE = files(__package__)
SCALE = 10**9
SCHEMA = "sv-quiet-error-v1"


@dataclass
class Problem:
    name: str
    center: int
    unit: int
    rows: dict
    target: dict
    minimal: set

    def arguments(self, names):
        return (self.center, self.unit, {k: self.rows[k] for k in names}, self.target)


@dataclass
class Budget:
    count: int
    total: int
    first: int
    tested: dict
    cutoff: int | None

    @property
    def best(self):
        return max(self.tested.values())

    @property
    def winners(self):
        highest = self.best
        return sorted(names for names, e in self.tested.items() if e == highest)


def problems():
    """Verify the earlier minimum search before relying on its successful sets."""
    doc, _ = audit.read(ROOT / "observers.json")
    proof, digest = audit.read(ROOT / "witnesses.json.z")
    audit.model(doc)
    must(digest == doc["proof_sha256"], "observation witnesses")
    seen = set()
    for layout in audit.LAYOUTS:
        data, stamp = audit.read(ROOT / (layout + ".json.z"))
        audit.model(data)
        must(data["mode"] == layout, "layout")
        for contrast, block in sorted(data["changes"].items()):
            code = layout + "/" + contrast
            claim = doc["results"][code]
            must(
                claim["source_sha256"] == stamp
                and sorted(data["tree"]) == block["clocks"],
                "model mismatch",
            )
            witnesses = proof[code]
            size, count = audit.audit(block, claim, witnesses)
            choices = {
                tuple(sorted(name.split(",")))
                for name, (kind, _) in witnesses.items()
                if kind == "yes"
            }
            must(
                len(choices) == count and all(len(k) == size for k in choices),
                "minimal sets",
            )
            yield Problem(code, *audit.decode(block), choices)
            seen.add(code)
    must(
        seen == proof.keys() == doc["results"].keys() and len(seen) == 6,
        "comparison inventory",
    )


def screen(problem, size, cutoff):
    """Return every subset still capable of beating a strict error cutoff.

    A new private coordinate with target zero charges the row exactly
    cutoff*|lambda_i|. The original independent price proof then applies
    unchanged. The artificial columns do not participate in any reading.
    """
    must(type(cutoff) is int and cutoff > 0, "invalid cutoff")
    target = problem.target.copy()
    first = max(target) + 1
    augmented = {}
    for j, (key, row) in enumerate(problem.rows.items(), first):
        target[j] = 0
        augmented[key] = row | {j: cutoff * problem.unit}
    limit = audit.limits(augmented, target)
    need = sum(map(abs, target.values())) - abs(problem.center)
    pool = audit.families(limit(augmented), size, need)
    return len(pool), {tuple(sorted(x)) for x in pool if sum(limit(x).values()) > need}


def label(keys):
    return ",".join(keys)


def compare(problem, row):
    """Derive both optima from the certified archive. Check the whole inventory."""
    must(set(row) == {"minimum", "extra", "cutoff"}, "unexpected contrast fields")
    count = len(next(iter(problem.minimal)))
    result = []
    for kind, size in [("minimum", count), ("extra", count + 1)]:
        cutoff = None if kind == "minimum" else row["cutoff"]
        if kind == "minimum":
            choices = problem.minimal
            first = len(choices)
        else:
            first, choices = screen(problem, size, cutoff)
        must(
            choices and {label(k) for k in choices} == row[kind].keys(),
            "proof inventory",
        )
        limits = {
            k: threshold(*problem.arguments(k), row[kind][label(k)])
            for k in sorted(choices)
        }
        stage = Budget(size, comb(len(problem.rows), size), first, limits, cutoff)
        if cutoff is not None:
            must(
                ceil(stage.best * SCALE) - 1 == cutoff,
                "cutoff does not bracket optimum",
            )
            must(stage.best >= result[0].best, "extra reading reduced optimum")
        result.append(stage)
    return tuple(result)


def checked(record=None):
    if record is None:
        record, _ = audit.read(HERE / "thresholds.json.z")
    audit.model(record)
    _, digest = audit.read(ROOT / "observers.json")
    must(
        record["schema"] == SCHEMA and record["observer_sha256"] == digest,
        "wrong study",
    )
    arms = record["results"]
    verified = {p.name: compare(p, arms[p.name]) for p in problems()}
    must(verified.keys() == arms.keys(), "unknown contrast")
    return verified


def fixed(value, upper=False, places=12):
    scale = 10**places
    scaled = ceil(value * scale) if upper else int(value * scale)
    return f"{scaled // scale}.{scaled % scale:0{places}d}"


def table(verified):
    out = io.StringIO(newline="")
    csvout = csv.writer(out, lineterminator="\n")
    csvout.writerow(
        (
            "model",
            "catalog",
            "wires",
            "all_subsets",
            "cutoff_ff",
            "evaluated_sets",
            "floor_ff",
            "ceiling_ff",
            "global_best",
            "wire_names",
            "evidence",
        )
    )
    for code, stages in sorted(verified.items()):
        for stage in stages:
            cutoff = (
                "" if stage.cutoff is None else fixed(Fraction(stage.cutoff, SCALE))
            )
            scope = "all_working_minimum" if not cutoff else "survived_bounds"
            top = stage.best
            for keys, v in sorted(
                stage.tested.items(), key=lambda pair: (-pair[1], pair[0])
            ):
                csvout.writerow(
                    (
                        code,
                        scope,
                        stage.count,
                        stage.total,
                        cutoff,
                        len(stage.tested),
                        fixed(v),
                        fixed(v, True),
                        int(v == top),
                        label(keys),
                        "model_only",
                    )
                )
    return out.getvalue().encode()


def replay():
    results = checked()
    must(
        table(results) == (HERE / "thresholds.csv").read_bytes(),
        "different limits table",
    )
    return results
