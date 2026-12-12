# Check global and local design rules on the block as delivered

The existing Tiny Tapeout precheck and Magic reports are public. Their passing statuses apply to their own rule sets and configuration. The device LVS demonstrates a different property. No result of a transistor comparison erases a rule violation.

Run the original SG13CMOS5L GDS through the complete single-worker IHP KLayout runner, including antenna, density, maximal and recommended rules. Use the same PDK revision as the synthesis, deep mode, and no custom rule values or disabled checks. Separate tool failures from valid reports with violations. Preserve the individual rule and cell counts. A successful inventory job can report nonzero violations. No waiver is inferred. The default readiness decision remains HOLD, even on an empty marker list.

Begin with SV1. Extend the identical command to all eleven historical layouts in the device comparison, including the excluded fanout case and the practice chip. For any density or pad checks that require context beyond a shared-shuttle macro, report the raw block result and identify the missing larger context. Do not add geometry, pads, dummy fill, artificial nets or labels to a submission archive. The verified artifact, any diagnostic derivatives and the ultimate assembled die are distinct objects.
