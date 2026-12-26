# Can a fault label survive a new physical layout?

The question is about **logical identity** on two decoded digital circuits. A site number is an index into a list sorted by location. Moving the circuit changes the list. The same integer can then name a different logic output.

[Registered test](../relabelling-plan.md) · [Linux observations](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51626878798) · [First mapping](four.json) · [Exchange mapping](exchange4.json)

## Predictions before comparing the Linux sweeps

The two Linux captures are the unmodified passive archives from jobs [159576258373](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51626878798/job/159576258373) and [159576258918](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51626878798/job/159576258918). They contain the bitstream, decoded network, timing report, constraints, passive pin traces and decoded register identities. Neither contains a simulated inversion experiment. The source comparison uses the corresponding macOS [archives](../records). The Linux runs were under way when we produced these maps. The two Linux intervention sweeps were unread at the time of the prediction.

| Prediction | First | Exchange |
|---|---:|---:|
| Checked LUTs | 1,633 | 1,656 |
| Checked register definitions | 533 | 533 |
| Truth-table rows | 15,467 | 15,823 |
| Shared LUT outputs | 38 | 37 |
| Outputs changing index | 30 | 30 |
| Remaining candidate bijections after refinement | 4 | 8 |
| Rejected by incidence | 2 | 4 |
| Rejected by Boolean functions | 1 | 3 |
| Valid whole-circuit maps | 1 | 1 |

The `perm` arrays map macOS to Linux and reserve zero for an absent selector. Apply them to **both** indices and sort two nonzero indices. Singletons retain zero as the second entry. We expect all 947,650,560 ten-field response bytes to match after translation. In particular, the historical first pair (9, 11) should become (17, 28), the exchange pair (26, 30) should become (22, 27), and exchange single 22 should become 30. We expect each to pass all four earlier probes and fail at input 266.

## Outcome

The [comparison](comparison.json) and [fresh Linux reroute](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51635134924) agreed with both [frozen permutations](https://github.com/nazeeh111/Silicon-Verdict/commit/ecb270b3d413dbf940dbff93b643fd58837a2cae). Every translated label matched on all ten channels at all 65,536 addresses. That accounts for 947,650,560 response bytes. Only 147 of 1,446 matched when compared at the same row number. Of these 147, 77 matched despite being different labels with coincident responses.

| Build | All labels | Same row matched | Same row matched despite label change | Translated matches |
|---|---:|---:|---:|---:|
| First | 742 | 79 | 41 | 742 |
| Exchange | 704 | 68 | 36 | 704 |

The [one-edge serial check](serial.md) and [three slow counts](../edges/) used the same translation. The host names describe the origins of the layouts. Both sets of serial simulations ran on Linux. The match leaves the [failure of the original policy](../README.md) on the no-carry logic unchanged.

## How to check it

Run from the repository root. The first command reads the four pinned decoded networks without loading the matching code or any old or new intervention responses. The second reconstructs the proposed permutations. Neither requires an FPGA toolchain.

```sh
python3 -IBu fpga/stopped/sites/pairs/adaptive/remap/ports/check.py
p=fpga.stopped.sites.pairs.adaptive.remap.ports
python3 -Bu -m "$p.match"
python3 -Bu -m "$p.raw"
python3 -Bu -m "$p.outcomes"
python3 -Bu -m unittest -v "$p.test_ports"
```

[Matching](match.py) removes bypass aliases and starts one graph per build. Named pads, clock, register reset value, passive lane and bit, and control tags constrain initial groups. Register edges distinguish data, enable and reset. A LUT's incoming edges have equal status. Each refinement round splits groups by the previous groups at both ends of incoming and outgoing edges, preserving direction, role and multiplicity. A correspondence respecting the stated labels must respect every round by induction. At stability, the first circuit has two unresolved pairs of nodes, the exchange has three. Every permutation inside those blocks is tried. Only one per circuit satisfies all local truth tables. Physical position is used to recover the final site numbering after matching.

[Verification](check.py) starts from Verilog in each archive. It checks initialization, clock names, register controls, primary outputs, passive anchors and exact node bijection. It evaluates all immediate Boolean assignments to each decoded LUT with a stack of bit vectors, following aliases. The matcher uses scalar expression trees. A separate walk upstream from the 64 arithmetic data inputs recovers the shared-output indices. As a negative control, a simultaneous swap of two register/LUT pairs preserves graph incidence while changing a truth table.

For any corresponding register states, the same named inputs and equal inversion selections under the map, the LUT outputs agree by combinational evaluation. Each update therefore preserves register correspondence, including held and reset cases. Induction gives the same digital response under the same ordered clock events. This statement assumes the decoded synchronous semantics and no ambiguous event ordering. It entails no equality of path delay, combinational transients, energy, real defect location or behavior at a violated clock boundary. A difference in the recovered samples would require an audit of the implementation, selectors, passive labels and readout.
