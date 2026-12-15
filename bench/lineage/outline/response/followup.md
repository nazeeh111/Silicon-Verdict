# Can the nominal archive be recovered by matching the resistance options?

The [first comparison](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49475512063) preserved all 5,974 fill rectangles. Fresh bare, repeat and filled SPEFs were byte-identical after deleting the timestamp. The archived network was different. Its resistance list had 11,854 rows against 11,747. Of 4,800 endpoint slacks reported by standalone OpenSTA, 1,193 differed between the two bare extractions. The largest printed difference was 10 ps. The unmodified JSON writer printed these quantities to four significant digits. In particular these numbers do not locate the true difference to a femtosecond.

We have since inspected the pinned [LibreLane extraction script](https://github.com/librelane/librelane/blob/ad205bb27222391ad14740d71046f26e6fab5535/librelane/scripts/openroad/rcx.tcl), Git blob 5df77acc35631e9de13ba48cf318527c6b4df545. Its driver uses the extraction rules setter and passes the LEF resistance option. The [configuration](https://github.com/librelane/librelane/blob/ad205bb27222391ad14740d71046f26e6fab5535/librelane/steps/openroad.py) enables via merging by default. The [actual resolved input](https://github.com/nazeeh111/Silicon-Verdict/blob/d83f5b3081ee45c0607888772619df4858dff4a2/submission/resolved.json) also sets RCX_MERGE_VIA_WIRE_RES to true. The previous trial used the deprecated direct rules argument with default extraction. The first attempt and all its conclusions remain separate. No output with the three settings below on these DEFs is known.

Re-run the [identical experiment](plan.md), including a bare repeat, changed geometry, scaled control and full timing check, three times. Change only the specified Tcl invocation. Use the same process-corner name and raw pins in all three. Do not tune any setting after inspection.

| Setting | Rules | Extra arguments | Purpose |
|---|---|---|---|
| setter | set_extraction_rules_file | none | Does the newer calling convention alone reproduce the first result? |
| lef | set_extraction_rules_file | -lef_res | Primary attempt to recover the original archive |
| via | set_extraction_rules_file | -lef_res -no_merge_via_res | Distinguish a change of via treatment |

Compare each fresh bare SPEF separately with the original archive and the previous bare trial. Require exact bytes apart from the timestamp for a reproduction. Compare all endpoint files and every pin order as well. Equal numbers of resistors or identical rounded slacks cannot establish equal networks. Report differences without claiming that one script reconstructs the complete original flow. Keep a separate qualified timing comparison only where the digital and geometry checks pass. No new stored-bit or layout selection enters the analysis.

If the archive and the filled extraction are identical apart from the timestamp at the primary setting, the original nominal calculations still refer to the same computational network. That would show only that this export cannot distinguish these two DEFs. It cannot adjudicate the different Magic result, validate floating metal, supply a qualified fill-aware delay measurement or change HOLD. Any equipment, order, approval or process-specific signoff remains external.
