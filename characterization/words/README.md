# A correct low-bit choice gives a different word choice

**Binary returned both complete bytes before Skew at every simulated corner.** On the earlier short probe both Skew copies returned the right two low bits and both Binary copies missed bit 1. All four full bytes were wrong. Choosing the short probe’s winner therefore cost one or two grid steps on these tests.

[Forecast before the 42 new solves](https://github.com/nazeeh111/Silicon-Verdict/commit/c64d9d42f47abdbf6980d776592f44fab259f4b5) · [Exact plan](plan.md) · [Results](records/result.json) · [Receipts](records/receipts.json) · [Width follow-up](../width/) · [One-tile comparison](../aliases/)

## Closely related measurements in one model

A historical clock path, stub 34 and a project-era receiver drive the [two-tile SV5 core](../../asic/recurrence/). It is a [coupled simulation](../carrier/joint.md) with 124 flops. It does not reproduce the final shuttle, package, board, process distribution or a calibrated input source. Keep results separate from [one-tile direct drive](../aliases/). Corners jointly vary devices, temperature and voltage.

Starting from 2 with A = 205, the four target lanes compute `(21A + 25Q) mod 256` twice. Their correct launch and capture states are 3 and 28. Read lanes 10 and 13 as Binary and lanes 11 and 12 as Skew. Each candidate needs both copies to return the entire byte on both late reads in both solver settings. Report external rising-edge separations. Changing high time can also change the delivered interval.

| Case | Short probe (ps) | Binary first pass (ps) | Skew first pass (ps) | Grid cost (ps) | Threshold difference under monotonicity (ps) | Lower end less 50 ps |
|:---|---:|---:|---:|---:|:---|---:|
| Typical, primary | 1,462.5 | 1,700 | 1,825 | 125 | [0, 250] | −50 |
| Fast | 965 | 1,120 | 1,305 | 185 | [85, 265] | 35 |
| Slow | 2,333 | 2,505 | 2,900 | 395 | [200, 567] | 150 |

At the initial typical 1,462.5 ps probe, lanes 10–13 stored `30 4 0 30`. At 1,700 ps they held `28 12 12 28`. Both 12 and 28 end in binary 00, so the two low bits conceal the errors. At 1,825 ps all four stored 28. The grid cost is the extra requested spacing until both Skew lanes first pass. For the conditional interval, subtract Binary’s first pass from Skew’s last fail and Binary’s last fail from Skew’s first pass. The last column spends an illustrative opposing 25 ps error per boundary. The typical grid gives no positive lower separation. A [subsequent experiment](../width/) addresses this limitation.

All 21 new input points qualified. At the fast 1,305 ps point the two settings disagree on state bit 30, outside the four target bytes. Target correctness is a local condition. The full 124-bit bank can still be wrong. The independent readout checks the other arithmetic lanes too.

## Check the rest of the circuit

The [separate register reader](registers.py) reconstructs the full state with Python integer operations from the retained per-bit readouts. It checks the clocks and the four samples at each flip-flop without importing either scoring program. In the 21 main and 11 additional width cases, both numerical settings passed all four target bytes at 16 source conditions. Only four passed the **whole 124-bit state**. Three were the longest new spacing at each corner and one was the 5 ns fixed-width guard. This pools different conditions solely to audit coverage. It cannot estimate the probability of a fault.

The [64-row table](records/registers.csv) records the complete state with bit 0 on the right, error positions counted from zero and delivered durations in femtoseconds. The column `collateral` counts errors outside bits 80–111. All 28 control bits must pass. The table subtracts separately rounded timestamps. A duration computed before rounding may differ by one femtosecond. This reader checks the retained states, while `verify --fetch` also inspects the raw voltages.

## Verify

From a full repository clone, compare the compact records, then restore and re-read the solver inputs and samples. Replace `--fetch` with `--raw` for populated evidence branches. Omit `--corner tt` to replay all three corners. The first check binds the previous wide guards and short controls.

```sh
python3 -B -m characterization.words.prior
python3 -B -m characterization.words.verify
python3 -B -m characterization.words.verify --corner tt --fetch
python3 -B -m characterization.words.registers
python3 -B -m unittest characterization.words.test_words characterization.words.test_registers
```

[Archived input replay on Linux](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49522829528) and a second replay on macOS produced identical corner digests. Both read the same historical samples. No fresh circuits were measured.
