# How much repetition changes a choice

Each launch occurs once before any repeats. A budget of $k$ additional launches means an extra share $k/(65{,}536+k)$, excluding the first occurrence. **West through** certifies all allocations up to that budget. **East possible** gives a specific counterexample at the indicated count. The share through is rounded down to four decimal places in percent. The share by is rounded up. Counts are exact.

A dash in the word column means the original uniform sweep can already favor East. Open counts lie strictly between the two endpoints. The original launch is $w=A+256B$. Both operands are bytes. Reinitialize for each launch as in the [test definition](plan.md).

## Mixed

| Common ppm | Separate ppm | West through | Share through | East possible | Share by | Extra word | Open |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 132,124 | 66.8440% | 132,125 | 66.8443% | 4,794 | 0 |
| 1000 | 0 | 131,079 | 66.6678% | 131,083 | 66.6686% | 4,794 | 3 |
| 10000 | 0 | 122,011 | 65.0562% | 122,249 | 65.1006% | 4,794 | 237 |
| 0 | 25 | 50,322 | 43.4342% | 50,323 | 43.4347% | 4,794 | 0 |
| 1000 | 25 | 49,921 | 43.2377% | 49,923 | 43.2388% | 4,794 | 1 |
| 10000 | 25 | 46,386 | 41.4449% | 46,468 | 41.4879% | 4,794 | 81 |
| 0 | 50 | 18,028 | 21.5738% | 18,029 | 21.5749% | 4,794 | 0 |
| 1000 | 50 | 17,799 | 21.3583% | 17,801 | 21.3603% | 4,794 | 1 |
| 10000 | 50 | 15,770 | 19.3958% | 15,812 | 19.4375% | 4,794 | 41 |
| 0 | 75 | 739 | 1.1150% | 740 | 1.1166% | 4,794 | 0 |
| 1000 | 75 | 584 | 0.8832% | 585 | 0.8848% | 4,794 | 0 |
| 10000 | 75 | none | — | 0 | 0.0000% | — | 0 |
| 0 | 100 | none | — | 0 | 0.0000% | — | 0 |
| 1000 | 100 | none | — | 0 | 0.0000% | — | 0 |
| 10000 | 100 | none | — | 0 | 0.0000% | — | 0 |

## Swapped

| Common ppm | Separate ppm | West through | Share through | East possible | Share by | Extra word | Open |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 91,680 | 58.3146% | 91,681 | 58.3150% | 23,709 | 0 |
| 1000 | 0 | 90,747 | 58.0658% | 90,750 | 58.0667% | 23,709 | 2 |
| 10000 | 0 | 82,739 | 55.8010% | 82,956 | 55.8657% | 23,709 | 216 |
| 0 | 25 | 27,716 | 29.7216% | 27,717 | 29.7224% | 6,558 | 0 |
| 1000 | 25 | 27,361 | 29.4530% | 27,363 | 29.4546% | 6,558 | 1 |
| 10000 | 25 | 24,262 | 27.0184% | 24,338 | 27.0802% | 6,558 | 75 |
| 0 | 50 | 1,177 | 1.7642% | 1,178 | 1.7658% | 65,357 | 0 |
| 1000 | 50 | 995 | 1.4955% | 997 | 1.4986% | 65,357 | 1 |
| 10000 | 50 | none | — | 0 | 0.0000% | — | 0 |
| 0 | 75 | none | — | 0 | 0.0000% | — | 0 |
| 1000 | 75 | none | — | 0 | 0.0000% | — | 0 |
| 10000 | 75 | none | — | 0 | 0.0000% | — | 0 |
| 0 | 100 | none | — | 0 | 0.0000% | — | 0 |
| 1000 | 100 | none | — | 0 | 0.0000% | — | 0 |
| 10000 | 100 | none | — | 0 | 0.0000% | — | 0 |

[Read the assumptions and verification steps](README.md). These are deterministic score comparisons on extracted models. No physical measurement or approval is implied.
