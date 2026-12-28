# Two routed macros with one original name

## What is being tested

Can both matched version E macros be restored under the two names used by the [paired RTL kit](../pair/) while keeping every cell reference, extracted timing query and simulated readout attributable to its original build?

This is an engineering test on **known** designs. The [two original reports](../results.md), [direction queries](../records/directions/), [release holds](../release_check/) and [logical selector](../pair/) are development data. The project has already inspected the file inventory, top names, 40 shared structure names and their bodies, the repeated internal names, the counts of cells and the earlier replies. The following pass conditions are fixed before trying a combined gate simulation or timing replay on renamed views.

## Inputs

| Logical slot | Original build | New name in the rehearsal | Lane 0 then lane 1 |
|---:|---|---|---|
| 0 | [carrytile-matched](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52116993034) | `tt_um_sv_e_dn` | Direct, Neural |
| 1 | [carryfliptile-matched](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52117003363) | `tt_um_sv_e_nd` | Neural, Direct |

Use [the two immutable manifests](../pins.json) and the main-run **issued** geometry in each case. Never substitute a detached fill proposal or a tagged control. Recheck the original macro audit, the powered schematic digest and the three archived timing inputs. Keep the old name `tt_um_silicon_verdict` on internal objects. In particular, this is also the exact name of one tie cell and the prefix of other instances. Replacing every occurrence would change the reference problem.

## Tests

1. Generate separate review copies of each top-level declaration. Keep the original binary database and run metadata as provenance. Do not rewrite or represent them as regenerated design files. Require exact reconstruction of the original text and GDS bytes by undoing only the permitted edits. Keep the original ports and the issued power, parasitic, timing and geometry evidence separate. Require both slots, matching registration and original hashes. Reject a lost view, tag substitution, an exchanged source, an altered internal reference, corrupt data or an elevated approval claim.
2. Verify the hierarchy of a combined GDS library. Neither macro is placed relative to the other. Reject collisions in shared structures unless every record after the creation and modification timestamps is identical. Preserve all referenced definitions, layers and geometry. Independently read the original GDS, original OASIS, both renamed streams and the two roots of the combined library in the pinned KLayout. Require matching geometry on every layer, including vias, and a separate label comparison. Investigate any disagreement before accepting the copy.
3. Connect the **issued routed functional netlists** under these names to the same [stopped selector](../pair/pair_tb.sv), with both pinned IHP functional cell models. Replay all 2,400 alternating transactions and 259,200 reply bytes. Require the same rising-edge record and the same first mismatches for the five existing faults. Keep a clock-only failure even when all bytes agree. This uses zero-delay functional models. It does not test a shuttle address decoder or clock network.
4. At the original fast, typical and slow corners run the same 125 ns constraints, 250 ps clock uncertainty, 142-register census, base setup and hold, endpoint, unconstrained-path, pulse and parasitic checks. Compare the original and renamed results at each corner. Under the same four fixed polarity masks compare all 6,144 directed arithmetic slots, unsplit paths and taps against the [archived queries](../records/directions/). Check the complete path, direction, timing and presence, retaining differences in report bytes separately from numerical discrepancies. Require no new warnings. Do not turn a reproduction into an improvement claim.

## Decision

A passing result can settle file identity and reproducibility for this particular pair. **HOLD** applies throughout. There is no carrier position, neighboring design, connected power grid, accepted fill, authorized test limit or hardware evidence. Integrated DRC, LVS, antenna, fresh extraction and timing on approved geometry, as well as explicit approval for any payment or submission, remain required. See the [fabrication review](../../../../docs/fabrication-window.md). No hardware, remote service or personal information is required to use locally cached data.
