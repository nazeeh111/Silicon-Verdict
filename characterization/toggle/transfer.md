# Public prediction lock for the DELAY 4 implementation

The [one-bit design](../../asic/toggle.md) has only been hardened with AREA 0 at the time of this lock. The [prediction record](lock.json) records the four choices and the SHA-256 of every file reported by the [development job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/48965426082/job/150603997892). SHA-256 identifies content. It cannot authenticate a person. The [analysis commit](https://github.com/nazeeh111/Silicon-Verdict/commit/e6c685df41f89badb8e9262207928265ea59cb30) and job log identify the generator, clock and selection procedure.

The second implementation will reuse the same RTL, protocol, constraints and tile count. The only requested configuration change is the synthesis strategy. This is a test of mapping transfer. The underlying functions, tools and design are shared, and the task does not approximate an independent sample of foundry runs.

| Arm | A changes | B | Target bit | Predicted shorter lead | AREA 0 minimum margin (ps) |
|---|---|---:|---:|---|---:|
| Addition, draw | 6 → 7 | 1 | 3 | Skew | 126.420 |
| Addition, searched | 255 → 254 | 1 | 7 | Select | 228.325 |
| Weighted sum, draw | 2 → 3 | 0 | 2 | Select | 275.797 |
| Weighted sum, searched | 75 → 74 | 32 | 7 | Direct | 190.799 |

In each case the prediction is that the stated direction **and** both copies' clearance from the references survive at 25 ps sensitivity. An unavailable witness, unresolved path, placement failure or electrical failure is retained as an unsuccessful transfer, separately labeled. The primary denominator is four. No choice can be replaced. Each number in the last column is a minimum from the first design. We make no numerical prediction of an exact margin in the second design.

This lock does not qualify a carrier, authorize testing, register a shuttle or support any inference from a device. A lab study would need its own prior freeze.
