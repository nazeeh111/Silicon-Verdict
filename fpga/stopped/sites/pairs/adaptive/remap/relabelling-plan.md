# Can the decoded circuit translate a fault label before the sweep is read?

Follow-up on 24 December 2026 to the [host comparison](platform-plan.md). The two [Linux reroutes](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51626878798) reproduced the hashes, 38 and 37 shared LUT outputs, and the passive 1,480-byte serial transcripts per image. The wire names and register assignments moved. Only one and five shared-site coordinates respectively occur on both hosts. These observations, a few example equations and the two original macOS sweeps are known. Linux simulation has started. No Linux intervention responses have been inspected. This test concerns portability of logical labels rather than physical faults.

## Hypothesis

For each pair of configurations, an isomorphism of the decoded networks predicts a permutation of all shared-site numbers. Expect all ten returned bytes at every input, including echoes, to agree under that permutation for every tested single or pair. Retain the direct row-order and multiset comparisons in the host plan even if this prediction fails.

## Rule

Find a mapping using only the decoded netlists, primary signal names, the passive arithmetic and controller identifications, and circuit connectivity. Ignore physical position in matching. Normalize wire aliases. Preserve named primary inputs and outputs, the two clock domains, register inputs and controls, and each primitive Boolean function including any input permutations. Use refinement of input and fanout signatures to propose matches. Count unresolved and ambiguous matches. Report any additional search and any choices required to resolve symmetry. Do not call two nodes interchangeable just because they remain tied under refinement.

Check a full mapping with a separate verifier. It must be bijective on LUTs and registers, including the controller, and preserve the labeled boundaries. Check each LUT by evaluating all Boolean assignments to its immediate input pins after substitution. Derive the site permutation from this verified mapping. If the full mapping fails, report that result and label any restricted cones or subsequent matching as exploratory.

Write and hash the prediction before comparing either full Linux sweep. Apply the predicted permutation to both selectors, canonically order a pair, and keep the no-intervention sentinel fixed. Compare every byte of the observed ten-field records. Report naive row-order and site-coordinate matches even when incorrect. Exact logical correspondence cannot establish equivalent routing delay, glitch propagation, power, upset susceptibility, asynchronous behavior or physical correctness.
