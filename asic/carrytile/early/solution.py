"""Pin the published geometric solution before launching the independent decks."""

import argparse
import io
import json
import zipfile
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from ..encoded.layout import collect
from . import boundary

SOURCE = "c00fc61aecef5e5adf4483fea75c22e5691a4d41"
RUN = 52521711496
ARTIFACT = 18143364245
SHA = "aacb1389385593f522d71c45289b521cbf4b71ed139d3faba83ce56e5e8cb0a8"
SIZE = 55550
MEMBERS = ("proposal.json", "neighbors.json")
STAMP = "source.json"


def validate(files):
    require(set(files) == set(MEMBERS), "geometry members")
    hashes = {k: digest(v) for k, v in files.items()}
    prop = json.loads(files["proposal.json"])
    sides = json.loads(files["neighbors.json"])
    require(
        prop["mode"] == boundary.MODE
        and prop["protocol"] == digest(boundary.PLAN.read_bytes())
        and sides["selection"] == hashes["proposal.json"]
        and sides["first"]
        == prop["source"]
        == digest(boundary.process_reports.REVIEW.read_bytes())
        and sides["orientations"] == 512
        and sides["conflicts"] == 0
        and prop["reached"]
        and prop["target_nm2"] == boundary.edge.TARGET
        and prop["selected"]["edge_nm"] == 300
        and prop["selected"]["total_nm2"] - prop["target_nm2"] == 2381960
        and all(
            x["approved"] is x["physical"] is False and x["decision"] == "HOLD"
            for x in (prop, sides)
        ),
        "registered boundary",
    )
    return formatted(
        {
            "source": SOURCE,
            "run": RUN,
            "artifact": ARTIFACT,
            "bytes": SIZE,
            "sha256": SHA,
            "members": hashes,
            "decision": "HOLD",
            "physical": False,
            "approved": False,
            "measurements": 0,
        }
    )


def fetch(folder):
    if any((folder / p).exists() for p in (*MEMBERS, STAMP)):
        check(folder)
        return
    path = f"runs/{RUN}"
    note = json.loads(collect.api(path))
    require(
        note["head_branch"] == "main"
        and note["head_sha"] == SOURCE
        and note["event"] == "workflow_dispatch"
        and note["conclusion"] == "success"
        and note["path"] == ".github/workflows/reproduce.yml",
        "boundary job",
    )
    (entry,) = json.loads(collect.api(path + "/artifacts"))["artifacts"]
    require(
        entry["id"] == ARTIFACT
        and entry["digest"] == "sha256:" + SHA
        and entry["name"] == "audit-process-early-boundary-" + SOURCE,
        "boundary archive",
    )
    raw = collect.api(f"artifacts/{ARTIFACT}/zip")
    require(len(raw) == SIZE and digest(raw) == SHA, "geometry check")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(
            sorted(z.namelist()) == sorted("ui/boundary/" + k for k in MEMBERS),
            "unexpected archive",
        )
        data = {k: collect.select(z, "ui/boundary/" + k) for k in MEMBERS}
    write(folder, {**data, STAMP: validate(data)})


def check(folder=boundary.OUT):
    files = {p: (folder / p).read_bytes() for p in MEMBERS}
    raw = validate(files)
    require(raw == (folder / STAMP).read_bytes(), "source binding")
    print("Boundary stream identity", digest(raw), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    opts = cli.parse_args()
    if opts.out:
        fetch(opts.out)
    check(opts.out or boundary.OUT)
