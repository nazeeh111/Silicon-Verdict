"""Swap the two instantiated arithmetic programs, leaving C0 enables intact."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory

from bench.carrytile import selector, selector_scan
from manufacturing.records import digest, formatted, require

from .. import design, project, simulate
from . import audit


def mutate(source, *, enables=False):
    """Change exactly two terms, either the module names or the enable indices."""
    if enables:
        pattern = r"capture && setting\[([01])\]"
        swap = {"0": "1", "1": "0"}
    else:
        pattern = r"sv_(default|neural) lane_[01]\("
        swap = {"default": "neural", "neural": "default"}

    def change(match):
        return match[0].replace(match[1], swap[match[1]])

    require(sorted(re.findall(pattern, source)) == sorted(swap), "ambiguous swap")
    return re.sub(pattern, change, source)


def stimuli():
    """Send the production guard programs without any expected answer."""
    shots = [selector.steps(None, arm) for arm in selector.IDENTITY]
    for steps, value in zip(shots, (0x9F, 0xAF, 0x81, 0x82), strict=True):
        require([s.data for s in steps if s.op == 0xC0] == [value, value], "C0")
    return "".join(step.encode() for shot in shots for step in shot).encode("ascii")


def expected(base, variant):
    replies = []
    for arm in selector.IDENTITY:
        pre, post = selector.answers(base + "-matched", None, arm)
        if variant == "tagged" and arm in selector.POLARITY:
            # Both copies of the falling carry end at zero without inversion.
            post = bytes(8) + post[8:]
        replies.append(pre + pre[::-1] + post + post[::-1])
    return b"".join(replies)


def run(source, program, bench):
    with TemporaryDirectory(dir=audit.HERE) as folder:
        cwd = Path(folder).resolve()
        design.write(
            cwd,
            {
                "program.txt": program,
                "dut.v": source.encode(),
                "tb.sv": bench,
            },
        )
        simulate.run_tool(
            [
                "iverilog",
                "-g2012",
                "-s",
                "tb",
                "-DSV_CARRY_LOGIC",
                "-DCOUNT=4",
                "-o",
                "sim.vvp",
                "dut.v",
                "tb.sv",
            ],
            cwd,
        )
        reply = simulate.run_tool(["vvp", "sim.vvp"], cwd)
        require(b"PASS shots=4 bytes=432" in reply.splitlines(), "guard simulation")
        return (cwd / "received.bin").read_bytes()


def check():
    program = stimuli()
    bench = (selector_scan.HOME / "selector_tb.sv").read_bytes()
    rows = audit.report()
    require(formatted(rows) == (audit.HERE / "binding.json").read_bytes(), "binding")
    for mode in rows["layouts"]:
        base, variant = project.split(mode)
        source = design.rtl(base, variant)
        original = run(source, program, bench)
        require(original == expected(base, variant), "baseline guard mismatch")
        swapped = run(mutate(source), program, bench)
        require(original == swapped, "arithmetic swap changed a bypass reply")
        crossed = run(mutate(source, enables=True), program, bench)
        other = "carrytile" if base == "carryfliptile" else "carryfliptile"
        require(
            crossed == expected(other, variant)
            and crossed[:216] == original[:216]
            and all(crossed[i : i + 108] != original[i : i + 108] for i in (216, 324)),
            "enable swap control",
        )
        print(mode, "baseline and arithmetic swap", digest(original))
    print(
        "All 16 guard replies identical under arithmetic swap. Enable swaps detected. HOLD."
    )


if __name__ == "__main__":
    check()
