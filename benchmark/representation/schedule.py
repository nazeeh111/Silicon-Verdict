"""Bind the numbered public attempts before importing their results.

A stage is assigned only from public run and artifact metadata. No result
blob, timing file, or design report is opened to make an assignment.
"""

import argparse
import datetime
import json
import re
import subprocess

import frame as f

PROJECT = "nazeeh111/Silicon-Verdict"
FIRST = "bc22d2a19210d035d9024809973443dbc499282b"
PREPARATION = "49788563171"


def valid(record):
    f.require(re.fullmatch(r"[0-9]{9,}", record), "run number required")
    return record


def api(path):
    return json.loads(
        subprocess.check_output(["gh", "api", "repos/" + PROJECT + "/" + path])
    )


def assign(number, phase, head):
    source = "actions/runs/" + valid(number)
    run = api(source)
    f.require(
        run["head_sha"] == head
        and str(run["id"]) == number
        and run["html_url"] == "https://github.com/" + PROJECT + "/" + source
        and run["head_branch"] == "main"
        and run["head_repository"]["full_name"]
        == run["repository"]["full_name"]
        == PROJECT
        and run["repository"]["private"] is False
        and run["actor"]["login"] == "nazeeh111"
        and run["path"] == ".github/workflows/reproduce.yml"
        and run["event"] == "workflow_dispatch"
        and run["run_attempt"] == 1,
        "unexpected run",
    )
    f.require(
        run["status"] == "completed" and run["conclusion"] == "success",
        number + " " + run["status"] + " " + str(run["conclusion"]),
    )
    artifacts = api(source + "/artifacts")
    f.require(
        artifacts["total_count"] == len(artifacts["artifacts"]) == 1
        and artifacts["artifacts"][0]["name"]
        == "audit-presentation-" + phase + "-" + head,
        "incorrect stage",
    )
    return {
        "run": number,
        "head": head,
        "created": run["created_at"],
        "finished": run["updated_at"],
    }


def stamp(stages, head):
    pre = set(stages) == {"map"}
    f.require(re.fullmatch(r"[a-f0-9]{40}", head), "explicit revision required")
    f.require(
        (pre and stages["map"] == PREPARATION and head == FIRST)
        or (set(stages) == set(f.STAGES[1:]) and len(set(stages.values())) == 8),
        "incorrect assignments",
    )
    data = f.DATA
    path = data / ("dispatch.json" if pre else "routing.json")
    f.require(not path.exists(), "previous assignment")
    if not pre:
        from route_lock import verify

        verify()
    # Each input file at the public workflow revision must have the issued bytes.
    for x in ["inputs.json", "records/programs.json"] + (
        []
        if pre
        else [
            "records/forecast.json",
            "records/map.json",
            "records/map-receipt.json",
            "records/dispatch.json",
            "route_lock.py",
            "routing-inputs.json",
        ]
    ):
        f.require(
            (f.HERE / x).read_bytes()
            == subprocess.check_output(
                ["git", "show", head + ":benchmark/representation/" + x]
            ),
            "input revision " + x,
        )
    runs = {name: assign(n, name, head) for name, n in stages.items()}
    if not pre:
        prior = json.loads((data / "dispatch.json").read_bytes())["runs"]["map"]
        for v in runs.values():
            f.require(
                datetime.datetime.fromisoformat(prior["finished"])
                < datetime.datetime.fromisoformat(v["created"]),
                "layout before mapping",
            )
    entry = {
        "book": f.hashfile(f.BOOK),
        "inputs": f.hashfile(f.HERE / "inputs.json"),
        "protocol": f.PLAN,
        "forecast": None if pre else f.hashfile(data / "forecast.json"),
        "physical": False,
        "approved": False,
        "runs": runs,
    }
    with path.open("xb") as output:
        output.write(f.encoded(entry))
    print(f.hashfile(path), len(runs), "public GitHub runs registered")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("revision")
    p.add_argument("assignments", nargs="+", help="phase=run")
    a = p.parse_args()
    entries = dict(s.split("=", 1) for s in a.assignments)
    f.require(len(entries) == len(a.assignments), "duplicate stage")
    stamp(entries, a.revision)
