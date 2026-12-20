"""Rehearse every frozen command on logic aliases and the routed ASIC networks."""

import argparse
import subprocess
from pathlib import Path

from asic.carryline import stage as wide
from characterization.library import CMOS, verify
from manufacturing.records import digest, formatted, require

from . import stage, stimulus, timing

HERE = Path(__file__).resolve().parent


def expectation(item, op):
    plan = item["signs"][op["launch"]]
    setting = op["setting"]
    q = plan[op["policy"]]["q"][op["trial"]]
    first = plan["initial_carry"]
    target = 1 - first
    words = [
        (0xFFFFFFFF * target if setting & 128 else (plan["a"] + old + target) % 2**32)
        for old in q
    ]
    require(
        op["token"] == (op["index"] & 255) ^ 0xC1 and setting in (15, 143),
        "transaction",
    )
    return b"".join(w.to_bytes(4, "little") for w in [*words, plan["a"]]) + bytes(
        [
            164 + first * 2 + target,
            setting,
            target * 255,
            target * 255,
            op["token"],
            2,
            212,
        ]
    )


def pattern(item):
    lines = []
    expected = []
    for j, op in enumerate(item["transactions"]):
        command = bytes.fromhex(op["command_data"])
        answer = expectation(item, op)
        require(op["index"] == j and len(command) % 2 == 0, "command index")
        lines.append(f"{j} {len(command) // 2} {command.hex()} {answer.hex()}\n")
        expected.append([j, answer.hex()])
    return "".join(lines).encode(), expected


def simulate(base, kind, lanes, wanted):
    source = kind + ".v"
    target = kind + ".vvp"
    args = (
        ["-DSV_CARRY_LOGIC"]
        if kind == "alias"
        else [
            "-DFUNCTIONAL",
            "-DSIM",
            *(str(CMOS / "verilog" / f"sg13cmos5l_{k}.v") for k in ("udp", "stdcell")),
        ]
    )
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            f"-DLANES={lanes}",
            f"-DCOUNT={len(wanted)}",
            "-o",
            target,
            *args,
            source,
            "test.sv",
        ],
        cwd=base,
        check=True,
        timeout=900,
    )
    p = subprocess.run(
        ["vvp", target],
        cwd=base,
        capture_output=True,
        text=True,
        timeout=3000,
        check=False,
    )
    lines = p.stdout.splitlines()
    actual = [[int(v[1]), v[2]] for v in map(str.split, lines) if v and v[0] == "BANK"]
    signature = f"PASS scheduled={len(wanted)} bytes={len(wanted) * (4 * lanes + 11)}"
    require(
        p.returncode == 0 and actual == wanted and lines.count(signature) == 1,
        "simulation changed " + kind + " " + (p.stdout + p.stderr)[-360:],
    )
    return actual


def run(mode, item, folder, out, fetch, *, lock=stimulus.LOCK, routed=None):
    group = item["group"]
    if group == "span":
        rtl = stage.rtl(mode)
        lanes = 4
    elif group == "joint":
        from asic.carryjoint import stage as joint

        rtl = joint.rtl(mode)
        lanes = 8
    else:
        key = "carryflipsquare" if "flip" in mode else "carrysquare"
        rtl = wide.rtl(key)
        lanes = 8
    folder.mkdir(exist_ok=False, parents=True)
    net = stimulus.read_chip(group, mode, fetch)[1] if routed is None else routed
    cmd, expected = pattern(item)
    test = (HERE / "scheduled.sv").read_bytes()
    (folder / "test.sv").write_bytes(test)
    (folder / "alias.v").write_text(rtl)
    (folder / "routed.v").write_bytes(net)
    (folder / "commands.txt").write_bytes(cmd)
    a = simulate(folder, "alias", lanes, expected)
    b = simulate(folder, "routed", lanes, expected)
    require(a == b, "different gate responses")
    summary = {
        "mode": mode,
        "schema": "sv-carry-scheduled-gates-1",
        "scheduled": lock,
        "routed": digest(net),
        "logic": digest(rtl.encode()),
        "test": digest(test),
        "commands": digest(cmd),
        "electrical_exception": item["electrical_exclusion"],
        "physical": False,
        "approved": False,
        "alias_replies": a,
        "routed_replies": b,
    }
    out.mkdir(parents=True, exist_ok=True)
    with (out / (mode + "-banks.json")).open("xb") as f:
        f.write(formatted(summary))
    print(
        "::notice title=Full bank replay::",
        mode,
        len(b),
        "trials and",
        sum(len(v) // 2 for _, v in b),
        "bytes per simulation",
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=timing.REPORTS)
    cli.add_argument("--base", type=Path, default=stage.ROOT / "build/scheduled-gates")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--one", action="store_true")
    a = cli.parse_args()
    verify(a.fetch)
    for mode, data in stimulus.trials().items():
        try:
            run(mode, data, a.base / mode, a.out, a.fetch)
        except Exception as e:
            print(
                "::error title=Scheduled bank replay::",
                mode,
                " ".join(str(e).split())[-450:],
                flush=True,
            )
            raise
        if a.one:
            break
