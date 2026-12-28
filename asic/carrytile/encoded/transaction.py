"""Check a twenty-edge F request and challenge the actual RTL before archiving."""

import argparse
import subprocess
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from . import mapping
from .design import HERE, MODES, WIDTHS

STEPS = 20
CORRECT = f"(|transaction_n correct| s{STEPS})"


def system(mode, width, body):
    flag = "-DNEURAL_FIRST" if mode == MODES[1] else ""
    tb = (HERE / "transaction.v").read_text()
    harness = f"`define ENCODED_MASK 32'h{(1 << width) - 1:08x}\n" + tb
    script = f"""read_verilog -DSV_CARRY_LOGIC {flag} <<EOT
{body}
{harness}
EOT
prep -top transaction -flatten
memory_map
opt_clean
check -assert
write_smt2 -stbv
"""
    model = subprocess.run(
        ["yosys", "-Q", "-T", "-q", "-s", "-"],
        input=script,
        text=True,
        capture_output=True,
        timeout=300,
        check=True,
    ).stdout
    lines = ["(set-logic QF_BV)", model]
    for i in range(STEPS + 1):
        lines.extend(
            [
                f"(declare-fun s{i} () |transaction_s|)",
                f"(assert (|transaction_h| s{i}))",
            ]
        )
        if not i:
            lines.extend(
                ["(assert (|transaction_i| s0))", "(assert (|transaction_is| s0))"]
            )
        else:
            lines.extend(
                [
                    f"(assert (not (|transaction_is| s{i})))",
                    f"(assert (|transaction_t| s{i - 1} s{i}))",
                ]
            )
    return "\n".join(lines)


def check(model, queries):
    parts = [model]
    for conditions, _ in queries:
        parts.append("(push 1)")
        parts.extend(f"(assert {expr})" for expr in conditions)
        parts.extend(("(check-sat)", "(pop 1)"))
    result = subprocess.run(
        ["z3", "-in"],
        input="\n".join(parts) + "\n(exit)\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=600,
    )
    require(
        result.stdout.split() == [answer for _, answer in queries],
        "unexpected solver result " + result.stdout[-256:],
    )


def at(i, name, value, bits=8):
    literal = ("true" if value else "false") if bits == 1 else f"#b{value:0{bits}b}"
    return f"(= (|transaction_n {name}| s{i}) {literal})"


def request(setting, addr, enable=1, op=0xC1):
    return [at(0, k, 0, 32) for k in ("a", "q0", "q1")] + [
        at(0, "initial_carry", 0, 1),
        at(0, "control", setting),
        at(0, "second_enable", enable, 1),
        at(0, "second_command", op),
        at(0, "token", 0xAD),
        at(0, "address", addr, 5),
    ]


def prove(mode, width):
    body = mapping.source(mode, width).decode()
    valid = system(mode, width, body)
    probes = [
        (request(3, 26), 0xF4),
        (request(3, 26, 0), 0xF8),
        (request(3, 26, 1, 0x80), 0xF8),
        (request(3, 0), 1),
        (request(3, 4), 1),
        (request(0x43, 4), 0),
        (request(0x93, 0), 0),
        (request(0x93, 4), 0xFF),
    ]
    mutations = [
        ("status", "{4'hf,invalid,done", "{4'he,invalid,done", 0, 0xE4),
        ("held", "carry ^ ~setting[6]", "~carry", 5, 1),
    ]
    if width:
        for i in (0, 1):
            mutations.append(
                (
                    f"decode_{i}",
                    f".b(decoded{i}),.cin(delayed_sum)",
                    f".b(q{i}),.cin(delayed_sum)",
                    3 + i,
                    0,
                )
            )
    check(
        valid,
        [([f"(not {CORRECT})"], "unsat")]
        + [
            ([*pins, CORRECT, at(STEPS, "actual", value)], "sat")
            for pins, value in probes
        ],
    )
    print(
        mode,
        width,
        "all requests matched with",
        len(probes),
        "reachable controls",
        flush=True,
    )
    faults = {}
    for label, before, after, index, wrong in mutations:
        require(body.count(before) == 1, "mutation target " + label)
        broken = system(mode, width, body.replace(before, after))
        pins, want = probes[index]
        check(
            broken, [([*pins, f"(not {CORRECT})", at(STEPS, "actual", wrong)], "sat")]
        )
        faults[label] = {"expected_byte": want, "observed_byte": wrong, "probe": index}
    return {
        "source": digest(body.encode()),
        "edges": STEPS,
        "reachable_probes": len(probes),
        "counterexamples": faults,
        "wrong_final_byte": "unsat",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--out", type=Path, help="write missing records and verify existing proof records byte for byte"
    )
    p.add_argument("--mode", choices=MODES)
    p.add_argument("--width", choices=WIDTHS, type=int)
    args = p.parse_args()
    tools = [
        subprocess.check_output(a, text=True).strip()
        for a in (["yosys", "-V"], ["z3", "--version"])
    ]
    for mode in [args.mode] if args.mode else MODES:
        for width in [args.width] if args.width is not None else WIDTHS:
            label = mapping.name(mode, width) + ".json"
            info = {
                "registration": mapping.REGISTRATION,
                "harness": digest((HERE / "transaction.v").read_bytes()),
                "schema": "sv-encoded-symbolic-1",
                "evidence": "bounded_rtl",
                "physical": False,
                "approved": False,
                "decision": "HOLD",
                "tools": tools,
                "mode": mode,
                "width": width,
            }
            # Re-prove existing results and compare their canonical bytes.
            # A previous proof string alone cannot establish solver success.
            info["proof"] = prove(mode, width)
            if args.out:
                write(args.out, {label: formatted(info)})
            print(
                label,
                "detected",
                len(info["proof"]["counterexamples"]),
                "faults",
                flush=True,
            )


if __name__ == "__main__":
    main()
