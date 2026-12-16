# Separate fill and capacitance checks for both one-tile layouts

The [four-program design](../../asic/fourway/plan.md) has four markers in each standalone run. Apply the existing [geometry procedure](plan.md), the shared integer [placement rules](../density/placement.md) and the [matched extraction comparison](extraction.md) without changing the locked payload. Both one-tile layouts use a 202.08 × 154.98 µm domain. Use `--single` for this pair. Keep both the strict and the manual upper bounds and the first placer outcome. Preserve the original even if a changed copy passes the full deck.

The original DRC metadata and the matching GDS and schematic checksums are in [four](../../asic/fourway/silicon-checks/four/) and [exchange4](../../asic/fourway/silicon-checks/exchange4/). Early runner jobs [49741816195](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49741816195) and [49741821307](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49741821307) stopped before standalone rule evaluation because the validator lacked the one-tile design names. The subsequent runs identified both footprints and kept the original decks, geometry and mutation controls.

```sh
python3 -m manufacturing.panels.bounds --single --fetch
python3 -m manufacturing.panels.check --single --raw
python3 -m asic.accumulator.devices four
python3 -m asic.accumulator.devices exchange4
```

Use the `fill-demo.yml` workflow with `panel_four` and `panel_exchange4` to reproduce separate copies. Confirm the original GDS digest after stripping the additions, full marker inventory including density, the hierarchical schematic match and rejection of connectivity and width mutations. Extract original and modified copies independently. Keep the drawing-metal sensitivity case out of the manufacturing inventory. No action grants fabrication permission. An isolated diagnostic never substitutes for timing on the final assembled layout.
