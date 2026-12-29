"""Generate a single self-contained page. No model downloads at viewing time."""

import argparse
import json
from fractions import Fraction as Q
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from . import forecast as f
from . import records, score

DOCS = f.HERE.parents[2] / "docs" / "bypass"
NAME = "index.html"


def evidence():
    raw = (records.HERE / score.RESULT).read_bytes()
    observed = json.loads(raw)
    predictions = f.locked()
    require(
        observed["registration"] == digest(formatted(predictions))
        and observed["decision"] == "HOLD"
        and observed["physical"] is observed["approved"] is False
        and observed["measurements"] == 0
        and observed["verdict"]["primary"]
        and not observed["verdict"]["higher_bit_prediction"],
        "scope",
    )
    paths = records.read()
    actual, _ = score.observations(paths)
    require(actual == observed["clearance_fs"], "extrema")
    return {
        "layouts": {
            k + "/" + t: {key: values[key] for key in ("sums", "bypass", "control_fs")}
            for (k, t), values in paths.items()
        },
        "observed": actual,
        "predicted": {
            k: {rule: float(Q(v)) for rule, v in row.items()}
            for k, row in predictions["predicted_fs"].items()
        },
        "errors": {
            rule: {"mae": float(Q(t["mae_fs"])), "misses": t["mistakes"]["250000"]}
            for rule, t in observed["errors"]["108"].items()
        },
        "sha": json.loads((records.HERE / records.INDEX).read_bytes())["tables"],
    }


def page():
    html = (f.HERE / "explorer.html.in").read_text()
    values = json.dumps(
        evidence(), sort_keys=True, ensure_ascii=True, separators=(",", ":")
    )
    parts = {"CSS": "explorer.css", "ENGINE": "engine.js", "VIEW": "explorer.js"}
    for key, filename in parts.items():
        marker = "%%" + key + "%%"
        raw = (f.HERE / filename).read_text()
        require(
            html.count(marker) == 1 and "</script" not in raw.lower(),
            "unexpected inclusion",
        )
        html = html.replace(marker, raw)
    require(html.count("%%DATA%%") == 1 and "<" not in values, "dataset")
    data = html.replace("%%DATA%%", values).encode()
    require(
        len(data) < 220000 and b"<script src" not in data and b"%%" not in data,
        "page budget",
    )
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    raw = page()
    if args.out:
        write(args.out, {NAME: raw})
    require(((args.out or DOCS) / NAME).read_bytes() == raw, "website changed")
    print("Verified", len(raw), "bytes, SHA-256", digest(raw))
