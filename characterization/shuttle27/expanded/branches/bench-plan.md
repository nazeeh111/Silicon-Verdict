# Test the selected branches and a menu of complete assignments

26 December 2026 UTC. This is a follow-up on the [fixed-branch result](result.json) and the known [December 24 simulations](../relocation/). The displayed coordinates and roles are inputs. These tests measure no physical performance and cannot qualify a reservation or a tapeout.

## Digital prediction

Keep roles in the published order. Pin the closest optimal assignment under the [original rule](plan.md) to **420, 484, 544, 608, 800, 864, 674, 738**. Left branches 13, 17, 25 and 21 are assigned to the same four pairs, respectively. Both members of the last singleton pair and the two square blocks must now use different branches from the December 24 selection.

Use the same eight named designs from the [initial assembly](../evidence/assembly.json). Verify that only module names and the address-dependent parts of selection, probing and the configuration change. Use the frozen upstream source pins. Verify each placement under the official 560-position tool and compare generated address maps with its two templates. Retain the factory and ROM controls and exhaustive 1,024-selector census. Keep the protocol, three preprocessing rules, original scan sequences, and negative controls unchanged. Run the same three Icarus configurations as for the [previous move](../relocation/harness.py), including the function-only cell model and the routed module netlists.

Predict the same 23,808 returned data bytes for the 384 primary trials and the same 1,539,648 bytes for 14,256 additional preload trials on each model. Require all four legacy and three extended negative controls to fail for their specific prior reasons, including a selector mistake at 421. Record mismatches even if only one model fails. No clock margin or physical equivalence follows from these digital comparisons. The selected assignments have not been simulated for this experiment at registration.

## Withdrawing sites after the last design check

The previous [certificate](result.json) permits a fresh choice of slots **after** site losses. Now allow selection only among a finite list of complete 14-site panels prepared earlier. Keep the four chosen branch pairs fixed. Find the fewest complete panels guaranteeing that at least one survives every loss of at most nine free sites. Repeat if the list has to include the exact preferred assignment above. We have inspected the grid. Our conjecture is ten panels without the restriction and eleven with it. In particular selector 800 in the preferred assignment occupies a row that may be essential to a packing of ten square pairs.

Require explicit coordinates, branch compliance and two separate lower bounds. If ten disjoint panels exist, put a panel changing the fewest selector addresses from the preferred assignment first. Break ties by address bit changes and then lexicographic order. On a concrete list of withdrawals, return the first surviving panel or no result. Refuse duplicated or unavailable withdrawals. Check all menu members with the official placement tool and compare the generated selector logic. Only the preferred assignment is required to receive the complete paired-transaction simulation. Separate placement, generated logic, simulation and hardware evidence.

A menu does not grant access or imply that Tiny Tapeout permits arbitrary relocation after submission. This is a pre-submission mock-up only. A new map or template requires recomputing the certificate.
