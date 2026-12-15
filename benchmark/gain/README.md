# Did a learned correction buy a better second mapping?

**No on this test.** With two mappings per task, the corrected policy had 6.540% mean regret on 32 new coefficient pairs. Analytic had 5.716%. The correction changed seven actual selections, improved two and worsened five. The primary difference was **+0.824 percentage points**, with a paired percentile interval of [−0.090, 2.164] over 10,000 resamples. Omitting each task in turn gave [0.293, 0.959]. These are finite comparisons of layout estimates.

[Protocol](plan.md) · [Frozen before mapping](https://github.com/nazeeh111/Silicon-Verdict/commit/b6a5f440f7f33f318d70c7e5349859bcb250c2ed) · [Frozen before routing](https://github.com/nazeeh111/Silicon-Verdict/commit/3593f6a97a13e73ad9781d8b93b148484b450ef0) · [Left run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49472537940) · [Right run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49472557543) · [All costs](records/costs.csv) · [Results](records/result.json)

The output is the low byte of xA + yB. We chose the first 32 coefficient pairs in a fixed hash order from the 120 pairs of odd coefficients 65–95. The [previous results](../budget/) concern other pairs. The policy sees a fixed structural estimate and a [ridge correction](compiler.py) fitted on 442 distinct additive comparisons from those previous tasks. Its target is the reduction in the worse of two routed periods when the ideal-wire comparison actually chooses the proposed partner instead of Signed. The compiler evaluates programs before mapping. It maps Signed plus one source-distinct partner and chooses the better ideal result. The [predictions](records/decisions.json) precede both placements. The two-map allowance counts technology mappings. Program generation, proofs and scoring also consume compute.

| Partner policy | Mean regret | Chosen RTL differs from Corrected | Corrected wins / ties / losses |
|---|---:|---:|---:|
| Analytic | 5.716% | 7 | 2 / 25 / 5 |
| Uncorrected structural score | 5.716% | 7 | 2 / 25 / 5 |
| Conventional | 6.204% | 14 | 6 / 18 / 8 |
| Earlier Learned | 5.027% | 12 | 3 / 20 / 9 |
| Split | 1.463% | 23 | 2 / 9 / 21 |

Regret divides each policy's excess period by the best of nine available layout estimates. Signed alone gave 8.370%. Choosing by ideal timing after paying for all nine mappings gave 0.237%. Of 1,152 within-task label pairs, 54 were tied in both ideal and routed timing. The others had 51 strict reversals. Seven corrected selections and eight Analytic selections carried ideal electrical flags. Requiring a flag-free partner or anchor leaves two abstentions for each policy. The selected method and the realized effect are distinct, and no labeled estimate qualifies as a chip measurement.

## Trace the largest miss

On `k77x95` the correction scored Shared just above Analytic, 2.795 versus 2.703 predicted points. The two mapped periods for Signed and Shared were 2,009.989 and 2,303.171 ps. The decision therefore kept Signed. That choice cost 2,340.950 ps after routing. The Analytic policy chose its partner at 2,009.691 ps routed. The 331.259 ps difference was 17.305 percentage points of regret relative to the best observed cost of 1,914.207 ps.

The new Split program computes the signed-digit expansion for x − 64 and y − 64, then adds 64(A + B) modulo 256. Split was available to the corrected estimator, which chose it zero times. On the example it received a negative score, yet it had the lowest routed cost. The training comparisons did not include this construction. Its observed advantage on the 32 tasks is a secondary finding and motivates a [separate test](../split/plan.md) on the other 88.

## Reproduce

From the repository root with Python 3.12 or later run

```sh
python3 benchmark/gain/test_gain.py
python3 benchmark/gain/evaluate.py
python3 benchmark/gain/evaluate.py --fetch
```

The first two commands use the retained records. The last recovers all native builds in a full Git checkout and checks the tool recipes and reports. With the public commits already present use `--raw`. The 288 SAT-checked programs, 864 FPGA routing estimates and 576 ASIC layouts belong to three separate evidence classes.
