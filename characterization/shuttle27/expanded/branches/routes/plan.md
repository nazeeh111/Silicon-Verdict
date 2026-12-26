# How few branch assignments can preserve all 14 withdrawals?

26 December 2026 UTC. This is a proof and implementation study of the [observed grid](../snapshot.json). We have read the [120 ordered assignments](../result.json), [eleven complete panels](../menu.json), the [previous guarantees](../README.md), the three square strips and their addresses. We derived the following conjecture from those observations. We have not enumerated combined menus at this stage.

Use the same eight roles, order, two mirrored halves, paired branches and 14 physical tiles as [the fixed-branch protocol](../plan.md). A policy is a nonempty set of ordered four-tuples of left mux branches. Each tuple covers three singleton pairs and then the 2×2 pair. Choose the menu before losses. Once a list of withdrawn free physical tiles arrives, choose any one tuple from that menu and any legal local slots on its branches. A site inside a square invalidates that entire placement. Removing a tile from one half spoils any reflected pair using it. The loss budget permits adversarial choices, including withdrawals in the same region. Do not rearrange occupied sites.

## Decision

Match the unrestricted guarantee of surviving any 14 site losses. Minimize the number of ordered branch tuples in the menu. Among minimum menus keep the [preferred configuration](../assembly.json) if possible. Next minimize the largest number of pair roles which must change branch from the preferred tuple to any one fallback. Then minimize the number of roles whose branch is variable across the menu. Break remaining ties by lexicographic order of the sorted menu. Compare to fixing all addresses, fixing just the previous branches, fixing the best single tuple, selecting one of the eleven prepared panels without changing its slots and allowing all 120 tuples. Distinguish branch preparation from prebuilding complete panels.

Our conjectured minimum is **three**. Start at left branches (13, 17, 25, 21). One fallback changes only the first pair to branch 9. The other changes only the square to branch 9. In this policy just two pair roles can change branch. We expect no smaller menu to match the unrestricted guarantee. The first obstruction to surviving 15 losses is already known. We expect the three square strips and the ability to avoid each of the two ten-position singleton branches to characterize the optimal menus.

## Checks

* Enumerate all one-, two- and three-tuple menus without repetition, including without the preferred tuple. Report counts by largest loss budget guaranteed. Supply verifiable physical withdrawals and a lower-bound argument for arbitrary losses. Check all reported classes and the selection rule with a separate reader starting from the free-site CSV. Retain failures or an optimality gap if necessary.
* Evaluate a concrete loss list. Reject repeated, noninteger or unavailable withdrawals. Count every legal ordered address panel once. Among remaining panels prefer the exact preferred tuple, then fewer pair branch changes, then fewer changed addresses and fewer flipped selector bits relative to the preferred addresses, then lexicographic address order. These are edit counts, not timing predictions.
* Freeze representative addresses, losses and expected digital behavior separately before generating or testing any new carrier mock-ups. Keep the known simulations separate from coverage of a whole policy. A new map, a new revision of the mux, or a different cost assumption needs a new check.

This is an offline selection problem. The map is a timestamped drawing. The answer confers no rights to the tiles. No measured chip or board data are involved. Maintain HOLD on any order or submission.
