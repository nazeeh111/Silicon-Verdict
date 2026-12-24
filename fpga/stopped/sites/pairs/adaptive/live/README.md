# Did each response actually choose the next input?

**All 10,318 simulated paths resolved the correct arithmetic class. Only 3,954 resolved one intervention label.** The strict one-edge comparison would have stopped 10,057 paths. This experiment continued after those stops solely to evaluate an adaptive diagnostic in simulation.

[Before testing](plan.md) · [Predictions](schedule.json) · [Simulator jobs](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51616411193) · [Checks and hashes](returns/drivers.json) · [How to run the controller](../README.md)

The [prediction commit](https://github.com/nazeeh111/Silicon-Verdict/commit/06e278714592e3d0f6ddf26c62c082fefbd372e3) preceded the [implementation used for the six acquisitions](https://github.com/nazeeh111/Silicon-Verdict/commit/c3afbe221f89fff1fe93c7f0f615d1f606a34732). Both layouts are development data. Each label has one clean path in each policy. Every possible single loss along that clean path generates a separate run. The number of loss paths therefore depends on the policy. No frequencies or device error rates are estimated.

## What the two decisions mean

Each fresh simulator process accepts a new input over standard input. The [policy](engine.py) sees an eight-byte response or the loss flag. It does not receive the layout, intervention, path length, expected answer or later loss positions. The monitor withholds one arithmetic answer **after** transmission in a loss run. The serial record retains those bytes. A broken physical connection would be a hardware stop.

| Policy | Channel | Paths | Probes | Single label | First stop on arithmetic | First stop on control | Probes after first stop |
|---|---|---:|---:|---:|---:|---:|---:|
| Minimum sum | Clean | 1,724 | 3,449 | 601 | 1,495 | 200 | 1,569 |
| Early healthy | Clean | 1,724 | 3,421 | 601 | 1,495 | 200 | 1,582 |
| Minimum sum | One loss | 3,449 | 11,758 | 1,374 | 3,124 | 209 | 7,531 |
| Early healthy | One loss | 3,421 | 11,540 | 1,378 | 3,128 | 206 | 7,595 |

**Arithmetic diagnosis.** Within each known image, a class includes all labels agreeing on the eight arithmetic outputs at every one of 65,536 inputs. The acquisition paths were chosen without image information. The final check uses the known image. For each path the independent reader filters all eligible labels directly by the recorded, visible words and requires exactly the true full-domain equivalence class. It also verifies every projected byte against the forecast, including both auxiliary echoes and every suppressed answer.

**Strict comparison.** The firmware reads 16 payload bytes. The first rejection in the table is a control fault if any non-arithmetic field differs, even if arithmetic also differs. Otherwise it is an arithmetic fault. Of 30,168 probes, 11,891 would have occurred through the first rejection or successful end. The other 18,277 are hypothetical continuations. Each probe here uses **one** arithmetic edge. These are different checks from the [complete slow sequence](../remap/edges/plan.md).

The strict rule accepted all probes on 261 paths including 243 nonzero-label paths. Every accepted path was in the healthy arithmetic class. On 27 other paths healthy-equivalent arithmetic still failed a control. The pairs were (17, 41) on the first image and (34, 36), (34, 37) on the exchanged image. There were 1,062 unanimous wrong words in the full record. Each had a failed non-arithmetic field. The [previous hand-selected cases](../../wire.md) with unanimous errors and clean echoes used a different input selection. Repeated labels, paths and common prefixes preclude interpreting either fraction as a fault probability.

## Reproduce or inspect the returns

The six [archives](returns/) each store a receipt, all request and reply bytes, the original simulator output and process boundaries. Each received a separate public job. Reassembly from the job logs checked all chunks and the complete digest. The [checker](drivers.py) requires the original job digest for archival attribution. Three builds of a given image shared one compiled-test hash. Compiler log hashes varied.

```sh
p=fpga.stopped.sites.pairs.adaptive.live
mkdir -p build/feedback-export
python3 -Bu -m "$p.drivers" --export build/feedback-export/paths.csv
python3 -Bu -m "$p.packet" fpga/stopped/sites/pairs/adaptive/live/returns/four-2.xz --export build/feedback-export/first-2
python3 -Bu -m unittest -v "$p.test_live" "$p.test_returns"
```

Use fresh output paths. The exported table has 10,318 rows plus a header and SHA-256 `c99795e4b018b9e265016c5f58647c51a63bdb0e8fcdffeaaf1989416784939b`. The six jobs contain 241,344 request/reply pairs, 8,929,728 wire bytes and 301,680 projected bytes. The CSV reports the first strict rejection, including one at a diagnostically erased probe. It also reports when the class would already have been resolved on that same prefix if the layout were known earlier. This latter count does not reoptimize the tree.

For a new acquisition use the existing manual `livepins` workflow or run the following once per layout and part on a host with the [pinned tools](../../../../../../scripts/ci-toolchain.sh). New timing trailers may change the compressed archive. Compare raw wire bytes using `cmp`, leaving historical archives intact.

```sh
python3 -Bu -m "$p.run" four 2 build/repeated-first-2
python3 -Bu -m "$p.packet" build/repeated-first-2
cmp build/feedback-export/first-2/pins.bin build/repeated-first-2/pins.bin
```
