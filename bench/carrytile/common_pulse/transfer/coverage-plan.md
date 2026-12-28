# When does a usable coverage requirement fail?

The [least-covered configuration follow-up](balance-plan.md) used the weakest possible requirement, a strictly positive modeled fraction. At the two frontier witnesses this allowed one input in 33,554,432 or one in 2,048. Those are poor targets for a small chip experiment.

This additional diagnostic uses **known outcomes**. Select a floor of **one eighth** because all six configurations achieve it at 25 ps clock tolerance in the three-setting single-separator and six-setting two-separator solutions. It has no calibration as an acceptable field detection rate. Keep that target fixed across both rules. Ask how much the maximum allowed clock tolerance drops compared with requiring any positive fraction. Check both three and four settings for one separator per input and six for two separators. Retain a zero answer if necessary. Do not search for a more favorable target.

Keep the original both-direction forecasts, six configurations, uniform whole-input denominators, 25 ps independent static forecast allowance, zero variable lane error, and integer clock tolerance from 1 through 650 ps. For each setting budget and rule, give the last feasible tolerance, an explicit witness with its six fractions, and a bound on what the best grid can do at the next tolerance. Infeasibility is monotone because the windows shrink and the required separation grows. Use two methods to check both sides of every threshold. Include tests with integer boundary equality and with a witness too narrow by one picosecond. Record contrary results.

This is a sensitivity analysis of a static model on the same layouts. No hardware, validation, prediction update or fabrication approval follows from this result.
