# Results of the five loading checks

The two assignments expose 366 and 344 distinct physical nets in the union of the original one-bit target and the later common inputs. The same nets recur in different experiments on each layout. The extracted graph matched the schematic at 7,813 or 7,775 nodes over 17,234 or 17,156 MOS fingers respectively. We recovered the full port-preserving correspondence for bare, filler and drawing variants and rejected all three mutations on every graph. Each exact load agreed with its independently constructed numerical interval.

Each row compares a different fill with the bare layout. Columns count **distinct nets on the common data paths** by the sign of the exact passive load change. The largest magnitude is reported in fF. Every maximum in this table is negative. The two primary proposals with larger M2 quantities still differ in the distance to the boundary.

| Geometry | Lower | Equal | Higher | Largest absolute change |
|---|---:|---:|---:|---:|
| [Primary first](single/four/summary.json) | 274 | 9 | 61 | 0.610472 |
| [Primary refined](single/fine-four/summary.json) | 279 | 10 | 55 | 0.628102 |
| [Primary 210 nm](single/edge-four/summary.json) | 266 | 8 | 70 | 0.637922 |
| [Exchange first](single/exchange4/summary.json) | 257 | 10 | 54 | 0.814527 |
| [Exchange refined](single/fine-exchange4/summary.json) | 266 | 7 | 48 | 0.807177 |

The figures are not proof of a physical capacitance reduction. The sign of the change can depend on which isolated islands are included and how a tool represents their connections. The [between-proposal table](single/contrasts.json) compares the same terminal, the same bare value and different fill placements. On the primary, 24 of 344 common data nets switch strict sign from the initial placement to the 210 nm proposal. On exchange 19 of 321 change strict sign from first to refined. A numerical null becoming nonzero is counted separately. There is no associated frequency or energy claim.

## Verify

Use Python 3.12 or newer at the repository root. The first command needs only the two standalone checker sources and `single/`. The second recovers the complete transistor mapping and reduced networks from each archived SPICE source into separate fresh directories. These files are larger and require access to the public archive branches.

```sh
python3 manufacturing/loading/contrast.py
for design in four exchange4 fine-four fine-exchange4 edge-four; do
  python3 -m manufacturing.loading.single "$design" --search --rebuild "build/check-$design" --fetch
done
```

Data provenance is recorded under each case in `process-path-loads.json`. The workflow `waveform-replay.yml` with `study=path-loads` repeats all five. The only layouts used in the [transistor stimulus test](../../characterization/aliases/plan.md) are the unmodified ones.
