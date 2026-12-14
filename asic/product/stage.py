"""Stage the programmable product macro. Never send a manufacturing request."""

import argparse
import json
from pathlib import Path

from asic.accumulator import stage as template
from benchmark.product.sources import dump, need, put, sha

from . import coverage, device

BIND = coverage.OUTPUT / "suite.json"
TARGETS = {"mask": "1x2", "maskwide": "2x2"}


def board_sheet(role):
    return """## How it works

Six independently addressable words hold two copies of each of three full-width multiplier implementations. The first and last words use a mapped operator. The second and fifth use the published CSA-Wallace reduction with a carry-lookahead adder. The middle two use the session's prefix design. Each word supplies two unsigned operands. Every capture updates the whole word to the product of its two bytes XOR a shared mask. A common mask launches any desired transition from the same initial word in every replica. Status, echo and XOR controls support functional checks.

## How to test

Use an approved, slow clock. The mask example below uses only decimal numbers for data bytes. Command bytes are hexadecimal. All reads take place while the clock is stopped.

1. Reset on a rising edge. Release reset, enable and clock 0x40 with 3 and 0x41 with 1 to set each word to 259. Clock 0x1C with 0 and 0x1D with 3 to set the mask to 768. Write zero with 0x1E.
2. Hold 255 on the data inputs. Clock 0x30 once. Stop low. Verify every stored byte and status 0xA0 by setting the address with command zero.
3. Hold 0x2F and clock once. Stop low. Each word should be 771, the reference 255, status 0xA1.
4. Start again at step 1. Repeat step 3 with exactly two pulses without an intervening read or pin change. The expected word is 777, the reference 15 and status 0xA3. Confirm all 16 bytes twice.

## External hardware

An enabled Tiny Tapeout interface, digital pattern source, stopped-clock control and stable byte readout are required. Device operation and high-speed tests require separate confirmation of hardware, clock and supply limits.

""" + (device.BASE / "protocol.md").read_text().replace(
        "# Full product interface", "### Full product interface", 1
    ).replace("## Rehearsal", "### Rehearsal", 1)


def assemble(mode, rtl):
    src = template.project("area")
    src["src/project.v"] = rtl
    src["test/tb.sv"] = (device.BASE / "tb.sv").read_text()
    src["info.yaml"] = (
        src["info.yaml"]
        .replace("Silicon Verdict accumulator", "Silicon Verdict masked products")
        .replace(
            "One-shot arithmetic and DSP comparison with stopped-clock readback",
            "Three replicated byte multipliers with a programmable response mask",
        )
        .replace('tiles: "1x1"', f'tiles: "{TARGETS[mode]}"')
    )
    src["test/xunit.py"] = (
        src["test/xunit.py"]
        .replace('name="accumulator"', 'name="masked-product"')
        .replace("one_shot_readout", "two_edge_product")
        .replace(
            "PASS trials=260 checks=8320", "PASS trials=288 checks=18432 guards=18"
        )
    )
    src["docs/info.md"] = board_sheet(mode)
    src["test/Makefile"] = src["test/Makefile"].replace(
        "SOURCES = ../src/project.v",
        "SOURCES = $(LIB)/$(CELL)_udp.v $(LIB)/$(CELL)_stdcell.v ../src/project.v",
    )
    cfg = json.loads(src["src/config.json"])
    need(
        f'tiles: "{TARGETS[mode]}"' in src["info.yaml"]
        and cfg["CLOCK_PERIOD"] == 20
        and cfg["CTS_DISTANCE_BETWEEN_BUFFERS"] == 45
        and cfg["SYNTH_STRATEGY"] == "AREA 0"
        and "checks=18432" in src["test/xunit.py"],
        "project environment changed",
    )
    return {k: t.encode() for k, t in src.items()}


def inspect(fetch=False, create=False):
    source, _meta = device.material(fetch)
    designs = {mode: assemble(mode, source) for mode in TARGETS}
    hashes = {
        mode: {k: sha(v) for k, v in files.items()} for mode, files in designs.items()
    }
    need(
        {k for k, h in hashes["mask"].items() if h != hashes["maskwide"][k]}
        == {"info.yaml"},
        "only the footprint may change on fallback",
    )
    record = {
        "schema": "sv-mask-input-1",
        "controller": sha(device.BINDING.read_bytes()),
        "files": hashes,
        "physical": False,
        "approved": False,
        "planned": "mask",
        "retry_only_after_failed_fit": "maskwide",
    }
    if create:
        put(BIND, dump(record))
    need(BIND.read_bytes() == dump(record), "different project")
    return designs


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--prepare", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--out", type=Path, default=device.BUILD)
    cli.add_argument("--stage", choices=TARGETS)
    a = cli.parse_args()
    designs = inspect(a.fetch, a.prepare)
    if a.stage:
        print(device.emit(a.out / a.stage, designs[a.stage]))
    print(sha(BIND.read_bytes()))
