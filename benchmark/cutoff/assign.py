"""Reconstruct the route schedule from the two original metadata queries.

Reads the retained GitHub metadata and file names only. The four identifiers are those
returned by dispatch at the published prediction commit.
"""

import json
import subprocess
from datetime import datetime

import cohort as c
import receipts_cutoff as audit

REPOSITORY = "nazeeh111/Silicon-Verdict"
ROOT = "https://github.com/" + REPOSITORY
EXPECTED = "f82947335b7325204ee5a440017d4c46271457ac"
IDS = {
    "base-left": 49846172359,
    "base-right": 49846195032,
    "names-left": 49846232864,
    "names-right": 49846264784,
}
FORECAST = "419a86cd0609c434628f9a1993fd745dae79c189f64fc570e0b3f91633d975c5"
TEST = "49845673039"


def api(path):
    # The two GitHub reads were captured separately before timing import.
    # These are selected public fields from workflow_dispatch run metadata
    # and the per-run artifact inventory. Cross-check them with the raw tree.
    return json.loads((c.DATA / "dispatch.json").read_bytes())[path]


def source(revision, path):
    return subprocess.check_output(
        ["git", "show", revision + ":" + path.relative_to(c.ROOT).as_posix()]
    )


def run(number, workflow):
    item = api(number)
    c.require(
        str(item["id"]) == number
        and item["html_url"] == ROOT + "/actions/runs/" + number
        and item["repository"]["full_name"]
        == item["head_repository"]["full_name"]
        == REPOSITORY
        and item["head_sha"] == EXPECTED
        and item["event"] == "workflow_dispatch"
        and item["head_branch"] == "main"
        and item["path"] == ".github/workflows/" + workflow
        and item["repository"]["private"] is False
        and item["actor"]["login"] == "nazeeh111"
        and item["run_attempt"] == 1
        and item["status"] == "completed"
        and item["conclusion"] == "success",
        "unverified execution " + number,
    )
    return item


def identity(stage, number, after):
    record = run(str(number), "reproduce.yml")
    docs = api(str(number) + "/artifacts")
    c.require(
        docs["total_count"] == len(docs["artifacts"]) == 1
        and docs["artifacts"][0]["name"] == "audit-cutoff-" + stage + "-" + EXPECTED
        and datetime.fromisoformat(record["created_at"]) > after,
        "stage or chronology",
    )
    return {
        "source": EXPECTED,
        "run": str(number),
        "created": record["created_at"],
        "finished": record["updated_at"],
    }


def main():
    if not audit.ASSIGNED.exists():
        c.require(
            not any(a.exists() for s in IDS for a in audit.paths(s)),
            "schedule must precede reading the new outcomes",
        )
    c.require(
        c.f.hashfile(c.DECISIONS) == FORECAST and set(IDS) == set(c.policy.CONTEXTS),
        "public choices",
    )
    first = audit.read(audit.paths("map")[0])["manifest"]
    earliest = run(TEST, "cutoff-audit.yml")
    c.require(
        first["head_sha"] == audit.FIRST
        and datetime.fromisoformat(first["updated_at"])
        < datetime.fromisoformat(earliest["created_at"]),
        "audit before mapping",
    )
    for q in [
        c.HERE / "inputs.json",
        c.BOOK,
        c.FIT,
        c.HERE / "policy.py",
        c.HERE / "cohort.py",
        c.HERE / "plan.md",
    ]:
        c.require(source(audit.FIRST, q) == q.read_bytes(), "changed pre-mapping file")
    for q in [audit.SECOND, *(c.HERE / k for k in audit.second_inputs())]:
        c.require(source(EXPECTED, q) == q.read_bytes(), "changed pre-layout file")
    after = datetime.fromisoformat(earliest["updated_at"])
    doc = {
        **c.FACTS,
        "second": c.f.hashfile(audit.SECOND),
        "forecast": FORECAST,
        "forecast_audit": {"run": TEST, "finished": earliest["updated_at"]},
        "jobs": {s: identity(s, n, after) for s, n in IDS.items()},
    }
    c.keep(audit.ASSIGNED, doc, True)
    print(c.f.hashfile(audit.ASSIGNED), len(IDS), "registered executions")


if __name__ == "__main__":
    main()
