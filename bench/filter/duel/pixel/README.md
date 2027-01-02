# When the direct expression wins

A two-pixel blend tests the handoff between the two command-line tools. The output is the nearest integer to (3u + 5v) / 8, breaking half ties upward. Each pixel is unsigned with eight bits. The direct weighted sum competes with two signed corrections and a split into low and high input bits. This is an integration test written after the study. It contributes no rows to the paper.

Run `python3 -IB bench/filter/duel/pixel/replay.py` from the repository root. With Icarus and vvp installed it checks each source against the independently rounded result on all 65,536 input pairs. The Python checks reject the [incomplete export](selection.json), import the [twelve modeled placements](complete.json) and verify eleven decisions including both loss allowances. The placement tool independently verified the source and mapped logic during the original run.

| Expression | Longest nominal period in ps |
|---|---:|
| Weighted | 16,804 |
| FromLeft | 21,770 |
| FromRight | 22,431 |
| Split | 22,762 |

The weighted sum needed six placements for its first certificate. The other six preserved the decision. Even at the largest allowed wire factor, 1.212, its modeled period stays 581.844 ps below the smallest rival period at factor 0.792. No comparison is necessary **if those intervals hold**. This does not establish hardware performance.

For fresh maps and routes use the [placement environment](../../stress/usage.md) and the same ordered files. The second command checks the original run identity. If a different tool version changes it, preserve the new run separately.

~~~sh
d=bench/filter/duel/pixel
python3 -IB bench/filter/stress/timing.py solve build/pixels "$d/Weighted.sv" "$d/FromLeft.sv" "$d/FromRight.sv" "$d/Split.sv" --seeds 11,43,71
python3 -IB bench/filter/stress/timing.py check build/pixels --expect acc9f31d493143940c05d41669ef5ecccfeb3a20ed771bf332eecc7089de6537
python3 -IB bench/filter/stress/timing.py audit build/pixels --expect acc9f31d493143940c05d41669ef5ecccfeb3a20ed771bf332eecc7089de6537
~~~
