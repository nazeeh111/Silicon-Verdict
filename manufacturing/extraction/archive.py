"""Read the permanent, exact public ZIP via Git. Includes all exported capacitor rows."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from manufacturing.records import digest, require

from . import full
from .probe import HERE

COMMIT = "a67dd5505889710031ef9237d9e568c9f4cd523f"
REPO = "https://github.com/nazeeh111/Silicon-Verdict"
INDEX = "adf27857f8580b70c5ed6d7b1a700631437701a2c4eaea9458806c1ab6f9dddd"
NAME = "audit/capacitors.zip"


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=HERE)


def validate(raw):
    require(digest(raw) == INDEX, "unexpected second manifest")
    source = json.loads(raw)
    first = full.bound()
    require(
        source["conclusion"] == "success"
        and source["path"] == ".github/workflows/pex-pack.yml"
        and source["files"] == {NAME: first["digest"].removeprefix("sha256:")}
        and source["html_url"] == REPO + "/actions/runs/49242480160",
        "unbound historical artifact",
    )
    return first


def sealed(download):
    if download:
        git("fetch", "--no-tags", REPO + ".git", COMMIT)
    meta = validate(git("show", COMMIT + ":manifest.json"))
    data = git("show", COMMIT + ":" + NAME)
    require(
        meta["size_in_bytes"] == len(data)
        and "sha256:" + digest(data) == meta["digest"],
        "historical ZIP drift",
    )
    return data


def replay(download, save=None):
    raw = sealed(download)
    if save is not None:
        with save.open("xb") as stream:
            stream.write(raw)
        return full.archive(save)
    with tempfile.TemporaryDirectory() as folder:
        z = Path(folder) / "original.zip"
        z.write_bytes(raw)
        return full.archive(z)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fetch",
        action="store_true",
        help="download only the pinned evidence revision",
    )
    cli.add_argument(
        "--save", type=Path, help="also save the original ZIP to a new file"
    )
    args = cli.parse_args()
    replay(args.fetch, args.save)
