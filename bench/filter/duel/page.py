"""Build and verify all policies packed into the offline comparison explorer."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from . import check, data, meter, read_meter, study
from .data import require

HERE = Path(__file__).resolve().parent
PAGE = HERE.parents[2] / "docs" / "compare" / "index.html"
STORE = HERE / "cases.json.gz"


def build(directory):
    out = {}
    for key, p in study.inputs("routes"):
        report = data.load(directory / (key + ".json"))
        obj = {"model": p, "results": report}
        if p["coupling"] == "separate":
            for name, lost in (("meter", 0), ("loss", 1)):
                obj[name] = meter.plan(p, 1000, lost)
        out[key] = obj
    return out


def audit(records):
    locked = data.load(HERE / "routes.json")
    expected = dict(study.inputs("routes"))
    require(set(records) == set(locked) == set(expected), "missing examples")
    for key, rec in records.items():
        p = rec["model"]
        item = rec["results"]
        require(
            p == expected[key]
            and data.digest(p) == locked[key]["model"]
            and data.digest(item) == locked[key]["proof"],
            "changed decision " + key,
        )
        for name in ("adaptive", "fixed"):
            check.verify(p, item[name])
        if p["coupling"] == "separate":
            for name, lost in (("meter", 0), ("loss", 1)):
                read_meter.verify(p, rec[name], 1000, lost)
    print(
        "Checked all 222 binary policies, 74 calibrated reading plans and their lower bounds."
    )


def encode(obj):
    audits = data.load(HERE / "audit.json")["guard"]
    for key, entry in obj.items():
        if key in audits:
            entry["guard"] = audits[key]
    body = data.raw(obj).decode()
    require("<" not in body and "&" not in body, "unexpected markup")
    records = data.load(HERE / "conflicts.json")
    from .overruns import review

    require(records == review(), "conflict examples changed")
    history = data.raw(records).decode()
    require("<" not in history and "&" not in history, "unexpected markup")
    template = (HERE / "desk.html").read_text()
    for tag, text in (
        ("APP", (HERE / "desk.js").read_text()),
        ("STYLE", (HERE / "desk.css").read_text()),
        ("DATA", body),
        ("ARCHIVE", history),
    ):
        require(template.count("@" + tag + "@") == 1, "template slot")
        template = template.replace("@" + tag + "@", text)
    return template.encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--build", action="store_true")
    opts = parser.parse_args()
    if opts.pack:
        obj = build(opts.pack)
        audit(obj)
        with (
            STORE.open("xb") as f,
            gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as g,
        ):
            g.write(data.raw(obj))
    rec = json.loads(gzip.decompress(STORE.read_bytes()))
    if opts.pack:
        require(rec == obj, "round trip")
    else:
        audit(rec)
    if not opts.pack or opts.build:
        raw = encode(rec)
        if opts.build:
            PAGE.parent.mkdir(exist_ok=True, parents=True)
            PAGE.write_bytes(raw)
        require(PAGE.read_bytes() == raw, "changed page")
        print(len(raw), hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
