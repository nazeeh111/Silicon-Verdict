# One diagnostic sequence with multiple stopping points

The [distance study](distance-plan.md) asks for a separate schedule at each distance. Its observed first-pass results include solutions at two, three, fifteen and sixteen on the low seven bits of the input. We have seen a set of 64 addresses for distance sixteen and one removal that preserves fifteen. We also know that exactly one of the 372 reduced obligations is nonperiodic and it misses only one address per block of 128. None of this shows a single optimal order. This extension uses the same simulation, constraints and channels.

Before testing nested orders, predict the stronger property that a single list of distinct inputs can meet all of these stopping rules with no reordering or restart.

* After three inputs, every response class distinguishable from the fault-free class is detected.
* After five, all distinguishable classes are separated in each known image.
* At every multiple of four from eight through 32,768 inclusive, the minimum symbol distance is at least one quarter of that prefix length.

The order must be common to both configurations. Use the earlier lower bounds and report any gap. Test whether a 64-input block can be reused on successive high-bit assignments. Its first repetition may use a different ordering if the address set is unchanged. Explicitly check the join between blocks, the exceptional predicate, every possible prefix between stopping points, and worst-case erasure and substitution distances. Under the stated channel, a missing or rejected frame is an erasure of an entire eight-byte symbol, with its position known. The results cannot clear a hardware capture with a failed control. Keep the construction, proof and any empirical comparisons separate from the predeclared transfer study.
