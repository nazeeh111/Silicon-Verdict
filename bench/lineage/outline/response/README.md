# Which extraction setting reproduces the archived network?

**The LEF resistance option reproduces the archived nominal network. This extractor and export do not resolve the effect of added fill on this layout.** These are comparisons of computed networks. The fabrication decision remains **HOLD**.

[Initial protocol](plan.md) · [Initial run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49475512063) · [Raw reports](https://github.com/nazeeh111/Silicon-Verdict/tree/35bc1649b99ad889de4b263e8959dca8ec664736/audit/openrcx/reports) · [Follow-up plan](followup.md) · [Follow-up run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49477932378) · [Raw follow-up](https://github.com/nazeeh111/Silicon-Verdict/tree/9ea306f6c7a21edd69e6bce9ee5b6a5b89f9c543/audit/openrcx/reports)

## Do the original clocks still work?

The [separate timing check](outcome.md) holds each selected clock fixed. Both unscaled models admit all six choices. The Stored input loses its entire usable interval at the fast corner under the scaled control. The four-digit and nine-digit reports disagree beyond printing precision on 128 held-command slacks.

## What changed

The first attempt used the deprecated rules argument with default resistance options. The follow-up was specified after inspecting that mismatch and the [driver used by LibreLane](https://github.com/librelane/librelane/blob/ad205bb27222391ad14740d71046f26e6fab5535/librelane/scripts/openroad/rcx.tcl). It changed the rules interface, then enabled LEF resistance, then also disabled via merging. All four settings were evaluated on the same 2×2 Johnson subtraction layout. Each one reads back all 5,974 fill rectangles over four layers (M2, M3, M4 and TM1), with the same non-fill DEF. The original GDS remains unchanged.

| Treatment | Resistance rows | Bare match | Changed slacks against original | Changed limiting pin sequences against original | Changed slacks under scaling | Changed pin sequences under scaling |
|---|---:|---|---:|---:|---:|---:|
| Direct rules argument | 11,747 | First trial | 1,193 | 0 | 4,752 | 111 |
| Rules setter | 11,747 | First trial | 1,193 | 0 | 4,752 | 111 |
| Setter with -lef_res | 11,854 | Original archive | 0 | 0 | 4,752 | 112 |
| Above plus -no_merge_via_res | 11,854 | Original archive | 0 | 0 | 4,752 | 112 |

Here a match requires equality of SPEF bytes with only the timestamp removed. We also check every full path report and diagnostic against its matched reference. Bare, bare repeat and filled results coincide within every row. Disabling via merging produces the same result here. The experiment does not isolate a general rule for other layouts, versions, corners or extraction settings.

Each comparison covers 4,800 endpoints from 400 registers × setup and hold × unrestricted and held controls × three libraries. An endpoint appears repeatedly. Five networks per treatment give 96,000 checks, including 24,000 in the first study. The four-significant-digit JSON writer limits interpretation. The largest printed difference between the two bare networks is 10 ps. No sign changes occur. In the pipeline control, increasing all printed R and C entries by a factor of 1.25 moves slacks by up to 290 ps. This control checks sensitivity downstream of extraction. It cannot demonstrate that OpenRCX models floating fill.

The [separate Magic extraction](../capacitance.md) sees a change. The [terminal calculation](../ports/) depends on electrical boundary conditions. A passing stream check and an insensitive extraction do not qualify post-fill timing. Require an accepted fill representation, a process-approved extraction, timing and electrical checks on the actual final geometry, and shuttle integration review.

## Replay

~~~sh
python3 -m bench.lineage.outline.response.followup
python3 -m unittest bench.lineage.outline.response.test_response bench.lineage.outline.response.test_followup -v
python3 -m bench.lineage.outline.response.followup --fetch
python3 -m bench.lineage.outline.response.followup --raw
~~~

The first command checks the retained digests, settings and paired reports. The third reads the public evidence and reconstitutes both selections and every endpoint, using the original manufacturing inputs. The last repeats that audit offline with the pinned Git objects available. To run the extraction itself from a fresh checkout use `bash bench/lineage/outline/response/run.sh` or `bash bench/lineage/outline/response/run.sh resistance` in separate clean directories with Python, Git, network access and Docker. The extraction image is pinned and runs disconnected. No step submits a design.
