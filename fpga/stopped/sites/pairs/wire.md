# Checking every error missed by two echoes

[Protocol](wire-plan.md) · [Exact selection](wire-inputs.csv) · [Independent reader](wire_check.py) · [First local recording](wire-first.txt)

The [frozen CSV](https://github.com/nazeeh111/Silicon-Verdict/commit/463f686bd4b560bc626c0f6eff775f5b2265582c) comes from a completed logical experiment. It holds the predicted bytes before serial scoring. The earlier results deliberately select errors. This study asks whether the simulated controller and driver can distinguish them. It supplies no estimate of field failure rates.

## Recorded result

**All 3,718 selected errors passed the non-arithmetic controls.** Each returned eight identical wrong bytes at the simulated serial interface. The driver's full comparison reported all eight changed addresses every time. The strict preflight rejected all 3,718. Every ten-byte forecast agreed with the digital stream, including the 66 controls.

| Decoded configuration | Gate pairs | Different inputs among challenges | Selected errors | Controls | Independent processes | Bytes |
|---|---:|---:|---:|---:|---:|---:|
| [Original](serial/four.json) | 12 | 768 | 1,542 | 36 | 54 | 467,088 |
| [Exchanged](serial/exchange4.json) | 10 | 832 | 2,176 | 30 | 48 | 652,976 |

A process restarts the simulated controller. Inputs can recur under several pairs and the two configurations implement the same specification. Each pair contributes three controls on its first selected input. With neither inversion, all 22 controls were clean. The 44 single inversions each caused a flagged arithmetic discrepancy. None of those 44 produced eight equal wrong outputs. No input or process was removed. Both planted interface faults were caught in all 102 processes. These results test the logical transfer and the driver. They cannot give a probability of failure or establish what a physical fault would do.

### Open the original bytes

The [first Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50705253901) produced both archives. Its public annotations truncated long lines after 4,096 characters. The reader rejected those fragments. The [second job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51586525789) read the original two ZIPs, pinned by [ID, size and digest](wire_restore.py). It checked the complete file lists and each process, independently replayed the driver and returned the same packages in 7 and 9 shorter records. This recovery is a copy check, with no new simulated shots.

[Original compressed data](serial/four.z) · [Exchanged compressed data](serial/exchange4.z) · [Reader](wire_record.py) · [Experiment](https://nazeeh111.github.io/Silicon-Verdict/two-faults/)

```sh
python3 -Bu -m fpga.stopped.sites.pairs.wire_record --export build/serial-return
python3 -Bu -m unittest -v fpga.stopped.sites.pairs.test_record
```

The first command reconstructs 30,272 sent and received frame pairs from 1,120,064 bytes. It writes the two streams, every original process log, their receipts and both reports. The standalone checker runs again in isolated Python. Use a fresh directory. These files remain usable offline after the workflow artifacts expire. For an additional origin check while available, add `--fetch` with GitHub CLI read access. After acquiring a new pair below, add `--local build/paired-serial` to compare all frames. A different compiler log or runtime stamp is expected.

### Repeated from a clean checkout

A [fresh Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/51592013744) at [8a52b5a9](https://github.com/nazeeh111/Silicon-Verdict/commit/8a52b5a9a666d0bc77ae22bab8c428a117583a94) compiled and exercised both controllers again. The [original image](repetitions/four.z) returned the same 467,088 bytes and the [exchange](repetitions/exchange4.z) the same 652,976. All 102 process logs differ because they retain their own run statistics. The checker compares the stimulus, transaction boundaries, program, tools, exit status and every wire byte across both runs. It reconstructs each set of logs against its own receipts. The two Verilator and compiled test digests match across runs for each image. The compiler logs differ.

This is deterministic repeatability on the same simulator. There are still 3,718 selected challenges and 66 controls. The table counts them once. Neither the ZIP recovery nor the second run adds independent failure observations.

```sh
p=fpga.stopped.sites.pairs
python3 -Bu -m "$p.wire_record" --export build/linux-first --repeat-export build/linux-second
for m in four exchange4
do
    cmp "build/linux-first/$m/pins.bin" "build/linux-second/$m/pins.bin"
    cmp "build/linux-first/$m/score.json" "build/linux-second/$m/score.json"
done
```

Both compressed sets and all scores are checked by default. The optional `--fetch` compares job identities and the complete annotation payloads of the recovery and fresh run while GitHub retains the data. The digest pins identify these particular runs. A locally recompiled simulation can have different receipts and is compared with `--local` separately.

### Interrupted local acquisition

Check the terminal and simulator log before resuming. If an interrupted process has no exit receipt, restart that entire process in a fresh directory. Leave the original directory in place. This procedure checks the completed prefix against its input files, process controls and receipts. It recompiles from the repository, requires the same tool and executable digests, and never runs the old executable. A recorded process failure or a gap followed by more data blocks continuation. Keep failed attempts for review. Results from the original runs on GitHub are available independently.

```sh
p=fpga.stopped.sites.pairs
python3 -B -m unittest -v "$p.test_resume"
python3 -Bu -m "$p.continue_wire" four build/previous/four build/continued/four
python3 -Bu -m "$p.continue_wire" four build/continued/four --verify
python3 -Bu -m "$p.wire_report" four build/continued/four
```

Use the second and third commands only after a genuine interruption. The wire log may include processes from both compilations. The continuation file records the boundaries and the digest of each interrupted fragment. Retain that file and both build receipts separately from any portable representation. Resuming is a way to finish one experiment. It adds no independent replication.

### Continued local runs

The continued macOS simulation finished for both images on December 24, 2026. The [original recording](repetitions/continued/four.z) and [exchange recording](repetitions/continued/exchange4.z) reproduce all 1,120,064 simulated serial bytes from both Linux runs. These are repeated digital checks on the same finite inputs. Keep the population and its reported rates unchanged.

| Configuration | Completed processes | Retained from first interruption | Completely rerun | Wire bytes | Frames in discarded first fragment |
|---|---:|---:|---:|---:|---:|
| [Original](repetitions/continued/four.json) | 54 | 14 | 40 | 467,088 | 683 |
| [Exchange](repetitions/continued/exchange4.json) | 48 | 10 | 38 | 652,976 | 544 |

The two retained prefixes contain 232,360 validated bytes. Each image was compiled again. The new executable matched the earlier binary digest. Every recomputed process started in reset. An independent interrupted attempt contributed no bytes. Its discarded final fragments held 689 and 700 frames. The [reader](local_record.py) re-creates each text fragment from the corresponding complete response log and requires the original fragment digest. It also checks all process boundaries, the build records, the continuation chain and the decoded output against both Linux archives.

```sh
python3 -Bu -m fpga.stopped.sites.pairs.local_record
```

See the separate [adaptive diagnostic](adaptive/) for the cost of choosing another input after a full response or an erasure. These earlier fixed serial runs did not choose inputs adaptively.

### First case

The first trace comes from the original image with both primitive outputs 8 and 13 inverted for the capture edge. A and Q are both 40. At the eight arithmetic addresses the controller returned eight copies of 40 instead of the expected 48. The echoes are 40 and 215. The packet, edge counters, status and other controls pass. Unanimity alone would accept a wrong arithmetic result. The driver reports eight changed bytes. Its strict preflight rejects the response. The two planted control faults were caught in this run. This is one digital counterexample. The table above includes both configurations and the declared controls.

### Reproduce

Work at the repository root with Python 3.12. The controls and reconstruction of the input list require only the standard library. To repeat the acquisition use the [pinned Verilator](simulate.py) or select `pairedwire` in the manual [controller workflow](../../../../.github/workflows/carrier27.yml). Use an empty output path. Keep every failed attempt.

```sh
p=fpga.stopped.sites.pairs
python3 -Bu -m "$p.cohort"
python3 -Bu -m unittest -v "$p.test_wire"
for mode in four exchange4
do
    root="build/paired-serial/$mode"
    python3 -Bu -m "$p.wire" "$mode" "$root"
    python3 -Bu -m "$p.wire_report" "$mode" "$root"
    python3 -IB fpga/stopped/sites/pairs/wire_check.py "$mode" "$root/pins.bin" --report "$root/score.json"
    python3 -Bu -m "$p.wire_delivery" "$mode" "$root"
done
```

Each run starts with a fresh serial controller. The four commands reset the arithmetic registers, broadcast Q, arm the bank and capture using A. Each command requires two 8-byte requests with a 29-byte response to each, totalling 296 bytes per transaction. The CSV tag advances once per transaction and restarts at zero on a fresh process. Records use the first and second columns of site settings to select the active inversions. The left and right columns always name the parent pair. The ten predicted bytes are addresses 6 through 13 followed by 0 and 5.

The simulation checks start and stop bits, responses outside the endpoint, LEDs, an unsolicited edge and 17 reset edges. The separate reader reconstructs every command, activity witness, checksum, intermediate load and control. It never imports the compiler, driver or simulator. The driver also consumes the byte stream without a device. A rejected response retains its place in the comparison. If an active control is wrong the diagnostic reader continues through the saved stream only. It never directs another pulse at a board.

For compact transport, arrange byte 0 of every transaction first, byte 1 next and so on through byte 295. The compressed package also stores the simulator trailers, receipt and score digest. The reader reverses this permutation, reconstructs the text logs and checks every original digest. The optional workflow records carry digital inputs and outputs only.
