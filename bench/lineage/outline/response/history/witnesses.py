"""Inspect the actual constrained path reports behind the two failed fixed tests."""

import argparse
import json

from manufacturing.records import digest, formatted, require

from . import transfer as t

FILE = t.ROOT / "critical.json"
HASH = "75fa857db86347250f6728e53533d0ab1eb869f51ff1e6a157a352858d08ad27"
CORNERS = ("ff", "tt")


def queryset(links, queries):
    # Both sides of the narrowest interval, and their counterparts at TT.
    wanted = {}
    for c in CORNERS:
        for kind, lane in [("max", "6"), ("min", "7")]:
            label = "sub_conventional/stored/" + c + "/" + lane
            key = links[label][kind]
            desc, script, corner = queries[key]
            require(
                c == corner
                and t.mode(key, queries[key]) == kind
                and str(desc["lane"]) == lane,
                "different lane or process",
            )
            wanted[c + "/" + lane] = {
                "mode": kind,
                "key": key,
                "source_tcl": script,
                "executed_tcl": t.paired.extend(script),
                "description": desc,
            }
    return wanted


def recover(wanted, fetch, metadata):
    files = t.archives.raw(metadata, t.paired.STAGE, fetch)
    pairs = {}
    for label in t.LABELS:
        compressed = json.loads(files[t.PREFIX + label + ".json"])
        table = {k: json.loads(v) for k, v in t.run.unpack(compressed).items()}
        pairs[label] = {
            name: {k: v[info["key"]] for k, v in table.items()}
            for name, info in wanted.items()
        }
    return {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "evidence": "digital_model_sensitivity",
        "reference": t.HASH,
        "commands": wanted,
        "reports": pairs,
    }


def audit(document, wanted, results):
    buf = formatted
    require(
        document["reference"] == t.HASH
        and document["physical"] is document["approved"] is False
        and document["decision"] == "HOLD"
        and document["evidence"] == "digital_model_sensitivity"
        and buf(document["commands"]) == buf(wanted)
        and document["reports"].keys() == set(t.LABELS),
        "different command or evidence type",
    )
    for label, table in document["reports"].items():
        require(table.keys() == wanted.keys(), "missing corner or path")
        digits = 4 if label.startswith("image/") else 9
        limits = {}
        for tag, pair in table.items():
            req = wanted[tag]
            value = t.textlimits.measured(
                pair["text"], pair["json"], req["description"], req["mode"], digits
            )
            require(
                value == results["models"][label]["bounds_fs"][req["key"]],
                "different signed limit",
            )
            limits[tag] = value
        for c in CORNERS:
            ref = results["decisions"][label]["fixed"]["stored/" + c]
            lower, upper = limits[c + "/6"] + 25000, limits[c + "/7"] - 25000
            require(
                lower <= ref["lower_fs"] and upper >= ref["upper_fs"],
                "optimistic reported limits",
            )
            if label == "image/nominal":
                combined = results["decisions"]["common"]["fixed"]["stored/" + c]
                require(
                    lower == combined["lower_fs"] and upper == combined["upper_fs"],
                    "different active constraint",
                )
            print(
                label,
                c,
                lower / 1000,
                upper / 1000,
                "lane 6 and 7 limits only",
                flush=True,
            )


def replay(raw=False, fetch=False, write=False):
    data, meta = t.archives.read(t.paired.STAGE, t.NAMES, prefix=t.PREFIX, root=t.ROOT)
    t.check(data, meta)
    recorded = t.OUTPUT.read_bytes()
    require(digest(recorded) == t.HASH, "different build comparison")
    _, links, queries = t.base.roster()
    target = queryset(links, queries)
    if raw or fetch:
        table = recover(target, fetch, meta)
        body = formatted(table)
    else:
        body = FILE.read_bytes()
        table = json.loads(body)
    audit(table, target, json.loads(recorded))
    if write:
        require(raw or fetch, "raw records required")
        with FILE.open("xb") as out:
            out.write(body)
    else:
        require(
            digest(body) == HASH and body == FILE.read_bytes(),
            "critical evidence changed",
        )
    print(digest(body), "HOLD", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("raw", "fetch", "write"):
        cli.add_argument("--" + key, action="store_true")
    replay(**vars(cli.parse_args()))
