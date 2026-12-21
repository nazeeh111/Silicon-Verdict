"""Exercise the registered single-bit retention experiment on all six routed netlists."""

import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.carryspan.path import Network
from asic.carrytile import audit, delivery, direct, probe
from bench.carrytile import simulate
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import check, search, stimulus


def terminals(instances):
    require(len(set(instances)) == len(instances) == 64, "result storage")
    result = ["wire [63:0] actual_q;"]
    keep, release = [], []
    for i, instance in enumerate(instances):
        require(re.fullmatch(r"[a-zA-Z_]\w*", instance), "unknown register name")
        port = "dut." + instance + ".Q"
        result.append(f"assign actual_q[{i}] = {port};")
        keep.append(f"    {i}: if (v) force {port} = 1'b1; else force {port} = 1'b0;")
        release.append(f"    {i}: release {port};")
    for task, lines, args in (
        ("keep_one", keep, "input v;"),
        ("restore_one", release, ""),
    ):
        result += [
            f"task {task}; input integer j; {args}",
            "begin case (j)",
            *lines,
            '    default: $fatal(1, "bad injection");',
            "endcase end endtask",
        ]
    return ("\n".join(result) + "\n").encode()


def registers(net):
    graph = Network(net, 64)
    names = []
    for i in range(64):
        dev = graph.state[i]
        wire = f"lane_{i // 32}.b[{i % 32}]"
        require(
            graph.kind[dev] == "sg13cmos5l_dfrbpq_1"
            and graph.pins[dev]["Q"] == wire
            and graph.drivers[wire] == dev,
            "wrong lane register",
        )
        names.append(dev)
    return names


def exercise(net, names, folder, steps, masks):
    inputs = {
        "stopped.sv": (search.HERE / "faults.sv").read_bytes(),
        "steps.hex": steps,
        "masks.hex": masks,
        "terminals.vh": terminals(names),
    }
    source, meta = simulate.sources("routed", net, inputs)
    args = meta["compile"]
    require(len(steps) == 294624 * 6 and len(masks) == 2376 * 9, "stimulus size")
    args[args.index(f"-DSTEPS={simulate.STEPS}")] = "-DSTEPS=294624"
    for name, body in source.items():
        simulate.save(folder / name, body)
    for stage in ("compile", "run"):
        action = subprocess.run(
            meta[stage], cwd=folder, capture_output=True, timeout=1800, check=False
        )
        require(
            action.returncode == 0,
            f"{stage} failed {(action.stderr + action.stdout)[-900:]!r}",
        )
        meta[stage + "_log"] = [digest(action.stdout), digest(action.stderr)]
        if stage == "run":
            lines = action.stdout.decode().splitlines()
            matches = [
                s
                for s in lines
                if re.fullmatch(
                    r"PASS 38016 pulses 256608 clean 4320 injections 466560 reads [0-9]+ changed",
                    s,
                )
            ]
            require(len(matches) == 1, "incomplete readout")
            print(matches[0], flush=True)
            meta["changed"] = int(matches[0].split()[-2])
    require(
        all(b == (folder / name).read_bytes() for name, b in source.items()),
        "source drift",
    )
    return [(folder / b).read_bytes() for b in ("banks.bin", "faults.bin")], meta


def run(out, fetch=False, only=None):
    verify(fetch)
    check.verify()
    steps, masks, commands, responses = stimulus.streams()
    out.mkdir(parents=True, exist_ok=False)
    for group, modes in audit.PAIRS.items():
        if only and only not in modes:
            continue
        prior = direct.load(group)
        for mode in modes:
            if only and mode != only:
                continue
            old = prior[mode]
            net = delivery.gates(mode, fetch)
            test = probe.bench(old["names"])
            require(
                digest(net) == old["net"] and digest(test) == old["bench"],
                "different device or port order",
            )
            names = registers(net)
            print(
                mode,
                "holding one bit at its observed preload after capture",
                flush=True,
            )
            with TemporaryDirectory(dir=out.parent, ignore_cleanup_errors=True) as tmp:
                (banks, faults), meta = exercise(net, names, Path(tmp), steps, masks)
            simulate.save(out / (mode + ".bin"), banks)
            simulate.save(out / (mode + "-faults.bin"), faults)
            require(len(banks) == 256608 and len(faults) == 466560, "bank inventory")
            print(mode, "settled pins with held and active stimuli", flush=True)
            with TemporaryDirectory(dir=out.parent, ignore_cleanup_errors=True) as tmp:
                ports = probe.execute(Path(tmp), net, test, commands, responses)
            result = {
                "schema": "sv-retention-1",
                "mode": mode,
                "physical": False,
                "approved": False,
                "decision": "HOLD",
                "registration": search.REVISION,
                "plan": search.PLAN,
                "freeze": stimulus.FROZEN,
                "inputs": check.WORDS,
                "net": digest(net),
                "probe": digest(test),
                "prior": digest(formatted(old)),
                "commands": digest(commands),
                "instances": names,
                "observer": meta,
                "ordinary": digest(banks),
                "forced": digest(faults),
                "pins": ports["PORTS"],
                "banks": ports["BANK"],
            }
            simulate.save(out / (mode + ".json"), formatted(result))
            require(ports["BANK"] == [x for _, x in responses], "reported responses")
            print(mode, len(banks), len(faults), len(ports["BANK"]), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("build/carryline-reports"))
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--mode", choices=[m for group in audit.PAIRS.values() for m in group]
    )
    args = cli.parse_args()
    run(args.out, args.fetch, args.mode)
