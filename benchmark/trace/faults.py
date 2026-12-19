"""Generate a real wrong implementation for each source and replay both in Icarus."""

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

if __package__:
    from . import bitproof as proof
else:
    import bitproof as proof


def corrupt(text, n):
    # One wrong high carry input per prefix network. Preserve legal wiring.
    if "assign c[0]" in text:
        pattern = rf"assign c\[{n - 1}\] = [^;]+;"
        line = f"assign c[{n - 1}] = g[0] | (z[0] & c[0]);"
        result, count = re.subn(pattern, line, text)
    else:
        # A valid different word operation, including a disregarded control.
        rhs = "a-b" if "assign y = a+b;" in text else "a+b"
        result, count = re.subn(r"assign y = [^;]+;", f"assign y = {rhs};", text)
    proof.require(count == 1 and result != text, "failed to change arithmetic")
    return result


def arithmetic(op, n, a, b, control):
    if op == "addsub":
        op = "sub" if control else "add"
    value = {
        "add": a + b,
        "sub": a - b,
        "cin": a + b + control,
        "fir3": a + 3 * b,
        "fir5": a + 5 * b,
    }[op]
    return value % (1 << n)


def pairs(case, files):
    op, n = proof.task(case)
    d = proof.Diagram()
    expected = proof.specification(d, op, n)
    for name, rtl in sorted(files.items()):
        clean = proof.implementation(d, op, n, rtl)
        proof.require(clean == expected, "different parent " + case + "/" + name)
        changed = corrupt(rtl, n)
        wrong = proof.implementation(d, op, n, changed)
        witness = proof.difference(d, expected, wrong)
        proof.require(witness is not None, "missed fault " + case + "/" + name)
        good = arithmetic(op, n, witness["a"], witness["b"], witness["control"])
        proof.require(
            good == witness["expected"]
            and good != witness["actual"]
            and ((good ^ witness["actual"]) >> witness["bit"]) & 1,
            "incorrect witness",
        )
        yield name, rtl, changed, witness


def simulate(case, examples):
    op, n = proof.task(case)
    control = proof.CONTROL.get(op)
    modules = []
    instances = ["module exercise;"]
    check = ["initial begin", "#1;"]
    for idx, (name, rtl, wrong, w) in enumerate(examples):
        links = f".a({n}'h{w['a']:x}),.b({n}'h{w['b']:x})"
        if control:
            links += f",.{control}(1'b{w['control']})"
        for key, source in (("expected", rtl), ("actual", wrong)):
            identity = key + str(idx)
            modules.append(source.replace("module top(", f"module m_{identity}(", 1))
            instances.append(f"wire [{n - 1}:0] {identity};")
            instances.append(f"m_{identity} x_{identity}({links},.y({identity}));")
            check.append(
                f'if ({identity} !== {n}\'h{w[key]:x}) $fatal(1,"{case} {name} {key}");'
            )
    check += ['$display("witnesses reproduced");', "end", "endmodule"]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "check.v"
        path.write_text("\n".join(modules + instances + check) + "\n", encoding="ascii")
        subprocess.run(
            ["iverilog", "-g2012", "-s", "exercise", "-o", "test.vvp", "check.v"],
            cwd=folder,
            check=True,
            timeout=150,
        )
        out = subprocess.check_output(["vvp", "test.vvp"], cwd=folder, timeout=60)
        proof.require(out == b"witnesses reproduced\n", "unexpected simulation")


def run(icarus=False):
    rows = []
    for case, files in proof.catalog().items():
        examples = list(pairs(case, files))
        if icarus:
            simulate(case, examples)
        for name, _, _, w in examples:
            rows.append({"case": case, "program": name, **w})
        print(case, len(examples), "witnesses", flush=True)
    proof.require(len(rows) == 261, "missing witnesses")
    return (json.dumps(rows, sort_keys=True, indent=2) + "\n").encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--icarus", action="store_true", help="replay each pair in Icarus Verilog"
    )
    cli.add_argument("--save", type=Path, help="a new JSON file for counterexamples")
    args = cli.parse_args()
    records = run(args.icarus)
    proof.require(
        proof.sha256(records).hexdigest()
        == "0c0050b5cfdaf6df8f4380e7b42510a50932dfba3f6ffab8fcfcd169f67c94c7"
        and records == (proof.HERE / "witnesses.json").read_bytes(),
        "changed fault witnesses",
    )
    if args.save:
        with args.save.open("xb") as f:
            f.write(records)
    print(
        "261 rejected circuits.",
        "522 Icarus outputs checked." if args.icarus else "No simulation requested.",
    )
    print("Witness SHA-256", proof.sha256(records).hexdigest())
