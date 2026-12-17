"""Check both hosts' one-tile images or simulate a packed bitstream. No programming."""

import argparse
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

import four_audit
import four_serial as serial
import fourway as build

from manufacturing.records import digest, formatted, require

DARWIN = "darwin-arm64"
LINUX = "linux-x64"
HOSTS = (LINUX, DARWIN)
MODES = ("four", "exchange4")
INDEX = serial.EVIDENCE / "platforms.json"
PIN = "ff34dc4a0a35119e1ee046ae63bfe21f0670fb0073afc7d784027fa931eaa65f"
# The stand-alone Linux review kits keep their original loader and file pins.
MAC = {
    "four": "cb896b133241dbc365f6fb4530ae4e1a00b587ca75f4f21c16076acae14fcca7",
    "exchange4": "1884e06085bbc33b2ecc2ccebf0beb24a58b8c18b227c527e59e4fd3417666ea",
}
serial.DIGESTS[DARWIN] = MAC


def inspect(mode, host):
    folder = serial.EVIDENCE / host / mode
    key = serial.image(mode, host)
    summary = four_audit.check(mode) if host == LINUX else build.validate(mode, folder)
    require(
        summary["tools"]["suite"] == f"oss-cad-suite-{host}-20261025"
        and summary["files"][serial.IMAGE] == key
        and summary["device_tested"] is False
        and summary["count"] == 52
        and summary["rejected"] == 9,
        "host identity",
    )
    rows = serial.transcript(mode, host)
    require(
        len(rows) == 52 and all(len(tx) == 12 and len(rx) == 28 for tx, rx in rows),
        "UART framing",
    )
    reference = serial.demo(mode, host)
    require(
        reference["evidence"] == serial.DEMO
        and reference["hardware_authenticated"]
        is reference["timing_measurement"]
        is False,
        "evidence status",
    )
    return {
        "image": key,
        "summary": digest((folder / "summary.json").read_bytes()),
        "implementation": summary["estimates"],
        "inputs": digest(formatted(build.source(mode))),
        "tx_rx_sha256": digest(b"".join(tx + rx for tx, rx in rows)),
        "invalid_tx_sha256": digest(b"".join(build.invalid(mode))),
        "commands": len(rows),
        "malformed": summary["rejected"],
    }


def pair(left, right):
    shared = ("inputs", "tx_rx_sha256", "invalid_tx_sha256", "commands", "malformed")
    require(all(left[k] == right[k] for k in shared), "different circuit or transcript")
    return {
        "bytes_match": left["image"] == right["image"],
        "uart_matches": True,
        "timing_matches": left["implementation"] == right["implementation"],
    }


def audit(record=False):
    panels = {}
    for mode in MODES:
        images = {host: inspect(mode, host) for host in HOSTS}
        panels[mode] = {"images": images, **pair(images[LINUX], images[DARWIN])}
    require(
        panels["four"]["images"][LINUX]["tx_rx_sha256"]
        != panels["exchange4"]["images"][LINUX]["tx_rx_sha256"],
        "layout identity lost",
    )
    result = {
        "schema": "sv-fourway-platforms-1",
        "evidence": "fpga_simulation",
        "device_tested": False,
        "physical": False,
        "approved": False,
        "driver": digest(Path(__file__).with_name("four_host.py").read_bytes()),
        "layouts": panels,
    }
    raw = formatted(result)
    if record:
        require(PIN is None, "already sealed")
        with INDEX.open("xb") as output:
            output.write(raw)
    else:
        require(digest(raw) == PIN, "untrusted platform summary")
    require(raw == INDEX.read_bytes(), "incorrect platform summary")
    return result


def decode(mode, host, out):
    """Start only from an authenticated image, the pin map and the registered bench."""
    key = serial.image(mode, host)
    flow = build.flow
    previous = flow.BUILD
    dest = out / mode / host
    dest.mkdir(exist_ok=False, parents=True)
    (dest / "home").mkdir()
    flow.BUILD = dest
    try:
        run = flow.run
        tools = flow.tools()
        packed = serial.EVIDENCE / host / mode / serial.IMAGE
        asc = dest / "from-image.asc"
        new = dest / "repacked.bin"
        net = dest / "recovered.v"
        test = dest / "tb.sv"
        test.write_bytes(build.bench(mode))
        run("unpack", "iceunpack", packed, asc)
        run("repack", "icepack", asc, new)
        require(new.read_bytes() == packed.read_bytes(), "bitstream round trip")
        run(
            "decode",
            "icebox_vlog",
            "-s",
            "-d",
            "sg48",
            "-p",
            flow.PCF,
            "-n",
            flow.TOP,
            asc,
            output=net,
        )
        obj = dest / "test.vvp"
        run(
            "compile",
            "iverilog",
            "-g2012",
            "-s",
            "tb_uart",
            "-o",
            obj,
            flow.compatible_netlist(net),
            test,
        )
        output = run("simulate", "vvp", "-i", obj)
        frames = build.transcript(mode, output, False)
        expected = [[t.hex(), r.hex()] for t, r in serial.transcript(mode, host)]
        require(frames == expected, "different recovered UART response")
        result = {
            "mode": mode,
            "host": host,
            "image": key,
            "tools": tools,
            "evidence": "fpga_simulation",
            "physical": False,
            "requests": len(frames),
            "rejected": len(build.invalid(mode)),
            "tx_rx_sha256": digest(
                b"".join(bytes.fromhex(tx + rx) for tx, rx in frames)
            ),
        }
        (dest / "verification.json").write_bytes(formatted(result))
        return result
    finally:
        flow.BUILD = previous


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--demo", choices=MODES)
    action.add_argument("--decode", choices=MODES)
    action.add_argument("--record", action="store_true")
    action.add_argument("--replay", type=Path)
    action.add_argument("--port")
    cli.add_argument("--host", choices=HOSTS)
    cli.add_argument("--layout", choices=MODES, help="Required for --replay and --port")
    cli.add_argument("--device", help="Pseudonymous board label for an operator log")
    cli.add_argument("--out", type=Path, help="New path for a log or a fresh decode")
    a = cli.parse_args()
    if (a.replay or a.port) and not (a.layout and a.host):
        cli.error("--replay and --port require --layout and --host")
    if a.port and not (a.device and a.out):
        cli.error("--port requires --device and --out")
    if a.decode and not a.out:
        cli.error("--decode requires --out")
    with redirect_stdout(sys.stderr):
        doc = audit(a.record)
        if a.decode:
            result = [
                decode(a.decode, host, a.out)
                for host in ((a.host,) if a.host else HOSTS)
            ]
        elif a.demo:
            result = serial.demo(a.demo, a.host or DARWIN)
        elif a.replay:
            result = serial.replay(a.replay, a.layout, a.host)
        elif a.port:
            result = serial.capture(a.layout, a.host, a.port, a.device, a.out)
        else:
            result = {"sha256": digest(formatted(doc)), **doc}
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
