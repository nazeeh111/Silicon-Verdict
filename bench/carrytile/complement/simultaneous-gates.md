# A missed write in both lanes

A comparison needs one input that can expose **both** nominated bits in the same trial. On eight bare routed IHP netlists the [190-pair schedule](simultaneous.md) supplies such an input for every eligible lane comparison, separately for addition and bypass. The data are **functional simulations**. The switching speed of a chip remains unknown.

[Operand choices](records/simultaneous.json) · [All commands and byte predictions](simultaneous_bus.py) · [Per-layout results](records/simultaneous_logic.json) · [Raw pin observations](records/simultaneous/) · [Independent reader](read_simultaneous.py)

## Check it by hand

In the Direct–Skip 8 layout at 82% target density (`transfer/carrybase`), consider the fast corner, row 5 and a falling carry. The two nominated positions are 4 in lane 0 and 2 in lane 1, counted from bit zero. The preloads optimized for the six earlier layouts never expose these two bits together on this row. Two other pairs fit the same budget. Their first useful transactions in the eight-layout schedule are below. Each row gives the original word in both lanes, the correct answer in both, and the two answers after forcing just the named bits back to their original values.

| Transaction | Branch | A | Preloaded Q | Correct | Forced lane 0 | Forced lane 1 |
| ---: | --- | --- | --- | --- | --- | --- |
| 1605 | Add | `e8e8e8bc` | `e8e8e8a3` | `d1d1d15f` | `d1d1d14f` | `d1d1d15b` |
| 87 | Bypass | `17171743` | `1717175c` | `00000000` | `00000010` | `00000004` |

Run `python3 -B -m bench.carrytile.complement.simultaneous_bus --menu eight --transaction 1605` from the repository root. The first byte of the sum scan changes from `5f` to `4f` at address 0 and to `5b` at address 4. The two branches use separate commands. There is no assertion that a real delay fault repeats across commands.

## What changed with the preloads?

| Input choice | Ordinary transactions across eight layouts | Strict hits / strict checks | Accepted branch comparisons | Distinct joint overrides within each menu |
| --- | ---: | ---: | ---: | ---: |
| Previous pair | 12,672 | 248,472 / 248,472 | 6,469 | 2,482 |
| Fit to six layouts | 24,320 | 480,186 / 480,186 | 8,892 | 3,458 |
| Fit to eight layouts | 24,320 | 480,186 / 480,186 | 9,072 | 3,522 |
| Any two positions | 47,872 | 971,098 / 971,098 | 9,072 | 3,522 |

The maximum denominator for either branch is 4,536. The 216 unavailable comparisons are carried separately. The two branches can succeed separately on a comparison. For example the earlier schedule has 6,469 accepted branch comparisons, but only 2,696 comparisons for which **both** branches have a witness. Corner labels can nominate the same two bits on the same transaction. Collapsing those repetitions by layout, schedule, transaction and ordered bit pair gives the last column. These counts share inputs and hardware, so they cannot serve as independent samples for process statistics.

## What was simulated?

The [two-state evaluator](simultaneous_packed.py) reads the bare gate netlists and the pinned Liberty functions. Each bit in a Python integer represents an independent transaction. It clocks all 142 registers on each of 16 ideal edges. Stops and both scan directions are explicit. It checks the high and low clock levels at the register pins, ideal reset wiring, output enables and every read address. There are 11,791,872 ordinary read bytes. It compares 1,368,576 reference bytes and 20,129,472 internal pin bits with the [earlier Icarus records](records/results.json).

The central diagnostic is the pin vector between launch and capture. The four schedules contain 173,438,784 settled pin values across eight layouts. Comparing to the original unmodified operands in the historical path analysis changes 13,576,356 values. The direction tests on both branches and the side-input stability classifications were unchanged across 5,240,832 path checks. The 2,179,942 strict hits include repeated choices of operand, orientation, carry direction and corner. A settled side input can still glitch during a transition.

For each branch of each eligible comparison, select the **first** transaction whose expected result differs from the preload at both nominated positions. If none exists, record the miss. Verify that contrast on the modeled register outputs. Replace both by their preloads, scan forward and backward, release both and scan again with no further clock. This checks the two named changes, the other 62 result bits and every other visible byte. All 33,505 selections matched, including repeated corner nominations. These additional checks read 3,618,540 bytes. No timing fault, capture probability or physical energy is inferred from the forced values.

## Replay

Each compressed file stores one column per physical pin in the order of the original path record. Decompress with zlib. A column uses 1,706 bytes in little-endian bit order with transaction zero in the low bit of the first byte. Concatenate the four schedules in the table order. The column lengths, number of pins and SHA-256 of each decompressed file are [listed here](records/simultaneous/pins.json).

The separate reader transposes the bit columns, scores one transaction at a time, recomputes the first useful preloads using integer addition, and compares the initial and final values of every selected path. The five printed values for each schedule give ordinary transactions, path checks, strict checks, strict hits and the count of differing pins between an inhibited trial and the opposite active trial ending at that same carry.

```sh
python3 -B -m bench.carrytile.complement.read_simultaneous
python3 -B -m unittest bench.carrytile.complement.test_simultaneous_packed bench.carrytile.complement.test_read_simultaneous
```

For a new simulation with the pinned library and gate trees, choose a fresh output directory. Adding `--group transfer --mode carrybase` restricts the simulation to the example layout. In that case give the reader `--layout transfer/carrybase`.

```sh
python3 -Bu -m bench.carrytile.complement.simultaneous_packed --fetch --export build/pair-pins
python3 -Bu -m bench.carrytile.complement.read_simultaneous --export build/pair-pins
```

To save space, the two additional layouts also accept `--transfer-root DIR`. Under each of `DIR/carrybase` and `DIR/carryflipbase`, provide only `manifest.json` and `submission/tt_um_silicon_verdict.v` from the corresponding [pinned evidence commit](../../../asic/carrytile/density82/delivery.py). Both the manifests and Verilog are checked by digest.

## Cross-check with an event-driven simulator

The [Icarus bench](simultaneous.sv) receives commands and register indices. It has no table of predicted bytes or pin values. The [runner](event_simultaneous.py) compares ordinary scans, all probed pins, two simultaneous hierarchical forces and both full scans after release. It collapses identical overrides on a single transaction across corners and preserves the multiplicity in the output record.

The [clean Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52049898197/job/160938212298) tested **all eight** routed netlists. The [eight Icarus records](records/simultaneous/icarus.json) bind the source, commands and three returned streams for each layout. Each of 109,184 ordinary transactions matched. All 173,438,784 pin values agreed with the Liberty evaluator. Icarus forced and released 12,984 distinct pairs, covering all 33,505 selected branch comparisons. The 11,791,872 ordinary bytes and 1,402,272 override and release bytes give 13,194,144 checked read bytes. This differs from the first evaluator because Icarus combines identical corner requests.

The [independent decoder](check_event.py) reconstructs the command settings, the nominal banks and the first joint overrides from the word choices and the endpoint table. It transposes the archived columns to the exact Icarus pin text and compares all three stream hashes. This comparison uses the Linux job records. It cannot establish process variation or constitute independent laboratory replication.

The example below replays row 5 on one placement. It passed 128 fresh command sequences, 12 distinct joint overrides and 204,160 internal pin samples in Icarus. The first command checks the full record without a simulator. Each simulation needs a new directory.

```sh
python3 -Bu -m bench.carrytile.complement.check_event
python3 -Bu -m bench.carrytile.complement.event_simultaneous build/example-pair \
  --fetch --layout transfer/carrybase --row 5
python3 -Bu -m bench.carrytile.complement.event_simultaneous build/all-pairs --fetch
python3 -Bu -m bench.carrytile.complement.check_event --compare build/all-pairs
```

## Resume interrupted simulations

The [block replay](event_blocks.py) runs the same Icarus test bench in smaller processes and stores a compressed checkpoint after each verified block. Each transaction begins with three reset edges. A process restart can still change unknown or uninitialized state. For that reason, the replay compares every joined stream to the **uninterrupted Linux run**. It keeps the original record and labels a completed block run separately.

Run from the repository root. Use a local build directory. These commands never program a device. The first command pauses after one new block of 512 transactions. The second rechecks that block before continuing. Repeating the second command after an interruption validates each stored block against its inputs, functional responses and pin values. The final check requires all eight complete layout records.

~~~sh
python3 -Bu -m bench.carrytile.complement.event_blocks build/resumed-pairs --fetch --layout six/carryfliptile --limit 1
python3 -Bu -m bench.carrytile.complement.event_blocks build/resumed-pairs --fetch
python3 -Bu -m bench.carrytile.complement.check_event --compare build/resumed-pairs
python3 -B -m unittest -v bench.carrytile.complement.test_event_blocks
~~~

Only the command numbers in each block restart at zero. The checkpoint binds the original offset, compile command, simulator version, source hashes and local command stream. Never edit a checkpoint to make a run pass. If the simulator changes or a checkpoint is corrupt, preserve that directory for diagnosis and choose a new destination. Temporary files left by a killed process never enter the comparison. A pause is incomplete until the final records, read streams and pin hashes all agree.

## Subsequent operand search

The [byte-contrast certificate](margin.md) keeps the checks above intact. Its new operands have their own integer predictions and need their own gate or device results.

## Evidence boundary

Endpoint choices and both layout groups were known before the search. The [input and prediction commit](https://github.com/nazeeh111/Silicon-Verdict/commit/3af009e029ad55f7eeb157cdba0b2cf8e7dff53c) archives the source tree used for these tests. The tree was fixed before the full two-state calculation and its commit was published after the first calculation. The exported replay used that same tree. This is a retrospective methods check. Physical timing, eventual yield and externally repeated measurements remain open. The [equipment and integration gates](../../../docs/continuation.md) remain in force.
