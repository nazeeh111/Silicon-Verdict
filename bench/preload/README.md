# The cheapest complete pass of the mixed chip

[Predictions before scheduling](https://github.com/nazeeh111/Silicon-Verdict/blob/537c22b0ba2601f314fdf054d88b85361dda827d/bench/preload/plan.md) · [Proof bytes](cycle.bin) · [Independent verifier](verify.py) · [All budgets](costs.json) · [Clean Linux run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50604663665)

**The minimum is 98,739 data writes for one closed pass over all 65,536 inputs.** The two savings forecasts failed. Even this optimum needs 1.5066 writes per launch and reduces total cyclic edges by 24.89% against always writing all bytes. The forecasts required at most 0.70 and at least 40% respectively. The third prediction, an exact proof from a matching relaxation, passed.

The work concerns the [Mixed and Swapped](../../asic/mixed/protocol.md) control interface. Each register is read and checked before reuse. Logic timing, analog history, retries, wall-clock throughput, power and error rates remain unmeasured. **No board or chip was connected.** The program is a passive functional test. It has no hardware driver or fabrication authority.

[Explore the order at any launch](https://nazeeh111.github.io/Silicon-Verdict/preload/) · [Separate the repeated visits](spread/) · [Download this page for offline inspection](../../docs/preload/index.html)

Allowing each of four words to repeat anywhere saves at most 440 further broadcasts over grouping. The [follow-up](spread/) proves the exact count for every multiplicity in the registered range and explains the scope of the six simulations. Run `python3 -B -m bench.preload.readback --recover build/preload/derived` for byte files reconstructed independently of the compiler in a fresh directory. To compare an actual simulator output and its run receipt use `python3 -B -m bench.preload.readback --compare mixed-rtl build/preload/mixed-rtl`.

## Comparison

Each algorithm starts at zero and restores zero after the final launch. Each trial still has one launch, one control clear and one arm, with two 16-byte scans before launch and two more afterward. There are another four warm-up edges outside the cycle and two closing scans. All approaches need 4,194,336 stopped read bytes.

| Order and policy | Data writes | Cyclic rising edges |
|---|---:|---:|
| Always reload all three | 196,608 | 393,216 |
| Ascending byte pairs | 195,660 | 392,268 |
| Binary reflected Gray code | 195,858 | 392,466 |
| Shuffled with seed 53,257 | 195,840 | 392,448 |
| Preserve filter input on every transition | 130,666 | 327,274 |
| Greedy fewest writes, then smallest word | 107,475 | 304,083 |
| Proved minimum | **98,739** | **295,347** |

The [comparator generator](baselines.py) stores [order digests and counts](baselines.json). The filter construction views each input as a transition between two filter values. Since 37 is invertible modulo 256, each ordered pair of old and new filter values occurs once. Exchanging successors with identical filter outputs joins the cycles without losing any filter matches.

**Why the forecasts failed.** A word is a pair of bytes $(A,B)$. A launch leaves all four product registers at $P=(AB)\mathbin{\mathrm{xor}}53257$ and all four filters at $F=37A+45B\bmod256$. The next product high byte and next filter input must agree. Only 278 launches leave $P_{\rm high}=F$. This alone forces at least 65,258 writes, already inconsistent with the original 0.70 forecast. It should have been checked before forecasting. The need to visit every word makes the sharper bound considerably larger.

## A short proof with a separate reader

A move from $i$ to $j=a+256b$ saves one write for each of $P_{\rm low}=a$, $P_{\rm high}=b$ and $F=b$. Write $s_{ij}$ for that count. A valid certificate assigns nonnegative prices $x_i,y_i$ at every word, satisfying

$$s_{ij}\le 1+x_i+y_j \quad(i\ne j).$$

Every cycle visits each endpoint once on each side. Thus the number of writes is at least $2(65{,}536)-\sum_i(x_i+y_i)$. The saved prices total 380 at sources and 31,953 at targets, giving 98,739. Only 201,682 arcs need explicit testing. Every possible violation matches at least two of the three bytes. These are the two possible target words with low byte $P_{\rm low}$ and, when the upper and filter bytes agree, all targets with that high byte.

The [solver](solve.cc) represents each price by two vertices. A double match requires one bipartite cover edge. A triple requires that edge plus the two cross-layer edges. Two disjoint edges therefore require two units of price. An alternating-path minimum vertex cover gives a legal price assignment. The solver searches only arcs on which equality holds. The first perfect matching gave 12 cycles. Swapping the successors of two vertices in different cycles on tight arcs merged them into one. This merging procedure need not succeed on a different design.

The independent checker needs neither matching algorithm nor trust in the solver. Each three-byte record in `cycle.bin` corresponds to one source word, in ascending order. The first two bytes are the little-endian successor. The third byte is $x_i+4y_i$, with each price in 0 through 2. The reader verifies the price inequalities, checks a single cycle from zero, recomputes the commands, and requires equality of the two bounds. There are 16 transitions requiring zero writes, 32,301 requiring one, 33,219 requiring two, and none requiring three. Mutations include preserving all indegrees while splitting the cycle.

## Repeated inputs

Under the [grouping rule](plan.md), repeats of a word must remain adjacent. Deleting identical neighbors recovers a distinct-word tour. Every extra occurrence adds its fixed self-transition. All four [limiting inputs](../../manufacturing/toggles/mixture/turnover.md) require all three writes on a self-transition. Thus these grouped schedules cost $98{,}739+3k$ data broadcasts and $295{,}347+6k$ cyclic edges, including closure. [The accounting](costs.json) includes both adjacent budgets for each of the 19 positive thresholds and the 11 cases that need no repeats. The grouped formula is specific to this rule.

## Reproduce

Use Python 3.12 or newer at the repository root. The proof reader needs only the standard library and the checked-in data. Regenerating the schedule uses C++17.

~~~sh
python3 -B bench/preload/verify.py
python3 -B -m bench.preload.baselines
python3 -B -m unittest -v bench.preload.test_preload
mkdir -p build/preload
c++ -std=c++17 -O2 bench/preload/solve.cc -o build/preload/solve
build/preload/solve > build/preload/cycle.bin
cmp build/preload/cycle.bin bench/preload/cycle.bin
python3 -B -m bench.preload.program
python3 -B -m bench.preload.evidence
~~~

The [compiler](program.py) emits passive records of four unsigned bytes each. Byte 0 is the operation (0 for reset edge, 1 for a write or launch edge, 2 for a stopped read). The next three bytes are command, input and expected response. Edge records have zero in the last byte. Hold the data input at $A$ for every launch and the surrounding scans. The script can generate a specific grouped workload in a fresh directory.

~~~sh
python3 -B -m bench.preload.program --case swapped/10000/25/first_possible --emit build/preload/reversal
~~~

## Recover the simulator output

The [six original local runs](simulations/index.json) retain **26,784,960 bytes** of stopped reads. The two source and two gate models produced identical 4,194,336-byte streams for the common tour. Each run retains its own device and command digests and the logs of the four planted errors. A single gzip member stores the exact common bytes. Two other streams retain 5,749,536 and 4,258,080 bytes from separate repeated-input tours on the Swapped gate model. Partial runs are ineligible.

[The public Linux rerun](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50626708006) reported the same six output digests. Compare these independently of downloading a build artifact. The compressed data here came from local Icarus runs. No FPGA or silicon was measured.

```sh
python3 -B -m bench.preload.observations
python3 -B -m unittest -v bench.preload.test_observations
python3 -B -m bench.preload.observations --extract build/preload/unpacked
python3 -B -m bench.preload.observations --compare mixed-rtl build/preload/mixed-rtl
python3 -B -m bench.preload.observations --fetch
```

Use a new output directory for extraction. The comparison needs the simulated directory from the loop below. Only the last command requires GitHub CLI and network access. The [reader](observations.py) checks the stop position of every injected failure, the payload lengths and the headers and trailers of the compressed data. It also compares the expanded files to an [independent arithmetic replay](readback.py). The output contains the actual returned bytes, including repeats in acquisition order.

### Simulated command checks

Install Icarus Verilog on the executable path. The checks use the archived SG13CMOS5L primitive and standard-cell files after checking both digests. The first development build omitted these dependencies and did not elaborate. No outcome is credited to that attempt.

~~~sh
for mode in mixed swapped; do
  for kind in rtl gates; do
    out="build/preload/$mode-$kind"
    python3 -Bu -m bench.preload.simulate "$mode" "$out" --kind "$kind"
    python3 -Bu -m bench.preload.oracle "$out"
  done
done
~~~

The manual [clean checkout workflow](../../.github/workflows/checkout.yml) runs the full simulation when `full_preload` is selected. The [Mixed job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50604663665/job/156147202812) and [Swapped job](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50604663665/job/156147202427) each ran both implementation stages at [2f143c3c](https://github.com/nazeeh111/Silicon-Verdict/commit/2f143c3cb029ffaea00d0ddbb41c3f5e7d420c84). The [separate command reader](oracle.py) reconstructs the state and checks both scans before accepting a transition. The same 4,194,336 bytes appeared in all four runs. The reply SHA-256 is `d10bad5c15fab0cb7d24dc64fed673a15fb5aa34bd46220244dc63e28c5a887c`. Each run rejected the omitted low-byte broadcast, extra launch, corrupted second scan and missing rearm. Fault locations appear in the [Mixed source](mixed-rtl.json), [Swapped source](swapped-rtl.json), [Mixed gate](mixed-gates.json) and [Swapped gate](swapped-gates.json) summaries. Run `python3 -B -m bench.preload.evidence --fetch` with the GitHub CLI to compare the archived summaries with the original job annotations while available.
