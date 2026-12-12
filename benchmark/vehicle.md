# From an accepted graph to replicated hardware

[Enter the competition](README.md) · [Data contract](entry.py) · [Generator](vehicle.py) · [Audit a replication](../docs/replicate.md)

A submission can now be compiled into an actual Verilog macro, its independent arithmetic oracle and simulation and formal testbenches. Each vehicle has two tasks with three implementations per task. Address order is Direct, textbook, challenger, challenger, textbook, Direct. The host can read every byte with the clock stopped. The other four addresses are input echo, two XOR references and the edge count. Identical logic can map to shared gates or dissimilar routes. Verify actual register cones, clock endpoints, path exercise and control headroom after hardening.

## Try the complete pipeline without entering

Start in a repository checkout with Python 3.12+, Git and the [pinned tools](../README.md#reproduce) available. Use a new directory for every run. The two files are project-written examples with deliberately illustrative forecasts. There is one candidate per task here, so the choice is deterministic. They are never evidence of participation or accurate prediction.

```sh
mkdir -p build
python3 benchmark/vehicle.py prepare --practice benchmark/example/add.json benchmark/example/factor.json \
  --tasks add fir35 --source "rehearsal seed only" --out build/practice-roster > build/practice.sha
python3 benchmark/vehicle.py build --roster build/practice-roster \
  --commitment "$(cat build/practice.sha)" --beacon "$(printf '%064d' 15)" --out build/practice-chip
(cd build/practice-chip && python3 test/verify.py --full)
```

`vehicle.json` records the rules, draw, source hashes, origin labels and full lane map. The macro is in `src/project.v`. Compare `oracle.json` against your own byte arithmetic. The testbench exercises enable, reset, aliases, a single selected lane, broadcasts, both samples, held data, control addresses and the edge count. The ten-step symbolic proof checks a final read for arbitrary initial and final operands, target address, broadcast and read address. The negative test must catch a deliberate edge-count fault. The gate simulation here uses generic logic. A matching verification run for the archived IHP layout still has to follow.

To rehearse the enriched arm, substitute `benchmark/example/fir.json` for the second entry, add `--mode mixed` to preparation and change both directory names and the receipt filename. The preparation stage now requires Yosys and nextpnr as well. A pool with no strict inversion keeps that label in the output. The supplied practice graphs are proposals from the same coding session.

## Check the generated measurement path

The generator now specializes the host model to both signed coefficient pairs while preserving the original firmware bus sequence. It includes the firmware, serial host, plan validation, waveform checks, replay, energy analysis and interval scoring. Run `python3 chip_score.py self-test`, `python3 -m bench.rtl` and `python3 -m bench rehearse build/virtual` from each emitted project. The [operator guide](bench-guide.md) describes binding a later release and an entrant's reaffirmed physical forecasts. Practice rosters are ineligible. The profile requests the same two-tile footprint with the area-oriented synthesis strategy. A successful compile does not imply a device measurement or a slot on a shuttle.

The additional [subtraction](example/sub.json) and [weighted sum](example/fir57.json) examples are also internal practice data. The subtraction uses XOR and a shifted borrow term. The filter adds A − B to 4A + 8B. Their numerical forecasts are illustrative. They have no standing in any round.

## A public draw

1. Announce which **two distinct tasks**, mode, library, independent creator checks, eligibility deadline, area allocation and future public randomness source apply before closing. Specify the exact future beacon event, its 256-bit lowercase hex encoding and what happens if it is unavailable. Get agreement on conflicts, record disqualifications and settle duplicates before fixing any roster. Exclude directions or results that have already been physically disclosed from a prospective test.
2. On a clean published source revision use `prepare --accepted entries/first.json entries/second.json ...` in place of `--practice` with all eligible files. Entries must be committed, byte-identical, correctly licensed, for the die-pair track and exhaustively checked against their task. Only one approved entry per creator per task is permitted. Duplicate emitted modules and duplicate identifiers are rejected. Separate records are needed for alias checks and proof of authorship.
3. Publish the exact roster file, payload copies and signed SHA-256 receipt **before** that event. Each payload filename is a digest. The program checks the public Git revision, evaluator bytes, controls and graph hashes. The program cannot prove that the chosen beacon is unpredictable, its recorded time is honest, a signature is authentic or an omitted entry was ineligible. A second operator should independently check these facts.
4. Supply the independently obtained roster digest and beacon value to `build`. An independent operator can reconstruct the output on the same evaluator revision, compare the project files byte for byte, run the local tests above and trigger the generated manual hardening workflow in a public fork. For the mixed mode also reproduce the route receipts on the declared host. Publish any discrepancy and keep the original selection visible.
5. Reaffirm the physical forecasts against the actual GDS, workload, instrument and operating conditions before testing. No generated project inherits an SV1 signoff, measured result or hardware approval. Use the generated host oracle and the included measurement software. Run the [verification procedure](bench-guide.md) before hardening. The original SV1 host expects only its fixed task pair. Preserve the graph's licensing and authorship in any future submission package.

## Selection and limits

Within each task, Direct means unrestricted byte arithmetic inference. Choose the strongest by pilot median FPGA route among Ripple, Prefix and Select, breaking ties alphabetically. Its status is that of a transparent conventional control. It has no guarantee of being strongest on ASIC.

* Uniform mode samples one eligible graph per task with equal probability under a uniform hash assumption. Sort graph payload SHA-256 values, hash a domain separator, roster digest, beacon, task and a counter, then use integer rejection sampling before taking the remainder. The inclusion probability is one divided by that task's frame size. This describes participating, eligible creators on the declared tasks. It does not sample all circuit designers or functions.
* Mixed mode uses the same rule on task one. On task two rank each entrant against the same newly compiled Direct. Count strict sign changes between the three pairwise combinations of unit-delay settling ticks, generic gate depth and three-seed median FPGA route period. Ties contribute zero. Maximize that count, then the absolute route-period gap. Draw uniformly within any remaining tie. Preserve equal mapped-cone flags and report a zero-inversion result honestly. Compare the two arms separately. These are different tasks, so their performance difference cannot identify a causal effect of search.

Only a fixed emitter and reviewed templates produce HDL. Names supplied by entrants are never inserted into HDL or used as executable commands. The generated project has a manual hardening workflow, with no payment, booking, programming or fabrication endpoint.
