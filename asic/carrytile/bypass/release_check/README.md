# Why the four original E layouts remain on HOLD

Run from the repository root with Python 3.12 or later. Both commands work offline.

```sh
python3 -B -m asic.carrytile.bypass.release_check.audit
python3 -B -m unittest -v asic.carrytile.bypass.release_check.test_audit
```

**Exit 0 means the archive checks passed. Every layout stays on HOLD.** The JSON lists each layout’s missing evidence by key. Look up each key under `required_evidence` for the next check. An invalid input produces an error on the affected rows and exit 1. To verify a saved report byte for byte, pipe the original output into the same command with `--verify-stdin`. Changed claims, omitted layouts and substituted hashes fail verification.

The audit joins the [registered projects](../projects.json), [timing inputs](../records/directions/inputs/) and [isolated 27a reports](../records/process/) by layout and hash. It checks retained evidence only. No layout stream is generated or reopened, and no design rule or timing tool runs.

* Each `density_margin_nm2` is recorded metal area minus the rule minimum in square nanometres. Negative means a shortfall. The independent area calculation predicts all four markers on each issued macro and none on each detached copy. The 82% placement target plays no part in this calculation.
* The macro layout-versus-schematic check treated cells as black boxes. The separate device checks opened them. The reference must match and both deliberate faults must fail. The powered schematic lists two rails. Those ports and the archived PDN-1051 warning leave supply performance unresolved.
* Only `issued` binds the original timing parasitics (SPEF). The detached fill and the drawing control have distinct layout hashes. Their results cannot clear the issued layout or establish integrated timing.

See [the original experiment](../results.md) for the deck and timing scope.
