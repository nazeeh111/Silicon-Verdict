# How many broadcast writes does one exhaustive pass need?

We know the [signed launches](../../manufacturing/toggles/shift/), [repetition thresholds](../../manufacturing/toggles/mixture/turnover.md), [both mixed designs](../../asic/mixed/) and their RTL. We have not run a scheduler on these words. This is a new software question on previously studied logic. The predictions below precede computing a tour. No physical time, power or reliability gain follows from fewer commands.

## Workload and cost

Exercise each of the 65,536 words exactly once in a cyclic pass, starting at zero. Warm up with a synchronous reset, two mask writes to set 53,257, and an arm command. Exclude warm-up from the cyclic cost. Start and finish at the same armed, stopped, all-zero data and control state with this mask. Use the same schedule for both assignments. For each byte pair $(A,B)$ of index $A+256B$ do the following.

1. Check two complete 16-byte stopped reads before launch. Require all four products to equal the index, the four filters to equal $B$, the correct mask, zero control and status 0xA0.
2. Enable all lanes with command 0x2F and input $A$ on one settled rising edge. Check two complete stopped scans of the result, control and status before any setup write. Any mismatch terminates the pass. Never skip reads on repeated inputs.
3. Restore the next word using only 0x40 to broadcast the low product byte, 0x41 for its high byte and 0x50 for the filter byte. Skip unchanged bytes. Always clear control with 0x1E and arm with 0x30. Each enabled command takes one rising edge. Restore word zero after the last trial and perform two final stopped scans. No additional reset, individual lane repairs, masked launch or substitution after a failed read.

Minimize the number of data broadcasts. Report the total cyclic rising edges including the three fixed commands per trial. Report warm-up, closing scans and read volume separately. This test concerns settled states. Timing, supply, clock transfer, launch history and read overhead can all affect a physical experiment.

## Predictions and controls

We predict a legal cycle averaging at most **0.70 data writes per word** and at least a 40% reduction in total cyclic edges relative to writing all three data bytes, launching, clearing control and arming. With the three fixed edges the second prediction requires at most 0.60 broadcasts per word. We also predict that a matching bound identifies the exact minimum. Score these as three separate tests. Keep failures, the best tour and a rigorous gap if optimality stays open.

Compare full preload, ascending binary, binary reflected Gray code, a reproducible shuffle (Python `random.Random(53257)` on ascending positive indices after fixing zero), and a greedy policy taking the available next word requiring the fewest data broadcasts with ties broken by smallest index. Include a baseline matching the filter output to the next filter input. The map $(A,B)\mapsto(B,37A+45B\bmod256)$ is invertible. Merge its cycles by successor exchanges, reporting any lost matches. Apply the same scans, mask, start, end and control costs throughout.

## Bound and checks

The active product and filter results are $P=(AB)\mathbin{\mathrm{xor}}53257$ and $F=37A+45B\bmod256$. Data writes saved on going to $(a,b)$ are
$$
 s=[a=P_{\rm low}]+[b=P_{\rm high}]+[b=F].
$$
An arc in the distinct-word cycle saves at most one plus $g=\max(0,s-1)$. Give nonnegative prices $x_i,y_j$ to each source and destination with $x_i+y_j\ge g_{ij}$ for $i\ne j$. Any tour uses each source and destination once. The resulting bound permits disconnected cycles. Every excess edge either agrees on both product bytes, agrees on the low and filter bytes, or agrees on both high and filter bytes. Check the entire sparse union, including triple matches. Test the sparse rule exhaustively at small widths and challenge the checker with mutations. A separate reader must verify the witness and bound without calling the scheduler.

At all 19 positive repetition thresholds evaluate both adjacent counts under the extra constraint that copies of each word stay contiguous. Each repeat adds the fixed self-transition cost. Collapse each group before applying the distinct-word bound. Preserve the 11 original zero thresholds. The original worst-case score result concerns multisets of isolated transitions. No free-running score is inferred from the schedule.

Check both RTL assignments and independent byte oracles. Exercise actual command and read sequences, inject errors and check the negative controls. These are offline tests at logical settling. No instrument, board, submission, spending or fabrication is authorized.
