"""One declared engineering sensitivity on the sole failed timing program."""

import argparse
import json
import subprocess

from manufacturing.records import REPOSITORY, digest, formatted, require, tree

from . import blocks, eda, evidence, inspect_run, issue

TASK = "addsub-71"
METHOD = "ripple"
ROOT = eda.OUT / "setup-parents"
SOURCE = ("50531523229", "31bc57d3941069ca82d6796906728ea2934aa9c2")
LOCK = "eaf6acab15cdaf0ce2193240a74eb2f65fa282fbfd25a38f1832ad0e7f802605"


def program():
    return issue.read()["tasks"][TASK]["decisions"][METHOD]["task"]


def script():
    s = (eda.BASE / "route.tcl").read_text()
    k = "repair_timing -hold -max_buffer_percent 100"
    require(s.count(k) == 1, "route edit")
    return s.replace(
        k,
        "repair_timing -setup -setup_margin 8.0\ndetailed_placement\nestimate_parasitics -placement\n"
        + k,
    )


def originals(download):
    spec = json.loads((eda.BASE / "targets.json").read_bytes())[TASK]["basis"]
    pin, raw = evidence.certified(*SOURCE, "evaluate", download)
    require(pin == spec, "target run")
    return {
        side: raw[evidence.name(program(), "asic", side)] for side in ("left", "right")
    }


def prepare(download):
    ROOT.mkdir(parents=True, exist_ok=True)
    for side, data in originals(download).items():
        info, _ = inspect_run.unpack(data)
        actual = info["result"]["physical_estimate"]
        require(
            actual["timing"]["ss"]["period_fs"]
            == {"left": 18761023, "right": 20151656}[side],
            "initial period",
        )
        require(actual["clean"] == (side == "left"), "initial flag")
        with (ROOT / (side + ".json")).open("xb") as f:
            f.write(data)


def compare(raw, files, side):
    t = program()
    info, v = inspect_run.unpack(raw)
    original = info["result"]["physical_estimate"]
    part = side + "/"
    require(
        info["task"] == t
        and info["side"] == side
        and info["stage"] == "asic"
        and info["success"]
        and files["net.v"] == v["net.v"]
        and files[part + "oracle.v"] == v[part + "oracle.v"]
        and files[part + "script.txt"] == script(),
        "parent or script",
    )
    payload = {k: s for k, s in v.items() if "/" not in k}
    payload.update(files)
    evidence.reports(info, payload, "asic", side)
    measured = inspect_run.read_asic(t, payload, side)
    new = measured.pop("physical_estimate")
    require(
        {k: x for k, x in info["result"].items() if k != "physical_estimate"}
        == measured,
        "mapping",
    )
    return {"initial": original, "reroute": new}


def run(side):
    raw = (ROOT / (side + ".json")).read_bytes()
    _, files = inspect_run.unpack(raw)
    tag = "margin-" + side
    job = eda.OUT / "jobs" / tag
    sub = job / side
    sub.mkdir(parents=True)
    meta = {
        "schema": "sv-trace-setup-1",
        "parent": digest(raw),
        "task": program(),
        "side": side,
        "physical": False,
        "approved": False,
        "container": eda.IMAGE,
        "road": eda.tool(["openroad", "-version"]),
        "sta": eda.tool(["sta", "-version"]),
        "yosys": eda.tool(["yosys", "-V"]),
    }
    try:
        (job / "net.v").write_text(files["net.v"])
        (sub / "oracle.v").write_text(files[side + "/oracle.v"])
        (sub / "script.txt").write_text(script())
        w, h = eda.size(71)
        control = blocks.spec(71, "addsub")
        eda.run(
            sub,
            ["openroad", "-no_init", "-threads", "1", "-exit", str(sub / "script.txt")],
            "route.log",
            mirror=side,
            width=w / 1000,
            height=h / 1000,
            bits=71,
            control=control,
        )
        eda.sv4.prove(sub, "routed.v")
        for c in eda.CORNERS:
            eda.timing("routed.v", sub, control, c)
        x = compare(raw, eda.archive(job), side)
        meta.update(success=True, result=x)
        eda.notice(
            "notice",
            f"{side} {x['reroute']['timing']['ss']} area {x['reroute']['area_nm2']} clean {x['reroute']['clean']}",
        )
        return True
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        meta.update(success=False, error=repr(error)[-950:])
        eda.notice("error", tag + " " + repr(error))
        return False
    finally:
        eda.pack(job, meta, tag)


def recover(runid, commit, fetch=False):
    archive = tree(commit, fetch)
    meta = json.loads(archive.pop("manifest.json"))
    archive.pop("README.md")
    require(
        meta["html_url"] == REPOSITORY + "/actions/runs/" + runid
        and meta["path"] == ".github/workflows/reproduce.yml"
        and meta["conclusion"] == "success"
        and meta["artifacts"][0]["name"] == "audit-trace-margin-" + meta["head_sha"]
        and meta["files"] == {k: digest(v) for k, v in archive.items()},
        "margin run",
    )
    result = {}
    for side, parent in originals(fetch).items():
        tag = "audit/trace/records/margin-" + side + ".json"
        record, files = inspect_run.unpack(archive.pop(tag))
        require(
            record["success"]
            and record["physical"] is record["approved"] is False
            and record["parent"] == digest(parent)
            and record["container"] == eda.IMAGE
            and record["task"] == program()
            and record["side"] == side,
            "manifest identity",
        )
        result[side] = compare(parent, files, side)
        require(result[side] == record["result"], "reread")
    require(not archive, "extra records")
    return {
        "schema": "sv-trace-setup-result-1",
        "run": runid,
        "git": commit,
        "physical": False,
        "approved": False,
        "pairs": result,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--prepare", action="store_true")
    cli.add_argument("--implement", action="store_true")
    cli.add_argument("--capture", nargs=2)
    cli.add_argument("--raw", action="store_true")
    a = cli.parse_args()
    if a.prepare:
        prepare(a.fetch)
    elif a.implement:
        eda.sv4.pdk(False)
        results = [run(side) for side in ("left", "right")]
        require(all(results), "margin test")
    else:
        out = eda.BASE / "margin.json"
        if a.capture:
            require(LOCK is None, "closed")
            data = recover(*a.capture, a.fetch)
            with out.open("xb") as f:
                f.write(formatted(data))
        else:
            require(LOCK and digest(out.read_bytes()) == LOCK, "changed sensitivity")
            data = json.loads(out.read_bytes())
            if a.fetch or a.raw:
                require(
                    recover(data["run"], data["git"], a.fetch) == data,
                    "engineering drift",
                )
        print("margin", digest(formatted(data)), flush=True)
        for name, values in data["pairs"].items():
            for k, v in values.items():
                print(
                    name, k, v["clean"], v["area_nm2"], v["timing"]["ss"]["period_fs"]
                )
