"""Replay every requested path and literal choice through the intact clocked chip."""

import subprocess
from characterization.library import CMOS
from characterization.paired.replay import reference
from manufacturing.records import digest, require

from .paths import targets
from .stage import BASE


def vectors(panels, prior):
    # Keep choices even when no common path certificate exists.
    pool = {}
    for question, book in targets(prior).items():
        for tag, r in book.items():
            if r is not None:
                pool.setdefault(tuple(r["stimulus"]), [])
    for panel in panels.values():
        for trial in panel["classes"]:
            pool.setdefault(tuple(trial["stimulus"]), []).extend(trial["paths"])
    return pool


def levels(paths, after):
    values = {}
    for path in paths:
        for _, origin, start, end in path["path"]:
            for pin in (start, end):
                need = origin ^ after
                require(values.setdefault(pin, need) == need, "unstable path pin")
        for pin, need in path["case"].items():
            require(values.setdefault(pin, need) == need, "side pin conflict")
    return sorted(values.items())


def expected(a, b):
    return (
        [a, a ^ b] + [(a + b) % 256] * 6 + [(3 * a + 5 * b) % 256] * 6 + [a ^ b, 0xA1]
    )


def testbench(panels, prior):
    prefix = (BASE / "tb.sv").read_text().split("  task automatic trial(")[0]
    code = [prefix, "initial begin"]
    pins = 0
    cases = vectors(panels, prior)

    def check(paths, after):
        nonlocal pins
        points = levels(paths, after)
        for i in range(0, len(points), 48):
            batch = points[i : i + 48]
            expected_bits = "".join(str(bit) for _, bit in batch)
            name = "{" + ",".join(reference(p) for p, _ in batch) + "}"
            if pins == 0:
                expected_bits = expected_bits[:-1] + str(1 - int(expected_bits[-1]))
                code.append(
                    f'if ($test$plusargs("fault") && {name} !== {len(batch)}\'b{expected_bits}) '
                    '$fatal(1,"FAULT pin mismatch");'
                )
                expected_bits = expected_bits[:-1] + str(1 - int(expected_bits[-1]))
            code.append(
                f"if ({name} !== {len(batch)}'b{expected_bits}) "
                f'$fatal(1,"pin mismatch snapshot {after} start {pins}");'
            )
            pins += len(batch)

    for (a, b, c, d), probes in sorted(cases.items()):
        require(b == d and a ^ c == 1, "input identity")
        for after_clock in (False, True):
            code.append(f"""tests=tests+1; rst_n=0; pulse(0,0); rst_n=1;
              pulse(8'h1f,{b}); pulse(8'h30,{a});
              for (i=0;i<15;i=i+1) check_byte(i,{b});
              check_byte(15,8'ha0); uio=8'h2f; #50;""")
            check(probes, 0)
            if after_clock:
                code.append("clk=1; #30; clk=0; #30;")
            code.append(f"ui={c}; #40;")
            if not after_clock:
                check(probes, 1)
                code.append("clk=1; #30; clk=0; #30;")
            # After capture the B register has changed, so re-evaluating the
            # original combinational path now would observe a different test.
            for ix, y in enumerate(expected(a if after_clock else c, b)):
                code.append(f"check_byte({ix},{y});")
    code.append(
        ' $display("PASS trials=%0d checks=%0d",tests,checks); $finish; end endmodule'
    )
    return "\n".join(code) + "\n", dict(
        unique_vectors=len(cases),
        trials=2 * len(cases),
        bus_reads=64 * len(cases),
        pin_checks=pins,
    )


def simulate(folder, chip, panels, prior):
    folder.mkdir(exist_ok=True, parents=True)
    body, receipt = testbench(panels, prior)
    (folder / "tb.sv").write_text(body)
    (folder / "chip.v").write_bytes(chip)
    lib = CMOS / "verilog"
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            "tb",
            "-o",
            "test.vvp",
            lib / "sg13cmos5l_udp.v",
            lib / "sg13cmos5l_stdcell.v",
            "chip.v",
            "tb.sv",
        ],
        check=True,
        cwd=folder,
        timeout=600,
    )

    def play(*args):
        return subprocess.run(
            ["vvp", "test.vvp", *args],
            cwd=folder,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=600,
        )

    mark = f"PASS trials={receipt['trials']} checks={receipt['bus_reads']}"
    pos = play()
    require(
        pos.returncode == 0 and mark in pos.stdout,
        "incomplete gate checks\n" + pos.stdout[-500:],
    )
    neg = play("+fault")
    if receipt["pin_checks"]:
        require(
            neg.returncode != 0
            and "FAULT pin mismatch" in neg.stdout
            and mark not in neg.stdout,
            "gate pin control did not fail",
        )
    return dict(
        receipt,
        bench_sha256=digest(body.encode()),
        fault_detected=receipt["pin_checks"] > 0,
        netlist_sha256=digest(chip),
        kind="functional_gate_simulation",
    )
