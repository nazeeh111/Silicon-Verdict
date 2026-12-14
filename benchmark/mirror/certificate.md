# Certifying a choice after a partial second sweep

This note sharpens the lower bound from the [registered plan](plan.md). We found the distinction while testing small integer examples before observing any opposite-side outcome. The scoring rules and the complete census remain fixed. The proof concerns the number of independent model calls, conditional on all six labels having eligible implementations. Never skip physical qualification or treat a cost comparison as permission to fabricate.

## Query model

The known period of program i is Lᵢ. Its opposite-placement period Rᵢ is a positive but otherwise unrestricted number. The objective is to minimize Tᵢ = max(Lᵢ,Rᵢ). One query reveals one Rᵢ. We require the value and **one observed attaining label**, so other ties can remain undiscovered. Source similarity gives no free oracle calls in this model. We also report repeated implementations so this assumption can be assessed.

A nonempty set K of completed queries gives an incumbent C = min over K of Tᵢ. The minimum of C and the unqueried Lᵢ gives a lower bound B. Both endpoints of [B,C] are attainable. To obtain C, choose all missing costs above C. To obtain a smaller B, let a missing program with Lᵢ = B have Rᵢ ≤ B. Thus the worst relative regret of choosing the incumbent is exactly C/B − 1. This expression needs no distribution on placement errors. With no completed call, there is no finite guarantee for choosing a label among two or more under this unrestricted oracle. If eligibility in the 20 ns setup model were known separately, the maximum cost would be 20,000,000 fs. The corresponding zero-call regret bound would then be 20,000,000 / min(L) − 1. The original lower bound and the exact counts below still hold, because setting unobserved values equal to the incumbent suffices to attain the upper endpoint.

## Minimum for the observed instance

Let V be the actual optimum and S the set of labels with Lᵢ strictly below V. Each member of S must be queried, since otherwise it could have Tᵢ below V. An observed winner must also be included. These conditions are sufficient because every remaining label has Lᵢ ≥ V. The exact minimum is

```text
|S| + 1{no member of S achieves V}.
```

The registered lower bound max(1, |S|) can be loose by one. For L = (1,2), R = (3,2), the first query is needed to eliminate the first label. The second establishes cost 2. The lower bound gives one. The exact expression gives two.

Ascending L never needs a label with Lᵢ > V. After seeing S it can stop if a member has cost V. Otherwise it must find an attaining label among those with Lᵢ = V. If all left costs differ, that label is unique and the ascending policy attains the minimum. Tied floors can force extra queries. For L = (1,1,3), R = (4,1,5), visiting in listed order takes two calls while the second alone would certify the optimum. The per-instance minimum uses hindsight. No policy can know the right tie order in advance under these assumptions.

## Bounded sensitivity

With independent errors of at most e per estimated period, each maximum can move by at most e and a difference by at most 2e. Require a strict gap larger than 2e for a unique robust choice. If any rival has Tᵢ ≤ V + 2e there is no such certificate even with all queries. Otherwise the exact count is the number of labels with Lᵢ ≤ V + 2e, including the winner. Every one is necessary because an unqueried rival might fall at or below that cutoff. All remaining floors already exceed it. The study uses 25,000 fs for e. This is a sensitivity test. No probability or device calibration attaches to the radius.

## Verification

Run `python3 benchmark/mirror/test_budget.py -v`. The suite exhausts all 6,561 four-label two-view arrays with entries from 1 to 3, plus 625 opposite-placement arrays with distinct left floors. It tests budget exhaustion, forbidden cost lookups, missing data, tampering and exact margin boundaries. The [policy](budget.py) accesses hidden entries through a callback. The evaluator acquires the complete outcomes separately and enumerates every nonempty subset. The same nominal tests are repeated at all 51 observed tasks. An unobserved hardware outcome stays unobserved.
