"""Separate post-route antenna sensitivity. Never supplies primary target labels."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

from manufacturing.records import digest, require

from . import blocks, eda, evidence, inspect_run, issue

# The first available, diagnosed tasks are all in the prior cohort.
PRIOR = {
    "add-64": ["50526208341", "208f9731a4d0c58868e10b9245271009652f44ad"],
    "add-72": ["50525626130", "2068d16cbd88e6813094bb68011df3bf356b0a57"],
    "addsub-64": ["50525659321", "9a08f260686ef069cc87c638d8153a2e4d148c6f"],
    "cin-64": ["50525643379", "8c4b4e675f7b65e0ca6315c9efa425b26bc557cc"],
    "sub-64": ["50526631472", "3b1360e16d383bd68ea2a2a1ae5529421d929965"],
}
ROOT = eda.OUT / "parents"


def script():
    route = (eda.BASE / "route.tcl").read_text()
    key = 'if {![design_is_routed]} { error "incomplete routing" }'
    require(route.count(key) == 1, "base script")
    repair = (eda.BASE / "diode.tcl").read_text()
    return route.replace(key, key + "\n" + repair + "\n" + key)


def references(case):
    if case not in PRIOR:
        from . import assess

        records = json.loads(assess.SUMMARY.read_bytes())
        require(
            case in records
            and records[case]["phase"] == "evaluate"
            and issue.read()["tasks"][case]["population"] != "prior",
            "wrong phase",
        )
        basis = records[case]["basis"]
        return basis["run"], basis["git"], "evaluate"
    require(
        case in PRIOR and issue.read()["tasks"][case]["population"] == "prior",
        "unregistered engineering case",
    )
    return (*PRIOR[case], "prior")


def prepare(case, fetch):
    run, sha, stage = references(case)
    _, raw = evidence.certified(run, sha, stage, fetch)
    group = issue.read()["tasks"][case]["decisions"]
    ROOT.mkdir(parents=True, exist_ok=True)
    count = 0
    for key, value in sorted(raw.items()):
        info = json.loads(value)["info"]
        if not info["side"]:
            continue
        t = info["task"]
        require(
            t == group[t["method"]]["task"]
            and info["success"] is True
            and key == evidence.name(t, "asic", info["side"]),
            "unexpected program",
        )
        if info["result"]["physical_estimate"]["antenna"]:
            path = ROOT / key.split("/")[-1]
            with path.open("xb") as f:
                f.write(value)
            count += 1
    require(count, "no antenna reports")
    print(case, count, "initial failures")


def read(original, files, t, side):
    info, parent = inspect_run.unpack(original)
    sub = side + "/"
    require(
        info["task"] == t
        and info["side"] == side
        and info["stage"] == "asic"
        and info["success"] is True,
        "parent identity",
    )
    before = info["result"]["physical_estimate"]
    require(
        files["net.v"] == parent["net.v"]
        and files[sub + "oracle.v"] == parent[sub + "oracle.v"]
        and files[sub + "script.txt"] == script(),
        "source edits",
    )
    for kind in ("v", "def"):
        require(
            files[sub + "initial." + kind] == parent[sub + "routed." + kind],
            "did not recover original " + kind,
        )
    log = files[sub + "route.log"]
    faults = int(inspect_run.one(r"^ANT_BEFORE (\d+)", log))
    require(
        faults == before["antenna"]
        and faults > 0
        and files[sub + "initial.rpt"].strip(),
        "input diagnosis",
    )
    loops = int(inspect_run.one(r"^ANT_ROUNDS (\d+)", log))
    require(1 <= loops <= 3, "repair count")
    combined = {k: v for k, v in parent.items() if "/" not in k}
    combined.update(files)
    evidence.reports(info, combined, "asic", side)
    result = inspect_run.read_asic(t, combined, side)
    after = result.pop("physical_estimate")
    require(
        result == {k: v for k, v in info["result"].items() if k != "physical_estimate"},
        "mapping changed",
    )
    added = files[sub + "routed.def"].count(" sg13cmos5l_antennanp ") - files[
        sub + "initial.def"
    ].count(" sg13cmos5l_antennanp ")
    require(
        added >= 0
        and after["area_nm2"] - before["area_nm2"]
        == added * inspect_run.areas()["sg13cmos5l_antennanp"],
        "unexpected area change",
    )
    return {"before": before, "after": after, "passes": loops, "diodes": added}


def run(path):
    raw = path.read_bytes()
    info, part = inspect_run.unpack(raw)
    t, side = info["task"], info["side"]
    n, op = t["width"], t["operation"]
    label = "diode-" + path.stem
    job = eda.OUT / "jobs" / label
    sub = job / side
    sub.mkdir(parents=True)
    meta = {
        "schema": "sv-trace-antenna-1",
        "task": t,
        "side": side,
        "physical": False,
        "approved": False,
        "parent_sha256": digest(raw),
        "container": eda.IMAGE,
        "road": eda.tool(["openroad", "-version"]),
        "sta": eda.tool(["sta", "-version"]),
        "yosys": eda.tool(["yosys", "-V"]),
    }
    try:
        (job / "net.v").write_text(part["net.v"])
        (sub / "oracle.v").write_text(part[side + "/oracle.v"])
        code = script()
        (sub / "script.txt").write_text(code)
        w, h = eda.size(n)
        control = blocks.spec(n, op)
        eda.run(
            sub,
            ["openroad", "-no_init", "-threads", "1", "-exit", str(sub / "script.txt")],
            "route.log",
            mirror=side,
            width=w / 1000,
            height=h / 1000,
            bits=n,
            control=control,
        )
        eda.sv4.prove(sub, "routed.v")
        for c in eda.CORNERS:
            eda.timing("routed.v", sub, control, c)
        result = read(raw, eda.archive(job), t, side)
        meta.update(success=True, result=result)
        eda.notice(
            "notice",
            f"{label} {result['diodes']} diodes, remaining {result['after']['antenna']}, clean {result['after']['clean']}",
        )
        return True
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        meta.update(success=False, error=repr(error)[-1050:])
        eda.notice("error", label + " " + repr(error))
        return False
    finally:
        eda.pack(job, meta, label)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case")
    cli.add_argument("--prepare", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    a = cli.parse_args()
    if a.prepare:
        prepare(a.case, a.fetch)
        return
    eda.sv4.pdk(False)
    paths = sorted(ROOT.glob("*.json"))
    require(
        paths and all(p.name.startswith(a.case + "-") for p in paths),
        "mixed or absent inputs",
    )
    with ThreadPoolExecutor(max_workers=3) as pool:
        status = list(pool.map(run, paths))
    require(all(status), "engineering check failed")


if __name__ == "__main__":
    main()
