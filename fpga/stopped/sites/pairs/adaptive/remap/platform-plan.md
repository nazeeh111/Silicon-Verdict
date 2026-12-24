# Cross-host reproduction after a bitstream mismatch

The [first Linux reroute](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51624996455) at [0d59a1ca](https://github.com/nazeeh111/Silicon-Verdict/commit/0d59a1cad02718a3240b93c2ab97572df9ff7ef8) failed the image comparison in both jobs. Both images were synthesized with dedicated carries disabled. The original locally routed images were produced on macOS arm64. On two reroutes there their map and route outputs agreed. Standard Ubuntu x86-64 runners used the project's corresponding 20261025 OSS CAD Suite distribution and the same sources, pin constraints, device, nominal frequency, seed and thread count. Do not replace either reference hash.

| Configuration | Image SHA-256 | Logic cells | Controller MHz | BURST MHz |
|---|---|---:|---:|---:|
| First, macOS | `b3527d5787cb4be4b8ff57aaf42c19322825d9921d65cf91b27278d32fb9adcd` | 1,634 | 30.87468 | 41.74320 |
| First, Linux | `7f838ad834ac1ffbe8c6286b741387d70c0314be64657a453005aa3b024fa4e4` | 1,634 | 31.11678 | 41.74320 |
| Exchange, macOS | `1dbbb26b701ec6a025ef635e96c3e24f7f118295d5735be06abb3679c2fc781b` | 1,657 | 32.20301 | 43.32380 |
| Exchange, Linux | `54759a77440c2f86eba29a8154d1ee1b606108cabf97ef863e636b3ee24cf8bb` | 1,657 | 32.73429 | 43.32380 |

The estimates come from the macOS [first](records/four/receipt.json) and [exchange](records/exchange4/receipt.json) records and the Linux [first](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51624996455/job/159569983486) and [exchange](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51624996455/job/159569983780) job logs. They do not establish a difference in silicon frequency. Operating system, architecture, compiler and tool binary vary together. The cause of the bitstream difference is unresolved.

## Follow-up dated 24 December 2026

Only the cells, image hashes, clocks and the fact of divergence have been observed from the Linux jobs. These failed before passive pin observations or the intervention sweeps. Preserve this evidence. Address two separate questions.

1. **Archived-image replay.** Unpack the earlier bitstream on Linux, repack and compare the exact configuration bytes. Decode it afresh, check the recovered source, passive stimulus and register labels, repeat the SAT checks and compare all interventions, columns and serial controls with the original. A reroute is a different test.
2. **Native reroute.** Rerun the implementation on Linux and require a match to the first Linux image hash before pooling with that route. Retain a separate record of the decoded circuit and passive mapping. Compare cell placement, primitive connections, clock domains, arithmetic registers and shared output coordinates. Check the arithmetic with independent starting lane values. If the site map changes, compare complete ten-field functions in sorted order of their identities as well as the original site order. Recalibrate by response equivalence within each configuration, retaining multiplicity. Compare the original three trained graphs and fixed lists, the common extra input 266 and the repaired twelve-input sequence. Do not change a choice to accommodate a new dictionary.

Predict that Linux can replay the exact archived bitstreams, that the full arithmetic function inventories and class multiplicities of the new native routes are unchanged, and that the [committed sequence](sequence.csv) still reaches detection, identification, erasure and substitution stops at 3, 6, 8 and 12. Treat primitive site identities, decoded wire names and controller timing as separate observations. A mapping or measurement failure is a hold. Missing branches, ties and predictions that fail remain visible. The same RTL, synthesis release and two layouts recur here. This is a platform portability check in simulation, with no new application or device measurements.
