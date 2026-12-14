# A common programmable response mask

The [full product plan](../../benchmark/product/plan.md) specifies the intervention. This extension fixes the path analysis and physical comparison. The reference SV5 feedback experiment is known, including its 36 unsupported maxima under the settled-side condition. We have seen the full local FPGA results, made tool checks on a deliberately invalid shortened multiplier, and launched the Linux product screen. We have not looked at ASIC timing for the 22 products. No integrated multiplier project has been routed. This is an engineering test, separate from any subsequent hardware trial or measured-data fit.

## Question and invariant

How often is the reported endpoint maximum reachable with the specified transition directions? What does it cost to make a comparison on the same ordered inputs in six independent state banks?

Let F(U) be the product of the high and low bytes of U. Set the initial word to U and hold the mask M at F(U) XOR V. Keep it stable through both rising edges. Update Q to F(Q) XOR M on each edge. The expected triplet is

```text
before launch      U
after launch       V
after capture      F(V) XOR F(U) XOR V
```

Each ordered pair (U,V) has exactly one mask. Conversely each (U,M) generates exactly one V. The final word differs from V precisely on the bits where the two products differ. This proof applies to any total function with equal input and output widths. There is no inverse-product assumption. A two-pattern test, XOR control and feedback BIST all have prior art. Our test concerns the effect of this particular controllability intervention on a comparative instrument and its reported paths. There is no priority claim.

## Isolated timing paths

For each product label take **every** reported worst setup path per output bit, separately in the ideal typical fixture and the six extracted views (two orientations and three libraries). Give every chain its true endpoints and edge directions. Retain ties as reported. A maximum is any row tying the largest requirement across the 16 rows of that label and view. Flag unqualified routes explicitly and keep their status separate. Publish the whole per-path file and separate counts for maxima. Labels, bits and views share logic. They are not independent draws.

Use the actual combinational gates between the launch and capture banks. Check every used Boolean function against the declared library. Match the pin order and arc polarities from the report, enumerate the 65,536 settled words and verify multiplication at all 16 outputs. Check three input domains.

1. **Feedback** fixes M to zero and V to F(U).
2. **Programmable** allows any (U,V) under the invariant, including the first domain.
3. **Single change** allows only V = U XOR one input bit, still using the programmable mask. The changed bit must be the reported launch. These directed trials have an independently enumerable population of 16 × 65,536.

A direction witness makes every pin transition along the data chain, including launch and endpoint, in the order of polarities reported. A settled-side witness must also have equal values of every off-path input to those gates at both endpoints. For each of the first two domains count both criteria exactly. For direction the arbitrary-pair count is |L| × |R| with L and R the sets of initial and final words matching all corresponding pin values. For the settled-side count intersect each set with a partition by the full vector of side-input values. Sum the two cardinalities multiplied within each partition. Never materialize a 2³²-row stimulus table. Return a deterministic witness at each nonzero count and check it by direct evaluation. Confirm that unrestricted counts dominate subset counts. Use synthetic, exhaustively enumerated small functions and separate real-path SAT queries as checks.

For single changes count both criteria and a stronger sufficient criterion. Propagate the changing bit as unknown and hold all other inputs fixed in ternary evaluation. Require every side input to resolve to its settled value. Equality at two instants alone cannot exclude hazards. This is a logical test on a specific reported path, not a timing simulation. A zero count for the sufficient rule does not show that no other physical test can work. Report routes lacking a single-change witness even if a multiple-change pair exists.

For each view also tabulate the greatest period among those reported paths with at least one settled-side witness, separately in the first two domains, and among those with a single-change stable witness. Compare the resulting orders for all pairs and the two issued samples. Empty sets are unresolved. These are **restricted maxima over reported rows**. They cannot replace a worst-case timing constraint or identify Fmax. An additional qualifying path to the same endpoint may have been omitted. No sample or model is reselected based on these answers.

## Matched integrated comparison

Take exactly the three champions frozen by ideal period before isolated routing, in operator, published, session order. If two map identically, keep both. Preserve their logic from the mapped fixture by detaching only the 32-register shell. Treat new buffering, resizing, fanout and wire optimization as integration costs. Verify the resulting circuit and archive the actual mapping. A different frontend requires a separate identity and explanation. Require two independently writable copies per method. Arrange the six 16-bit state words in forward then reverse order. Keep the same 1×2 IHP CMOS5L footprint, AREA 0 synthesis, nominal 20 ns clock and 45 µm buffer spacing request as the SV5 DSP macro. At six products and one mask there are three pair comparisons in duplicate. Avoid a second tile pair unless a documented build failure shows it is necessary. A fresh build of the first qualified layout tests reproducibility.

Use 96 state bits in addresses 0–11, low byte first. Addresses 12–13 store the fixed shared mask. Address 14 holds a four-bit echo and four-bit XOR control. Address 15 exposes the independent saturating edge counter and extra-edge latch. The two data inputs of F are entirely local. No multiplication uses another lane's state. No stimulus changes during the two-edge window. The monitor can detect a wrong count but cannot prove edge shape. Read every stored word and status twice while the clock is stopped. Check one-edge preparation and two-edge trials from the same reset and preload. Include individual writes, nulls, bad inputs, extra and missing pulses and mask errors. Prove the arbitrary-state next-state relation, readback and clocks. Verify the uncut gates separately. The [instrument contract](protocol.md) fixes pin semantics before hardening.

Before routing, commit the exact staged sources, formal and functional results, six lane assignments, all available isolated estimates and the forecast order for each pair. The primary integrated endpoint takes the largest of the 16 data-to-own-state setup requirements at typical conditions in the implemented macro, command held. Record both copies and take the larger. Compare signs and excess period to ideal and isolated extracted predictions. Require both copies and both alternatives to clear the common control maximum before any decision about comparative observability. Report fast and slow sensitivity. At a ±25 ps radius require strictly more than 50 ps separation between programs and from the active control bound. Report the complete timing audit including stable mask and control paths separately. Measure the XOR and control contribution on each reported chain where the mapped network allows a decomposition. Never subtract an assumed overhead.

These tests authorize no device operation. Release requires the separate integration, density, exposure, access and approval checks. No physical validation follows from successful simulation, formal proofs, clean routing or a repeated software build.
