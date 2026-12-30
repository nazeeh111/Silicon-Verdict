# Can the instrument resolve the selected comparison?

**The planned pair of 44,815 and 45,202 ps stops covering any complete case when the reconstruction allowance increases by 2 ps.** Increasing the sampling rate by itself cannot repair that pair under the reader defined here. A different pair can still identify a useful directed test. The calculation uses a hypothetical measurement model on the [stage 108 simulated layouts](../asic/carrytile/early/outcomes.md). It says nothing about an actual oscilloscope trace or a manufactured chip.

[Run the planner](README.md) · [Analysis scope](reader-plan.md) · [72 sampled comparisons](sampling.json) · [Grid sensitivity](phase.json) · [Earlier sampling study](../bench/carrytile/common_pulse/transfer/sampling.md)

## Specify the reader and the target

Use the portable Python app or replace the first two words of each command with `python3 -B -m clockplan` at the repository root.

~~~sh
python3 silicon-verdict-clockplan.pyz --demo adder --budget 2 --goal 1/128
python3 silicon-verdict-clockplan.pyz --demo adder --budget 2 --goal 1/128 --rate-gsps 16 --reader-ps 2 --out sampled
python3 silicon-verdict-clockplan.pyz --demo adder --verify sampled
python3 silicon-verdict-clockplan.pyz --demo binary --budget 4 --setup-only --goal 0.30
~~~

The requested share can be a positive fraction or decimal through 1. It is a fraction of all case weight, including blocked cases. A goal does not change the main optimization. It adds two questions in the report and a `coverage_goal` record in `plan.json`.

1. At the stated delivery tolerance, what is the **fewest settings** that can reach the goal? If no number will suffice, the report gives the ceiling.
2. Inside the budget, what is the **largest delivery error** for which some schedule reaches the goal? When a schedule exists it comes with a witness, and an independent check rejects the next femtosecond. If even exact delivery fails, the limit is absent.

The settings in these answers may differ. For example, a 30% target on the Binary and Skew feedback probes needs five settings at ±25 ps of delivery error. With just four, the target remains possible through ±11.730 ps of delivery error. Both answers use the setup-only model because those inputs omit hold checks. The budget counts distinct programmed periods. It does not include per-command time or instrument charges.

## An input to take to the next simulation

The [Virginia Tech BRICCS inventory](https://bricc.ece.vt.edu/equipment_facilities.html) lists up to 16 billion samples per second (GSa/s) on an EXR scope. Use that rate as a scenario, with a 2 ps reconstruction allowance, 25 ps model error on each threshold and 25 ps of delivery error. With two periods, one class of inputs qualifies in both layouts. Its uniform probability is just **1 in 4,294,967,296**. Select the input explicitly to study the case. Keep the original population weights in any claim about coverage.

Take A = `0x07ffffff`, Q = `0x08000000`, and carry from 0 to 1. The expected sum changes from `0x0fffffff` to `0x10000000`. The plan uses both outcomes of that transition. A retained bit is visible at every nominated arithmetic pin.

| First lane | Request (ps) | Entire reconstructed range (ps) | Predicted to meet | Predicted late |
|---|---:|---:|---|---|
| Direct | 49,188 | 49,060.5–49,314.5 | Direct bit 27 | Neural bit 28 |
| Neural | 49,688 | 49,560.5–49,814.5 | Neural bit 28 | Direct bit 28 |

The command above maximizes coverage, then minimizes the setting count and maximizes delivery tolerance. The table in [sampling.json](sampling.json) also supplies right-endpoint witnesses for the first two objectives. Numerical settings can differ among tied optima. For this input, retained writes are visible in the [digital replay](reports.md). A change on a stopped output is different from a measured physical failure at the requested period.

All three individually possible classes combined account for just 5 in 17,179,869,184 inputs. They are covered by three settings. More settings alone cannot reach 1/128 with this model, even with zero delivery error.

## What more sampling buys in the model

Two settings, 25 ps delivery error. Each row uses all 2⁶⁵ input triples. The middle column recomputes the best settings using a single worst-case symmetric enclosure for every period. The last column uses the exact all-phase bounds for each period. Reusing the original unsampled optimum earns **zero** in all nine rows.

| Rate in GSa/s | Symmetric enclosure | Sampled bounds |
|---:|---:|---:|
| 16 | 1 / 17,179,869,184 | 1 / 4,294,967,296 |
| 32 | 1 / 2,147,483,648 | 1 / 65,536 |
| 64 | 1 / 256 | 1 / 256 |
| 80 | 1 / 256 | 1 / 256 |
| 100 | 1 / 256 | 1 / 256 |
| 160 | 1 / 256 | 1 / 256 |
| 320 | 1 / 256 | 1 / 256 |
| 500 | 1 / 256 | 1 / 256 |
| 1,000 | 1 / 256 | 1 / 256 |

These rates are sensitivity calculations. The study compares reoptimization and transfer on published data. It is retrospective. Rates other than 16 are mathematical choices. No lab access, independent participation, calibration or waveform acquisition is implied.

## Why sampling rate alone cannot close the gap

Let h be the time between samples, b the symmetric delivery tolerance and e the extra reconstruction allowance. A sample exactly at a threshold gives no certain state. For a request t, the outer lower and upper limits over all phases are

$$
L(t)=(\lceil(t-b)/h\rceil-2)h-e,\qquad
U(t)=(\lfloor(t+b)/h\rfloor+2)h+e.
$$

Placing the first edge exactly on a sample leaves one full pitch to the closest certain sample on either side. Every intermediate phase has brackets contained in these outer bounds. Varying the true separation moves both ends monotonically. Use the shortest separation for the lower limit and longest for the upper. The [derivation](../bench/carrytile/common_pulse/transfer/sampling.md#exact-interval-construction) and [phase tests](test_sampling.py) cover equality at a sample. The symmetric comparison rounds the radius b + 2h + e upward to integer femtoseconds.

The envelope contains the interval from t − b − e through t + b + e at any positive rate. With b = 25 ps and e = 2 ps, every qualifying request must already work under ±27 ps. Even before adding the sampling pitch, the best two-period coverage on the integer-ps grid at that error is 1/256. The best pair at ±25 ps loses both its original cases at ±26.803 ps. No finite rate recovers them at the original settings under this reader.

There is a second issue. The Direct-first window for the five-bit carry pair at ±27 ps is **44,815.198 through 44,815.306 ps**. No integer ps fits. As a separate diagnostic, before any finite sampling penalty, shift the 1 ps programming grid by a common offset of 0 through 999 fs. Exactly offsets 198 through 306 fs recover 1/128. The other offsets reach 1/256. The [grid check](phase.py) partitions the offsets into 74 regions of constant membership. It enumerates left endpoint pairs and checks the boundaries with a second search. The extra headroom on a hypothetical 1 fs grid is only 54 fs. Rounding, model error and physical transfer could dominate such a small reserve. This calculation is not an instrument specification.

## Replay

~~~sh
python3 -B -m clockplan.sampled
python3 -B -m clockplan.phase
python3 -B -m unittest -v clockplan.test_sampling clockplan.test_targets
~~~

The reader assumes perfect plateaus, ideal threshold crossings and one observation point. It cannot verify waveform shape, loading, noise, missed pulses, internal propagation, sampling independence or the relation of a package pin to an internal clock. Covering different cases at separate presets makes no assertion that those presets give disjoint physical brackets for one endpoint. Hardware testing remains on hold.
