"""Record transitions in the digital simulation. There is no serial port code."""

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import snapshot as design
import snapshot_audit as verify

from manufacturing.records import digest, formatted, require


def collect(folder):
    folder.mkdir(exist_ok=False, parents=True)
    output = folder / "raw"
    output.mkdir()
    sources = [
        Path("fpga") / file for file in ("uart.v", "snapshot.v", "icebreaker.pcf")
    ]
    configs = (*sources, HERE / "wire.sv", HERE / "protocol.md", HERE / "acquire.py")
    receipt = {
        "physical": False,
        "device_tested": False,
        "approved": False,
        "evidence": "digital_simulation",
        "inputs": {x.name: digest(x.read_bytes()) for x in configs},
        "files": {},
        "images": {},
    }
    receipt["versions"] = {
        p: subprocess.run(
            [p, "-V"],
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        ).stdout.splitlines()[0]
        for p in ("iverilog", "vvp")
    }

    def run(*args, stdout=None):
        subprocess.run(args, check=True, stdout=stdout, timeout=1800)

    def record(label, top, modules):
        executable = folder / (label + ".vvp")
        run(
            "iverilog",
            "-g2012",
            "-s",
            top,
            "-o",
            executable,
            *modules,
            HERE / "wire.sv",
        )
        log = folder / (label + ".log")
        with log.open("xb") as out:
            run("vvp", executable, stdout=out)
        lines = log.read_bytes().splitlines()
        require(
            lines.count(b"DONE") == 1
            and not any(x.startswith(b"FATAL") for x in lines),
            "testbench",
        )
        events = (
            b"\n".join(
                x
                for x in lines
                if x.startswith(
                    (b"EDGE ", b"BUS ", b"CASE ", b"END ", b"TEST ", b"DONE")
                )
            )
            + b"\n"
        )
        f = output / (label + ".txt")
        with f.open("xb") as out:
            out.write(events)
        receipt["files"][f.name] = digest(events)
        print(label, len(events), digest(events), flush=True)

    record("receiver", "receiver_limit", sources[:1])
    rtl = folder / "design.v"
    rtl.write_bytes(design.rtl("dsp"))
    receipt["rtl"] = digest(rtl.read_bytes())
    record("rtl", "wire_scope", ["-DINTERNAL", rtl, *sources[:2]])
    for host in ("darwin-arm64", "linux-x64"):
        raw, summary = verify.check_host(host, "dsp")
        path = verify.HERE / host / "dsp" / design.image("dsp")
        asc = folder / (host + ".asc")
        cycle = folder / (host + ".bin")
        run("iceunpack", path, asc)
        run("icepack", asc, cycle)
        require(path.read_bytes() == cycle.read_bytes(), "image round trip")
        net = folder / (host + ".v")
        with net.open("xb") as out:
            run(
                "icebox_vlog",
                "-s",
                "-d",
                "sg48",
                "-p",
                sources[2],
                "-n",
                design.flow.TOP,
                asc,
                stdout=out,
            )
        module = design.flow.compatible_netlist(net)
        receipt["images"][host] = {
            "image": digest(path.read_bytes()),
            "frames": digest(raw),
            "rtl": summary["rtl"],
            "decoded": digest(net.read_bytes()),
            "header_adjusted": digest(module.read_bytes()),
        }
        record(host, "wire_scope", [module])
    with (output / "record.json").open("xb") as out:
        out.write(formatted(receipt))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    collect(p.parse_args().out)
