# Reassignment with fixed selector branches

26 December 2026 UTC. We saw a change of physical locations in the [shuttle drawing](https://app.tinytapeout.com/shuttles/ttihp27a). Its aggregate count and our [combined price scenario](snapshot.json) stayed unchanged. The previous [unrestricted placement proof](../relocation/README.md) was replayed on these coordinates before this note. There are 80 reflected pairs of singletons, three strips of reflected squares, 38,000 choices of three singleton pairs and 712,800 combined choices without ordering the singletons. The [December 24 example](../relocation/) remains legal in the mock-up. It has already been simulated.

## Missing decision

Choosing another branch can change the harness and the paths that drive or read a block. Consider freezing just the two mux branches of each matched pair while leaving its local selector slot open until a later map. Reuse exactly the three ordered 1×1 pairs and one 2×2 pair in the [existing experiment](../panel-plan.md), retaining left and right roles, reflection, nonoverlap and eight distinct active mux branches. A resource loss is the loss of any currently free 1×1 physical site on either side. It can spoil several possible larger placements. No rearrangement of anyone else's project is allowed.

Enumerate every ordered assignment of four distinct left branches represented by the mirrored singleton opportunities. Keep the mating right branch fixed by reflection. For each assignment, find the smallest number of site losses that **can prevent all reassignments of local slots**. Maximize that minimum. Compare the fixed-address, current fixed-branch and previous flexible-branch models on this same display. Certify physical blocking sets and surviving choices, or disclose the gap. Independently repeat from the coordinate list. Expose the reassignment decision for a concrete withdrawal list.

Among the most robust assignments prefer the fewest pairs changing branches from the current mock-up, then the fewest changed selector addresses, the least total Hamming distance between previous and new 10-bit addresses and finally lexicographic address order. Hamming distance is a tie-breaker. It does not predict delays, power or routing cost.

## Predictions and validation

The branch counts and shape adjacency are known. We expect the previous set of branch assignments to admit four arbitrary losses but to fail on a particular five. We expect placing the paired squares on branches 21 and 23 to permit nine arbitrary losses and a specific ten to be sufficient to block it. Predict no higher guarantee within this model. This is a design conjecture on a known grid. Retain all assignments including infeasible ones. No fault probabilities are assumed.

Before running a digital follow-up, freeze the exact chosen addresses, panel and candidate workload. Compare to the previous results without weakening the selector, readout, power-request, timing-sequence or negative controls. Report tool failures and do not infer timing, DRC, packaging, energy or device readiness from a successful simulation. This project has no reservation or vendor approval. A changed display or carrier invalidates a placement pending re-evaluation. No study here authorizes a purchase or submission.
