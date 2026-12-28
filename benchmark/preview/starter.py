"""Recreate the small, source-only SV Open 01 participant download."""

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = "sv-open-01"
OUTPUT = ROOT / "output/replication" / (NAME + ".zip")
SITE = "https://nazeeh111.github.io/Silicon-Verdict/"
RULES = "https://github.com/nazeeh111/Silicon-Verdict/blob/main/benchmark/README.md"
# An explicit list keeps private drafts, submissions and unrelated evidence out.
SOURCES = (
    "LICENSE",
    "NOTICE",
    "benchmark/check_pr.py",
    "benchmark/entry.py",
    "benchmark/example/add.json",
    "benchmark/example/entry.json",
    "benchmark/example/receipt.json",
    "benchmark/example/reply.json",
    "benchmark/preview/review.py",
    "benchmark/preview/test_review.py",
    "benchmark/propose.py",
    "benchmark/test_entries.py",
    "docs/mark.svg",
    "docs/studio/index.html",
    "docs/studio/studio.css",
    "docs/studio/studio.js",
    "entries/README.md",
    "scripts/designs.py",
    "scripts/screen.py",
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(name):
    path = ROOT / name
    require(path.is_file() and path.resolve() == path, f"invalid source {name}")
    return path.read_bytes()


def members():
    files = {name: read(name) for name in SOURCES}
    files["README.md"] = read("benchmark/preview/start.md")
    # The results index and the rulebook live online. Keep the local JS, CSS,
    # entry compiler, PR validation and examples byte-identical to the checkout.
    for name, old, new, count in (
        ("docs/studio/index.html", 'href="../index.html', 'href="' + SITE, 2),
        ("entries/README.md", "](../benchmark/README.md)", "](" + RULES + ")", 1),
    ):
        raw = files[name]
        require(raw.count(old.encode()) == count, "navigation changed")
        files[name] = raw.replace(old.encode(), new.encode())
    files["SHA256SUMS"] = "".join(
        f"{digest(files[name])}  {name}\n" for name in sorted(files)
    ).encode("ascii")
    return files


def pack(files):
    out = io.BytesIO()
    # Uncompressed, stable member metadata keeps the bytes independent of zlib.
    with zipfile.ZipFile(out, "w") as z:
        for name in sorted(files):
            entry = zipfile.ZipInfo(f"{NAME}/{name}", (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, files[name])
    return out.getvalue()


def unpack(data, folder):
    files = members()
    require(data == pack(files), "archive differs from trusted checkout")
    require(
        folder.absolute() == folder.resolve() and not folder.exists(),
        "choose a new, unlinked folder",
    )
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        require(z.testzip() is None, "archive CRC")
        folder.mkdir()
        for name, raw in files.items():
            target = folder / name
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("xb") as f:
                f.write(z.read(f"{NAME}/{name}"))
            require(target.read_bytes() == raw, f"changed member {name}")


def exercise(data):
    with tempfile.TemporaryDirectory(prefix="sv-open-") as t:
        kit = Path(t).resolve() / "entrant workspace"
        unpack(data, kit)

        def run(*args):
            p = subprocess.run(
                [sys.executable, "-EsB", *args],
                cwd=kit,
                check=True,
                stdout=subprocess.PIPE,
                timeout=300,
            )
            return p.stdout

        reviewer = "benchmark/preview/review.py"
        example = json.loads(run(reviewer))
        require(
            example["checked_inputs"] == 65536
            and example["evidence"] == "functional_enumeration",
            "worked example",
        )
        require(not (kit / "scratch").exists(), "preview wrote an entry")
        prompt = run("benchmark/propose.py", "fir35")
        run(
            "benchmark/propose.py",
            "fir35",
            "--reply",
            "benchmark/example/reply.json",
            "--id",
            "example",
            "--creator",
            "Codex",
            "--version",
            "GPT-6",
            "--out",
            "scratch",
        )
        require(
            (kit / "scratch/prompt.txt").read_bytes() == prompt, "prompt disagreement"
        )
        raw = (kit / "scratch/entry.json").read_bytes()
        require(
            raw == (kit / "benchmark/example/entry.json").read_bytes(), "import bytes"
        )
        review = json.loads(
            run(
                reviewer,
                "scratch/entry.json",
                "--public-fields",
                "example",
                "Codex",
                "GPT-6",
                "--sha256",
                digest(raw),
                "--out",
                "review",
            )
        )
        require(review == example, "import receipt")
        produced = {
            p.relative_to(kit / "review").as_posix()
            for p in (kit / "review").rglob("*")
            if p.is_file()
        }
        require(
            produced == {"entries/example.json"}
            and (kit / "review/entries/example.json").read_bytes() == raw,
            "unexpected material in review",
        )
        run("benchmark/preview/test_review.py")
        run("-m", "unittest", "discover", "-s", "benchmark", "-p", "test_entries.py")
        print(
            "Example import, 65,536 pairs, one-file preview and validator tests passed."
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--write", type=Path, help="write a new ZIP after checking it")
    mode.add_argument(
        "--extract", type=Path, help="verify and unpack to this new folder"
    )
    p.add_argument(
        "--exercise",
        action="store_true",
        help="test the archived programs in isolation",
    )
    args = p.parse_args()
    files = members()
    expected = pack(files)
    if args.write:
        require(
            args.write.absolute() == args.write.resolve() and not args.write.exists(),
            "output must be new",
        )
        data = expected
    else:
        data = OUTPUT.read_bytes()
        require(data == expected, "stale participant kit")
    if args.exercise:
        exercise(data)
    if args.extract:
        unpack(data, args.extract)
    if args.write:
        with args.write.open("xb") as f:
            f.write(data)
        require(args.write.read_bytes() == data, "output bytes")
    print(len(files), "members,", len(data), "bytes. SHA-256", digest(data))


if __name__ == "__main__":
    main()
