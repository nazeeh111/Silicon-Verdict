"""Identify the immutable first public OpenSTA run and import its exact report ZIP."""

import io
import json
import zipfile
from itertools import product

from manufacturing.records import digest, formatted, require

from ...bypass.design import write
from . import collect, forecast, stage

TIMING_SOURCE = "dcbb9fdf328494e48f81894a6cbe19811ee4a958"
TIMING_RUN = 52405680923
TIMING_DIGEST = "70d09901c9941540918e6563f9d450ce3c71d87dfa1cffe7f687cab3535342d3"
ARTIFACT = 18095018815
SIZE = 7618986


def download(folder):
    token = {
        "schema": "sv-f-extracted-1",
        "revision": TIMING_SOURCE,
        "run": TIMING_RUN,
        "sha256": TIMING_DIGEST,
        "artifact": ARTIFACT,
        "bytes": SIZE,
        "evidence": "extracted_static_timing",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
    }
    if (folder / "replies.zip").exists() or (folder / "source.json").exists():
        require(
            (folder / "source.json").read_bytes() == formatted(token)
            and digest((folder / "replies.zip").read_bytes()) == TIMING_DIGEST,
            "existing capture",
        )
        print("Existing report verified")
        return
    path = f"runs/{TIMING_RUN}"
    data = json.loads(collect.api(path))
    require(
        data["head_sha"] == TIMING_SOURCE
        and data["head_branch"] == "main"
        and data["repository"]["full_name"] == collect.d.REPO
        and data["repository"]["private"] is False
        and data["path"] == ".github/workflows/reproduce.yml"
        and data["run_attempt"] == 1
        and data["conclusion"] == "success"
        and data["event"] == "workflow_dispatch",
        "source run",
    )
    (archive,) = json.loads(collect.api(path + "/artifacts"))["artifacts"]
    require(
        archive["name"] == "audit-process-encoded-timing-" + TIMING_SOURCE
        and archive["id"] == ARTIFACT
        and archive["digest"] == "sha256:" + TIMING_DIGEST
        and archive["size_in_bytes"] == SIZE,
        "artifact",
    )
    payload = collect.api(f"artifacts/{ARTIFACT}/zip")
    require(
        len(payload) == SIZE and digest(payload) == TIMING_DIGEST,
        "changed timing report",
    )
    names = {
        f"ui/f-endpoints/{m}-{c}.{ext}"
        for m, c, ext in product(stage.MODES, forecast.CORNERS, ("xz", "json"))
    }
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        require(
            len(z.namelist()) == len(names)
            and set(z.namelist()) == names
            and z.testzip() is None,
            "file inventory",
        )
    write(folder, {"replies.zip": payload, "source.json": formatted(token)})
    print("Verified reports", len(names), "bytes", len(payload), digest(payload))


if __name__ == "__main__":
    download(stage.HERE / "analysis")
