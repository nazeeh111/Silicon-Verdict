# Compact diagnostic schedule

The 383-pair workload remains frozen. The minimum four-pair addition addresses only the omissions among the 77 stable limiting cases. This next engineering exercise asks a different question. If an operator needs a small diagnostic before a benchmark run, how few pairs can reach **all** 77 of these cases? Keep all seven electrically eligible layouts and use one shared suite. Keep SV1, the eight-layout screen and the public competition unchanged. No hardware is available.

## Inputs known before optimization

The disclosed evidence includes 11 distinct first-found single-bit pairs for those 77 cases. Only launch positions 0, 1, 8 and 9 occur. Each of 20 missing cases has a witness in the four additional trials. Report results both for the 77 and for that 20-case subset. Compare the minimum over all legal pairs with the minimum when exactly one bit may change. This diagnostic is selected for circuit coverage. It is unsuitable for estimating a distribution of user inputs.

## Search and checking rule

A successful pair has a specified directed source transition on each covered path. Keep its final word unchanged. For any changed launch bit that is not a source for the covered set, hold that bit at its final value. This shrinks the possible signals without changing any certified constant or selected source. No capture cone may use a changing external selector or the original storage word. Verify those preconditions. A nonempty coverage set therefore has a representative changing only a nonempty subset of the four source bits.

Enumerate the 15 choices of that subset and all 65,536 starting words exactly. Group by covered set. Check single-bit counts against the previous results. Use an exact minimum set cover recurrence restricted only by equality and dominance of covered sets. Provide a directly checkable lower bound by incompatible cases if available. Cross-check the 20-case minimum against the independently solved unrestricted SMT problem. Keep every test from any proposed solution and replay the corresponding pins, arithmetic and monitor in the extracted zero-delay gate model. Publish any failure. The compressed suite is a separate candidate smoke test. Do not replace the original workload, reclassify a missing limiting path or equate path exercise with a frequency measurement.
