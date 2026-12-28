# What one version E transaction returns

**Both matched lane orders passed a bounded check from reset through readback.**
The [mapped proof](../verify.py) compares individual state transitions. Here a
[driver and scoreboard](transaction.v) use only the public pins. Their expected
bytes come from the request, independently of the circuit's intermediate state.
The [runner](check.py) checks the generated RTL and method order against
[the registered projects](../projects.json) before invoking Yosys and Z3.

## Exact scope

One rising edge advances all registers. The driver samples a free request once.
No initial state is imposed on the circuit before its synchronous reset.
Enable stays high except for the freely chosen value on edge 17. All commands,
addresses and returned bytes below are hexadecimal.

| Rising edge | Input |
|---|---|
| 1 | Assert reset, then release it for the rest of the transaction |
| 2–9 | Load independent 32-bit Q words at 80–87, low byte first |
| 10–13 | Load the 32-bit operand A at 94–97, low byte first |
| 14 | Write either carry bit at 98, with the upper seven bits zero |
| 15 | Arm with C0 and any of the 256 settings |
| 16 | Launch with C1 and arbitrary data |
| 17 | Supply any command, data and enable, including an interrupted capture |

Immediately after edge 17, select **any one byte from 00 through 1F** with
enable high and no further edge. The solver searches for a disagreement on
any choice of request or address. A single read covers every byte by universal
quantification. A sequence of clocked reads is outside this bound.

The launch complements carry unless bit 6 holds it. Only an enabled second
C1 commits. Bit 0 enables Direct and bit 1 enables Neural even when the lanes
exchange places. A disabled lane retains its own Q. Addition returns the low
32 bits of A plus that Q plus the launched carry. With bit 7 set, each enabled
lane repeats the launched carry across its word, inverted by bit 4 for physical
lane 0 or bit 5 for lane 1. Holding carry still allows a write.

A commit returns E4 and captures the **second** data byte and sixteen copies
of the launched carry. An interruption returns E8, retains both Q words and
leaves the reset token and reference bits at zero. In both cases the checker
also verifies A, settings, previous and current carry, zero extra count, empty
addresses, and both zero bidirectional output buses.

## Reproduce

From the repository root with Python, Yosys and Z3 on the search path, run

```sh
python3 -B -m asic.carrytile.bypass.sequence_proof.check
```

Yosys 0.70+219 (5053d0e26) and Z3 4.15.5 gave the following results.
The runner streams the Boolean RTL model and solver queries in memory.
An unexpected result, tool error or timeout fails the run.

| Matched source | Counterexample search | Reachable requests | Detected faults |
|---|---|---:|---:|
| carrytile, Direct first | Unsatisfiable | 8 of 8 | 4 of 4 |
| carryfliptile, Neural first | Unsatisfiable | 8 of 8 | 4 of 4 |

The eight concrete checks per order reach active and held addition and bypass,
successful status, two interruptions and token readback. For example, start
from zero words and carry one. Arm with 91 for Direct first or 92 for Neural
first, then issue C1 twice. Lane 0 returns FF at address 00 in both orders.
Connecting this lane to bit 5 or enabling it by the other method instead gives
00. With setting C3, ignoring hold also changes FF to 00. Finally, accepting
80 in place of the second C1 changes status E8 to E4. Each fault is injected
alone in memory and must produce the stated wrong byte on a reachable request.

**HOLD.** This is a two-state RTL proof using `SV_CARRY_LOGIC` and a fixed
17-edge schedule. It establishes no unbounded behavior, delays, routed timing,
or physical device operation.
