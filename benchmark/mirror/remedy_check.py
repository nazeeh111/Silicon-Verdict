"""Verify a post-outcome repair experiment without substituting a new result."""

import argparse
import json
import re
from itertools import combinations
from pathlib import Path

import binding
import checker
import net_check
import predict
import programs as p
import remedy as r
from programs import DATA, METHODS, encoded, require

KEYS = [r.case(policy, m) for policy in r.POLICIES for m in METHODS]
WORKFLOW = ".github/workflows/remedy.yml"
FILES = [r.OUTPUT, "remedy-run.json", "remedy-pins.json"]


def validate(data, identity, names):
    meta = identity["manifest"]
    rev = meta["head_sha"]
    (entry,) = meta["artifacts"]
    require(
        re.fullmatch("[a-f0-9]{40}", identity["archive"])
        and re.fullmatch("[a-f0-9]{40}", rev)
        and meta["path"] == WORKFLOW
        and meta["conclusion"] == "success"
        and re.fullmatch(
            re.escape(binding.URL) + "/actions/runs/[0-9]+", meta["html_url"]
        )
        and entry["name"] == "audit-remedy-" + rev
        and entry["selected"] == 37
        and set(meta["files"]) == {"audit/" + k + ".json" for k in [*KEYS, "remedy"]},
        "repair archive",
    )
    require(
        binding.sha(encoded(data)) == meta["files"]["audit/" + r.OUTPUT]
        and data["tools"] == checker.doc("prepare")["tools"]
        and data["task"] == r.TARGET
        and data["evidence"] == "asic_model"
        and data["plan"] == p.hashfile(p.BASE / "incomplete/plan.md") == r.PROTOCOL
        and data["schema"] == "mirror-recovery-1"
        and data["post_outcome"] is True
        and data["device_tested"] is data["manufacture"] is False
        and data["script_sha256"]
        == {k: binding.sha(r.script(k).encode()) for k in r.POLICIES},
        "repair identity",
    )
    require(set(data["results"]) == set(KEYS) == set(names), "policy coverage")
    for key in KEYS:
        method = key.split("_")[1]
        base = data["results"][r.case("base", method)]
        pair = data["results"][key]
        require(set(pair) == set(r.SIDES) == set(names[key]), "missing pinout")
        for side, row in pair.items():
            source = row["assessment"]
            require(
                row["strict"] is predict.qualifying(source)
                and row["connectivity"]["nets"] == source["nets"],
                "eligibility",
            )
            require(
                all(
                    row["connectivity"][k] == v
                    for k, v in names[key][side].items()
                    if k not in ("sta_exceptions", "different_pins")
                ),
                "connectivity readback",
            )
            if key.split("_")[0] in r.FIXED:
                require(
                    all(
                        source[k] == base[side]["assessment"][k]
                        for k in ("def_sha256", "net_sha256")
                    ),
                    "fixed layout changed",
                )
    return meta


def raw(key, download=False):
    tree = binding.read_tree(key, download)
    meta = json.loads(tree["manifest.json"])
    manifest = {"manifest": meta, "archive": key}
    require(
        set(tree) == {"manifest.json", "README.md", *meta["files"]}
        and all(binding.sha(tree[k]) == v for k, v in meta["files"].items())
        and re.fullmatch("[a-f0-9]{40}", meta["head_sha"]),
        "unexpected archive content",
    )
    version = meta["head_sha"]
    if download:
        binding.git("fetch", "--no-tags", binding.URL + ".git", version)
    binding.source("right", meta)
    for name in [
        WORKFLOW,
        *(
            "benchmark/mirror/" + f
            for f in (
                "incomplete/plan.md",
                "remedy.py",
                "interconnect.py",
                "analysis_lock.py",
                "records/analysis.json",
            )
        ),
    ]:
        require(
            binding.git("show", version + ":" + name) == (p.ROOT / name).read_bytes(),
            "different engineering inputs",
        )
    with p.tool_context():
        data = r.summary(
            lambda name: tree["audit/" + name],
            r.prior(),
            checker.doc("prepare")["tools"],
        )
    require(encoded(data) == tree["audit/" + r.OUTPUT], "reconstructed summary differs")
    names = {}
    for name in KEYS:
        _, files = p.reader.unpack(tree["audit/" + name + ".json"])
        names[name] = {
            side: net_check.inspect(
                files, side, data["results"][name][side]["assessment"]
            )
            for side in r.SIDES
        }
    validate(data, manifest, names)
    print("Verified 72 complete placements and their two-edge proofs")
    return data, manifest, names


def summarize(data, manifest, names):
    validate(data, manifest, names)
    rows = data["results"]
    # Compare all twelve reference cases to independently acquired census records.
    for pin in r.SIDES:
        original = {
            v["method"]: v[pin] for v in binding.reduced(pin) if v["task"] == r.TARGET
        }
        for m in METHODS:
            base = rows[r.case("base", m)][pin]["assessment"]
            require(base == original[m], "control did not reproduce " + m + " " + pin)
    groups = {}
    ref = {}
    for policy in r.POLICIES:
        issues = []
        tt = {}
        counts = {
            k: 0
            for k in (
                "changed_def",
                "changed_netlist",
                "changed_spef",
                "qualified",
                "connectivity_ok",
                "sta_ok",
                "eligible",
            )
        }
        shifts = []
        for m in METHODS:
            key = r.case(policy, m)
            costs = []
            for pin in r.SIDES:
                row = rows[key][pin]
                side = row["assessment"]
                base = rows[r.case("base", m)][pin]["assessment"]
                verification = names[key][pin]
                good = not any(
                    verification[k] for k in ("different_pins", "disconnected")
                )
                adc = not verification["sta_exceptions"]
                ok = good and adc and row["strict"]
                counts["connectivity_ok"] += int(good)
                counts["sta_ok"] += int(adc)
                counts["qualified"] += int(ok)
                counts["eligible"] += int(side["eligible"])
                for label, f in [
                    ("def", "def_sha256"),
                    ("netlist", "net_sha256"),
                    ("spef", "spef_without_date_sha256"),
                ]:
                    counts["changed_" + label] += int(side[f] != base[f])
                if not ok:
                    issues.append(m + "_" + pin)
                costs.append(side["views"]["tt"]["period_fs"])
                shifts.append(costs[-1] - base["views"]["tt"]["period_fs"])
            tt[m] = max(costs)
        if policy == "base":
            ref = tt
        inversions = [
            [i, j]
            for i, j in combinations(METHODS, 2)
            if (tt[i] - tt[j]) * (ref[i] - ref[j]) < 0
        ]
        groups[policy] = {
            **counts,
            "maximum_absolute_tt_shift_fs": max(map(abs, shifts)),
            "issues": issues,
            "max_pinout_tt_fs": tt,
            "admissible_model_minima": [
                m for m, v in tt.items() if v == min(tt.values())
            ]
            if not issues
            else [],
            "strict_inversions_vs_diagnostic_base": inversions,
        }
        print(
            policy,
            counts["qualified"],
            issues,
            "DEF",
            counts["changed_def"],
            "SPEF",
            counts["changed_spef"],
            "max shift",
            max(map(abs, shifts)),
            groups[policy]["admissible_model_minima"],
        )
    return {
        "policies": groups,
        "evidence": "diagnostic_after_failure",
        "replacement": False,
        "manufacture": False,
        "source": binding.sha(encoded(data)),
        "archive": manifest["archive"],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--at")
    cli.add_argument("--out", type=Path)
    cli.add_argument("--write-report", type=Path)
    opt = cli.parse_args()
    require(bool(opt.at) == bool(opt.out), "new archive needs --at and --out")
    if opt.at or opt.raw or opt.fetch:
        evidence = raw(opt.at or checker.doc("remedy-run")["archive"], opt.fetch)
    else:
        evidence = tuple(json.loads((DATA / f).read_bytes()) for f in FILES)
    if opt.out:
        opt.out.mkdir(parents=True, exist_ok=False)
    for name, value in zip(FILES, evidence, strict=True):
        path = (opt.out or DATA) / name
        if opt.out:
            with path.open("xb") as stream:
                stream.write(encoded(value))
        require(path.read_bytes() == encoded(value), "stale " + name)
    if not opt.out:
        report = encoded(summarize(*evidence))
        if opt.write_report:
            with opt.write_report.open("xb") as stream:
                stream.write(report)
        else:
            require(
                (DATA / "remedy-report.json").read_bytes() == report,
                "different control results",
            )
