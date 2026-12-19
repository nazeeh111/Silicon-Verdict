# Separating process and mismatch controls

[Read the follow-up on extracted paths](results.md) · [Inspect the 612-call plan](paths.md)

The control experiment below establishes reproducible draws. The follow-up tests a frozen rank reversal on three word and bit pairs.

**An echoed seed was insufficient to reproduce a draw.** With the final input option, two clean executions produced identical numerical waveforms for all 16 trials. The default mismatch card with the unmodified inverter cell produced no detectable spread. Explicitly enabling mismatch on each low-voltage device yielded differences within a bank of four identical chains. These are checks on the pinned simulator and model cards, with no measured device data.

[Original control conditions](https://github.com/nazeeh111/Silicon-Verdict/blob/9d46048b3a445ae35e04671cdafbbd7512cd9ffa/characterization/variation/control.md) · [All receipts and delays](records/generator.json) · [Startup failures](startup.md) · [Input program](twins.py) · [Replay](audit.py)

## What changed

Four copies of five cascaded inverters receive the same input on an ideal supply at 1.20 V and 25 °C. All gates see an explicit 3 fF load. The program verifies rail states, the source edge times and one crossing in each direction on every output. Each process starts afresh. The seed sequence is 1013, 6719, 8273, 1013. The last is a deliberate repeat. All figures below are differences in modeled delay at 50% of the supply.

| Typical low-voltage model | Distinct vectors on three draws | Largest within-draw spread on falling output | Largest spread on rising output |
|---|---:|---:|---:|
| Ordinary | 1 | 0 ps | 0 ps |
| Common statistical parameters | 3 | 0 ps | 0 ps |
| Mismatch card, default device calls | 1 | 0 ps | 0 ps |
| Mismatch card with `mm_ok=1` | 3 | 9.205 ps | 6.603 ps |

Each vector contains both propagation delays for all four copies. Equalities are at the reported femtosecond precision. For common variation the identical chains track each other in this test. Local variation changes both the mean and the differences within each group. Three distinct draws give no useful estimate of a manufacturing distribution. A physical interpretation would also require correct device grouping, spatial correlations, loading, parasitic variation and independent validation.

## Why the failed runs matter

| Run | Evidence |
|---|---|
| [Startup option](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50063438791) | Requested 1013, reported 1. The job rejected the first call. Only the ordinary simulator pilot was retained. |
| [Startup command](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50064251923) | Both echoes matched the request. The [16 retained traces](https://github.com/nazeeh111/Silicon-Verdict/tree/a184797994765eb9419ae58fc9b831b89c34857d/audit/transient/reports) showed different outputs on repeating the same statistical and local seeds. |
| [Startup and deck option](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50065309730) | All four conditions passed. [Numerical traces and logs](https://github.com/nazeeh111/Silicon-Verdict/tree/cf2758021c535f23a352a51cb0fcd6ba9e080127/audit/transient/reports) |
| [Second clean run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50065698736) | All 16 time series matched the preceding run byte for byte after decompression. [Independent build outputs](https://github.com/nazeeh111/Silicon-Verdict/tree/98811485aaacbc503adc3ba7bdd74c493e27241d/audit/transient/reports) |

The two successful runs use the same code and tools. Neither is an independent laboratory replication. We compare every recorded numerical sample and allow the wall-clock times in the logs to differ. The diagnostic identifies a repeatable procedure without establishing why the first two configurations failed on this build.

## Reproduce

From the root of the repository with Python 3.12 or later, verify the sealed summaries and the rejection tests.

```sh
python3 -B -m characterization.variation.audit
python3 -B -m unittest -v characterization.variation.test_controls
```

For all 48 retained non-pilot time series and their logs, add `--fetch` to the audit command. This reads the archived Git objects, reconstructs every input and checks each output and the two successful runs against each other. Use `--raw` with the offline bundle and pinned cell files. The raw replay is the `model-draws` option in the [evidence workflow](../../.github/workflows/waveform-replay.yml). To repeat the actual solves use the `transient-draws` option of the [Linux acquisition workflow](../../.github/workflows/reproduce.yml). Retain a new receipt separately.

The [card selector](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13g2/libs.tech/ngspice/models/cornerMOSlv.lib), [statistical parameters](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13g2/libs.tech/ngspice/models/sg13g2_moslv_stat.lib) and [mismatch model](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13g2/libs.tech/ngspice/models/sg13g2_moslv_mod_mismatch.lib) use the pinned IHP revision linked from the five-metal technology. Only the in-memory inverter instances in the enabled mode receive the additional mismatch argument. The PDK stays untouched.
