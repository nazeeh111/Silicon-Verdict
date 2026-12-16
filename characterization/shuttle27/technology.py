"""Compare public Git trees and check every included technology input on disk."""

import argparse
import json
import os
import subprocess
from collections import Counter
from hashlib import sha1
from pathlib import Path

from manufacturing.records import REV, digest, formatted, require

from .inputs import HERE, snapshot

KIT = "ihp-sg13cmos5l"
BOTH = (KIT, "ihp-sg13g2")
LIB = KIT + "/libs.ref/sg13cmos5l_stdcell"
ROOTS = sorted(
    [
        f"{kit}/libs.tech/{directory}"
        for kit in BOTH
        for directory in (
            "magic",
            "klayout/tech/drc",
            "klayout/tech/lvs",
            "klayout/python/" + kit[4:] + "_pycell_lib",
        )
    ]
    + [LIB + "/spice", LIB + "/cdl"]
)
REVISIONS = (REV, snapshot()["repositories"]["pdk"][1])
MANIFEST = HERE / "technology.json"
PIN = "981d0dd323fa2b985d2e419cc6f4e7493030e49ad5e5cec25039bccd9220ff8a"


def tree_from_dump(path, rev):
    """GitHub git/trees/<commit>?recursive=1. Require complete listings."""
    item = json.loads(path.read_bytes())
    require(item["sha"] == rev and item["truncated"] is False, "incomplete tree")
    files = {}
    for r in item["tree"]:
        if r["type"] == "blob":
            name = r["path"]
            require(name not in files, "duplicate file")
            files[name] = [r["mode"], r["sha"]]
    return files


def git(pdk, *args):
    return subprocess.check_output(["git", "-C", str(pdk), *args])


def tree_from_checkout(pdk, rev):
    require(git(pdk, "rev-parse", "HEAD").decode().strip() == rev, "wrong PDK")
    # Check the object *and* actual bytes at the sparse checkout, including
    # link text. Git diff by itself can overlook skip-worktree entries.
    files = {}
    for item in git(pdk, "ls-tree", "-rz", "HEAD").split(b"\0"):
        if not item:
            continue
        metadata, name = item.decode().split("\t", 1)
        mode, kind, token = metadata.split()
        if kind == "blob":
            files[name] = [mode, token]
    git(pdk, "diff", "--exit-code", "HEAD", "--", *ROOTS)
    for directory in ROOTS:
        subset = {p for p in files if p.startswith(directory + "/")}
        root = pdk / directory
        found = {
            p.relative_to(pdk).as_posix()
            for p in root.rglob("*")
            if p.is_symlink() or p.is_file()
        }
        require(
            subset and subset == found, "missing or unexpected input under " + directory
        )
        for name in sorted(subset):
            path = pdk / name
            mode, token = files[name]
            require((mode == "120000") == path.is_symlink(), "substituted symlink")
            if mode == "120000":
                data = os.fsencode(os.readlink(path))
            else:
                require(mode in ("100755", "100644"), "file type")
                data = path.read_bytes()
            require(
                sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == token,
                "checkout differs from tree " + name,
            )
    return files


def delta(first, second):
    return {
        k: [first.get(k), second.get(k)]
        for k in sorted(set(first) | set(second))
        if first.get(k) != second.get(k)
    }


def compare(trees):
    folders = {}
    for directory in [KIT, *ROOTS]:
        subsets = [
            {
                k.removeprefix(directory + "/"): v
                for k, v in tree.items()
                if k.startswith(directory + "/")
            }
            for tree in trees
        ]
        require(len(subsets) == 2 and all(subsets), "incomplete PDK inventory")
        folders[directory] = {
            "files": [len(s) for s in subsets],
            "modes": [dict(Counter(m for m, _ in s.values())) for s in subsets],
            "index_sha256": [digest(formatted(s)) for s in subsets],
            "delta": delta(*subsets),
        }
    return {
        "schema": "sv-carrier27-pdk-1",
        "revisions": list(REVISIONS),
        "folders": folders,
    }


def check(data=None):
    raw = MANIFEST.read_bytes()
    require(digest(raw) == PIN, "technology lock")
    obj = json.loads(raw)
    folders = obj["folders"]
    require(
        obj["revisions"] == list(REVISIONS) and set(folders) == {KIT, *ROOTS},
        "different scope",
    )
    if data is not None:
        require(formatted(data) == raw, "different inputs from published snapshot")
    for directory in ROOTS:
        section = folders[directory]
        require(
            (not section["delta"]) == (len(set(section["index_sha256"])) == 1),
            "inconsistent diff",
        )
    return obj


def checkouts(original, fork):
    return check(
        compare(
            [
                tree_from_checkout(path, rev)
                for path, rev in zip([original, fork], REVISIONS, strict=True)
            ]
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--trees", type=Path, nargs=2)
    group.add_argument("--checkouts", type=Path, nargs=2)
    args = p.parse_args()
    if args.trees:
        data = compare(
            [
                tree_from_dump(path, rev)
                for path, rev in zip(args.trees, REVISIONS, strict=True)
            ]
        )
        if PIN is None:
            with MANIFEST.open("xb") as out:
                out.write(formatted(data))
            print(digest(MANIFEST.read_bytes()))
        else:
            check(data)
    else:
        data = checkouts(*args.checkouts) if args.checkouts else check()
    for path, row in data["folders"].items():
        print(path, row["files"], len(row["delta"]), "differences")
