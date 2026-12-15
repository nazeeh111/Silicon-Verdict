# External configuration study · selection before outcome inspection

Can a strategy selector trained on one synthesis and routing sweep transfer to other circuits? The downstream data are software reports on SKY130A. This is a retrospective analysis of previously public data. It is separate from the IHP macro trials, does not confirm their predictions and cannot count as testing on manufactured devices.

## Source boundary

Use only Md. Atair Rahman Alvi's [CSV in revision 8f9dcff6](https://github.com/a1vi/openlane-parameter-sweep/blob/8f9dcff6f497e24ee480142870df8c63d48b8761/results/sweep_results.csv). The author provides an [Apache 2.0 notice](https://github.com/a1vi/openlane-parameter-sweep/blob/8f9dcff6f497e24ee480142870df8c63d48b8761/LICENSE). Keep it with the data. Do not fill gaps from other versions. The [Mendeley record](https://doi.org/10.17632/x2yhzts4h3.1) describes a grid of 1,440 runs. That file was not acquired or compared with this CSV. The repository has a different number of rows. Git blob and SHA-256 identities are in frame.py.

Before allocating roles we checked the public abstracts and project metadata, the schema, row count, script, and first seven columns. No numerical response column or status from the CSV was examined for this split. Public availability and common authorship rule out an independent prospective claim.

## Units and roles

Hold design, requested clock period, utilization and density fixed. Compare AREA 0, 1, 2 and 3 within each block. Eight periods, five utilizations and three densities give 120 blocks per design. The [driver](https://github.com/a1vi/openlane-parameter-sweep/blob/8f9dcff6f497e24ee480142870df8c63d48b8761/scripts/sweep.py) sets those four controls. The source contains 1,053 records and 981 distinct tags. Preserve all indices and multiplicities.

* Development consists of ten SPM multiplier blocks per requested clock. Sort the 15 blocks by SHA-256 of the ASCII string `SV:skygrid:v1/` followed by the AREA 0 run tag. Use the first ten. The last five per clock form the locked 40-block within-design check. There is one row per tag.
* Primary transfer consists of all 102 PicoRV32 blocks represented once per strategy. No target-device fitting or threshold choice is allowed.
* Keep the 18 PicoRV32 blocks with two rows per strategy as a separate sensitivity test. Use the first instance of each tag in file order together, then the second. Also test adverse pairings without assuming they are independent replicates or that the order records a physical trial. Do not pick a better status after the fact.
* Report the five complete accelerator blocks separately. Keep one partial and 114 wholly absent blocks visible. Never infer a missing outcome from its neighbors. Exclude incomplete blocks from point comparisons and bound what remains unknown.

## Two locks

First publish this allocation and the input-only reader. After that, examine only the 320 development observations. Use them to check measurement support and specify endpoints, fixed baselines, models, absolute or relative losses, resource matching, abstentions, missing-data rules and sensitivity checks. Fit using only development labels. Commit that second plan and all decisions before scoring any held-out result. Record any failure of the procedure without changing the sample or redefining outcomes after scoring.

The official [OpenLane report code](https://github.com/The-OpenROAD-Project/OpenLane/blob/ff5509f65b17bfa4068d5336495ab1718987ff69/scripts/report/report.py#L528-L556) takes synthesis and signoff timing from different reports and can insert a missing-value sentinel. The study driver marks completion from a message in standard output. Flow completion alone is insufficient evidence of timing closure. Treat status, recorded timing, and physical validation as separate quantities.
