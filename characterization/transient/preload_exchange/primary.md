# First primary-layout comparison

The [registration](plan.md) fixed a comparison of the original and byte-optimized inputs before the [simulation](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50707020512). This page records the first placement in the typical model only. The full question requires the other placement. The [new retained-bit inputs](../../../bench/carrytile/targets/) are a separate follow-up.

The source is a falling transition at the output of the shared branch buffer. Each delay ends at the last half-supply crossing of the specified D pin. The idealized cut excludes the launch and capture flops, common delay chain, supply noise and external clock. A smaller segment delay cannot by itself establish a faster chip.

| Low ones | Implementation | Result bit | Original (ps) | Byte-optimized (ps) | Change (ps) | Sample interval for both crossings after launch (ps) |
|---:|---|---:|---:|---:|---:|---:|
| 31 | Direct | 30 | 5595.664 | 5595.645 | −0.019 | 5594–5596 |
| 31 | Neural | 31 | 6375.707 | 6375.708 | +0.001 | 6374–6376 |
| 32 | Direct | 31 | 5745.034 | 5745.014 | −0.020 | 5744–5746 |
| 32 | Neural | 30 | 6296.421 | 6296.423 | +0.002 | 6296–6298 |

All four fine-grid changes fall within the registered 5 ps sensitivity band, including the allowance for paired grid refinement. The largest absolute interpolated difference is 0.020 ps. Both crossings in each comparison lie in the same saved 2 ps interval. Subtracting the sample brackets without interpolation gives −2 to +2 ps in all four cases. The interpolated signs should not be interpreted as a resolved improvement. The bracket calculation describes printed samples. It provides no bound on model error, behavior between samples or an uncut circuit.

The [19 raw records](https://github.com/nazeeh111/Silicon-Verdict/tree/17a1c23d51834d659d13aae5a51238818b28e8a3/audit/transient/reports) include eight branch transients, their timing reductions, the run request, the comparison and calibration waveforms. Four initial DC solves reported a failure of dynamic GMIN stepping, then successful true GMIN stepping. We retained those diagnostics under the existing convergence policy. Every trace completed. Both readers checked all 45,116 rows and agreed on the half-supply crossings, directions and rounded delays. There is no measurement on a physical device.

## Replay

The first two commands read only the repository. The third downloads the pinned files and regenerates the circuit description from the gate netlist, nominal SPEF, Liberty loads and device schematics. It runs the analytic RC and inverter checks on the archived samples, then re-reads each voltage without launching an external simulator. Use `--raw` without `--fetch` if the Git objects and libraries are already present.

~~~sh
python3 -Bm characterization.transient.preload_exchange.evidence carrytile tt
python3 -Bm unittest -v characterization.transient.preload_exchange.test_evidence characterization.transient.preload_exchange.test_metric characterization.transient.preload_exchange.test_independent
python3 -Bm characterization.transient.preload_exchange.evidence carrytile tt --raw --fetch
~~~

Running the solver again uses the public `transient-operand-pair` stage of [the workflow](../../../.github/workflows/reproduce.yml) with `panel=carrytile` and `corner=tt`. It builds ngspice 46 and the pinned IHP models on Linux. Different tool versions or operating systems can change numerical results.
