# Asking whether a lead survives

This extension was specified after the opposite-placement census. Keep the original publication, including the rejected delay and its failed decision. Use only the 50 functions with all placement and network checks. No measurement uncertainty is calibrated here.

The first stopping rule proves the minimum paired cost V and one attaining label in the [positive-cost model](certificate.md). Now also require a definite yes or no to the following question. Is there a unique winner under every additive period error of magnitude at most e? Assume the error intervals may vary independently. A tie in an admissible completion rules out robustness. This is a second, more demanding query problem. All labels, calls and floor assumptions remain unchanged.

For robustness the second smallest paired cost has to be strictly above h = V + 2e. We can certify this after optimality if all other lower bounds exceed h. Conversely, two observed costs no larger than h disprove the required separation once V is known. In any other case both answers remain possible. An unqueried rival with floor at most h can equal that floor or exceed h.

## Exact minimum with hindsight

Let S contain every label with floor less than V. Let D contain every label whose true cost is at most h. Define δ as one if S lacks a minimizer and zero otherwise. Exactly |S| + δ calls are needed for nominal optimality. An attaining label added when δ is one lies in D.

* If the answer is yes, exactly the labels with floors at most h must be queried. Every unobserved one could otherwise disprove separation. Their set includes all nominally mandatory labels and the unique minimizer.
* If the answer is no, first query S and add an attaining label when needed. These queries have observed |S ∩ D| + δ near-optimal costs. The exact number of additional calls is max(0, 2 − |S ∩ D| − δ). They can be taken from the remaining members of D. Fewer calls cannot prove the absence of separation because all unseen rivals could have arbitrarily high positive costs.

Independently enumerate every subset. Compare this lower bound with extending both frozen priority lists to query any remaining floor at or below h until the yes/no status is settled. Do not stop for a negative decision until optimality is proved. Charge only that policy's own calls. Use e = 25 ps as the main sensitivity setting and also show 0, 1, 5, 10, 50 and 100 ps. Replays reuse previously computed costs. They do not involve additional executed router jobs or identify the actual error radius.
