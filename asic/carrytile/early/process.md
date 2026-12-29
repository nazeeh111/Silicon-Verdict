# Check each direct bypass layout against the independent 27a decks

Use the four [locked binary layout packets](https://github.com/nazeeh111/Silicon-Verdict/tree/3e4857a7a5f5bcd5fc57de0be302c454c52f73bb/asic/carrytile/early/records) and [recorded forecast](plan.md). This process study follows the original macro deliveries and is separate from the timing test. Never substitute a fill candidate for a timed source.

Use the [same procedure](../density78/carrier.py) and [27a library identities](../../../characterization/shuttle27/technology.py) as the earlier F process comparison. Use the existing 420 nm boundary, integer area targets, geometric search order, default rule sets and separate drawing-purpose extraction. Preserve the original GDS and the powered netlist. Fix the proposed geometry before calling the device decks. Record all failed proposals and warnings.

For each order and each of the two tap depths, test the unmodified layout and one detached fill candidate. Report every DRC category, compare the device-level reference with the layout and require width and cell substitutions to fail. Keep the original populated design, the proposed fill and a drawing-purpose control distinct. Restore all three streams by hash, extract all three networks and compare the signed capacitor counts and totals. Test compact storage by decoding the exact reports and circuit text and rechecking every digest. The original public run contains the complete reports.

All results apply only to these isolated geometries. Filler interpretation, interaction with adjacent cells, extraction suitable for post-fill timing, supply integrity, carrier placement, clock transfer and the actual run owner's approval remain separate questions. No device data, purchase or submission is authorized.
