"""Archive and verify each held stage. Run only in the study checkout."""

import argparse
import re
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import readback as reader
import run

need = reader.require


def pack(root, audit):
    frozen = reader.public_file("frozen.json")
    need(reader.sha(reader.seq(frozen)) == reader.CONFIG, "changed freeze")
    stage = "audit" if audit else "select"
    target = "audit.json.z" if audit else "choices.json.z"
    menu = "audit-report.json" if audit else "choice-report.json"
    if audit:
        prior = reader.public_file("choices.json.z")
    data = {}
    summary = {}
    for label in reader.NAMED:
        folder = root / label
        if not audit:
            need(not (folder / "audit").exists(), "late registration")
        config = frozen["freeze"][label]
        reader.equal(run.prepare.confirm(folder), config)
        run.execute(folder, stage, check_only=True)
        first = reader.local(folder, "select")
        if audit:
            reader.equal(prior[label], first)
            record = reader.local(folder, stage)
        else:
            record = first
        data[label] = record
        reports = len(record["reports"]) + (len(first["reports"]) if audit else 0)
        need(len(list(folder.rglob("timing.json"))) == reports, "additional report")
        row, _ = reader.examine(config, first, record if audit else None)
        summary[label] = row
    raw = reader.seq(data)
    need(
        not re.search(rb"/Users/|/private/|/home/|\.work/|github_pat_|ghp_", raw),
        "local path in archived report",
    )
    if not (HERE / target).exists():
        run.seal(HERE / target, zlib.compress(raw, 9))
    reader.equal(reader.public_file(target), data)
    doc = {
        "frozen": reader.FROZEN,
        "stage": stage,
        "records_sha256": reader.sha(raw),
        "summary": summary,
        "hardware_measurements": 0,
    }
    run.seal(HERE / menu, reader.seq(doc))
    print(stage, len(raw), "uncompressed bytes", reader.sha(raw))
    for name, r in summary.items():
        print(name, r["chosen"], r["first_stage"], r["strict"], r["first_margin_ps"])


if __name__ == "__main__":
    opts = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    opts.add_argument("directory", type=Path)
    opts.add_argument("--audit", action="store_true")
    args = opts.parse_args()
    pack(args.directory, args.audit)
