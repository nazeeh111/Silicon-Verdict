"""Prove and challenge one pin-driven transaction on each locked E source."""

import json
import subprocess
from pathlib import Path

from manufacturing.records import digest, require

from .. import design, project

HERE = Path(__file__).resolve().parent
ORDERS = {
    "carrytile": ["default", "neural"],
    "carryfliptile": ["neural", "default"],
}
EDGES = 17


def transition_system(source, harness, neural_first):
    flag = "-DNEURAL_FIRST" if neural_first else ""
    script = f"""read_verilog -DSV_CARRY_LOGIC {flag} <<EOT
{source}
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
        stdout=subprocess.PIPE,
        timeout=60,
        check=True,
    ).stdout
    # Apply the initial condition only to s0. Each transition advances every
    # positive-edge register, including the scoreboard, by exactly one edge.
    lines = ["(set-logic QF_BV)", model]
    for step in range(EDGES + 1):
        lines.append(f"(declare-fun s{step} () |transaction_s|)")
        lines.append(f"(assert (|transaction_h| s{step}))")
        if step == 0:
            lines.extend(
                ["(assert (|transaction_i| s0))", "(assert (|transaction_is| s0))"]
            )
        else:
            lines.append(f"(assert (not (|transaction_is| s{step})))")
            lines.append(f"(assert (|transaction_t| s{step - 1} s{step}))")
    return "\n".join(lines)


def check(model, conditions, wanted):
    assertions = "".join(f"(assert {condition})\n" for condition in conditions)
    result = subprocess.run(
        ["z3", "-in"],
        input=f"{model}\n{assertions}(check-sat)\n(exit)\n",
        text=True,
        stdout=subprocess.PIPE,
        timeout=120,
        check=True,
    ).stdout.strip()
    require(result == wanted, f"expected {wanted}, got {result} for {conditions}")


def equal(step, signal, value, bits=8):
    literal = ("true" if value else "false") if bits == 1 else f"#b{value:0{bits}b}"
    return f"(= (|transaction_n {signal}| s{step}) {literal})"


def request(control, address, carry=1, command=0xC1, enable=1):
    return [equal(0, name, 0, 32) for name in ("a", "q0", "q1")] + [
        equal(0, "initial_carry", carry, 1),
        equal(0, "control", control),
        equal(0, "launch_data", 0xDA),
        equal(0, "token", 0xAD),
        equal(0, "second_enable", enable, 1),
        equal(0, "second_command", command),
        equal(0, "address", address, 5),
    ]


def prove(mode, methods, harness, entry):
    source = design.rtl(mode, "matched")
    source_hash = digest(source.encode())
    require(
        entry["methods"] == methods and source_hash == entry["files"]["src/project.v"],
        "changed matched source",
    )
    neural_first = methods[0] == "neural"
    model = transition_system(source, harness, neural_first)
    correct = f"(|transaction_n correct| s{EDGES})"
    check(model, [f"(not {correct})"], "unsat")
    print(mode, "no counterexample", flush=True)

    # Each witness is a concrete, fully driven pin request. The first lane's
    # method changes across layouts while its polarity stays on bit 4.
    method = int(neural_first)
    copy = request(0x90 | (1 << method), 0)
    held = request(0xC3, 0)
    interrupted = request(0x03, 26, command=0x80)
    probes = [
        (copy, 0xFF),
        (held, 0xFF),
        (request(0x03, 4, carry=0), 1),
        (request(0x43, 4, carry=0), 0),
        (request(0x03, 26), 0xE4),
        (interrupted, 0xE8),
        (request(0x03, 26, enable=0), 0xE8),
        (request(0x03, 24), 0xAD),
    ]
    for pins, value in probes:
        check(model, [*pins, correct, equal(EDGES, "actual", value)], "sat")
    print(mode, len(probes), "reachable witnesses", flush=True)

    # Change just one expression at a time in memory. Require a specific wrong
    # byte from the same request that reached the correct byte above.
    mutations = [
        (
            "lane 0 polarity",
            "delayed_copy ^ setting[4]",
            "delayed_copy ^ setting[5]",
            copy,
            0,
        ),
        (
            "lane 0 enable",
            f"capture && setting[{method}]",
            f"capture && setting[{1 - method}]",
            copy,
            0,
        ),
        ("hold ignored", "carry ^ ~setting[6]", "~carry", held, 0),
        (
            "wrong command accepted",
            "wire capture=ena && fire && pending;",
            "wire capture=ena && pending;",
            interrupted,
            0xE4,
        ),
    ]
    for name, before, after, pins, wrong in mutations:
        require(source.count(before) == 1, "mutation site changed for " + name)
        mutant = transition_system(source.replace(before, after), harness, neural_first)
        check(mutant, [*pins, f"(not {correct})", equal(EDGES, "actual", wrong)], "sat")
    print(mode, len(mutations), "mutants detected", source_hash, flush=True)


def main():
    harness = (HERE / "transaction.v").read_text()
    lock = json.loads(project.LOCK.read_bytes())
    for command in (["yosys", "-V"], ["z3", "--version"]):
        print(subprocess.check_output(command, text=True).strip(), flush=True)
    for mode, methods in ORDERS.items():
        prove(mode, methods, harness, lock["inputs"][mode + "-matched"])


if __name__ == "__main__":
    main()
