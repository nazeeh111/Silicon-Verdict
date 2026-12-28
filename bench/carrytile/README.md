# When a correct answer hides a missing clock

In 70 of 792 input settings a reader can see the correct value in both arithmetic lanes even if the clock never starts. In all 792 a third pulse under the capture command escapes a check of both results and the done flag. **Read the extra-edge count and the status. Record the waveform separately.**

These are deterministic functional simulations of six [one-tile designs](../../asic/carrytile/). The [test plan](plan.md) was [committed before running these histories](https://github.com/nazeeh111/Silicon-Verdict/commit/023726483494802dc839f46e16837114e28b1bc6). No board or silicon measurements have been made in this study. Fabrication remains on hold.

[What a shared pulse can establish](common_pulse/) · In an illustrative timing model, the minimum is 18 settings using simultaneous outcomes and 36 using separated brackets on the same 33 cases. The distinction relies on an exact common period. A 1 fs lane perturbation removes the extra sign in a synthetic example. Keep the primary measurement gates and hardware hold.

The [matched operand exchange](preload/) keeps the same output transitions and timing classes while changing the preload. The two headline inputs now differ from their correct outputs in at least three bits per byte. Across the full panel, a simple alternating mask reaches the same six unavoidable whole-word matches under those constraints.

The [retained-bit study](targets/) shows why a changed byte can still hide an unchanged timing target. An exact operand selection exposes 620 of 720 distinct input and bit combinations while preserving those byte guarantees. The six routed simulations include 25,920 single-bit injections. [Rehearse a matched comparison](measurement.md#compare-three-preloads-on-the-same-device) with all three input choices and a continuous clock recording.

The [E matched experiment](selector.md) tests both lane polarities and the enable mapping before scoring a timing prediction. It keeps an unfiltered reference sample and a separate paired sweep. The [simulated response archives](records/replays/) can be replayed without equipment.

## Replay an ambiguous case

Run at the repository root with Python 3.12 or newer. This check needs no download, simulator or serial port.

```sh
python3 -B -m bench.carrytile.proof --index 253
python3 -B -m bench.carrytile.proof --index 261
python3 -B -m firmware.tile_capture --index 253 --history interrupted
```

For trial 253, A is zero and Q is 7FFFFFFF. For 261 the starting Q is FFFFFFFF. In each, the carry falls from one to zero, so both words end exactly where they started. These are the two typical-corner examples in Table 5 of the [preprint](../../output/pdf/silicon-verdict.pdf). The examples still exercise a transition at the adder input. The final stored value alone cannot say whether capture happened.

| History | Events after arming | Count, status in hex | Matches both expected words | Also done | Also count zero |
|---|---|---|---:|---:|---:|
| Omitted | None | 00 D1 | 70 | 0 | 0 |
| Short | C1 | 00 D2 | 70 | 0 | 0 |
| Complete | C1 C1 | 00 D4 | 792 | 792 | 792 |
| Long | C1 C1 C1 | 01 D4 | 792 | 792 | 0 |
| Interrupted | C1 then 00 | 00 D8 | 70 | 0 | 0 |

Every column to the right adds a condition. Each denominator is the same 792 settings within one design. Of the 396 addition cases, 66 leave both words unchanged. Of the 396 bypass cases, four do so (indices 2, 7, 259 and 262). The input set deliberately overrepresents long carry chains and includes held controls. These fractions describe the stimulus set. They do not estimate the incidence of clock faults or the probability of a random input hiding one.

All 27 single-byte tests failed to separate the five histories. Among the 351 fixed pairs only addresses 19 and 1A in hexadecimal worked on all inputs. At index 0 an omitted launch and a single pulse give identical bytes except for status. At that same index a complete and a long burst differ only in the count. These two collisions force both bytes. [The results](records/findings.json) include a witness for every failed single, all working pairs and the matching indices.

## What the checker compares

The [firmware](../../firmware/tile_capture.py) specifies reset through three rising edges, four byte loads for each operand, a carry load and two arms. With the clock stopped low the [bench](stopped.sv) reads 00 through 1A and back. It executes a burst and repeats both scans. It checks bidirectional drives and enables twice per step. The 125 ns functional test period gives no supported operating limit. No delays are annotated.

A [separate decoder](read.py) reconstructs operands bit by bit from the trial index, checks 108 bytes per history and compares every post-burst bank. It imports neither the driver nor the ASIC modules. [A second calculation](proof.py) projects the actual bytes for each candidate address set and checks the witnesses. The [fault controls](test_stopped.py) inject missing or reordered histories, one-bit faults and agreeing wrong values on both scans.

One run per pair covers both lane assignments, each simulated as Boolean RTL, RTL with the IHP cells and the archived routed gates. Each model returns 3,960 records from 61,776 pulses and 427,680 reads. All 18 files were compared byte by byte before storing a [single lossless copy](records/banks.bin.gz). The six simulation descriptions include program, test, circuit, library and tool log digests. The original files remain in the three public archives.

| Pair | Clean Linux run | Raw files at the evidence commit |
|---|---|---|
| Direct and Neural | [50696724883](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50696724883) | [Both orders](https://github.com/nazeeh111/Silicon-Verdict/tree/c2111605bc68f63ee064f34107b0a6395e782a3f/audit/carryline-reports) |
| Neural and Skip 8 | [50696732165](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50696732165) | [Both orders](https://github.com/nazeeh111/Silicon-Verdict/tree/ead95abf65b58077415d52ec556cfceaf3489fd2/audit/carryline-reports) |
| Direct and Skip 8 | [50696737408](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50696737408) | [Both orders](https://github.com/nazeeh111/Silicon-Verdict/tree/c05938dfd12951148fc1c1c227f46d1f944b9d46/audit/carryline-reports) |

To inspect the original stream, decompress once. The offset for zero-based trial `i` and history `h` in table order is `540*i + 108*h`. Successive 27-byte blocks are pre-forward, pre-reverse, post-forward and post-reverse.

```sh
sample=$(mktemp)
gzip -dc bench/carrytile/records/banks.bin.gz > "$sample"
python3 -IB bench/carrytile/read.py "$sample"
```

For source-level verification, use a full Git checkout and the repository toolchain. Fetching retrieves the pinned cell libraries and the public evidence for these layouts. Simulation writes only into a new directory. Replace `carrytile` with `carryrace` or `carrybase` for the other comparisons and choose a fresh output path each time.

```sh
python3 -B -m unittest -v bench.carrytile.test_stopped
python3 -B -m bench.carrytile.recover --fetch
python3 -B -m bench.carrytile.simulate carrytile --fetch --out build/stopped-carrytile
```

The earlier [FPGA protocol](../../fpga/carrytile/) uses **four** C1 edges, reads 19 addresses and expects an extra count of two. Its transcripts cannot be substituted here. This stopped protocol fixes the command and token at C1 and AD on launch and capture. An event at a different command, a short pulse, clock skew or a control path violation can invalidate the inference. Any physical use needs a separately reviewed device, approval, clock witness and pretest freeze.

## An extra edge the entire register file cannot see

We then [specified a symbolic follow-up](symbolic-plan.md) after examining the first five histories. An extra edge with a read address held leaves all 142 state bits unchanged immediately after arming or immediately after capture. The same edge between the launch and capture invalidates the transaction. This holds for all 27 read addresses on all six routed networks under the ideal two-state clock and the prescribed protocol. A lab must record the received clock continuously through the scans. Neither a done flag nor the whole bank can count these edges.

The [bounded proof](symbolic.py) starts with arbitrary values of all 142 registers, applies reset and the fixed preload order and propagates all 67 stimulus bits through the gate graph using reduced ordered binary decision diagrams. It compares all internal state bits and readout bytes against separate arithmetic and control formulas. An omitted capture is invisible to both result words exactly when A plus the final carry is zero modulo 2³² in addition, or Q equals the final broadcast word in bypass. For each fixed control choice exactly one of the two words is fixed by that condition. Under independent uniform operands the fraction is 2⁻³². This does not describe the frequency of physical clock faults.

An [independent Icarus check](edges.py) used eight concrete settings with 81 injected read-edge locations and five controls each. It compared 688 histories and 74,304 observed bytes per layout. The [Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50698284622) includes four register mutations, all detected. The [raw observations](https://github.com/nazeeh111/Silicon-Verdict/tree/4e46e6b41cc69074fd080fc70b9534a9a49cb074/audit/carryline-reports) are distinct from the earlier five-history files.

~~~sh
python3 -B -m bench.carrytile.injections
python3 -B -m bench.carrytile.injections --fetch
python3 -B -m bench.carrytile.symbolic --fetch
python3 -B -m unittest -v bench.carrytile.test_symbolic bench.carrytile.gate_controls
~~~

The counting and pulse-stream controls run offline in a clean source checkout. The [four gate mutations](gate_controls.py) require the pinned library and the routed netlist fetched by the symbolic proof command. Both the library job in the [checkout workflow](../../.github/workflows/checkout.yml) and the dedicated proof job run these controls explicitly.

The first check uses the compact retained files. The following checks require network access for evidence and cell models. The [measurement protocol](measurement.md) includes a synthetic, hardware-free rehearsal and a reader for future mixed-signal traces.
