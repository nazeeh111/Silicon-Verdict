"""Recover the individual electrical warnings behind SV4's aggregate counts."""

import argparse
import json
from collections import Counter
from hashlib import sha256

from binding import PATH, check_offline, tree
from candidates import FROZEN
from flow import encoded, require
from reader import unpack

OUTPUT = FROZEN / "limits.json"
EMPTY = sha256(b"").hexdigest()


def reports(raw):
    for stage, name, receipt in (
        ("train", "train.json", "training-run.json"),
        ("evaluate", "physical.json", "evaluation-run.json"),
    ):
        check_offline(stage)
        manifest = json.loads((FROZEN / receipt).read_bytes())
        if raw:
            files = tree(manifest["commit"])
        for row in json.loads((FROZEN / name).read_bytes())["panel"]:
            key = row["task"] + "_" + row["method"]
            if raw:
                path = PATH + key + ".json"
                require(
                    sha256(files[path]).hexdigest()
                    == manifest["publication"]["files"][path],
                    path,
                )
                _, block = unpack(files[path])
            for side, route in row["routes"].items():
                for lib, view in route["views"].items():
                    require(
                        view["limits_sha256"] == EMPTY
                        and view["limit_violations"] == 0,
                        "expected empty routed report",
                    )
                    if raw:
                        require(
                            block[f"{side}/{lib}-limits.rpt"] == "", "routed warning"
                        )
            yield key, row["ideal"], block["tt-limits.rpt"] if raw else None


def verify(data, raw=False):
    total = Counter()
    affected = set()
    for key, view, original in reports(raw):
        text = data.get(key, "")
        require(sha256(text.encode()).hexdigest() == view["limits_sha256"], key)
        require(not raw or original == text, "archive mismatch")
        if text:
            affected.add(key)
            category = None
            count = 0
            for line in text.splitlines():
                if line.startswith("max "):
                    category = line.strip()
                if "VIOLATED" in line:
                    require(
                        category in ("max fanout", "max slew", "max capacitance"), line
                    )
                    count += 1
                    total[category] += 1
            require(count == view["limit_violations"] > 0, key)
        else:
            require(view["limit_violations"] == 0, key)
    require(set(data) == affected, "extra reports")
    print(
        len(affected),
        "pre-placement circuits",
        dict(total),
        "and 576 empty routed reports",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()
    if args.extract:
        result = {k: text for k, _, text in reports(True) if text}
        verify(result)
        with OUTPUT.open("xb") as stream:
            stream.write(encoded(result))
    else:
        verify(json.loads(OUTPUT.read_bytes()), args.raw)
