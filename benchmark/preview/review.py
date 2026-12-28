"""Rehearse the one-file SV Open 01 change without editing the checkout's entries."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

BENCHMARK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCHMARK))
from check_pr import validate
from entry import compile_graph, decode, read_bytes, require, sha


def preview(source, public_fields, expected_sha, out):
    example = source is None
    if example:
        source = BENCHMARK / "example/entry.json"
    raw = read_bytes(source)
    if example:
        reference = json.loads((BENCHMARK / "example/receipt.json").read_bytes())
        require(
            sha(raw) == reference["payload_sha256"],
            "example file differs from reference",
        )
    obj = decode(raw)
    compile_graph(obj)  # Check the full schema before using any field as a path.
    identity = [obj[k] for k in ("id", "creator", "version")]
    if not example or public_fields is not None:
        require(
            public_fields == identity,
            "confirm the exact public ID, creator and version with --public-fields",
        )
    if expected_sha is not None:
        require(sha(raw) == expected_sha, "payload differs from expected SHA-256")

    name = obj["id"] + ".json"
    existing = BENCHMARK.parent / "entries"
    require(
        all(f.name.casefold() != name.casefold() for f in existing.iterdir()),
        "entry filename already in use",
    )
    change = {
        "status": "added",
        "filename": "entries/" + name,
        "sha": hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest(),
    }
    # Isolate the addition. Do not copy other submissions or adjacent input files.
    with tempfile.TemporaryDirectory(dir=Path.cwd(), prefix=".sv-open-") as tmp:
        before, after = Path(tmp) / "before", Path(tmp) / "after"
        before.mkdir()
        after.mkdir()
        (after / name).write_bytes(raw)
        receipt = validate(after, before, [change])
    require(receipt["payload_sha256"] == sha(raw), "validated bytes changed")
    if example:
        require(
            receipt["rtl_sha256"] == reference["rtl_sha256"],
            "example RTL differs from reference",
        )

    if out is not None:
        require(
            not out.resolve().is_relative_to(existing.resolve()),
            "choose an output folder outside entries",
        )
        out.mkdir(parents=True, exist_ok=False)
        target = out / change["filename"]
        target.parent.mkdir()
        with target.open("xb") as file:
            file.write(raw)
        require(read_bytes(target) == raw, "output differs from validated bytes")

    return {
        "scope": "Local one-file rehearsal only. No timing, rank or submission.",
        "would_add": change["filename"],
        "bytes": len(raw),
        "forecast": obj["forecast"],
        **{k: obj[k] for k in ("creator", "version", "source", "task", "license")},
        **receipt,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source",
        type=Path,
        nargs="?",
        help="one public JSON file (default is the excluded example)",
    )
    parser.add_argument(
        "--public-fields",
        nargs=3,
        metavar=("ID", "CREATOR", "VERSION"),
        help="required for your file, must match its public identifiers",
    )
    parser.add_argument(
        "--sha256", help="expected payload digest from the local editor"
    )
    parser.add_argument(
        "--out", type=Path, help="save only entries/<id>.json inside a new directory"
    )
    args = parser.parse_args()
    try:
        report = preview(args.source, args.public_fields, args.sha256, args.out)
    except FileExistsError:
        parser.error("choose a fresh output directory")
    except OSError:
        parser.error("cannot read input or write review files")
    except RecursionError:
        parser.error("JSON nesting too deep")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
