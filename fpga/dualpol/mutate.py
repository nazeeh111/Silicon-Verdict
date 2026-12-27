"""Replace one core behind a fixed controller ID and require the exact first error."""

import argparse
import subprocess
from pathlib import Path

from asic.carrytile.bypass import design
from firmware import tile_link as legacy
from manufacturing.records import require

from . import build
from . import protocol as wire


def challenge(mode, folder):
    code = build.sources(mode)
    packet, _ = build.requests(mode)
    samples = packet[: build.PROBES]
    base, variant = mode.split("-")
    swapped = "carrytile" if base == "carryfliptile" else "carryfliptile"
    different = "tagged" if variant == "matched" else "matched"
    for label, b, v, stop in (
        ("other-polarity", base, different, 0),
        ("other-order", swapped, variant, 4),
        ("previous", base, "published", 0),
    ):
        path = folder / mode / label
        path.mkdir(parents=True, exist_ok=False)
        for name in ("bank_tb.sv", "uart.v", "session.v", "bus.txt"):
            (path / name).write_bytes(code[name])
        (path / "changed.v").write_text(design.rtl(b, v))
        frames = build.responses(mode, samples)
        (path / "frames.txt").write_text("".join(f"{x} {y}\n" for x, y in frames))
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-DSV_CARRY_LOGIC",
                f"-DMODE=8'h{wire.LAYOUTS[mode]:02x}",
                "-s",
                "tb_dualpol_bank",
                "-o",
                "case.vvp",
                "changed.v",
                "uart.v",
                "session.v",
                "bank_tb.sv",
            ],
            cwd=path,
            timeout=120,
            check=True,
        )
        task = subprocess.run(
            ["vvp", "case.vvp"],
            cwd=path,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=120,
            check=False,
        )
        (path / "trace.log").write_text(task.stdout)
        p = samples[stop]
        if v == "published":
            reply = legacy.expected(b, wire.original(mode, p))
        else:
            other = b + "-" + v
            reply = wire.expected(other, wire.retag(p, wire.LAYOUTS[other]))
        got = wire.retag(reply, wire.LAYOUTS[mode])
        desired = frames[stop][1]
        diagnostic = f"request={p.hex()} expected={desired} observed={got.hex()}"
        prior = [
            line.split()[1:]
            for line in task.stdout.splitlines()
            if line.startswith("FRAME ")
        ]
        require(
            task.returncode > 0
            and got.hex() != desired
            and prior == frames[:stop]
            and task.stdout.count(diagnostic) == 1,
            "wrong rejection " + mode + " " + label + " " + task.stdout[-420:],
        )
        print(mode, label, "detected in frame", stop, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", type=Path, default=Path("build/dualpol-mutants"))
    opt = ap.parse_args()
    for layout in wire.LAYOUTS:
        challenge(layout, opt.base)
