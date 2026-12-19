"""Build or compare the small offline carry study without unzipping input files.

The archive is a projection of this source tree. An exercise runs in a fresh
directory only after byte comparison with the local source projection.
"""

import argparse
import hashlib
import io
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = Path("benchmark/trace")
TARGET = ROOT / "output/replication/silicon-verdict-carry.zip"
PAGES = "https://nazeeh111.github.io/Silicon-Verdict/"
TRACES = (
    "bitproof.py",
    "crosscheck.py",
    "faults.py",
    "test_bitproof.py",
    "witnesses.json",
    "layouts.csv",
    "decisions.csv",
    "roster.json",
    "scores.json",
    "inputs.json.z",
    "routed.json.z",
    "predictions.json",
    "targets.json",
    "upstream/LICENSE",
)
VIEW = ("style.css", "data.js", "sources.js", "view.js", "index.html")


def require(value, message):
    if not value:
        raise ValueError(message)


def projection():
    paths = [
        "LICENSE",
        "NOTICE",
        "docs/mark.svg",
        *("docs/carry/" + s for s in VIEW),
        *(str(STUDY / s) for s in TRACES),
    ]
    entries = {s: (ROOT / s).read_bytes() for s in paths}
    entries["README.md"] = (ROOT / STUDY / "bitproof.md").read_bytes()
    # Other sections stay online. Preserve local state, scripts and markup.
    name = "docs/carry/index.html"
    html = entries[name].decode("utf-8")
    for path, count in (("index.html", 2), ("probes/index.html", 1)):
        link = f'href="../{path}"'
        require(html.count(link) == count, "unexpected site link")
        html = html.replace(link, f'href="{PAGES}{path}"')
    entries[name] = html.encode("utf-8")
    entries["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(b).hexdigest()}  {s}\n" for s, b in sorted(entries.items())
    ).encode("ascii")
    return entries


def archive(entries):
    # Store the short files without compression so zlib revisions cannot change
    # the download. The two large JSON input tables are already compressed.
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, value in sorted(entries.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, value)
    return data.getvalue()


def compare(file, expected):
    require(
        file.is_file()
        and not file.is_symlink()
        and file.stat().st_size == len(expected)
        and file.read_bytes() == expected,
        "different offline kit",
    )
    return hashlib.sha256(expected).hexdigest()


def exercise(contents, icarus=False):
    with tempfile.TemporaryDirectory() as tmp:
        # Members must exactly equal the trusted source projection.
        expected = projection()
        with zipfile.ZipFile(io.BytesIO(contents)) as z:
            require(z.namelist() == sorted(expected), "different member set or order")
            for name, b in expected.items():
                require(
                    z.getinfo(name).file_size == len(b) and z.read(name) == b,
                    "different archive member",
                )
                dst = Path(tmp) / name
                dst.parent.mkdir(exist_ok=True, parents=True)
                with dst.open("xb") as out:
                    out.write(b)
        for script in ("crosscheck", "bitproof", "test_bitproof", "faults"):
            args = [sys.executable, "-E", "-s", "-B", str(STUDY / (script + ".py"))]
            if script == "faults" and icarus:
                args.append("--icarus")
            subprocess.run(args, cwd=tmp, check=True, timeout=1200)
        actual = {
            str(p.relative_to(tmp)): p.read_bytes()
            for p in Path(tmp).rglob("*")
            if p.is_file()
        }
        require(actual == expected, "exercise changed files")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    target = cli.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", type=Path, help="new archive")
    target.add_argument(
        "--check", type=Path, nargs="?", const=TARGET, help="compare a local copy"
    )
    cli.add_argument(
        "--exercise", action="store_true", help="run the standalone checks"
    )
    cli.add_argument(
        "--icarus", action="store_true", help="exercise including Icarus Verilog"
    )
    args = cli.parse_args()
    entries = projection()
    content = archive(entries)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("xb") as output:
            output.write(content)
    value = compare(args.out or args.check, content)
    if args.exercise or args.icarus:
        exercise(content, args.icarus)
    print(
        f"Carry kit verified, {len(entries)} files, {len(content)} bytes, SHA-256 {value}"
    )


if __name__ == "__main__":
    main()
