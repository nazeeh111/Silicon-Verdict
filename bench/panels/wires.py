"""Send actual firmware actions to source and routed gates through the published pins."""

import subprocess
from argparse import ArgumentParser
from pathlib import Path

from ..model import digest, dumps, loads, require, sha
from . import catalog, compressed, model, plan

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LIBRARY = ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v")
VIEWS = ("source", "routed")
FAULTS = ("short", "extra", "bad_preflight")


def vectors(key, suite=None):
    """Compile one complete stopped transaction for each registered command."""
    actions = []
    snapshots = []
    count = edges = queries = 0
    arms = plan.menu_for(key, suite)["vectors"]
    grouped = compressed.groups(arms) if suite is not None else None
    ids = sorted(grouped) if grouped else list(arms)
    for i, tag in enumerate(ids):
        case = arms[tag]
        word = case["operands"]
        rec = model.Recorder(key)
        result = model.transact(rec, key, word, 80000, lambda *_: None)
        require(result["controls"] and not result["mismatch"], "invalid firmware")
        wanted = []
        state = 0
        for step in rec.actions:
            kind, *values = step
            op = ("begin", "slow", "read", "pair", "isolate").index(kind)
            release = cmd = data = expected = 0
            if kind == "slow":
                release, cmd, data = values
                edges += 1
                state = state + 1 if cmd == 47 else 0
            elif kind == "pair":
                cmd, data, period = values
                require(period == 80000 and state == 0, "unexpected pair")
                state = 2
                edges += 2
            elif kind == "read":
                (cmd,) = values
                expected = model.snapshot(key, word, state)[cmd]
                wanted.append(expected)
                queries += 1
            actions.append(f"{i} {op} {int(release)} {cmd} {data} {expected}\n")
        require(len(wanted) == (256 if key == "mask" else 112), "scan count")
        snapshots.append(f"SCAN {i} {bytes(wanted).hex()}\n")
        count += 1
    snapshots.append(f"DONE {count} {len(actions)} {queries} {edges}\n")
    return (
        "".join(actions).encode(),
        "".join(snapshots).encode(),
        {
            "firmware": sha(Path(model.plan.firmware(key).__file__)),
            "tests": count,
            "reads": queries,
            "clocks": edges,
            "actions": len(actions),
            "menu": plan.binding({"suite": suite}),
            **({"suite": suite, "targets": len(arms)} if grouped else {}),
            "bench": sha(HERE / "wires.sv"),
        },
    )


def roots(key, fetch):
    package = ROOT.parent
    if ROOT.name == "operator" and (package / "review.json").is_file():
        stamp = loads((package / "review.json").read_bytes())
        require(
            stamp["layout"] == key
            and stamp["decision"] == "HOLD"
            and stamp["approved_for_submission"] is False,
            "different review kit",
        )
        return (
            {k: (package / "models" / k).read_bytes() for k in LIBRARY},
            {
                "source": (package / "source/src/project.v").read_bytes(),
                "routed": (package / "models/routed.v").read_bytes(),
            },
            stamp["rtl_sha256"],
        )
    from characterization import library
    from manufacturing.panels import bounds

    library.verify(fetch)
    files = bounds.package(key, fetch)[0]
    reports = bounds.locations(key)[1]
    pin = loads((reports / (key + "-report.json")).read_bytes())
    from manufacturing.records import from_zip, tree

    raw = tree(pin["run_receipt"]["kit_tree"], fetch)["tt_submission.zip"]
    require(digest(raw) == pin["kit_sha256"], "different kit")
    return (
        {k: (library.CMOS / "verilog" / k).read_bytes() for k in LIBRARY},
        {
            "source": from_zip(raw)["src/project.v"],
            "routed": files["submission/tt_um_silicon_verdict.v"],
        },
        pin["rtl_sha256"],
    )


def simulate(key, dest, fetch=False, suite=None):
    lib, sources, rtl = roots(key, fetch)
    require(
        digest(sources["routed"]) == catalog.read(key)["netlist"]
        and digest(sources["source"]) == rtl,
        "source identity",
    )
    requests, expected, facts = vectors(key, suite)
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "records.txt").write_bytes(requests)
    for file, contents in lib.items():
        (dest / file).write_bytes(contents)
    (dest / "wires.sv").write_bytes((HERE / "wires.sv").read_bytes())
    result = {}
    for view, content in sources.items():
        (dest / (view + ".v")).write_bytes(content)
        options = ["-g2012", "-s", "stopped_wires", "-o", view + ".vvp"]
        if view == "routed":
            options += ["-DGL_TEST", "-DFUNCTIONAL", "-DSIM"]
        subprocess.run(
            ["iverilog", *options, *LIBRARY, view + ".v", "wires.sv"],
            cwd=dest,
            timeout=240,
            check=True,
        )
        for fault in (None, *FAULTS):
            f = dest / "records.txt"
            if fault == "bad_preflight":
                lines = requests.splitlines(keepends=True)
                index = next(i for i, row in enumerate(lines) if row.split()[1] == b"2")
                parts = lines[index].split()
                parts[-1] = str(int(parts[-1]) ^ 1).encode()
                lines[index] = b" ".join(parts) + b"\n"
                f.write_bytes(b"".join(lines))
            try:
                reply = subprocess.run(
                    ["vvp", view + ".vvp", *(["+" + fault] if fault else [])],
                    capture_output=True,
                    cwd=dest,
                    timeout=1200,
                    check=False,
                )
            finally:
                if fault == "bad_preflight":
                    f.write_bytes(requests)
            log = reply.stdout
            if fault:
                require(
                    reply.returncode != 0 and b"read mismatch case=0 " in log,
                    "missed negative control "
                    + str(fault)
                    + " "
                    + log[-200:].decode(errors="replace"),
                )
            else:
                require(
                    reply.returncode == 0
                    and log.startswith(expected)
                    and all(
                        s.startswith(b"wires.sv:") and b"$finish called" in s
                        for s in log[len(expected) :].splitlines()
                    ),
                    "incorrect bus response " + log[-200:].decode(errors="replace"),
                )
                body = log[: len(expected)]
                (dest / (view + ".txt")).write_bytes(body)
                result[view] = {"input": digest(content), "trace": digest(body)}
        print(
            key,
            view,
            facts["tests"],
            facts["reads"],
            "reads. Caught",
            *FAULTS,
            flush=True,
        )
    require(result["source"]["trace"] == result["routed"]["trace"], "gate disagreement")
    obj = {
        **facts,
        "evidence": "logic_simulation",
        "physical": False,
        "approved": False,
        "layout": key,
        "views": result,
        "stimulus": digest(requests),
        "negative_controls_per_view": list(FAULTS),
        "cells": {k: digest(v) for k, v in lib.items()},
    }
    (dest / "result.json").write_text(dumps(obj) + "\n")
    return obj


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("layout", choices=catalog.MODES)
    cli.add_argument("out", type=Path)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--suite", choices=compressed.MODES)
    a = cli.parse_args()
    simulate(a.layout, a.out, a.fetch, a.suite)
