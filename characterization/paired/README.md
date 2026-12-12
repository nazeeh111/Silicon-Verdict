# A shared transition and a specified bit

A path passing a Boolean test does not imply that the instrument can resolve an ordering. We looked for one reproducible transition and one changing result bit to separate each pair of implementations, with **the same input and output bit on all four lanes**. This is a narrower decision than the [worst-path test](../exercise/). Twelve trials test a clock period and four test a relative input lead. These endpoints have distinct physical meanings.

**Result.** All 192 pin-level checks agreed with the selected chains and data polarities. None of the sixteen matched trials cleared both the control floor and the two-copy 25 ps sensitivity screen in the independent timing replay. This is a negative engineering result. The SDF search and the conditioned timing replay evaluate different summaries. The replay checks only the sixteen frozen trials. It cannot rule out other transitions.

[All comparisons](contrasts.csv) · [Clock selection](selection.json) · [Select selection](phase-selection.json) · [Timing and gate replay](replay.json) · [Full raw archive](https://github.com/nazeeh111/Silicon-Verdict/tree/0e50396fdb92557cb903f451bdfb5a793123782e)

## What the numbers mean

* The [clock plan](plan.md) considers each of the 16 input-bit flips from every possible 16-bit word. The [lead plan](phase-plan.md) preloads those same old and new words and then changes only UI0. For each changing output bit the engine computes the intersection of four bitsets. A set bit certifies that a single switching input traverses each gate while the side inputs are stable in the digital abstraction. All eligible words with a common quadruple of directed pin chains form a class.
* Timing envelopes enclose the entries in each SDF table, including conditional alternatives. Search uses the appropriate clock and setup terms, 250 ps uncertainty, a separate reference requirement and both copies in all three library corners. The SDF pair and control columns are the minima under the selected ordering. A negative score indicates overlap or a possible control veto. The direction field includes the prescribed tie break even for unsuccessful searches.
* The two pre-replay commits fix the [period](https://github.com/nazeeh111/Silicon-Verdict/commit/9dc8584fc6e5fd07ead610fb6760bc18188b80e2) and [lead](https://github.com/nazeeh111/Silicon-Verdict/commit/a227aed3fee974c10ff1fb37f043caf26573cc58) choices. The [second implementation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48962373858) uses the routed Verilog, nominal SPEF, original constraints and three libraries. Each query starts a new OpenSTA process. It fixes stable side pins at their certified values and verifies every directed pin against the original selection. Both STA columns must strictly exceed 50,000 fs for a 25 ps radius on each endpoint. The reported differences are sensitive to fitting a single design and do not establish process distributions.
* Twenty uncut functional gate trials include the early and late select cases. All 760 byte reads and 5,224 internal and external pin checks passed. An incorrect expected polarity caused a failure in each of four harnesses. The local and hosted gate receipts match. Functional replay does not exercise propagation delays.

For example, the counter-only adder draw had a minimum modeled clearance of 58.515 ps past controls in the replay. Its required pair difference changed sign, with a minimum of −5.841 ps. Conversely, the combined layout's adder search cleared the pair threshold for the input lead by 3.257 ps, but the control margin was −1,585.497 ps. An ordering screen that omits controls would keep the second comparison. These observations motivated the [single-bit perturbation](../../asic/toggle.md).

## Reproduce

Run from the repository root. The first command checks the receipts with the Python standard library, the second reads the pinned public records, and the remaining commands need the open toolchain. The final two commands use the [instrumented OpenSTA build](../../.github/workflows/paired.yml) on Linux.

```sh
python3 -m characterization.paired.audit
python3 -m characterization.paired.audit --fetch
python3 characterization/library.py --fetch
python3 -m characterization.paired.search
python3 -m characterization.paired.search --select
python3 -m characterization.paired.replay --gates
python3 characterization/exercise/instrument.py
python3 -m characterization.paired.replay --gates --sta build/timing-tools/bin/sta
cmp build/paired/records/replay.json characterization/paired/replay.json
```

All files are implementation or functional evidence. There are zero physical observations and no hardware authorizations in this record.
