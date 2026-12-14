"""Check the original SPEFs against their own DEF and STA, one pin at a time."""

import argparse
import json
import re
from pathlib import Path

import binding
import interconnect
import programs as p
from programs import DATA, JOBS, encoded, require


def unquote(s):
    return s.replace("\\", "")


def def_nets(design):
    raw = design.split("\nEND SPECIALNETS\n")[1].split("\nEND NETS")[0]
    title, *entries = raw.strip().split("    - ")
    require(title.strip() == f"NETS {len(entries)} ;" and entries, "DEF size")
    pins = {}
    for item in entries:
        key, rest = item.split(None, 1)
        name = unquote(key)
        require(name not in pins, "DEF alias")
        connections = rest.split("+", 1)[0]
        require(re.fullmatch(r"(?:\(\s*\S+\s+\S+\s*\)\s*)+", connections), "DEF syntax")
        terms = [
            pin if ins == "PIN" else ins + ":" + pin
            for ins, pin in re.findall(r"\(\s*(\S+)\s+(\S+)\s*\)", connections)
        ]
        require(len(terms) == len(set(terms)) >= 2, "DEF terminals")
        pins[name] = sorted(map(unquote, terms))
    return pins


def spef_nets(spef):
    header, *blocks = spef.split("*D_NET ")
    names = re.findall(r"^(\*\d+) (\S+)$", header, re.MULTILINE)
    table = dict(names)
    require(len(table) == len(names) > 0, "SPEF name map")

    def identity(token):
        a, sep, b = token.partition(":")
        return unquote((table[a] if a.startswith("*") else a) + sep + b)

    result = {}
    for block in blocks:
        key = identity(block.split(None, 1)[0])
        require(key not in result, "SPEF alias")
        conn = block.split("*CONN\n")[1].split("*CAP\n")[0].splitlines()
        require(
            conn and all(x.startswith(("*I ", "*P ")) for x in conn), "SPEF terminals"
        )
        result[key] = sorted(identity(x.split()[1]) for x in conn)
    return result


def inspect(data, side, ref):
    route = data[side + "/routed.def"]
    spef = data[side + "/routed.spef"]
    require(
        binding.sha(route.encode()) == ref["def_sha256"]
        and binding.sha(re.sub(r"^\*DATE .*\n", "", spef, flags=re.MULTILINE).encode())
        == ref["spef_without_date_sha256"],
        "changed route",
    )
    s = spef_nets(spef)
    d = def_nets(route)
    errors = {
        k: {"def": d.get(k), "spef": s.get(k)}
        for k in sorted(d.keys() | s.keys())
        if d.get(k) != s.get(k)
    }
    g = interconnect.graph(spef)
    require(
        g["nets"] == ref["nets"] == len(s) == len(d)
        and sum(map(len, s.values())) == g["terminals"],
        "different sizes",
    )
    bad = {}
    for corner, v in ref["views"].items():
        lines = p.reader.cleaned(data[side + "/" + corner + "-annotation.rpt"])
        good = lines in (
            p.reader.POWER,
            ["Found 0 unannotated drivers.", "Found 0 partially unannotated drivers."],
        )
        require(lines and good == v["signal_annotation"], "annotation flag")
        if not good:
            bad[corner] = lines
    return {**g, "different_pins": errors, "sta_exceptions": bad}


def panel(stage, download):
    identity = json.loads((DATA / (stage + "-run.json")).read_bytes())
    meta = binding.links(stage, identity)
    refs = binding.reduced(stage)
    tree = binding.read_tree(identity["archive"], download)
    require(
        meta == json.loads(tree["manifest.json"])
        and set(tree) == {"manifest.json", "README.md", *meta["files"]}
        and all(binding.sha(tree[k]) == v for k, v in meta["files"].items()),
        "receipt tree",
    )
    result = {}
    for (t, m), ref in zip(JOBS, refs, strict=True):
        name = t + "_" + m
        mark, data = p.reader.unpack(tree[f"audit/{name}.json"])
        require(
            (mark["task"], mark["method"], mark["stage"], mark["success"])
            == (t, m, stage, True),
            "job",
        )
        result[name] = inspect(data, stage, ref[stage])
    return {
        "archive": identity["archive"],
        "rows": result,
        "stage": stage,
        "schema": "mirror-terminals-1",
    }


def read(stage):
    path = DATA / ("nets-" + stage + ".json")
    return json.loads(path.read_bytes())


def check(stage, obj):
    archive = json.loads((DATA / (stage + "-run.json")).read_bytes())["archive"]
    labels = {f"{t}_{m}" for t, m in JOBS}
    require(
        obj["archive"] == archive
        and obj["stage"] == stage
        and set(obj["rows"]) == labels
        and obj["schema"] == "mirror-terminals-1",
        "bad network set",
    )
    rows = obj["rows"]
    cells = {r["task"] + "_" + r["method"]: r[stage] for r in binding.reduced(stage)}
    for label, g in rows.items():
        ref = cells[label]
        require(
            g["nets"] == ref["nets"]
            and g["nodes"] >= g["terminals"] >= 2 * g["nets"]
            and g["resistors"]
            >= g["nodes"]
            - g["nets"]
            - sum(len(k["components"]) - 1 for k in g["disconnected"])
            and set(g["sta_exceptions"])
            == {k for k, v in ref["views"].items() if not v["signal_annotation"]},
            "network totals",
        )
    count = {
        k: sum(row[k] for row in rows.values())
        for k in ("nets", "nodes", "resistors", "terminals")
    }
    issues = [
        k
        for k, r in rows.items()
        if r["different_pins"] or r["sta_exceptions"] or r["disconnected"]
    ]
    print(stage, count, len(issues), "exceptions", issues[:12], flush=True)
    return issues


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "stage", choices=("left", "right", "both"), nargs="?", default="both"
    )
    cli.add_argument("--out", type=Path)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    args = cli.parse_args()
    for stage in ("left", "right") if args.stage == "both" else (args.stage,):
        obj = (
            panel(stage, args.fetch)
            if args.raw or args.out or args.fetch
            else read(stage)
        )
        check(stage, obj)
        name = "nets-" + stage + ".json"
        if args.out:
            args.out.mkdir(exist_ok=True, parents=True)
            with (args.out / name).open("xb") as f:
                f.write(encoded(obj))
        else:
            require(
                encoded(obj) == (DATA / name).read_bytes(), "different terminal audit"
            )
