# Test what the instrument actually sees

Use this kit to replay four simulated iCEBreaker controllers alongside
four routed IHP gate models. The physical status is **HOLD**. The FPGA
controllers implement the serial protocol and the logic. Their delay
lines do not reproduce the timing of manufactured chips. No programming,
fabrication or operating authorization accompanies these files.

## Start offline

Use Python 3.12 on a POSIX host with no extra packages. From this folder,
first check the archive against the externally supplied SHA-256 digest.
Check the extracted files and run the demonstrations.

~~~sh
shasum -a 256 -c SHA256SUMS
python3 -B -m fpga.dualpol.report
python3 -B -m fpga.dualpol.bench demo carrytile-tagged
python3 -B -m fpga.dualpol.bench demo carrytile-matched
python3 -B -m unittest -v fpga.dualpol.test_bench
~~~

The first response for setting 9F should have a zero first word on the
tagged controller and eight hexadecimal Fs on the matched one.
Both last status bytes are E4. The ten demonstration rows per image
came from decoded pin simulation, including a reset retry. The tests
play the longer session transcripts over virtual serial ports. The
detector must stop on stale input, an incomplete or extra reply, or
an incorrect bank with a valid checksum.

The [launch study](fpga/dualpol/launch.md) explains why all 9,660
functional ASIC register banks can agree while a reference path fails
a stricter test. The report includes 9,636 simulated FPGA sessions.
Recounting observations and checking deposited timing witnesses works
offline. Add `--details` to list each unresolved register. The 142
registers use the shared physical design's indices. The lane words
are 0–31 and 32–63. The smaller bank skips 64–255. Input A, carry and
previous carry occupy 256–289, settings 290–297, taps 298–313, token
and extra count 314–329, and the four control flags 330–333.

Rebuilding the netlists, re-extracting the paths, and recomputing the
timing bounds require a [full checkout](https://github.com/nazeeh111/Silicon-Verdict/tree/7ab44838f84b7c803da0a6b2bb62ec4045e333bf/fpga/dualpol).
The six commands at the end of the launch study apply to that checkout.
The archived compressed JSON and original inputs are pinned by digest.
Do not transfer clock estimates between builds.

## Prepare an independent observation

A lab can freeze a prediction without a device. Choose a public pseudonym
for each physical board. Keep a separate private record of its serial
number, board revision, operator, oscillator check, voltage, temperature,
instrumentation, reset observation, original firmware and tested rollback
method. The kit intentionally has no board identifier database.

~~~sh
python3 -B -m fpga.dualpol.bench plan carrytile-matched before.json --board lab01
~~~

Preserve the reported plan hash and image hash outside the acquisition
directory before testing. A later evidence claim needs an independent
timestamp. The commands refuse to replace existing plans and logs.
An intact hash alone cannot establish when a forecast was made.

The target is the [v1.0e iCEBreaker](https://github.com/icebreaker-fpga/icebreaker/blob/7ac3d6c14d49333f3d588c4c2785ff4d2ee8614a/hardware/v1.0e/icebreaker-sch.pdf),
UP5K SG48 with the on-board 12 MHz oscillator and on-board USB UART.
Use the [published six-pin mapping](fpga/offset/offset.pcf).
Only after lab authorization, device and voltage checks, a rollback plan
and confirmation of the exact selected image, the lab may use its own
programming procedure. No programming command is provided here. The
Linux images are under `fpga/dualpol/records/LAYOUT/controller.bin`.

| Layout key | ID | Lane order |
|---|---|---|
| carrytile-tagged | E8 | Direct, Neural |
| carrytile-matched | E9 | Direct, Neural |
| carryfliptile-tagged | EA | Neural, Direct |
| carryfliptile-matched | EB | Neural, Direct |

For a supervised session on a verified, already configured board, use an
idle dedicated UART. Substitute the saved 64-character plan digest and
the operator-verified serial path. Only the capture command opens a port.

~~~sh
python3 -B -m fpga.dualpol.bench capture before.json raw.jsonl --sha256 "$PLAN_SHA" --port "$PORT"
python3 -B -m fpga.dualpol.bench review before.json raw.jsonl --sha256 "$PLAN_SHA" --source operator
~~~

UART uses 115200 baud and 8N1. Never transmit a second request before a
complete response. If the first diagnostic, CRC, length, frame ID, pins,
supply or clock are suspect, stop and preserve raw bytes. No silent
retry or splicing is allowed. Mark an unexpected truncation incomplete.
The host waits for a reply and logs the bytes it receives, including a
possible 40th byte during its guard interval. It cannot establish that
the device never sent anything later.

The review identifies operator-declared FPGA traffic. A loopback or
simulation does not qualify as an observation. A complete match does
not authenticate the device, prove a timing limit, measure energy,
or demonstrate ASIC behavior. Report failed and partial runs separately.
For public replication use the [independent-lab issue](https://github.com/nazeeh111/Silicon-Verdict/issues/1)
after local review. Share only material you have permission to release.
