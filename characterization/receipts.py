"""Verify each archived result against its immutable public evidence tree."""

import argparse
import hashlib
import subprocess

from guard import strict
from library import ROOT

BASE = ROOT / ".work/foundry"
REMOTE = "https://github.com/nazeeh111/Silicon-Verdict.git"
BUILDS = {
    "first": (
        "48936182704",
        "2c162310f78ade9ed62de24ebaae37e77a7d4113",
        "e9fa886c34c7c501ada362a07f96b62e4c25af87e76979d63b8a5f5089391a50",
    ),
    "second": (
        "48938314080",
        "68c0542adbcc5a450328fe9f2be20adf796886a1",
        "562179e5d5a69195d3f55c67ef2ef875048e5d06dd1a62a6c924f1ce591afc4c",
    ),
    "sta": (
        "48939392864",
        "7e8b9225d36240f16f33d6a6e1e8824fbff07caf",
        "310d321f300685bdf813bd8b6341f08f3fd477eb74faba701703c50951175d68",
    ),
}


def hashfile(p):
    if not p.is_file() or p.is_symlink():
        raise ValueError("missing, non-regular or linked file " + p.name)
    return hashlib.sha256(p.read_bytes()).hexdigest()


def validate(name, fetch=False):
    run, revision, digest = BUILDS[name]
    d = BASE / name
    if not d.exists() and fetch:
        d.parent.mkdir(exist_ok=True, parents=True)
        subprocess.run(
            [
                "git",
                "clone",
                "--no-tags",
                "--single-branch",
                "--depth",
                "1",
                "--branch",
                "codex/evidence-" + run,
                REMOTE,
                str(d),
            ],
            check=True,
            timeout=900,
        )
        if (
            subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=d, text=True
            ).strip()
            != revision
        ):
            raise ValueError("evidence branch changed. Restore " + revision)
    if hashfile(d / "manifest.json") != digest:
        raise ValueError("manifest drift " + name)
    obj = strict((d / "manifest.json").read_text())
    if obj["conclusion"] != "success" or not obj["html_url"].endswith("/runs/" + run):
        raise ValueError("source run status or identity")
    for file, sha in obj["files"].items():
        if hashfile(d / file) != sha:
            raise ValueError("artifact digest differs " + file)
    print(name, run, len(obj["files"]), "verified outputs")
    return d


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    opts = parser.parse_args()
    for key in BUILDS:
        validate(key, opts.fetch)
