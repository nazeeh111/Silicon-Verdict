"""Independent Boolean cross-check over maximal command patterns, using Z3."""

import gzip
import subprocess
from argparse import ArgumentParser
from functools import reduce
from operator import or_
from pathlib import Path

from bench.model import digest, loads, require, sha
from manufacturing.records import formatted

from . import alternative, incidence, verify

STORE = incidence.HERE / "z3.json"
PIN = "63a3d2fbdeef80e0238723829dc137bc9a4421b452f499311b4340417384b2df"


def smt(patterns, k):
    coverage = reduce(or_, patterns)
    names = [f"u{value}" for value in patterns.values()]
    body = ["(set-option :print-success false)", "(set-logic QF_FD)"]
    body.extend("(declare-const " + name + " Bool)" for name in names)
    while coverage:
        mask = coverage & -coverage
        row = [name for name, col in zip(names, patterns, strict=True) if col & mask]
        body.append("(assert (or " + " ".join(row) + "))")
        coverage -= mask
    for n in [k - 1, k]:
        body.extend(
            [
                "(push)",
                "(assert ((_ at-most " + str(n) + ") " + " ".join(names) + "))",
                "(check-sat)",
                "(pop)",
            ]
        )
    return ("\n".join(body) + "\n").encode()


def verify_domains(cases, m, c):
    # The solver represents each word by its whole set of feasible targets.
    # Every omitted set is contained in one that remains selectable.
    require(
        m.items() <= cases.items()
        and len(m) == len(set(m.values()))
        and all(any(z & x == x for z in m) for x in cases),
        "missing candidate",
    )
    require(len(m) >= c >= 1, "invalid size")


def solve(text):
    r = subprocess.run(
        ["z3", "-in", "-smt2"],
        input=text,
        capture_output=True,
        timeout=600,
        check=False,
    )
    require(
        not r.stderr and r.returncode == 0 and r.stdout == b"unsat\nsat\n",
        "unexpected solver response " + repr(r.stdout[:200]),
    )
    return r.stdout.decode()


def cases():
    require(sha(verify.SAMPLES) == verify.PIN, "different minimum under test")
    summaries = loads(verify.SAMPLES.read_bytes())
    raw = gzip.decompress(incidence.RELATION.read_bytes())
    require(digest(raw) == incidence.PIN, "matrix")
    for launch in range(16):
        partitions, total = alternative.classes(raw, launch)
        for direction, membership in partitions.items():
            method = "position" if direction is None else "directed"
            (section,) = [
                r
                for r in summaries["cases"][method]
                if r["launch"] == launch and r["start"] == direction
            ]
            count = len(section["commands"])
            name = f"{method}-{launch:02d}" + (
                "" if direction is None else f"-{direction}"
            )
            reduced = alternative.maximal(membership)
            verify_domains(membership, reduced, count)
            keys = reduce(or_, reduced).bit_count()
            require(keys == section["required"], "omitted obligation")
            query = smt(reduced, count)
            yield (
                name,
                query,
                {
                    "obligations": keys,
                    "candidate_sets": len(membership),
                    "maximal": len(reduced),
                    "minimum": count,
                    "query": digest(query),
                    "joint_support": total,
                },
            )


def trial(dest):
    dest.mkdir(exist_ok=False, parents=True)
    tool = subprocess.check_output(["z3", "-version"], text=True).strip()
    results = {}
    for name, query, tags in cases():
        (dest / (name + ".smt2")).write_bytes(query)
        reply = solve(query)
        (dest / (name + ".log")).write_text(reply)
        results[name] = dict(tags, output=reply)
        print(
            name,
            tags["candidate_sets"],
            tags["maximal"],
            tags["minimum"],
            reply.splitlines(),
            flush=True,
        )
    require(len(results) == 48, "all controls")
    record = {
        "solver": tool,
        "evidence": "offline_solver",
        "physical": False,
        "approved": False,
        "scope": incidence.PLAN,
        "source": incidence.PIN,
        "comparison": verify.PIN,
        "cases": results,
    }
    (dest / "receipt.json").write_bytes(formatted(record))


def check(src, full=False):
    r = loads(src.read_bytes())
    require(
        r["physical"] is r["approved"] is False
        and r["evidence"] == "offline_solver"
        and r["scope"] == incidence.PLAN
        and r["source"] == incidence.PIN
        and r["comparison"] == verify.PIN
        and len(r["cases"]) == 48,
        "incorrect evidence",
    )
    cert = loads(verify.SAMPLES.read_bytes())
    for name, row in r["cases"].items():
        subject, launch, *polarity = name.split("-")
        start = int(polarity[0]) if polarity else None
        (item,) = [
            x
            for x in cert["cases"][subject]
            if x["launch"] == int(launch) and x["start"] == start
        ]
        require(
            row["output"] == "unsat\nsat\n"
            and row["minimum"] == len(item["commands"])
            and row["obligations"] == item["required"]
            and row["candidate_sets"] >= row["maximal"] >= row["minimum"],
            "unexpected recorded bound",
        )
    if full:
        for name, query, tags in cases():
            row = r["cases"][name]
            require({k: row[k] for k in tags} == tags, "different formula")
    print(r["solver"], len(r["cases"]), "pairs of checks", sha(src))
    return r


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--solve", type=Path)
    cli.add_argument("--full", action="store_true")
    cli.add_argument("--admit", type=Path)
    args = cli.parse_args()
    if args.solve:
        trial(args.solve)
        got = check(args.solve / "receipt.json")
        if PIN:
            require(got["cases"] == check(STORE)["cases"], "solver comparison mismatch")
    elif args.admit:
        require(PIN is None, "already admitted")
        path = args.admit / "receipt.json"
        check(path, True)
        with STORE.open("xb") as handle:
            handle.write(path.read_bytes())
    else:
        require(sha(STORE) == PIN, "unknown solver record")
        check(STORE, args.full)
