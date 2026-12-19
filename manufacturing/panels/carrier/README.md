# What can the 27a carrier fill add?

**The carrier's two square sizes cannot reach 35% Metal2 in either fixed design footprint at 420 nm clearance.** This holds even if each square can be placed anywhere, can cross the footprint boundary and has no obligations to external wires. The original footprint is short by at least 178.245439 µm². Exchanging the assignments reduces this minimum shortfall to 67.004743 µm².

The conclusion concerns a specific question about a **standalone** marker. The [27a assembly process](https://github.com/TinyTapeout/tinytapeout-ihp-27a/tree/8e9bd6dfdeb0b20350fbf483af4aee0241e705fd/fill) places metal on a much larger layout. Neighboring fill, carrier conductors, global area and local windows matter there. An integrated pass is still possible and requires a separate check. Both original designs remain on hold.

[Experiment and upstream sources](plan.md) · [Actual generated islands](records/) · [Area bounds](bounds.json) · [Independent calculation](independent.py)

## What the scripts placed

We ran the unmodified Metal1–4 and additional Metal2 steps in KLayout 0.30.14. Each diagnostic GDS contained four instances of one unmodified macro, empty space and an exclusion control. We used **synthetic sites** from a 320-position fixture checked against the [multiplexer source](https://github.com/TinyTapeout/tt-multiplexer/tree/7c96bba11fcc9f0926e276c397cb2293961ed35d). No position is an assignment, reservation or estimate of vacant slots. Reflections and offsets change together.

| Assignment | Mux / block | Orientation | After standard fill (µm²) | Additional Metal2 (µm²) | Final coverage | Clipped islands |
|---|---|---|---:|---:|---:|---:|
| Original | 0 / 4 | FS | 5,633.338400 | 414.320000 | 19.31027% | 73 |
| Original | 0 / 5 | N | 5,667.158400 | 482.000000 | 19.63436% | 83 |
| Original | 3 / 4 | FN | 5,540.656000 | 477.360000 | 19.21562% | 202 |
| Original | 3 / 5 | S | 5,620.556000 | 472.720000 | 19.45592% | 190 |
| Exchanged | 0 / 4 | FS | 5,669.811275 | 442.400000 | 19.51638% | 72 |
| Exchanged | 0 / 5 | N | 5,645.891275 | 505.340000 | 19.64098% | 89 |
| Exchanged | 3 / 4 | FN | 5,618.768875 | 512.000000 | 19.57564% | 196 |
| Exchanged | 3 / 5 | S | 5,695.498875 | 492.720000 | 19.75908% | 180 |

The [coordinate reader](check.py) verifies the unchanged Metal2 union, all square sizes, additions on the 1.42 µm grid and 420 nm Euclidean clearance from all original conductors and other filler. It counts only the overlap with the 202.080 × 154.980 µm footprint. Both empty controls received Metal2 and both blocked controls remained clear. The [coverage record](records/coverage.json) also counts islands outside those footprints but inside the artificial frames.

| Source | Workflow | Archived geometry |
|---|---|---|
| Original | [50512986202](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50512986202) | [a7cf4eb4](https://github.com/nazeeh111/Silicon-Verdict/tree/a7cf4eb42115dc52948f35f92d4bb9db06796f59/audit/carrier27/carrier/reports) |
| Exchanged | [50512994104](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50512994104) | [a75f53f7](https://github.com/nazeeh111/Silicon-Verdict/tree/a75f53f78e1d2910b16e2b1930523431ae5d6b92/audit/carrier27/carrier/reports) |

Both [initial runs](records/attempts.json) failed at import of Python's math module. There were no fill results. The [fix](https://github.com/nazeeh111/Silicon-Verdict/commit/9c9eecfb80a64c4fadaac853c81d39c34e35be30) isolates KLayout's embedded Python and runs a probe before starting the same input jobs. The retained failure fields come from the public check annotations. The generic evidence filter omitted those log-only artifacts. The successful geometry reports and their manifests are stored separately.

## Could better placement of those squares change the verdict?

The two square sizes are 1,000 and 3,500 nm. Consider the portion of an axis-aligned square inside the tile. If this rectangle has sides $u,v>0$, enlarge it by the diamond $|x|+|y|≤210$ nm. Each diamond is contained within the disk of radius 210 nm, so the enlarged rectangles have disjoint interiors under 420 nm Euclidean spacing. They may touch. The enlarged area is $uv+420(u+v)+88{,}200$ nm². The covered fraction is therefore at most

$$
w(s)=s^2/(s^2+840s+88{,}200)
$$

for a square of side $s$, since each side of the clipped part is at most $s$. Dividing through by $uv$ shows the fraction increases in both sides. This also protects the bound against over-counting small pieces that cross an edge.

For each size we cover all possible enlarged rectangles by an outer set of cells. We keep even those that could host mutually incompatible placements.

1. Cover all possible lower-left origins with cells of side 10 or 20 nm, starting one square length outside the lower and left edges. Origins are continuous. For a conductor interval $[a,b]$ on one axis and an origin interval $[p,p+h]$, the largest possible gap on that axis is $\max(0,a-p-s,p+h-b)$.
2. Remove an origin cell only when a single conductor and a single pair of distance limits exclude every origin inside it. Each pair has squared length strictly less than $420^2$. Equality stays eligible. The six limits are in [the record](bounds.json).
3. Cover each surviving cell by the box spanning all its possible squares, extended 210 nm on each side. Clip this box to the tile similarly extended. All coordinates of these covers align with the same grid measured from the enlarged lower edge. Let $U$ be the union of both covers and $L$ the large-square cover.
4. Large squares can occupy only $L$. Outside $L$ the lower weight of the small square applies. Within $L$ charge the larger weight regardless of which shape actually covers a point. Disjointness gives an upper bound on added area of $w(1000)|U\setminus L|+w(3500)|L|$. Add the fixed wire union and round **up** to integer nm².

| Layout | Grid (nm) | Upper bound on total Metal2 (µm²) | Minimum shortfall (µm²) |
|---|---:|---:|---:|
| Original | 20 | 10,818.149740 | 143.275700 |
| Exchanged | 20 | 10,928.319811 | 33.105629 |
| Original | 10 | 10,783.180001 | 178.245439 |
| Exchanged | 10 | 10,894.420697 | 67.004743 |

The [Python construction](cap.py) uses bit vectors and moving unions. An independent [C++ sweep](scan.cpp) blocks runs of origins and tracks the last viable row in each column. The two implementations agree on hashes for 1,573,425,000 binary cells across eight maps and on the exact rounded bounds. These deterministic bounds describe geometry. They carry no statistical interpretation.

The [earlier rectangular designs](../corners/) use more shapes. Their results can exceed the square bound without contradiction. Neither the conditional custom fill nor a different tile policy is accepted yet. Test the assembled carrier, obtain the responsible engineer's disposition, repeat extraction, timing, DRC, antenna and LVS, and obtain explicit approval before considering a submission.

## Replay

From the repository root the first four commands use committed inputs. The independent check needs a C++17 compiler. The last two steps restore the public script bytes and native grid generator, and compare the normalized coordinates with both raw Git archives. The native generator needs PyYAML 6.0.2.

```sh
python3 -B -m unittest -v manufacturing.panels.carrier.test_coupon manufacturing.panels.carrier.test_cap manufacturing.panels.carrier.test_checks
python3 -B -m manufacturing.panels.carrier.check
python3 -B -m manufacturing.panels.carrier.cap
python3 -B -m manufacturing.panels.carrier.independent
python3 -B -m manufacturing.panels.carrier.inputs --fetch
python3 -B -m manufacturing.panels.carrier.check --raw --fetch
```

The `carrier-fill` study of [waveform replay](../../../.github/workflows/waveform-replay.yml) runs the full sequence. The separate `carrier-fill` stage of [clean builds](../../../.github/workflows/reproduce.yml) regenerates a diagnostic stream on Ubuntu 24.04 with `panel=four` or `panel=exchange4`. The job uses an isolated scratch directory and retains coordinates and logs without publishing the framed GDS. Never send those synthetic layouts to a shuttle.
