# Predeclared inputs for the retained-bit experiment

The [plan](plan.md) precedes the [enumeration](search.py). Its eight hand-selected observations are an anticipated example. The 198-input census uses each bit once per input even if multiple lanes nominate it. Both [checking the source masks and counting by a second algorithm](check.py) and [testing the arithmetic invariants in Yosys](prove.ys) preceded the new routed tests. The [table](inputs.json) has SHA-256 `c8bf50e17958ce31989892226ce203ab05dcc55253e70c5c492dab34ea56d378`.

Use the protected modular choice indexed by `4 * (trial // 4) + 1` for all four commands in a group. At indices 253 and 261 use `examples.modular` in the same file instead. Across the primary and exchanged placements these two inputs expose eight of eight selected typical-corner readings to a single retained bit. The strict common-A optimum exposes four. The full choice exposes 620 of 720 distinct bit and input combinations in the [prior target masks](findings.json). These are logical predictions under a particular fault model. This file records no gate simulation, cycle time or physical observation.

Keep the originals and the earlier coupled operands as controls. For each of the three choices, test each of the 720 bit and input combinations in both lanes of all six routed instances. Force one result register output to the actual corresponding preloaded value after normal capture. Read the stopped bus in both directions, release the force and require the nominal value to return. Preserve unchanged responses as well as detections. A path enters the headline count only where that specific lane and timing view selected it. Artificially forcing a value is a test of readout logic. It does not model transistor physics or predict fault rates.

~~~sh
python3 -IB bench/carrytile/targets/check.py
python3 -Bm bench.carrytile.targets.search
python3 -Bm unittest -v bench.carrytile.targets.test_search
yosys -Q -s bench/carrytile/targets/prove.ys
~~~

The first SAT query must prove the stated equivalence. The next three use `-falsify`. They must produce counterexamples for the assumptions that the carry-out stays unchanged, that the same extra freedom works at bit 30 or that the old input class was necessary. The complete script must exit successfully.
