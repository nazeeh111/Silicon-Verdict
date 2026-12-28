# Which controller answered?

Two probes distinguish the four archived simulations using the two returned
words alone. A third checks whether the carry stays low. **Hardware remains
on HOLD.** This offline test opens no port and writes no files.

Use Python 3.12 or later from the checkout root. The standalone
[reader](check.py) also works from the extracted [lab kit](../kit.md)
root if you substitute the path to this script. It imports only Python's
standard library.

~~~sh
python3 -B fpga/dualpol/rehearsal/check.py
python3 -B fpga/dualpol/rehearsal/check.py E9 6
python3 -B fpga/dualpol/rehearsal/check.py E9 6 --ignore-hold
~~~

The first two commands must succeed. The last must exit **1** and report
`CRC valid, register 00 expected 00, received FF`. This fault leaves the
request and echo intact. It changes the simulated result as if the carry
rose, then recalculates the checksum. A checksum-only reader would miss it.

## Read the first table

Each pair of columns shows physical lane 0 then lane 1, in hexadecimal.

- Sequence 0 uses setting `9F`. The matched images write `FFFFFFFF` to
  lane 0. The tagged images write zero. Lane 1 reads zero throughout.
- Sequence 4 enables Direct alone. Adding 3 and a carry of 1 advances
  either lane 0 to `1234567C` (E8, E9) or lane 1 to `1234567D` (EA, EB).
- Sequence 6 uses setting `CF`. Both initial words are nonzero. Holding
  carry at zero and selecting bypass writes zero to both lanes.

The reader checks the pinned [manifest](../records/archive.json), four
image hashes and four decompressed frame hashes. It verifies all 40
decoded exchanges, including the repeated sequence 25 after reset.
Seven sequences have identical input payloads across all four images.
The search excludes sequences 23 and 25 because their payloads differ.
None of the seven alone separates all four. Of 21 possible pairs, six do.
This minimum applies only to these common decoded inputs.

## Check a second implementation

Use `--reply HEX` with the image and sequence to check a reply produced
by another host model. For example, the archived E9 sequence 6 is

~~~sh
python3 -B fpga/dualpol/rehearsal/check.py E9 6 --reply 5ae9060003000000785634127956341202cfad000000000000000003000000a4cf0000ad02e461
~~~

[Reply bytes](../../carrytile/board.md) 19–26 contain the two little-endian
words. Byte 31 is `A4` for carry 0 to 0. Bytes 36–37 are `02 E4` for two
extra edges and the E-series status. The last byte is the CRC-8 checksum.
Length, checksum, echo or any register mismatch stops the check.

From the full checkout, run `python3 -B -m unittest fpga.dualpol.rehearsal.test_check`
to compare the shipped ZIP in memory and exercise wrong replies. A pass
checks these simulated bytes only. The reader cannot establish how they
were acquired, identify a physical board, validate timing or authorize
power-on. See the [launch study](../launch.md) for the internal limits.
