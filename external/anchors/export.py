"""Create the local-only calibration explorer from verified external readings."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path

from . import gain, local_errors

HERE = Path(__file__).resolve().parent
UI = HERE.parents[1] / "docs" / "anchors"
OUTPUT = UI / "data.js"
SCRIPTS = ("../research.css", "gain.css", "data.js", "model.js", "view.js")
VERSION = "334871fa32fcec10b12292eace5902d83e7f3417"


def encode():
    proof = gain.certificate()
    gain.check(
        (gain.DIR / "reissue.json").read_bytes()
        == (json.dumps(proof, sort_keys=True, indent=2) + "\n").encode("ascii"),
        "changed exact intervals",
    )
    local = local_errors.certificate()
    gain.check(
        (gain.DIR / "local-errors.json").read_bytes()
        == (json.dumps(local, sort_keys=True, indent=2) + "\n").encode("ascii"),
        "local model",
    )
    levels, targets = gain.data()
    sets = json.loads((gain.DIR / "issue.json").read_bytes())["rules"]
    primary = json.loads(gain.input_bytes("results.json"))
    names = ["Decision", "Fit", "Distance", "Center", "Speed", "Interpolate"]
    rows = []
    for name in names:
        summary = primary["scores"][name]
        rows.append(
            [
                name,
                1 if name == "Center" else 4,
                summary["wrong"],
                summary["mean"][0] / 1e9,
                summary["max"][0] / 1e9,
            ]
        )
    doc = {
        "source": VERSION,
        "evidence": "External measurements. Hypothetical gains. No project hardware.",
        "attribution": "Tim Strobel (2026), DaRUS V1, doi:10.18419/DARUS-5866, CC BY 4.0. Transformed ratios and labels.",
        "denominator": primary["paired"],
        "summary": rows,
        "sets": [sets[name]["set"] for name in names[:2]],
        "anchors": {
            str(k): [*gain.GRID[k], float(q)]
            for k, q in sorted(levels[gain.PAIR].items())
        },
        "breaks": proof["reissue"]["crossings"],
        "local": local,
        "targets": [
            [*t, a, b, float(r)] for t, (a, b, r, _) in sorted(targets.items())
        ],
    }
    text = json.dumps(doc, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return ("globalThis.CalibrationRecords=" + text + ";\n").encode("ascii")


def links():
    result = (UI / "index.html").read_bytes()
    for file in SCRIPTS:
        key = file.encode()
        digest = sha256((UI / file).read_bytes()).hexdigest()[:12].encode()
        result, count = re.subn(
            rb'"' + re.escape(key) + rb'\?v=[a-z0-9]+"',
            b'"' + key + b"?v=" + digest + b'"',
            result,
        )
        gain.check(count == 1, "version in HTML for " + file)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    for name, operation in ((OUTPUT, encode), (UI / "index.html", links)):
        expected = operation()
        if args.write:
            name.write_bytes(expected)
        gain.check(name.read_bytes() == expected, "stale " + name.name)
    print("Six historical policies and 204 target ratios. All asset hashes match.")


if __name__ == "__main__":
    main()
