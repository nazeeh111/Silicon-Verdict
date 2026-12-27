# Reading the stronger byte schedules through eight routed layouts

All eight settled two-state gate checks passed. The experiment exercises the new [byte-contrast schedules](margin.md), including the costlier alternative rows. The [local prediction commit](https://github.com/nazeeh111/Silicon-Verdict/commit/a96da0ba3197bd474691aeae52ce8a4bd5aad809) fixed the words and test criterion before the complete gate run. Public synchronization followed the local commit. The netlists, eligibility table and previous campaigns were already known. This is a retrospective functional check. It cannot show a timing improvement or estimate a device failure rate.

## Actual and distinct work

| Data | Per layout | Eight layouts |
| --- | ---: | ---: |
| Primary and alternative transactions | 12,720 | 101,760 |
| Distinct transactions evaluated | 9,312 | 74,496 |
| Active launches among distinct transactions | 4,656 | 37,248 |
| Ordinary scanned bytes | 1,005,696 | 8,045,568 |
| Scanned bytes with retention and after restoration | 1,005,696 | 8,045,568 |
| Boolean output identities | 648 | 5,184 |

Every primary row and each alternative row enters once. The six-layout, eight-layout and position-independent sets contribute 3,280, 3,328 and 6,112 transactions. A transaction starts with three resets. The evaluator collapses identical command streams only after confirming identical expected replies. Each distinct transaction occupies one bit of an integer in the two-state simulator. Keep physical repeats separate.

For each transaction the simulator compares the complete 27-byte bank in both directions before and after the firing edges. It then returns all 64 result registers to their stored inputs together, scans forward and backward, restores the captured values and repeats the scans without another edge. Across eight routed netlists this compares 16,091,136 bytes with the specification. The [receipts](records/margin_gates/) contain stimulus and reference digests. They are comparison records. They contain no electrical waveforms or measured responses.

## Why a check with all 64 bits applies to a pair

For each of the 27 addresses, set the clock low, reset inactive, enable high and input data zero. Represent the 142 register outputs by independent variables. Reduce each Liberty output function to an ordered binary decision diagram. Compare the resulting roots with the register map, including the reserved bytes, controls and both eight-bit bidirectional bus outputs. The 64 lane bits map one-to-one to the first eight read addresses. None modifies any other read address. All output-enable bits are zero.

This identity covers any substitution of register values, including two selected bits. Combining it with the actual preloads and captured states proves the corresponding settled readouts for every pair without enumerating injections. There are 1,383,644 ordered lane pairs with both bits changing across the 4,656 active commands per layout, counting each command separately. This is a logical count over all positions. It is neither a count of independent timing targets nor a count of individual fault simulations. A pair with no contrast in one lane can still hide a missed write.

The gate simulation and symbolic read use the same cells, netlist resolver and Boolean model. A common error in these inputs can affect both. The separately implemented [integer reader](margin_read.py) enumerates the command and reference streams, verifies the eight identities against earlier records and rejects incomplete or modified summaries. It does not execute the gate model. The older [Icarus replay](simultaneous-gates.md) uses a different operand corpus.

## Reproduce

Use Python 3.12 or later from the repository root. The first two commands need no CAD tools or downloads. The third resolves the registered models and routed netlists. Omit `--fetch` if the inputs are already available.

~~~sh
python3 -Bu -m bench.carrytile.complement.margin_read
python3 -Bu -m unittest -v bench.carrytile.complement.test_margin_gates
python3 -Bu -m bench.carrytile.complement.margin_gates --fetch
~~~

To retain a fresh copy, add `--out build/my-margin-run` to the last command. Run `python3 -Bu -m bench.carrytile.complement.margin_read --folder build/my-margin-run` against that directory. The low-storage alternative for the two transfer layouts uses `--transfer-root` and the published [manifest and netlist inputs](simultaneous_packed.py).
