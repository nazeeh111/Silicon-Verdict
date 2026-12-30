"use strict";
// All variants are counterfactual. Old outcomes and their bounds never move.
// Every boundary that is reported includes the neighboring contrary proof.
const Remedies = (() => {
  const nt =
    typeof module !== "undefined" && module.exports
      ? require("./next.cjs")
      : NextTest;
  const MAX = 10000000;
  function explore(original, ceiling = 720000) {
    if (original.status !== "impossible")
      throw Error("A blocking completion is required first.");
    const p = original.problem;
    function solve(problem) {
      if (ceiling < 2400) return null;
      const api = nt.engine(problem, Math.min(240000, ceiling));
      const doc = api.solve();
      ceiling -= api.effort();
      return doc.status === "limited" ? null : doc;
    }
    const ok = (x) => x.status === "choose" || x.status === "test";
    // True at zero, then false, or false everywhere. Cap or new row.
    function boundary(change, high, end) {
      let lo = 0,
        hi = high;
      let pass = solve(change(0));
      if (!pass) return null;
      if (!ok(pass)) return { pass: null, fail: pass };
      if (!hi) return { pass, fail: null };
      let fail = end || solve(change(hi));
      if (!fail) return null;
      if (ok(fail)) return { pass: fail, fail: null };
      while (hi - lo > 1) {
        const mid = Math.floor((lo + hi) / 2);
        const q = solve(change(mid));
        if (!q) return null;
        if (ok(q)) {
          lo = mid;
          pass = q;
        } else {
          hi = mid;
          fail = q;
        }
      }
      return { pass, fail };
    }
    function tolerance() {
      let fail = original;
      if (p.limit === MAX || fail.final.risk[fail.final.best] === null)
        return { pass: null, fail };
      let lo = p.limit,
        hi = MAX;
      let pass = solve({ ...p, limit: hi });
      if (!pass) return null;
      if (!ok(pass)) return { pass: null, fail: pass };
      while (hi - lo > 1) {
        const mid = Math.min(
          hi - 1,
          Math.max(
            Math.floor((lo + hi) / 2),
            Number(fail.final.risk[fail.final.best]) - 1,
          ),
        );
        const q = solve({ ...p, limit: mid });
        if (!q) return null;
        if (ok(q)) {
          hi = mid;
          pass = q;
        } else {
          lo = mid;
          fail = q;
        }
      }
      return { pass, fail };
    }
    function tighten() {
      const hi = Math.max(
        0,
        ...p.rows.filter((r) => r[4] === ".").map((r) => r[2]),
      );
      if (!hi) return { pass: null, fail: original };
      return boundary(
        (cap) => ({
          ...p,
          rows: p.rows.map(([a, b, r, c, v]) => [
            a,
            b,
            v === "." ? Math.min(r, cap) : r,
            c,
            v,
          ]),
        }),
        hi,
        original,
      );
    }
    function oneMore() {
      if (p.rows.length === 64) return null;
      const failures = [];
      for (let a = 0; a < p.names.length; a++)
        for (let b = a + 1; b < p.names.length; b++) {
          const plus = (ppm) => ({
            ...p,
            rows: [...p.rows, [a, b, ppm, 1, "."]],
          });
          const d = boundary(plus, p.limit);
          if (!d) continue;
          if (d.pass) return { pair: [a, b], ...d };
          failures.push(d.fail);
        }
      return failures.length === (p.names.length * (p.names.length - 1)) / 2
        ? { failures }
        : null;
    }
    const cap = tighten(),
      extra = oneMore(),
      target = tolerance();
    return { format: "sv-remedies-1", original, cap, extra, target };
  }
  const largest = (proof) =>
    Math.max(
      0,
      ...proof.problem.rows.filter((r) => r[4] === ".").map((r) => r[2]),
    );
  function lines(report) {
    const { original, cap, extra, target } = report,
      p = original.problem;
    const high = largest(original);
    const words = [];
    if (high)
      words.push([
        "Tighter measurements",
        !cap
          ? "Precision threshold unresolved."
          : cap.pass
            ? "Cap each unused test at " +
              largest(cap.pass) +
              " ppm. One ppm looser can fail."
            : "Even exact future comparisons can leave the decision open.",
      ]);
    if (p.rows.length < 64)
      words.push([
        "One extra comparison",
        !extra
          ? "Single-test repair unresolved."
          : extra.pass
            ? "Add " +
              p.names[extra.pair[0]] +
              " vs " +
              p.names[extra.pair[1]] +
              " at up to " +
              extra.pass.problem.rows.at(-1)[2] +
              " ppm. This example prices the new test at one unit."
            : "No single new comparison suffices, even at zero margin.",
      ]);
    words.push([
      "Different target",
      !target
        ? "Decision threshold unresolved."
        : target.pass
          ? "The smallest attainable limit is " +
            target.pass.problem.limit +
            " ppm. That changes the question."
          : target.fail.final.risk[target.fail.final.best] === null
            ? "No finite tolerance guarantees a choice with this menu."
            : "No limit through 10000000 ppm suffices.",
    ]);
    return words;
  }
  return { explore, lines };
})();
if (typeof module !== "undefined" && module.exports) module.exports = Remedies;
