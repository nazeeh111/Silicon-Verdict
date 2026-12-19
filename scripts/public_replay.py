"""Recover v1.1.0-rc.1 from the published attachments without a GitHub login.

Use --starter for a small integrity check. --fetch authenticates every
attachment. --rebuild then joins the bundle in a separate, fresh directory
and exercises the exact release source against its restored evidence.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import parts
from portable import digest, git, require

TAG = "v1.1.0-rc.1"
REV = "e74186f3bc77d7c0ae327cb2b3c9b1f5395fa1ac"
BASE = f"https://github.com/nazeeh111/Silicon-Verdict/releases/download/{TAG}/"
CHECK = "DOWNLOADS.sha256"
PIN = "1fccb4082c04201dee517c436f11740fd811b8864dce3c25cfa47924b0e3fd8b"
INVENTORY = "0ee424e1b7383ecc33c3590b22676bfc4267080fcbe4b9ce5f76a3d072037c27"
STUDY = "silicon-verdict-carry.zip"


def read_index(content):
    require(hashlib.sha256(content).hexdigest() == PIN, "unexpected release index")
    rows = {}
    for row in content.decode("ascii").splitlines():
        value, name = row.split("  ")
        require(
            re.fullmatch("[a-f0-9]{64}", value)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name)
            and name not in rows
            and name != CHECK,
            "unexpected release filename",
        )
        rows[name] = value
    require(len(rows) == 62 and STUDY in rows, "incomplete receipt")
    return rows


def check_file(path, expected):
    require(
        path.is_file()
        and not path.is_symlink()
        and 0 < path.stat().st_size < parts.LIMIT
        and digest(path) == expected,
        "missing, changed or non-regular file " + path.name,
    )


def get(folder, name, expected, fetch):
    path = folder / name
    if fetch and not (path.exists() or path.is_symlink()):
        # Never display a redirect URL or leave a partially written public file.
        with tempfile.TemporaryDirectory(dir=folder) as work:
            tmp = Path(work) / "artifact"
            subprocess.run(
                [
                    "curl",
                    "-q",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--location",
                    "--proto",
                    "=https",
                    "--proto-redir",
                    "=https",
                    "--connect-timeout",
                    "20",
                    "--retry",
                    "3",
                    "--max-time",
                    "1800",
                    "--max-filesize",
                    str(parts.LIMIT - 1),
                    "--output",
                    str(tmp),
                    BASE + name,
                ],
                check=True,
            )
            check_file(tmp, expected)
            os.link(tmp, path)
    check_file(path, expected)
    return path


def complete(files):
    data = json.dumps(files, sort_keys=True, separators=(",", ":")).encode("ascii")
    total = sum(v[0] for v in files.values())
    require(
        hashlib.sha256(data).hexdigest() == INVENTORY
        and len(files) == 63
        and total == 8_331_844_146,
        "wrong attachment inventory",
    )
    return {"files": len(files), "bytes": total, "sha256": INVENTORY}


def collect(folder, fetch=False, starter=False):
    require(not folder.is_symlink(), "ordinary directory required")
    if fetch:
        folder.mkdir(parents=True, exist_ok=True)
    first = get(folder, CHECK, PIN, fetch)
    entries = read_index(first.read_bytes())
    sizes = {CHECK: (first.stat().st_size, PIN)}
    for name in [STUDY] if starter else sorted(entries):
        file = get(folder, name, entries[name], fetch)
        sizes[name] = (file.stat().st_size, entries[name])
        print("Verified", name, file.stat().st_size, flush=True)
    if starter:
        return {"starter_sha256": sizes[STUDY][1]}
    require({v.name for v in folder.iterdir()} == sizes.keys(), "unexpected attachment")
    return complete(sizes)


def restore(folder, destination):
    """Require the complete attachment receipt before any project code is run."""
    verified = collect(folder)
    destination.mkdir(parents=True, exist_ok=False)
    joined = destination / parts.BUNDLE
    with joined.open("xb") as writer:
        parts.read(folder, writer)
    git("bundle", "verify", str(joined))
    clone = destination / "replica"
    git("clone", "--no-tags", "--branch", "main", str(joined), str(clone))
    require(
        git("rev-parse", "HEAD", cwd=clone).decode().strip() == REV
        and not (clone / ".git/objects/info/alternates").exists(),
        "unexpected replica",
    )
    git("fsck", "--connectivity-only", "--no-dangling", cwd=clone)

    def execute(script, *args):
        subprocess.run(
            [sys.executable, "-B", "-u", "scripts/" + script + ".py", *args],
            cwd=clone,
            check=True,
        )

    execute("portable", "--check", folder / "public-history.json")
    history = json.loads((folder / "public-history.json").read_bytes())
    require(
        history["revision"] == REV
        and len(history["branches"]) == 722
        and history["files_checked"] == 30_177
        and history["device_evidence"] is False
        and history["fabrication_approval"] is False,
        "wrong published history",
    )
    execute("rehearse", "--out", "build/handoff")
    execute("replay")
    execute("distribute", "--out", "build/regenerated")
    info = json.loads((folder / "release.json").read_bytes())
    require(
        info["commit"] == REV
        and info["approved_for_submission"] is False
        and info["hardware_measurements"] == 0
        and len(info["review_kits"]) == 16,
        "release decision or kit count",
    )
    new = clone / "build/regenerated"
    rebuilt = json.loads((new / "release.json").read_bytes())
    require(
        info["review_kits"] == rebuilt["review_kits"]
        and set(rebuilt["files"])
        == set(info["files"])
        - {parts.BUNDLE, "Silicon-Verdict.zip", "public-history.json"},
        "different rebuild scope",
    )
    for name, data in rebuilt["files"].items():
        require(data == info["files"][name], "different reproduction " + name)
        check_file(new / name, data["sha256"])
    require(not git("status", "--porcelain", cwd=clone), "dirty reproduction")
    return {
        **verified,
        "revision": REV,
        "branches": 722,
        "evidence_files": 30177,
        "reconstructed": len(rebuilt["files"]),
        "kits": 16,
        "physical": False,
        "handoff": digest(clone / "build/handoff/receipt.json"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="separate download directory")
    parser.add_argument("--fetch", action="store_true", help="download missing files")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--starter", action="store_true", help="only the small carry kit")
    mode.add_argument(
        "--rebuild", type=Path, help="new directory for full offline replay"
    )
    args = parser.parse_args()
    require(not args.directory.is_symlink(), "ordinary download directory required")
    src = args.directory.resolve()
    if args.rebuild:
        dest = args.rebuild.resolve()
        require(
            not dest.exists()
            and dest != src
            and src not in dest.parents
            and dest not in src.parents,
            "use two separate directories and a new rebuild location",
        )
        if args.fetch:
            collect(src, True)
        info = restore(src, dest)
    else:
        info = collect(src, args.fetch, args.starter)
    print("Public download verified", json.dumps(info, sort_keys=True), flush=True)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(
            "::notice title=Public download verified::"
            + json.dumps(info, sort_keys=True)
        )


if __name__ == "__main__":
    main()
