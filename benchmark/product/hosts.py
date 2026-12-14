"""Check a two-host, two-input, three-seed FPGA crossover from both route archives."""

import argparse
import json
import subprocess
from statistics import median

from asic.recurrence import archives

from . import cross, issue
from .sources import DATA, HERE, LABELS, ROOT, dump, need, put, sha

RECEIPT = DATA / "products-cross.json"
PIN = "f33eca1b3d872e6f7cfaa41efa7211b83f048ba766c4a72da6843c67eb4d3772"
LINUX = DATA / "linux-cross"
PREFIX = "audit/product/crossover/data/"
OUT = DATA / "host-order.json"


def compare(hosts):
    a, b = [hosts[k] for k in cross.HOSTS]
    need(
        a["tools"]["version"] == b["tools"]["version"]
        and a["tools"]["binary"] != b["tools"]["binary"],
        "unmatched release or redundant executable",
    )
    table = {}
    totals = {
        "same_graph": 0,
        "same_cones": 0,
        "input_seed_matches": {},
        "previous_seed_matches": {},
    }
    for k in LABELS:
        mac, linux = a["rows"][k], b["rows"][k]
        shared = ("connectivity", "cones", "macos", "linux")
        need(
            all(mac[i] == linux[i] for i in shared),
            "crossover disagreement on original input",
        )
        totals["same_graph"] += int(mac["connectivity"])
        totals["same_cones"] += int(mac["cones"])
        row = {}
        for host, data in (("macos", mac), ("linux", linux)):
            repeats = {r: data[cross.identifier(r, host)] for r in cross.HOSTS}
            left, right = repeats.values()
            need(
                all(
                    len(x) == 3 and all(type(v) is int and v > 0 for v in x)
                    for x in [left, right, data[host]]
                ),
                "seed inventory",
            )
            n = sum(x == y for x, y in zip(left, right, strict=True))
            same = sum(
                q == p
                for values in (left, right)
                for q, p in zip(values, data[host], strict=True)
            )
            row[host] = {
                "inputs": repeats,
                "original": data[host],
                "median_ps": median(data[host]),
                "same_with_either_input": n,
                "matches_original": same,
            }
            for field, count in (
                ("input_seed_matches", n),
                ("previous_seed_matches", same),
            ):
                totals[field][host] = totals[field].get(host, 0) + count
        row["linux_minus_macos_ps"] = (
            row["linux"]["median_ps"] - row["macos"]["median_ps"]
        )
        table[k] = row
    need(
        a["summary"]["macos_vs_linux"] == b["summary"]["macos_vs_linux"],
        "baseline table",
    )
    return {
        "original": a["summary"]["macos_vs_linux"],
        "rows": table,
        "totals": totals,
        "physical": False,
        "approved": False,
        "reports": {h: sha(dump(t)) for h, t in hosts.items()},
        "provenance": sha(RECEIPT.read_bytes()),
    }


def inspect(raw=False, fetch=False, record=False):
    proof = json.loads(RECEIPT.read_bytes())
    need(sha(RECEIPT.read_bytes()) == PIN, "unbound paired comparison")
    manifest = archives.check(proof, "products-cross")
    names = {
        "comparison.json",
        *(h + "-" + k + ".json" for h in cross.HOSTS for k in LABELS),
    }
    need(
        manifest["files"] == {PREFIX + f: sha((LINUX / f).read_bytes()) for f in names}
        and manifest["artifacts"][0]["selected"] == len(names) == 45,
        "wrong crossover coverage",
    )
    if raw or fetch:
        archives.raw(proof, "products-cross", fetch)
        for path in [
            *issue.INPUTS,
            issue.SOURCE,
            issue.BEFORE,
            HERE / "cross.py",
            HERE / "replica.py",
            HERE / "hosts.md",
            HERE / "followup.md",
            cross.replica.MACHINE / "paths.json",
            DATA / "products-screen.json",
        ]:
            gitpath = path.relative_to(ROOT).as_posix()
            blob = subprocess.check_output(
                ["git", "show", manifest["head_sha"] + ":" + gitpath], cwd=ROOT
            )
            need(blob == path.read_bytes(), "wrong sealed input " + gitpath)
        source, version = cross.sources(fetch)
        hosts = {
            k: cross.check(source, version, folder, False, k)
            for k, folder in zip(cross.HOSTS, [cross.PRIMARY, LINUX], strict=True)
        }
    else:
        hosts = {
            h: json.loads((d / "comparison.json").read_bytes())
            for h, d in zip(cross.HOSTS, [cross.PRIMARY, LINUX], strict=True)
        }
        need(
            sha((cross.PRIMARY / "comparison.json").read_bytes()) == cross.PIN,
            "local comparison",
        )
        for h, d in zip(cross.HOSTS, [cross.PRIMARY, LINUX], strict=True):
            need(
                hosts[h]["archives"]
                == {
                    item: sha((d / item).read_bytes())
                    for item in names - {"comparison.json"}
                },
                "raw timing file changed",
            )
    results = compare(hosts)
    if record and raw:
        put(OUT, dump(results))
    need(OUT.read_bytes() == dump(results), "host comparison changed")
    print(results["totals"], results["original"])
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("raw", "fetch", "record"):
        p.add_argument("--" + k, action="store_true")
    a = p.parse_args()
    inspect(a.raw or a.fetch, a.fetch, a.record)
