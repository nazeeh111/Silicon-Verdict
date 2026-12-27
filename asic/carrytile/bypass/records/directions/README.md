# Both directions of every arithmetic endpoint

[Registration](https://github.com/nazeeh111/Silicon-Verdict/blob/133c8425bd6ede216c2803023e68fa4d97a85108/asic/carrytile/bypass/directions.md) · [Clean run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52162469363) · [Unmodified returned ZIP](replies.zip) · [Review](review.json)

The four earlier 82% E layouts produced all **12,288** requested slots.
All 1,536 unsplit arithmetic scores and their endpoint directions replayed.
In every case the larger of the two directed periods equals the previous
score. The three nonzero setting comparisons cover 9,216 slots. No pin
path, transition, period or availability changed. Even the full raw reports
were identical across settings within a layout and corner. These are static
predictions with settled controls. This check cannot establish how quickly
the control becomes stable, the absence of a dynamic hazard, or the
timing of a physical part.

## Exact inputs and output

The nine files in [inputs](inputs/) are public design data. Each of four
netlists and each nominal SPEF matches its original main-run submission
archive byte for byte after XZ decompression. All four SDCs were identical.
The [original delivery records](../) bind the files, run IDs, methods,
placements and register maps. The clock constraint is 125 ns with 250 ps
uncertainty. The data path leaves the delay line after stage 112. Its
calibration taps continue through stage 140. The three standard-cell
library files are identified in [the library table](../../../../../characterization/cmos5l.json).
No PDK or tool binary is bundled.

The returned ZIP has one metadata file and one XZ file per layout and
corner. Metadata binds all commands, file hashes, tool identity and
56 report names. Within the decompressed stream, each distinct JSON
payload has a four-byte unsigned big-endian length. Read in sorted order
of the metadata report names, skipping digests already encountered.
The [decoder](../../directional.py) checks exact end of stream and
hashes every report. The [auditor](../../direction_audit.py) independently
checks the launch register, active edge, chain, isolation gate, final pin,
polarity, printed times and slack. The zlib-compressed ASCII table
[slots.csv.z](slots.csv.z) contains the lane, bit, carry, initial bit,
printed times in seconds, required period in femtoseconds and a digest
of all pin names and their transitions. An empty field would be missing.

## Replay

Run from the project root with Python 3.12 or later. The first two
commands are offline and require no timing executable.

~~~sh
python3 -Bu -m asic.carrytile.bypass.direction_audit
python3 -Bu -m unittest -v asic.carrytile.bypass.test_directional asic.carrytile.bypass.test_direction_audit
~~~

To repeat static timing, use an installed [instrumented OpenSTA](../../../../../characterization/exercise/instrument.py)
and the three digest-matching libraries. Use an empty destination. The
capture step copies only those libraries into the standard project cache,
refuses a conflict and has no network operation. The comparison accepts a
different binary build of the same version only when the reconstructed
table and checks agree exactly. The published binary digest remains fixed.

~~~sh
python3 -Bu -m asic.carrytile.bypass.directional --sta "$STA" --libraries "$PDK" --out build/fresh-directions
python3 -Bu -m asic.carrytile.bypass.direction_audit --reports build/fresh-directions
~~~

The optional manual `process-end-directions` stage in the existing clean
build uses the project's caches on public main. A missing cache stops it.
The archive at this path is sufficient for offline analysis even after
workflow storage expires. No device has been measured. **HOLD**.
