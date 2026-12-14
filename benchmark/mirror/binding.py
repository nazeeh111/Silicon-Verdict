"""Authenticate the stage and independently read its input bytes before installing it."""

import argparse
import csv
import io
import json
import re
import subprocess
import tarfile
from hashlib import sha256
from pathlib import Path
from statistics import median

import engine
import programs as p
from programs import DATA, JOBS, ROOT, encoded, hashfile, require

URL = "https://github.com/nazeeh111/Silicon-Verdict"
STAGES = ("prepare", "left", "right")
ROUTING = (
    ".github/workflows/mirror.yml",
    "benchmark/mirror/engine.sh",
    "benchmark/mirror/engine.py",
    "benchmark/mirror/programs.py",
    "benchmark/mirror/test_programs.py",
    "benchmark/mirror/plan.md",
    "benchmark/portability/flow.py",
    "benchmark/portability/reader.py",
    "benchmark/portability/candidates.py",
    "benchmark/portability/design.sdc",
    "benchmark/portability/route.tcl",
    "benchmark/portability/read.tcl",
    "benchmark/recoding/circuits.py",
    "benchmark/recoding/infer.py",
    "characterization/cmos5l.json",
    "characterization/library.py",
    "scripts/ci-toolchain.sh",
    "scripts/transfer.py",
    "scripts/screen.py",
    "scripts/designs.py",
)
PREDICTION = (
    "benchmark/mirror/binding.py",
    "benchmark/mirror/predict.py",
    "benchmark/portability/records/periods.csv",
)


def sha(x):
    return sha256(x).hexdigest()


def tables(stage):
    require(stage in STAGES, "unexpected stage")
    return [stage + ".json"] + (["fpga.csv", "fpga.json"] if stage == "prepare" else [])


def products(stage):
    return [f"{t}_{m}.json" for t, m in JOBS] + tables(stage)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def read_tree(commit, download):
    require(re.fullmatch("[0-9a-f]{40}", commit), "commit id")
    if download:
        git("fetch", "--no-tags", URL + ".git", commit)
    members = {}
    with tarfile.open(
        fileobj=io.BytesIO(git("archive", "--format=tar", commit)), mode="r:"
    ) as tf:
        for f in tf:
            if f.isdir():
                continue
            require(f.isfile() and f.name not in members, "evidence member")
            members[f.name] = tf.extractfile(f).read()
    return members


def source(stage, meta):
    paths = ROUTING
    if stage in ("left", "right"):
        paths += PREDICTION + ("benchmark/mirror/records/before-left.json",)
    if stage == "right":
        paths += ("benchmark/mirror/records/before-right.json",)
    for path in paths:
        require(
            git("show", meta["head_sha"] + ":" + path) == (ROOT / path).read_bytes(),
            "different build input " + path,
        )


def links(label, identity):
    require(
        label in STAGES and re.fullmatch("[0-9a-f]{40}", identity["archive"]),
        "archive id",
    )
    doc = identity["manifest"]
    require(
        doc["conclusion"] == "success"
        and re.fullmatch("[a-f0-9]{40}", doc["head_sha"])
        and doc["path"] == ".github/workflows/mirror.yml"
        and re.fullmatch(re.escape(URL) + "/actions/runs/[0-9]+", doc["html_url"])
        and set(doc["files"]) == {"audit/" + k for k in products(label)},
        "stage manifest",
    )
    (artifact,) = doc["artifacts"]
    require(
        artifact["selected"] == len(doc["files"])
        and artifact["name"] == "audit-mirror-" + label + "-" + doc["head_sha"],
        "stage artifact",
    )
    return doc


def fpga(json_data, csv_data):
    bundle = json.loads(json_data)
    table = list(csv.DictReader(io.StringIO(csv_data.decode())))
    require(len(bundle) == len(table) == len(JOBS), "incomplete FPGA screen")
    controls = p.circuits.designs
    with p.tool_context():
        for (task, method), z, row in zip(JOBS, bundle, table, strict=True):
            fp = z["row"]
            graph = p.Graph(*p.TASKS[task], method)
            rtl = graph.render()
            require(
                z["success"] is True
                and z["sat"] == [engine.SOLVED]
                and z["source"]
                == sha((rtl + controls.miter(task) + controls.WRAP).encode())
                and z["pcf"] == sha(controls.PCF.encode())
                and (fp["task"], fp["method"], fp["rtl_sha256"])
                == (task, method, sha(rtl.encode()))
                and row == {k: str(v) for k, v in fp.items()}
                and fp["exhaustive"] == 65536
                and fp["sat"] == "pass"
                and graph.adders == fp["adders"],
                "different graph, solution or costs",
            )
            require(set(z["routes"]) == {"11", "29", "47"}, "missing route")
            periods = []
            for seed, item in z["routes"].items():
                (clock,) = item["fmax"].values()
                require(
                    clock["constraint"] == 12
                    and clock["achieved"] > 0
                    and re.fullmatch("[0-9a-f]{64}", item["sha256"]),
                    "clock record",
                )
                period = round(1e6 / clock["achieved"])
                require(period == fp[f"seed_{seed}_ps"] > 0, "period")
                periods.append(period)
            require(median(periods) == fp["route_ps"], "wrong seed median")
    return [z["row"] for z in bundle]


def verify(label, identity, files):
    doc = links(label, identity)
    require(
        {k: sha(v) for k, v in files.items()}
        == {k.removeprefix("audit/"): v for k, v in doc["files"].items()},
        "archive members",
    )
    data = json.loads(files[label + ".json"])
    require(
        data["schema"] == "mirror-placement-1"
        and data["stage"] == label
        and data["evidence"] == "asic_model"
        and data["device_tested"] is data["approval"] is False
        and data["tools"]["image"] == engine.IMAGE
        and len(data["panel"]) == len(JOBS),
        "receipt metadata",
    )
    if label == "prepare":
        ice = fpga(files["fpga.json"], files["fpga.csv"])
    else:
        initial = json.loads((DATA / "prepare.json").read_bytes())
        require(
            initial["tools"] == data["tools"],
            "different timing, synthesis or routing tools",
        )
    with p.tool_context():
        for i, (task, method) in enumerate(JOBS):
            row = engine.read(files[f"{task}_{method}.json"], task, method, label)
            require(row == data["panel"][i], "raw record differs")
            if label == "prepare":
                require(ice[i]["rtl_sha256"] == row["rtl"], "ASIC/FPGA disagreement")
            else:
                require(
                    {k: v for k, v in row.items() if k != label} == initial["panel"][i],
                    "changed mapping",
                )
    return data


def checkout(label, key, download=False, write=None):
    p.core_check()
    tree = read_tree(key, download)
    require(
        set(tree)
        == {"manifest.json", "README.md", *("audit/" + k for k in products(label))},
        "tree membership",
    )
    proof = {"archive": key, "manifest": json.loads(tree["manifest.json"])}
    doc = links(label, proof)
    files = {k: tree["audit/" + k] for k in products(label)}
    if download:
        git("fetch", "--no-tags", URL + ".git", doc["head_sha"])
    source(label, doc)
    dataset = verify(label, proof, files)
    target = write or DATA
    payload = {
        label + "-run.json": encoded(proof),
        **{k: files[k] for k in tables(label)},
    }
    if write:
        target.mkdir(exist_ok=False, parents=True)
    for k, blob in payload.items():
        path = target / k
        if write:
            with path.open("xb") as f:
                f.write(blob)
        require(path.read_bytes() == blob, "mismatch " + k)
    print(
        label,
        len(dataset["panel"]),
        "verified raw netlist and proof records from",
        key,
        flush=True,
    )


def reduced(stage):
    identity = json.loads((DATA / (stage + "-run.json")).read_bytes())
    doc = links(stage, identity)
    for name in tables(stage):
        require(
            hashfile(DATA / name) == doc["files"]["audit/" + name],
            "different reduced file " + name,
        )
    data = json.loads((DATA / (stage + ".json")).read_bytes())
    require(
        data["stage"] == stage
        and data["device_tested"] is data["approval"] is False
        and data["evidence"] == "asic_model"
        and data["tools"]["image"] == engine.IMAGE,
        "wrong stage",
    )
    panel = data["panel"]
    require([(r["task"], r["method"]) for r in panel] == list(JOBS), "cohort order")
    return panel


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("stage", choices=STAGES)
    arg.add_argument("--at", help="bind a new archive object, requires a fresh --out")
    arg.add_argument("--out", type=Path)
    arg.add_argument("--fetch", action="store_true")
    opt = arg.parse_args()
    require(bool(opt.at) == bool(opt.out), "set both --at and --out")
    key = (
        opt.at or json.loads((DATA / (opt.stage + "-run.json")).read_bytes())["archive"]
    )
    checkout(opt.stage, key, opt.fetch, opt.out)
