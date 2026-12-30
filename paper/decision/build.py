"""Render and check the two-file submission. Run from the repository root."""

import argparse
import json
import runpy
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import paired_build as kit

STAMP = int(datetime(2026, 12, 30, tzinfo=UTC).timestamp())


def main(args):
    spec = runpy.run_path(str(HERE / "numbers.py"))
    name = spec["NAME"]
    pdf = kit.ROOT / "output" / "pdf" / (name + ".pdf")
    source = HERE / (name + "-source.tar.gz")
    doc = HERE / "publication.json"
    files = kit.included(spec, HERE)
    packaged = kit.bundle(files, STAMP)
    if not args.publish:
        kit.check(source.read_bytes() == packaged, "source archive changed")
        packaged = source.read_bytes()
    contents = kit.read(packaged)
    kit.check(contents == files, "wrong source bytes")
    observations = {}
    for path in spec["INPUTS"]:
        buf = (kit.ROOT / path).read_bytes()
        if args.publish:
            sealed = subprocess.check_output(
                ["git", "--no-replace-objects", "show", spec["PIN"] + ":" + path],
                cwd=kit.ROOT,
            )
            kit.check(buf == sealed, "changed analysis input " + path)
        observations[path] = kit.sha(buf)
    data = pdf.read_bytes() if args.check else kit.build(contents, args, spec, STAMP)
    if args.publish:
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(data)
        source.write_bytes(packaged)
    if args.exact:
        kit.check(pdf.read_bytes() == data, "recompiled PDF differs")
    receipt = {
        "analysis": spec["PIN"],
        "inputs": observations,
        "source_date_epoch": STAMP,
        "independent_field_measurements": 0,
        "project_hardware_measurements": 0,
        "external_oscillator_rows": 1770,
        "source_sha256": kit.sha(packaged),
        "files": {k: kit.sha(v) for k, v in contents.items()},
        "references": spec["REFS"],
        "pages": len(spec["ANCHORS"]),
        "published_pdf_sha256": kit.sha(pdf.read_bytes()),
    }
    expected = (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode("ascii")
    if args.publish:
        doc.write_bytes(expected)
    kit.check(doc.read_bytes() == expected, "metadata changed")
    print("Checked published package", kit.sha(packaged))
    print("PDF", kit.sha(data), len(data), "bytes")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    group = p.add_mutually_exclusive_group(required=True)
    for option in ("publish", "check", "from-package"):
        group.add_argument("--" + option, action="store_true")
    for option in ("render", "exact", "texlive", "offline"):
        p.add_argument("--" + option, action="store_true")
    args = p.parse_args()
    kit.check(
        not args.publish or (not args.texlive and args.render), "render the publication"
    )
    kit.check(
        not args.check or not (args.exact or args.render or args.texlive),
        "compile to inspect",
    )
    args.study = "decision"
    main(args)
