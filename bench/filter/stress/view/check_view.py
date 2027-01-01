"""Check a local explorer export against the original input and Python readers."""

import argparse
import hashlib
import json
import sys
from fractions import Fraction as Q
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT.parent)]
import check_decisions as independent
import decision
import examples
import read_queue
import robust

need = independent.check


def require(obj, fields):
    need(type(obj) is dict and set(obj) == set(fields.split()), "unexpected fields")


def compare(doc, report):
    examples.safe(doc)
    require(report, "version case settings keep result")
    need(report["version"] == "margin-check-1", "export version")
    settings = report["settings"]
    examples.safe([*doc[:-1], settings])
    spread, r, total = (Q(n, 10**6) for n in settings)
    band = 1 - spread, 1 + spread
    opts = decision.Policy(*band, r, total)
    keep = report["keep"]
    check_ids(doc, keep)
    result = report["result"]
    require(result, "status choice next proof best excess eligible outcomes")
    table = menu(doc, keep)
    ref = decision.stage(table, opts)
    check_ids(doc, result["proof"])
    state, choice, step, names = read_queue.next_step(table, band, r, total)
    need(
        [result[k] for k in ("status", "choice", "next", "eligible")]
        == [state, choice, step, names],
        "independent verdict",
    )
    need(
        all(result[k] == ref[k] for k in ("status", "choice", "next", "eligible")),
        "queue verdict",
    )
    answer = ref["bounds"]
    need(
        result["best"] == answer["choice"] and result["excess"] == answer["excess"],
        "minimax costs",
    )
    ids = result["proof"]
    if state == "continue":
        need(not ids, "unresolved evidence")
    else:
        need(
            set(ids) <= set(keep) and len(ids) == ref["proof"]["jobs"],
            "incorrect proof cost",
        )
        compact = menu(doc, ids)
        reduced = read_queue.next_step(compact, band, r, total)
        if state == "impossible":
            need(reduced[0] == state, "unproven impossibility")
            read_queue.impossible(table, ref["proof"], band, r, total)
        else:
            need(reduced[0] == "certified", "unproven choice")
            independent.minimum(
                table,
                choice,
                band,
                r,
                total,
                {
                    "jobs": len(ids),
                    "add": {
                        m: [s for s, z in row.items() if z]
                        for m, row in compact.items()
                    },
                },
            )
    need(
        type(result["outcomes"]) is list and len(result["outcomes"]) == len(table),
        "outcomes",
    )
    for i, name in enumerate(table):
        out = result["outcomes"][i]
        witness = answer["rows"][i]
        if witness["state"] != "bounded":
            need(out is None, "unsupported guarantee")
            continue
        require(out, "rival loss factor scale high low radius")

        def path(term, model, source=table):
            ix, a, b, t = term
            need(
                type(ix) is int
                and ix in keep
                and ix // len(doc[2]) == doc[1].index(model),
                "placement",
            )
            seed = str(doc[2][ix % len(doc[2])])
            need(type(a) is type(b) is int and [a, b] in source[model][seed], "path")
            return {"line": [a, b], "job": seed, "time_ps": t}

        other = out["rival"]
        need(
            out["factor"] == witness["versus"] and out["loss"] == witness["excess"],
            "wrong ratio",
        )
        independent.verify_entry(
            table,
            {
                "state": "bounded",
                "design": name,
                "rival": other,
                "versus": out["factor"],
                "excess": out["loss"],
                "scale": out["scale"],
                "upper": path(out["high"], name),
                "lower": path(out["low"], other),
            },
            name,
            band,
            r,
        )
        radius = robust.radius(table, name, band, total)
        independent.radius(table, name, band, total, radius)
        need((radius["radius"] if radius else None) == out["radius"], "precision limit")
    return state, choice, step, len(ids)


def check_ids(doc, ids):
    need(
        type(ids) is list
        and all(type(n) is int for n in ids)
        and sorted(set(ids)) == ids
        and set(ids) <= set(doc[4][0]),
        "unknown or repeated placement",
    )


def menu(doc, ids):
    _, names, seeds, grid, _, _ = doc
    return {
        m: {
            str(n): grid[i * len(seeds) + j] if i * len(seeds) + j in ids else []
            for j, n in enumerate(seeds)
        }
        for i, m in enumerate(names)
    }


def read(path):
    value = path.read_bytes()
    need(len(value) <= 1_000_000, "large export")
    doc = json.loads(value, object_pairs_hook=independent.no_repeats)
    return doc, hashlib.sha256(value).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("result", type=Path)
    p.add_argument("--input", type=Path, help="the original local wire-1 comparison")
    args = p.parse_args()
    try:
        obj, identity = read(args.result)
        if args.input:
            need(obj["case"] == "private", "public and local cases differ")
            source, digest = read(args.input)
            print("Using private table", digest)
        else:
            key = obj["case"]
            need(key != "private", "supply the original wire-1 comparison with --input")
            source = examples.public()[key][2]
        status, choice, next_job, count = compare(source, obj)
        print(
            "Verified",
            identity,
            status,
            choice or next_job or "no fixed winner",
            "proof size",
            count,
        )
        print("Conditional on the declared timing table and variation model only.")
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        IndexError,
        AttributeError,
        RecursionError,
    ) as e:
        sys.exit("REJECTED. " + str(e))


if __name__ == "__main__":
    main()
