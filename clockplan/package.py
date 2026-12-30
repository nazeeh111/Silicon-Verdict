"""Rebuild the portable Python app from named tracked modules and public models."""

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from . import examples
from .records import require

HERE = Path(__file__).resolve().parent
DEST = HERE.parent / "output" / "replication" / "silicon-verdict-clockplan.pyz"
MODULES = (
    "__init__.py",
    "__main__.py",
    "records.py",
    "solve.py",
    "audit.py",
    "sheets.py",
    "view.py",
    "report.html.in",
    "starter.csv",
    "opensta.py",
    "fixture.py",
    "targets.py",
)
ENTRY = b"from clockplan.__main__ import main\nmain()\n"


def members():
    # Never scan the working tree, home directory or operator-created outputs.
    docs = {"clockplan/" + k: (HERE / k).read_bytes() for k in MODULES}
    docs["__main__.py"] = ENTRY
    docs["LICENSE"] = (HERE.parent / "LICENSE").read_bytes()
    docs["clockplan/adder.csv"] = examples.encode(examples.adder())
    for name in ("binary", "signed"):
        docs["clockplan/" + name + ".csv"] = examples.encode(examples.feedback(name))
    return docs


def pack(docs):
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w") as z:
        for name, data in sorted(docs.items()):
            entry = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return result.getvalue()


def verify(raw, docs):
    require(
        raw.startswith(b"PK\x03\x04") and raw.endswith(b"\x00\x00"),
        "unexpected wrapper",
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(
            z.namelist() == sorted(docs) and z.testzip() is None and not z.comment,
            "archive inventory",
        )
        for record in z.infolist():
            require(
                record.date_time == (2000, 1, 1, 0, 0, 0)
                and not record.extra
                and not record.comment
                and record.external_attr == 0o100644 << 16
                and record.compress_type == zipfile.ZIP_DEFLATED
                and z.read(record) == docs[record.filename],
                "unexpected member " + record.filename,
            )


def identity(raw):
    return hashlib.sha256(raw).hexdigest()


def exercise(path):
    """Isolated interpreter, empty working directory and no imports from checkout."""
    with tempfile.TemporaryDirectory(prefix="verdict-replay-") as d:

        def call(*args):
            return subprocess.run(
                [sys.executable, "-I", "-B", str(path), *args],
                cwd=d,
                capture_output=True,
                text=True,
                check=True,
            ).stdout

        call("--example-map", "example")
        source = str(Path("example") / "map.csv")
        call("--sta-map", source, "--budget", "1", "--out", "from-sta")
        require(
            "770 ps" in call("--sta-map", source, "--verify", "from-sta"),
            "portable map",
        )
        sampled = call(
            "--demo",
            "adder",
            "--budget",
            "2",
            "--rate-gsps",
            "16",
            "--reader-ps",
            "2",
            "--goal",
            "1/128",
        )
        require(
            "1/4294967296" in sampled and "More settings alone cannot help" in sampled,
            "sampled limit",
        )
        call("--demo", "starter", "--export", "input.csv")
        require(
            (Path(d) / "input.csv").read_bytes() == (HERE / "starter.csv").read_bytes(),
            "starter",
        )
        call("input.csv", "--out", "report")
        require(
            "verified every output byte" in call("input.csv", "--verify", "report"),
            "verification",
        )
        call(
            "--demo", "adder", "--budget", "2", "--keep-ps", "47901", "--out", "pinned"
        )
        verified = call("--demo", "adder", "--verify", "pinned")
        require("129/8388608" in verified and "1/128" in verified, "retained request")
        call("--demo", "adder", "--budget", "3", "--out", "adder")
        summary = json.loads((Path(d) / "adder" / "plan.json").read_bytes())
        require(
            summary["fraction"] == "3/256"
            and summary["last_delivery_fs"] == 26802
            and summary["requests_fs"] == [44815000, 45067000, 45351000],
            "portable adder",
        )
        for demo, fraction in (("binary", "112/409"), ("signed", "24/409")):
            require(
                fraction in call("--demo", demo, "--budget", "3", "--setup-only"),
                "portable " + demo,
            )
        print(
            "Isolated replay passed for the CSV, synthetic STA reports and three archived models."
        )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--write", type=Path, help="build a new portable executable at a fresh path"
    )
    cli.add_argument(
        "--exact", action="store_true", help="also require an identical DEFLATE stream"
    )
    cli.add_argument(
        "--exercise",
        action="store_true",
        help="run the new archive away from the checkout",
    )
    a = cli.parse_args()
    dest = (a.write or DEST).absolute()
    docs = members()
    raw = pack(docs)
    verify(raw, docs)
    if a.write:
        with dest.open("xb") as f:
            f.write(raw)
    saved = dest.read_bytes()
    verify(saved, docs)
    require(not a.exact or saved == raw, "different compressed bytes")
    if a.exercise:
        # Always execute our own reconstructed bytes, not a candidate with
        # undetected extra ZIP metadata or arbitrary prefixes.
        if raw == saved:
            exercise(dest)
        else:
            with tempfile.TemporaryDirectory(prefix="verdict-build-") as d:
                app = Path(d) / "clockplan.pyz"
                app.write_bytes(raw)
                exercise(app)
    print(
        len(docs),
        "matching members,",
        len(saved),
        "bytes. Archive SHA-256",
        identity(saved),
    )
    print("Identical compression", saved == raw)


if __name__ == "__main__":
    main()
