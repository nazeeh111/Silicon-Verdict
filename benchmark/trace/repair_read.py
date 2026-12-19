"""Make a matched analysis of the antenna reroutes and their untouched parents."""

import argparse
import json
from collections import Counter
from pathlib import Path

from manufacturing.records import REPOSITORY, digest, formatted, require, tree

from . import blocks, diode, evidence, inspect_run, issue, selector

HERE = issue.HERE
LOCK = "42108d93acc3280712c49c894d530ec08c5787a028b6c3b4e143df83ded49b20"
INDEX = HERE / "antenna.json"


def audit(records, pins, download=False, scope="prior"):
    require(
        set(pins)
        == {
            k
            for k, v in records.items()
            if any(
                y["antenna"]
                for x in v["results"].values()
                for y in x["layouts"].values()
            )
        },
        "repair population missing or contains extras",
    )
    table = {}
    board = issue.read()
    counts = Counter()
    for task, p in sorted(pins.items()):
        point = records[task]["basis"]
        original, items = evidence.certified(
            point["run"], point["git"], scope, download
        )
        require(original == point, "source identity")
        raw = tree(p["git"], download)
        log = raw.pop("manifest.json")
        raw.pop("README.md")
        receipt = json.loads(log)
        head = receipt["head_sha"]
        (artifact,) = receipt["artifacts"]
        require(
            receipt["conclusion"] == "success"
            and receipt["run_attempt"] == 1
            and receipt["path"] == ".github/workflows/reproduce.yml"
            and receipt["html_url"] == REPOSITORY + "/actions/runs/" + p["run"]
            and artifact["name"] == "audit-trace-diode-" + head
            and artifact["selected"] == len(raw)
            and receipt["files"] == {k: digest(v) for k, v in raw.items()}
            and receipt["created_at"] > point["finish"],
            "engineering provenance",
        )
        pairs = {}
        rows = records[task]["results"]
        rebuilt = {}
        for method, entry in rows.items():
            t = board["tasks"][task]["decisions"][method]["task"]
            patched = {}
            for side, before in entry["layouts"].items():
                if not before["antenna"]:
                    patched[side] = before
                    continue
                key = evidence.name(t, "asic", side)
                raw_key = key.replace("records/", "records/diode-")
                info, files = inspect_run.unpack(raw.pop(raw_key))
                require(
                    info["task"] == t
                    and info["side"] == side
                    and info["schema"] == "sv-trace-antenna-1"
                    and info["success"] is True
                    and info["physical"] is info["approved"] is False
                    and info["parent_sha256"] == digest(items[key]),
                    "repair identity",
                )
                data = diode.read(items[key], files, t, side)
                require(
                    data == info["result"] and data["before"] == before,
                    "repair observations",
                )
                after = data["after"]
                counts["replayed"] += 1
                counts["zero_antenna"] += after["antenna"] == 0
                counts["clean"] += after["clean"]
                counts["diodes"] += data["diodes"]
                delta = max(v["period_fs"] for v in after["timing"].values()) - max(
                    v["period_fs"] for v in before["timing"].values()
                )
                counts[
                    "increased"
                    if delta > 0
                    else "decreased"
                    if delta < 0
                    else "unchanged"
                ] += 1
                data["period_delta_fs"] = delta
                data["area_delta_nm2"] = after["area_nm2"] - before["area_nm2"]
                data["initial_nets"] = [
                    line[5:].strip()
                    for line in files[side + "/initial.rpt"].splitlines()
                    if line.startswith("Net: ")
                ]
                require(data["initial_nets"], "missing flagged nets")
                pairs[method + "/" + side] = data
                patched[side] = after
            rebuilt[method] = {**entry, "layouts": patched}
        require(not raw, "extra repairs")
        order = [k for k in blocks.METHODS if k in rows]
        c = {m: selector.cost(t) for m, t in rows.items()}
        d = {m: selector.cost(t) for m, t in rebuilt.items()}
        table[task] = {
            "pin": p,
            "manifest": digest(log),
            "input": point,
            "reroutes": pairs,
            "before": c,
            "after": d,
            "head": head,
            "accepted_after": all(
                l["clean"] for e in rebuilt.values() for l in e["layouts"].values()
            ),
            "before_winners": [m for m in order if c[m] == min(c.values())],
            "after_winners": [m for m in order if d[m] == min(d.values())],
        }
        print(task, len(pairs), "verified", flush=True)
    series = [
        p["period_delta_fs"] for t in table.values() for p in t["reroutes"].values()
    ]
    return {
        "schema": "sv-trace-antennas-1",
        "scope": scope,
        "physical": False,
        "approved": False,
        "initial_violations": dict(counts),
        "tasks": table,
        "period_change_fs": [min(series), max(series)],
        "revised_winner_sets": [
            k for k, v in table.items() if v["before_winners"] != v["after_winners"]
        ],
    }


def read_cases():
    from . import seal

    source, _ = seal.read()
    return {k: r for k, r in source.items() if r["phase"] == "prior"}


def check():
    raw = INDEX.read_bytes()
    require(LOCK and digest(raw) == LOCK, "unversioned report")
    doc = json.loads(raw)
    require(doc["physical"] is False and doc["approved"] is False, "hardware claim")
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--issue", type=Path)
    opt = cli.parse_args()
    if opt.issue:
        require(LOCK is None and not INDEX.exists(), "already stored")
        report = audit(read_cases(), json.loads(opt.issue.read_bytes()), opt.fetch)
        with INDEX.open("xb") as stream:
            stream.write(formatted(report))
    else:
        report = check()
        if opt.raw or opt.fetch:
            observed = audit(
                read_cases(),
                {k: v["pin"] for k, v in report["tasks"].items()},
                opt.fetch,
            )
            require(observed == report, "repair summary changed")
    print(
        "Antenna sensitivity",
        digest(formatted(report)),
        report["initial_violations"],
        report["period_change_fs"],
        report["revised_winner_sets"],
    )
