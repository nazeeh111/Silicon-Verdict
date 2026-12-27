# Raw simulated replies

These are the four unmodified GitHub Actions ZIPs from
[the published simulation revision](https://github.com/nazeeh111/Silicon-Verdict/commit/7385a370976386c4177002c293b8e5119f226115).
They contain **no hardware measurements**. Each job ran from a separate
checkout on Linux. The [reader](../../public_replay.py) pins the archive
size, digest, run ID and artifact ID. It opens named members in memory
and compares the exact binary streams with independently generated replies.

| Archive | Clean run | Scope | Reply bytes |
|---|---|---|---:|
| [six.zip](six.zip) | [52139964706](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52139964706) | Six issued D layouts, including diagnostic overrides | 9,917,748 |
| [transfer.zip](transfer.zip) | [52139930657](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52139930657) | Two additional D placements, including diagnostic overrides | 3,276,396 |
| [matched.zip](matched.zip) | [52139863641](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52139863641) | Matched E RTL and mapped cells | 3,919,104 |
| [fpga.zip](fpga.zip) | [52139702111](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52139702111) | Six FPGA transport models | 3,198,312 |

Across the four files, 20,311,560 counts bytes returned by simulated
interfaces. It excludes internal probes, commands and file overhead.
Repeated inputs and repeated simulations count again. Byte count is a
replay check, never a sample count for statistical inference.

## What was tested

* Every routed D layout receives 13,648 two-edge transactions. The two
  archives also retain 12,984 pairs of forced register values and
  173,438,784 internal probe bits. The first number counts distinct
  overrides within the tested menus. Those interventions deliberately
  create incorrect readouts. They do not model a physical failure rate.
* Both E implementations exercise 4,536 eligible inherited target pairs
  with four commands per target. A command returns 108 bytes. The
  [eligibility rule](../../../../asic/carrytile/bypass/plan.md) excludes
  216 comparisons. There is no inference of a timing limit from these
  functional scans.
* The FPGA models return 81,888 session replies and 120 replies from
  serial-pin simulations. Pin tests split equally between RTL and logic
  decoded from the image. Every reply is 39 bytes. A separate Mac
  simulation returned the same 3,198,312 bytes. See the
  [register mapping](../../../../fpga/carrytile/joint.md) for differences
  between the four-edge FPGA controller and the two-edge ASIC procedure.

## Replay from the repository root

The first two commands work offline on a clean checkout. Full replay
of the mapped E case also needs the pinned cell libraries. Use the
existing project-local cache or provision those libraries separately.

~~~sh
python3 -Bu -m bench.carrytile.public_replay
python3 -B -m unittest -v bench.carrytile.test_public_replay
python3 -Bu -m bench.carrytile.public_replay --full
~~~

For one archive add `--group fpga`, `--group matched`, `--group six`
or `--group transfer`. For a second independent result, run the
corresponding [simulation](../../responses.py) with the project toolchain
and a new, empty output directory. The corresponding manual workflow
stages are named `tile-waves-` followed by the group. The example below
requires Icarus and IceStorm and opens no serial device.

~~~sh
python3 -Bu -m fpga.carrytile.joint_sim build/new-uart
python3 -Bu -m bench.carrytile.public_replay --group fpga --full --compare build/new-uart
~~~

The archive members ending in `.z.bin` hold one zlib stream each. The
paired register scans, probe masks, raw UART replies and fault injections
retain separate names. The corresponding JSON files bind the tool,
command, source data and response hashes. All four groups remain on
**HOLD** for hardware and fabrication.
