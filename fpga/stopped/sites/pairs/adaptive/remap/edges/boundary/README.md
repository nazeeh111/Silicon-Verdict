# A sharp bound for stopping on any reply error

Under the [digital test contract](plan.md), the common screen needs **three addresses and 3,782 trials across 3,170 labels**. Of these, 3,117 labels are detectable. The 53 remaining labels, including four healthy controls, cannot be separated from healthy by a longer screen of this kind. Repeating addresses is permitted. A trial is one reset, preload, hold and arithmetic comparison. The same address is tested from a fresh state with one, two and three arithmetic edges, in that order. The driver must stop on the first rejected comparison.

[Full calculation](result.json) · [Actual stops](../precheck/returns/summary.json) · [Probe records](records/jobs.json) · [Two-simulator checks](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51921741322)

This is a **post-hoc analysis** of a fixed [earlier experiment](../precheck/). It uses four decoded images and deterministic, paired or single gate inversions during the selected burst. All frequencies are counts over labels, with no defect distribution. The claim does not extend to propagation delay, unknown logic, a failed reset, a different interface, new images or fabricated hardware.

## What changed when control data counted?

The prior [arithmetic proof](../costs.json) used the eight arithmetic bytes. It counted 3,822 trials, including all nine on each of 58 arithmetic passes. The first-stop simulation also compared control fields. Five of those 58 changed byte 15 on trial one and saved eight comparisons each. The remaining question was whether a different order could make **other** control failures occur earlier.

| Population | Labels | Lower bound on total trials | Reason |
|---|---:|---:|---|
| Detectable through arithmetic, with no direct path into control | 2,246 | 2,434 | Exact finite search |
| Passes with no direct path | 39 | 351 | Nine trials every time |
| Passes with a structural path | 14 | 126 | Isolation proof, nine trials each |
| All other labels | 871 | 871 | Give each an immediate rejection |
| **Total** | **3,170** | **3,782** | **Matched by the original observations** |

A site is counted as reaching control if its output occurs in the fan-in of any data, enable or reset expression of any of the 469 registers outside the 64 arithmetic bits, or of any of the three output pins. Include a pair if **either** site qualifies. Each path is cut at register outputs. As long as the arithmetic states match, inversions outside that fan-in cannot change another state or output. The fitted arithmetic boundary has disjoint byte updates and unrestricted prior bits within each byte. All 65,536 A and Q inputs were covered by the [transition records](../../README.md).

The repeated-edge rule is essential. A two-edge trial is requested only if the fresh one-edge trial passed. A three-edge trial additionally requires the two-edge trial to have passed. The armed arithmetic transition is independent of counters and tags. Consequently the first discrepant arithmetic prefix is always read out before any longer trial that could cancel it. Every comparison reloads Q. This argument would fail for a device observed only once, after three edges.

## Why a path into control need not produce a visible difference

1. Compare a healthy copy and a switched copy on identical pins. At the start of a comparison step, require equality of 525 register outputs. Give the eight temporary receiver registers arbitrary independent values in the two copies. Both copies use the settled arithmetic command, including the six fitted low bits. The token, operand and other stored bits remain free.
2. With the [three-bit condition](plan.md) in force, prove equality of the next values outside those eight bits and of TX and both LEDs. These are simultaneous Boolean comparisons of the enable, synchronous reset and data functions for **both** domains. Equality suffices for any individual edge. The temporary registers clock only on receiver edges.
3. Remove both switches. With the same boundary still held, the next receiver edge restores equality including the eight temporary bits. Switching is inactive everywhere else. Induction over intervals now gives identical replies for any length of allowed screen.
4. The three-bit condition itself follows on a nominal image initialized as decoded. Start with all registers at zero. Of the four bits consisting of the fitted armed bit followed by the listed triple, only 1110 is forbidden. For each of the other 15 patterns the [local truth tables](induction.py) contradict a transition to 1110, allowing all other state and pins to vary. These four bits are receiver-clocked. They do not change on a burst edge. The separate Verilog proof checks the unmodified one-step implication in one SAT problem per image. This discharges the extra condition even in the broader comparison class **from the defined initialization**.

The [paired SAT check](formal.py) uses the exact switched Verilog with the flip-flops replaced by their current-state ports and next-state logic. A separate [expression comparison](relation.py) substitutes each of three sufficient literals into the decoded equations. It requires identical simplified expressions for every relevant control output and uses the independent arithmetic tables for the arithmetic bytes. These checks share the identity of the circuit and interface. Neither infers an electrical timing margin.

As a sensitivity check, drop only the scan restriction and allow arbitrary temporary bits. The solver then finds mismatching next states in all four images even with the switches off. The [reader](evidence.py) evaluates each saved assignment anew. It finds 3, 1, 1 and 4 different receiver bits, respectively. These are **unreachable starting states** of the modeled healthy machine.

## Why fewer or cheaper probes cannot do the same work

Consider first the three required labels at the [registered site numbers](../verify.py). The original (1, 0) and (7, 39) and the no-carry (6, 9) have no direct control path. They belong to three different arithmetic predicates. Starting at x = A + 256 Q, test their first-step discrepancy at x, H(x), H(H(x)), with H keeping A and replacing Q by (21 A + 25 Q) modulo 256. At most one of the three labels can be exposed at any one address. The reader checks this for every x. Since none of the 53 passes can replace a detected label, both matching the count and identifying the very same 3,117 require all three witnesses.

For trial cost, let S be the projected, still-undetected labels. For a candidate word, let P1, P2 and P3 be its successively intersected pass sets. Its contribution is

```text
|S| + |S ∩ P1| + |S ∩ P2|,     next S = S ∩ P3.
```

The [certificate](certificate.py) collapses identical triples of masks across all 65,536 words. It retains the lowest price for each survivor set and counts ties with their raw multiplicities. A suffix only sees that set, so a higher prefix cost cannot improve the answer. A lower-bound cut charges every survivor at least one further trial. The separate [strict search](../verify.py) tries all 65,536 raw addresses at every retained prefix, without grouping. There are 65,536, 12,386,304 and 524,288 candidate extensions at depths one, two and three. The surviving state counts are 189, 8 and 0. It finds no complete cover cheaper than 2,434 in the projected population. The 8,388,608 optimal ordered triples counted by the certificate apply only to the relaxation. Some tied orders may cost more when all labels are included.

The measured upper bound here consists solely of the [previously observed simulation replies](../precheck/returns/). Addresses 13580, 351, 8251 in order attain every row of the table. All 871 optimistic labels stop on trial one. In the 2,246-label projection the first rejection occurs at trial one in 2,193 cases, two in two cases, four in 40 and seven in 11. The remaining 53 labels in the full screen pass all nine trials. The total includes no commands issued after a rejection.

## Reproduce

Run from the repository root with Python 3.12 or later. The offline checks require neither a board nor a solver. Use an unused directory for optional exports.

```sh
p=fpga.stopped.sites.pairs.adaptive.remap.edges
python3 -Bu -m "$p.precheck.audit"
python3 -Bu -m "$p.boundary.certificate"
python3 -Bu -m "$p.boundary.evidence" --export build/guard-export
python3 -Bu -m unittest -v "$p.boundary.test_passive" "$p.boundary.test_proof"
```

For an independent acquisition, use the [pinned toolchain](../../../../../../../../scripts/ci-toolchain.sh). The manual `isolation` option in the carrier workflow runs these jobs on Linux. Each checked image receives full control-state comparison, induction and passive observation of the earlier input sequence in two simulators. The observation probe never drives the circuit.

```sh
p=fpga.stopped.sites.pairs.adaptive.remap.edges.boundary
for i in original exchanged remap remap_exchange
do
    d="build/guard-rerun/$i"
    python3 -Bu -m "$p.formal" "$i" "$d/miter"
    python3 -Bu -m "$p.induction" --image "$i" --yosys "$d/reach"
    python3 -Bu -m "$p.passive" "$i" "$d/pins"
    python3 -Bu -m "$p.archive" "$i" "$d"
done
```

The [first acquisition](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51916544531) stopped because the monitor compared a cumulative pulse counter with an index local to a trial. The [second](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51917277515) passed Verilator and stopped at a filename collision between Icarus compilation and simulation. The [complete run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51917898920) split those logs and also checked reachability. The [earlier logs](https://github.com/nazeeh111/Silicon-Verdict/tree/0db9204e6036286cd06b2a7f7e4bde23dc069436/fpga/stopped/sites/pairs/adaptive/remap/edges/boundary/records) check A at arithmetic pulses. The [repeat](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51921741322) also retains A at all 37 active receiver edges and the nine first inactive edges. All 368 extra readings matched the expected operand. It preserved the eight UART stream digests and both kinds of formal results. Each of its eight transcripts contains 72 frames with 2,664 UART bytes, 18 arithmetic edges, 37 receiver edges under selection and nine first edges after the selection ended. Their role is to check that the chosen upper bound uses the assumed interface. The formal results apply only on the stated digital domain. HOLD for hardware use.
