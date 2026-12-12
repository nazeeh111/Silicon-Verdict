# Engineering commitments before physical testing

Run `python3 -m manufacturing.freeze verify` from the project root to regenerate and check the ten engineering records for seven eligible layouts. The [eight-layout matrix](../comparison/README.md) includes a fourth phase implementation that fails a fanout limit. It receives no forecast. The original [33-transition protocol](../../characterization/routed.md) remains a separate study. Do not replace an older commitment with a newer one.

The new workload has 383 distinct transitions. It takes the original directed stimuli, the pilot's 346 input transitions and the six phase controls in that order and removes duplicates. It is fixed across variants. The 33 witnesses were identified for the first SV1 route only. They provide no guaranteed worst-case coverage on a different layout. Distinguish an interval for this workload from a device rating.

Each unbound record fixes the GDS, netlist, implementation digest, software workload, twelve lane identities and typical timing estimates. The register-period records use a held broadcast command. The phase records estimate lead time from the UI0 macro input. The control exclusions are the union over all three library views. The forecasts remain separate even on the same chip. The software refuses to bind the excluded variant or an unsupported mode.

## Bind to a real setup

Use a new file and run identifier for each freeze. Complete qualification and obtain the actual lab procedure independently. The [bench specification](../../bench/protocol.md) defines the period plan. Its `vectors` must equal [workload.json](workload.json) exactly. Use separate condition IDs and files for repeated conditions. Choose only authorized targets, clocks and electrical limits based on measured delivery at the declared planes. Do not infer permissible controls from the library corners.

```sh
python3 -m manufacturing.freeze bind counter_two --mode held \
    --plan lab/nominal.json --plan lab/return.json --run-id period01 \
    --procedure lab/approved.pdf --out lab/locked-period.json
python3 -m bench check --plan lab/nominal.json --setup lab/die01.json --frozen lab/locked-period.json
```

For the optional phase experiment, the supplied plan contains the remaining environment, grid, repetition, seed and calibrated scope fields from [the phase schema](../../bench/phase.md). Omit the schema, endpoint, evidence, identifiers for the run and GDS, procedure hash, lane map, predictions and vectors. The binder supplies them from verified inputs. The phase setup requires its own hardware controller.

```sh
python3 -m manufacturing.freeze bind dual --mode select --run-id phase01 \
    --plan lab/phase.json --procedure lab/phase-procedure.pdf --out lab/locked-phase.json
python3 -m bench.phase_stream compile lab/locked-phase.json > lab/phase-patterns.jsonl
```

Do not publish personal lab records or device serial numbers. Have an independent operator sign or timestamp the exact predictions, pseudonymous device inventory and approved plans before any powered testing, and retain the raw hashes separately. A digest proves byte integrity only. None of these commands supplies permission to order or operate hardware.
