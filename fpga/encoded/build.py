"""Build and independently read back a functional, single-clock F controller."""

import argparse
import json
import os
import subprocess
import tempfile
import zlib
from functools import lru_cache
from pathlib import Path

from asic.carrytile.bypass.design import write
from asic.carrytile.encoded import identity, mapping
from asic.carrytile.encoded import visibility as v
from fpga import serial_image
from manufacturing.records import digest, formatted, require

from . import protocol as wire

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "carrytile"
RECORDS = HERE / "records"
COUNT = 2 + (v.N + 3 * 66) * 4 + 256


@lru_cache(maxsize=6)
def requests(mode):
    base, width = wire.decode(mode)
    messages = []

    def add(*args, **kw):
        messages.append(wire.request(mode, len(messages), *args, **kw))

    for enable in identity.SLOTS:
        add(identity.A, identity.Q, identity.Q, 0, enable)
    for _, _, t in v.cases(base, width):
        for arm in v.ARMS:
            steps, _ = t.transaction(arm)
            add(t.a, *t.loaded, t.carry, steps[16] & 255)
    for setting in range(256):
        q = (0xD1CE2501 * setting + 0x1234567) & v.WORD
        add(
            (q * 7) & v.WORD,
            q,
            q ^ (1 << (setting % 32)),
            setting.bit_count() & 1,
            setting,
            setting ^ 0x6E,
            private=bool(setting & 4),
        )
    require(len(messages) == len(set(messages)) == COUNT, "missing frames")
    picks = [0, 1, 2, 3, 4, 5, 2 + v.N * 4 + 4 * 32, COUNT - 256 + 1, COUNT - 1]
    return tuple(messages), tuple(messages[i] for i in picks)


def responses(mode, packets):
    return [[p.hex(), wire.expected(mode, p).hex()] for p in packets]


def independent(mode, rows):
    """Compare common post-capture registers with the separate two-edge oracle."""
    base, width = wire.decode(mode)
    corpus, _ = requests(mode)
    require(
        len(rows) == COUNT and tuple(bytes.fromhex(tx) for tx, _ in rows) == corpus,
        "request order",
    )
    replies = [bytes.fromhex(rx) for _, rx in rows]
    wire.verify_run(mode, corpus, replies)
    for i, enable in enumerate(identity.SLOTS):
        word = int.from_bytes(replies[i][19:27], "little")
        require(identity.identify(word, enable) == mode, "functional identity")
    k = 2
    for _, _, trial in v.cases(base, width):
        for arm in v.ARMS:
            _, expected = trial.transaction(arm)
            bank = bytearray(expected[54:81])
            require(bank[25] == 0 and bank[26] == 0xF4, "stopped readout")
            bank[25] = 2
            require(
                replies[k][19:38] == bytes(bank[j] for j in wire.READS),
                "ASIC oracle differs at " + str(k),
            )
            k += 1
    require(
        k == COUNT - 256 and {tx[17] for tx in corpus[k:]} == set(range(256)),
        "missing setting",
    )
    return k - 2


def sources(mode):
    base, width = wire.decode(mode)

    def controller(name):
        content = (PARENT / name).read_text()
        require("_carrytile_" in content, "template names")
        return content.replace("_carrytile_", "_encoded_")

    session = controller("session.v")
    require(session.count("DESIGN=8'hb0") == 2, "controller ID")
    session = session.replace("DESIGN=8'hb0", f"DESIGN=8'h{wire.LAYOUTS[mode]:02x}")
    edges = []
    for message in requests(mode)[0]:
        data = wire.bus(mode, message)
        edges.extend([0] * 3)
        edges.extend(
            65536 + int.from_bytes(data[k : k + 2], "big")
            for k in range(0, len(data), 2)
        )
        edges.extend(65536 + 256 * i for i in wire.READS)
    bench = controller("bank_tb.sv")
    require(
        bench.count("NCLOCKS") == 1 and bench.count("NFRAMES") == 2, "bench symbols"
    )
    bench = bench.replace("NCLOCKS", str(len(edges))).replace("NFRAMES", str(COUNT))
    return {
        "core.v": mapping.source(base, width),
        "session.v": session.encode(),
        "bank_tb.sv": bench.encode(),
        "pins_tb.sv": controller("pins_tb.sv").encode(),
        "uart.v": (PARENT.parent / "uart.v").read_bytes(),
        "bus.txt": "".join(f"{k:05x}\n" for k in edges).encode(),
        "offset.pcf": (PARENT.parent / "offset/offset.pcf").read_bytes(),
    }


def verify(mode, files):
    require(set(files) == set(serial_image.ARTIFACTS), "inventory")
    summary = json.loads(files["summary.json"])
    require(
        summary["schema"] == "sv-encoded-image-1"
        and summary["evidence"] == "fpga_simulation"
        and summary["layout"] == mode
        and summary["approved"] is summary["device_tested"] is False
        and summary["timing_measurements"] == 0
        and summary["seed"] == 17
        and summary["session_controls"] == 9
        and summary["pin_controls_each"] == 5
        and summary["pin_replies_each"] == 10
        and summary["frames"] == COUNT,
        "incorrect FPGA claims",
    )
    require(
        summary["top"]["clock"] == "CLK"
        and summary["top"]["synchronizers"] == 2
        and summary["top"]["pads"] == serial_image.PINS,
        "clock and ports",
    )
    require(
        summary["sources"] == {n: digest(vv) for n, vv in sources(mode).items()},
        "input change",
    )
    require(
        summary["files"]
        == {n: digest(raw) for n, raw in files.items() if n != "summary.json"},
        "file identity",
    )
    require(
        summary["route"] == serial_image.timing(json.loads(files["route.json"])),
        "routing report",
    )
    frames = json.loads(files["frames.json"])
    _, end = requests(mode)
    require(
        frames["decoded"] == frames["logic"] == responses(mode, [*end, end[-1]]),
        "bitstream readback",
    )
    print(
        mode,
        independent(mode, frames["sessions"]),
        "two-edge cross-checks",
        summary["route"],
        digest(files["controller.bin"]),
        flush=True,
    )


def portable(files):
    """Replace only the local Yosys install prefix in route source references."""
    summary = json.loads(files["summary.json"])
    original = files["route.json"]
    require(digest(original) == summary["files"]["route.json"], "raw route identity")
    data = json.loads(original)
    changed = 0
    for path in data["critical_paths"]:
        for step in path["path"]:
            for i, source in enumerate(step.get("sources", [])):
                if "/share/yosys/" in source:
                    _, name = source.rsplit("/share/yosys/", 1)
                    require(
                        name
                        and not name.startswith("/")
                        and ".." not in name.split("/"),
                        "unexpected Yosys source",
                    )
                    step["sources"][i] = "share/yosys/" + name
                    changed += 1
    route = formatted(data)
    require(serial_image.timing(data) == summary["route"], "timing changed")
    updated = {**files, "route.json": route}
    summary["files"]["route.json"] = digest(route)
    summary["source_path_rule"] = "share/yosys/"
    summary["source_paths"] = changed
    updated["summary.json"] = formatted(summary)
    return updated


def pack(files):
    return {
        k + ".z" if k != "summary.json" else k: zlib.compress(vv, 9)
        if k != "summary.json"
        else vv
        for k, vv in files.items()
    }


def recover(folder):
    files = {}
    for name in serial_image.ARTIFACTS:
        if name == "summary.json":
            files[name] = (folder / name).read_bytes()
        else:
            dec = zlib.decompressobj()
            raw = dec.decompress((folder / (name + ".z")).read_bytes(), 3_000_001)
            require(
                dec.eof and not dec.unused_data and len(raw) <= 3_000_000, "archive"
            )
            files[name] = raw
    return files


def build(mode, output):
    if output.exists():
        verify(mode, recover(output))
        return
    # One isolated build at a time. No bitstream is sent to a device.
    with tempfile.TemporaryDirectory(prefix="sv-fpga-") as folder:
        tmp = Path(folder).resolve()
        serial_image.build(
            mode=mode,
            folder=tmp,
            session_only=False,
            family="encoded",
            symbol="SV_CARRY_LOGIC",
            wire=wire,
            sources=sources,
            requests=requests,
            responses=responses,
            session_controls=9,
        )
        built = tmp / "offset-reports" / mode
        files = portable({n: (built / n).read_bytes() for n in serial_image.ARTIFACTS})
        verify(mode, files)
        require(
            all(
                part not in raw
                for part in (b"/Users/", b"/private/var/", b"/home/", b"/var/folders/")
                for raw in files.values()
            ),
            "local paths in reports",
        )
        (tmp / "home").mkdir()
        tools = {
            key: subprocess.check_output(
                args,
                env={**os.environ, "HOME": str(tmp / "home")},
                text=True,
                stderr=subprocess.STDOUT,
            ).splitlines()[0]
            for key, args in (
                ("verilator", ["verilator", "--version"]),
                ("yosys", ["yosys", "-V"]),
                ("nextpnr", ["nextpnr-ice40", "--version"]),
                ("iverilog", ["iverilog", "-V"]),
            )
        }
        require(
            all("/Users/" not in s and "/private/" not in s for s in tools.values()),
            "tool version includes a local path",
        )
        write(output, {**pack(files), "tools.json": formatted(tools)})
    verify(mode, recover(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout", choices=(*wire.LAYOUTS, "both"))
    task = parser.add_mutually_exclusive_group()
    task.add_argument(
        "--out", type=Path, help="build into this folder, or check archives if omitted"
    )
    task.add_argument(
        "--verify", type=Path, help="check saved artifacts without rebuilding"
    )
    args = parser.parse_args()
    for key in (
        ("carrytile-8", "carryfliptile-8") if args.layout == "both" else [args.layout]
    ):
        if args.out is None:
            verify(key, recover((args.verify or RECORDS) / key))
        else:
            build(key, args.out / key)
