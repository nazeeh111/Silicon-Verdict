"""Recover the interrupted acquisition and compare a fresh run with the census."""

import argparse
import json
import re
from pathlib import Path

import adaptive
import analysis_lock
import binding
import checker
import engine
import predict
import programs as p
import resume
from programs import DATA, encoded, require

INITIAL = "30d0423db17d3238654f99a3aa998178ab95c23d"
INITIAL_WORKFLOW = "64a3ab7a95e00330df51ae63594a9c8b49f88b99b52ee96ca63cd24b7bd42bf4"
INITIAL_MANIFEST = "2fe307a4434f3ef9f33e158c7ffc30b4583185f222696411737adae43350315e"
QUERIES = "716b3f2c77dc7dcd4e3ea8e66d8f140333a0dabee7aac6314aec2d0693d7b020"
FOLDER = p.BASE / "incomplete"
WORKFLOW = ".github/workflows/adaptive.yml"


def original_queries():
    requests = json.loads((FOLDER / "requests.json").read_bytes())
    lines = FOLDER / "queries.txt"
    require(p.hashfile(lines) == QUERIES, "different calls")
    seq = lines.read_text().splitlines()
    require(
        sorted(seq) == requests["successful"]
        and len(seq) == len(set(seq)) == 64
        and requests["interrupted"] == "k27x31_signed"
        and requests["run"] == 49237423049
        and requests["claims"] == [],
        "interrupted job",
    )
    return seq + [requests["interrupted"]]


def files(doc, archive, initial):
    revision = doc["head_sha"]
    require(
        doc["path"] == WORKFLOW
        and doc["conclusion"] == ("failure" if initial else "success")
        and re.fullmatch("[0-9a-f]{40}", revision)
        and re.fullmatch("[0-9a-f]{40}", archive)
        and re.fullmatch(
            re.escape(binding.URL) + "/actions/runs/[0-9]+", doc["html_url"]
        ),
        "wrong job",
    )
    (item,) = doc["artifacts"]
    require(
        item["selected"] == len(doc["files"])
        and item["name"] == "audit-adaptive-" + revision,
        "artifact metadata",
    )
    if initial:
        require(
            archive == INITIAL and binding.sha(encoded(doc)) == INITIAL_MANIFEST,
            "original identity",
        )
    return doc["files"]


def analyze(doc, archive, read, initial):
    inventory = files(doc, archive, initial)
    versions = checker.doc("prepare")["tools"]
    lock = checker.doc("before-right")
    tasks = {}
    prep = {(r["task"], r["method"]): r for r in binding.reduced("prepare")}
    require(
        adaptive.SEAL == analysis_lock.check()
        and p.hashfile(p.BASE / "adaptive.md") == adaptive.PLAN,
        "changed prediction",
    )
    names = set()
    logged = original_queries()
    with p.tool_context():
        for t in p.TASKS:

            def execute(m, t=t):
                key = f"audit/{t}_{m}.json"
                require(
                    key in inventory and key not in names, "unknown or repeated request"
                )
                names.add(key)
                return read(key, t, m, prep[t, m])

            task = resume.observe(*adaptive.plan(lock, t), execute)
            if initial:
                require(
                    [t + "_" + m for m in task["executed"]]
                    == [name for name in logged if name.startswith(t + "_")],
                    "actual query order " + t,
                )
                require(
                    task["unavailable"] == ("signed" if t == "k27x31" else None),
                    "different interrupted endpoint",
                )
            tasks[t] = task
    obj = resume.report(tasks, versions)
    if not initial:
        key = "audit/adaptive.json"
        require(binding.sha(encoded(obj)) == inventory[key], "different query receipt")
        names.add(key)
    require(set(inventory) == names, "unused label or unobserved claim")
    return obj


def actual(archive, initial, download=False):
    tree = binding.read_tree(archive, download)
    doc = json.loads(tree["manifest.json"])
    inventory = files(doc, archive, initial)
    require(
        set(tree) == {"README.md", "manifest.json", *inventory}
        and all(binding.sha(tree[k]) == v for k, v in inventory.items()),
        "archive mismatch",
    )
    rev = doc["head_sha"]
    if download:
        binding.git("fetch", "--no-tags", binding.URL + ".git", rev)
    binding.source("right", doc)
    for name in (
        "adaptive.md",
        "adaptive.py",
        "records/analysis.json",
        "budget.py",
        "score.py",
        "analysis_lock.py",
        *(() if initial else ("resume.py",)),
    ):
        require(
            binding.git("show", rev + ":benchmark/mirror/" + name)
            == (p.BASE / name).read_bytes(),
            "different scheduling inputs",
        )
    require(
        binding.sha(binding.git("show", rev + ":" + WORKFLOW))
        == (INITIAL_WORKFLOW if initial else p.hashfile(p.ROOT / WORKFLOW)),
        "different workflow",
    )
    if initial:
        supplied = (
            binding.git("ls-tree", "--name-only", rev + ":benchmark/mirror/records")
            .decode()
            .splitlines()
        )
        require(
            not {
                "right.json",
                "right-run.json",
                "scores.json",
                "certificates.json",
            }.intersection(supplied),
            "prior access to opposite data",
        )

    def read(key, t, m, prior):
        row = engine.read(tree[key], t, m, "right")
        side = row.pop("right")
        require(row == prior, "mapping or proof drift")
        return side

    obj = analyze(doc, archive, read, initial)
    if not initial:
        require(encoded(obj) == tree["audit/adaptive.json"], "raw calls differ")
    return obj, {"manifest": doc, "archive": archive}


def store(raw, out, initial):
    stem = "attempt" if initial else "adaptive"
    if out:
        out.mkdir(parents=True, exist_ok=False)
    for item, name in zip(raw, (stem + ".json", stem + "-run.json"), strict=True):
        f = (out or DATA) / name
        if out:
            with f.open("xb") as stream:
                stream.write(encoded(item))
        require(f.read_bytes() == encoded(item), "local receipt drift")
    print(
        "Verified",
        stem,
        raw[1]["archive"],
        sum(len(t["executed"]) for t in raw[0]["groups"].values()),
        "raw requests",
    )


def compare(initial):
    prefix = "attempt" if initial else "adaptive"
    record = checker.doc(prefix + "-run")
    opposite = {(r["task"], r["method"]): r["right"] for r in binding.reduced("right")}

    def read(key, t, m, prior):
        return opposite[t, m]

    predicted = analyze(record["manifest"], record["archive"], read, initial)
    supplied = checker.doc(prefix)
    require(
        predicted == supplied,
        "on-demand timing, placement, annotation or schedule differs",
    )
    suites = checker.doc("certificates")
    invalid = {t for (t, m), side in opposite.items() if not predict.qualifying(side)}
    invalid.update(
        r["task"] for r in binding.reduced("left") if not predict.qualifying(r["left"])
    )
    counts = {"baseline": 0, "learned": 0}
    failed = []
    for t, group in supplied["groups"].items():
        if group["unavailable"]:
            require(
                group["baseline"] is group["learned"] is None and t in invalid,
                "failed result was used",
            )
            failed.append(t)
            continue
        for rule in counts:
            require(
                group[rule] == suites[t]["priority"][rule][-1],
                "completed certificate mismatch",
            )
            counts[rule] += len(group[rule]["completed"])
    print(
        prefix,
        len(supplied["groups"]),
        "groups, unresolved",
        failed,
        "ineligible in census",
        sorted(invalid),
        "calls on completed groups",
        counts,
    )
    return supplied


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--at", help="an additional successful retry archive")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--first",
        action="store_true",
        help="read original records only, without census comparisons",
    )
    a = cli.parse_args()
    if a.out:
        require(bool(a.at) != a.first, "specify --first or --at for a new archive")
        store(actual(a.at or INITIAL, a.first, a.fetch), a.out, a.first)
    else:
        require(not a.at, "--at requires --out")
        if a.raw or a.fetch or a.first:
            store(actual(INITIAL, True, a.fetch), None, True)
        if not a.first:
            if a.raw or a.fetch:
                store(
                    actual(checker.doc("adaptive-run")["archive"], False, a.fetch),
                    None,
                    False,
                )
            require(
                compare(True) == compare(False), "retry differs from original attempts"
            )
