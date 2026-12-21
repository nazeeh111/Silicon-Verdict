# Checking every error missed by two echoes

[Protocol](wire-plan.md) · [Exact selection](wire-inputs.csv) · [Independent reader](wire_check.py) · [First local recording](wire-first.txt)

The [frozen CSV](https://github.com/nazeeh111/Silicon-Verdict/commit/463f686bd4b560bc626c0f6eff775f5b2265582c) comes from a completed logical experiment. It holds the predicted bytes before serial scoring. The earlier results deliberately select errors. This study asks whether the simulated controller and driver can distinguish them. It supplies no estimate of field failure rates.

### First case

The first trace comes from the original image with both primitive outputs 8 and 13 inverted for the capture edge. A and Q are both 40. At the eight arithmetic addresses the controller returned eight copies of 40 instead of the expected 48. The echoes are 40 and 215. The packet, edge counters, status and other controls pass. Unanimity alone would accept a wrong arithmetic result. The driver reports eight changed bytes. Its strict preflight rejects the response. The two planted control faults were caught in this run. This is one digital counterexample. The complete study requires both configurations and all declared controls.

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
