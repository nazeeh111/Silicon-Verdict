"""Exercise both monitor policies inside the stopped bank and at decoded pins."""

import argparse
import json
import subprocess
from pathlib import Path

from bench.fourway import catalog
from bench.model import digest, require, sha
from firmware import fourway
from fpga.stopped import build, driver, protocol

from . import bus, graph

OUT = Path(__file__).resolve().parent / "records"


def requests(mode, a, b):
    return [graph.packet(mode, policy, a, b) for policy in graph.POLICIES]


def stages(mode, packets):
    answer = []
    vectors = []
    reading = []
    before = (0, 0, 0)
    for tx in packets:
        for command, state in protocol.expected(mode, tx):
            arm = command.request(protocol.ARM)
            ack = command.response(protocol.ARM, *before, state)
            seal = command.request(protocol.SEAL)
            read = command.response(protocol.SEAL, *before, state)
            before = command.counts(*before)
            # Simulation values solely for changing the phase of the two clocks.
            spacing = (109313, 177137, 51383, 238841, 139927)[len(vectors) % 5]
            vectors.append(
                f"{arm.hex()} {ack.hex()} {seal.hex()} {read.hex()} {command.count} {spacing}\n"
            )
            answer.extend([[arm.hex(), ack.hex()], [seal.hex(), read.hex()]])
            reading.append(read.hex() + "\n")
    return "".join(vectors).encode(), answer, "".join(reading).encode()


def check_trace(mode, probe, messages):
    stream = iter(messages)

    def wire(tx):
        request, answer = next(stream)
        require(tx.hex() == request, "wrong serial order")
        return bytes.fromhex(answer)

    prev = None
    samples = []
    a, b = probe["a"], probe["b"]
    for policy, packet in zip(graph.POLICIES, requests(mode, a, b), strict=True):
        prev, score = driver.exchange(
            mode,
            packet,
            probe["bit"],
            wire,
            lambda c: None,
            lambda row: None,
            prev,
            clean=True,
        )
        expected = graph.state(mode, policy, a, b)[2]
        require(
            score["actual"] == expected.hex()
            and expected[6:14] == bytes([probe["r"]] * 8),
            "pin sample",
        )
        samples.append(expected)
    require(
        next(stream, None) is None
        and samples[0][:3] + samples[0][4:] == samples[1][:3] + samples[1][4:],
        "unexpected byte",
    )
    return [sample[3] for sample in samples]


def corpus(mode):
    # Keep one zero-edge case for the protocol testbench's negative controls.
    population = bus.probes()
    tx = [fourway.requests(mode)[0]]
    tx.extend(packet for a, b in population for packet in requests(mode, a, b))
    bank, _, reads = stages(mode, tx)
    require(len(bank.splitlines()) == 4 + 9 * 626, "wrong controller coverage")
    selected = json.loads((OUT / "proof.json").read_bytes())["results"][
        "private/order"
    ]["levels"]["robust"]["minimum"]
    require(len(set(selected)) == len(selected) == 5, "wrong probe count")
    pins = {}
    for key in selected:
        probe = catalog.read()["vectors"][key]
        pairs = requests(mode, probe["a"], probe["b"])
        trace, uart, _ = stages(mode, pairs)
        require(len(uart) == 18 and probe["group"] == "shared", "pin assignment")
        pins[key] = (trace, uart, check_trace(mode, probe, uart))
    return bank, reads, pins


def replay(mode, folder=None):
    bank, reads, pins = corpus(mode)
    image = driver.image(mode)
    code = build.sources(mode)
    summary = json.loads((driver.audit.ROOT / mode / "summary.json").read_bytes())
    require(
        {name: digest(data) for name, data in code.items()} == summary["sources"],
        "different FPGA design",
    )
    expected = {k: v[1] for k, v in pins.items()}
    observation = {
        "schema": "sv-private-fpga-1",
        "evidence": "fpga_simulation",
        "physical": False,
        "device_tested": False,
        "approved": False,
        "layout": mode,
        "image_sha256": image,
        "proof": sha(OUT / "proof.json"),
        "controller_stages": len(reads.splitlines()),
        "reference_steps": 4,
        "controller_checks": 16,
        "bank_stimulus_sha256": digest(bank),
        "bank_readback_sha256": digest(reads),
        "monitor_bytes": {tag: item[2] for tag, item in pins.items()},
        "commands": {tag: digest(item[0]) for tag, item in pins.items()},
        "replies_per_version": sum(len(rows) for rows in expected.values()),
        "logic": expected,
        "decoded": expected,
    }
    if folder is None:
        return observation
    folder.mkdir(exist_ok=False, parents=True)

    def run(label, *args):
        job = subprocess.run(
            args, cwd=folder, check=False, capture_output=True, timeout=5400
        )
        (folder / (label + ".stdout")).write_bytes(job.stdout)
        (folder / (label + ".stderr")).write_bytes(job.stderr)
        require(
            job.returncode == 0, label + " " + repr((job.stdout + job.stderr)[-360:])
        )
        return job.stdout.decode()

    for name, raw in code.items():
        (folder / name).write_bytes(raw)
    (folder / "all.txt").write_bytes(bank)
    sources = ["core.v", "uart.v", "session.v"]
    run(
        "compile",
        "iverilog",
        "-g2012",
        f"-DMODE=8'h{fourway.LAYOUT[mode]:02x}",
        "-s",
        "tb_session",
        "-o",
        "bank.vvp",
        *sources,
        "bank_tb.sv",
    )
    raw = run("bank", "vvp", "-i", "bank.vvp", "+vectors=all.txt")
    response = "".join(
        s[5:] + "\n" for s in raw.splitlines() if s.startswith("READ ")
    ).encode()
    require(reads == response and "PASS 5638 stages 16 controls" in raw, "bank replay")
    print(mode, "verified 5,638 stages and 16 fault controls", flush=True)
    (folder / "image.bin").write_bytes(
        (driver.audit.ROOT / mode / build.IMAGE).read_bytes()
    )
    require(sha(folder / "image.bin") == image, "wrong board bytes")
    run("unpack", "iceunpack", "image.bin", "design.asc")
    run("repack", "icepack", "design.asc", "again.bin")
    require(sha(folder / "again.bin") == image, "FPGA round trip")
    decoded = run(
        "decode",
        "icebox_vlog",
        "-s",
        "-d",
        "sg48",
        "-p",
        "burst.pcf",
        "-n",
        build.TOP,
        "design.asc",
    )
    (folder / "post.v").write_text(build.header(decoded))
    for kind, models in (("logic", sources), ("decoded", ["post.v"])):
        run(
            "compile-" + kind,
            "iverilog",
            "-g2012",
            "-s",
            "tb_pins",
            "-o",
            kind + ".vvp",
            *models,
            "pins_tb.sv",
        )
        collected = {}
        for tag, (trace, oracle, bytes3) in pins.items():
            (folder / "pulse.txt").write_bytes(trace)
            actual = build.frames(
                run(kind + "-" + tag, "vvp", "-i", kind + ".vvp", "+vectors=pulse.txt")
            )
            require(
                actual == oracle
                and check_trace(mode, catalog.read()["vectors"][tag], actual) == bytes3,
                "wrong scan",
            )
            collected[tag] = actual
            print(
                mode, kind, tag, "18 replies, idle and 17-edge fault tests", flush=True
            )
        observation[kind] = collected
    return observation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=graph.MODES)
    parser.add_argument("--run", type=Path)
    parser.add_argument("--record", action="store_true")
    a = parser.parse_args()
    data = replay(a.mode, a.run)
    body = (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()
    path = OUT / ("fpga-" + a.mode + ".json")
    if a.record:
        require(a.run is not None, "simulation required")
        with path.open("xb") as output:
            output.write(body)
    require(path.read_bytes() == body, "changed FPGA evidence")
    print(
        "Simulated" if a.run else "Reconstructed",
        data["replies_per_version"],
        "frames per version",
        digest(body),
    )


if __name__ == "__main__":
    main()
