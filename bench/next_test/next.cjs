"use strict";
/* One common positive cost vector. Exact worst-case choice from noisy comparisons.
 * Portable core for Node and the standalone page. No hardware or network calls. */
const NextTest = (() => {
  const M = 1000000n;
  const MAXOPEN = 12,
    MAXROWS = 64,
    MAXN = 12;
  const need = (ok, message) => {
    if (!ok) throw new Error(message);
  };
  function nat(x, lo, hi, label) {
    const s = String(x);
    need(
      (typeof x === "number" || typeof x === "string") &&
        /^(0|[1-9][0-9]*)$/.test(s) &&
        +s >= lo &&
        +s <= hi,
      label + " needs an integer from " + lo + " to " + hi + ".",
    );
    return Number(s);
  }
  const validName = (x) =>
    typeof x === "string" &&
    /^[A-Za-z0-9][A-Za-z0-9_ .()+/-]{0,39}$/.test(x) &&
    x === x.trim();
  const namesOf = (args) => {
    need(
      Array.isArray(args) &&
        args.length >= 2 &&
        args.length <= MAXN &&
        args.every(validName) &&
        new Set(args.map((x) => x.toLowerCase())).size === args.length,
      "Use 2–12 distinct names of at most 40 letters, digits, spaces, _ . ( ) + / or -. Start each with a letter or digit.",
    );
    return args;
  };
  function fields(text) {
    need(
      typeof text === "string" && text.length <= 40000,
      "Expected plain text shorter than 40,001 characters.",
    );
    const lines = text
      .replace(/^\uFEFF/, "")
      .replace(/\r\n?/g, "\n")
      .split("\n")
      .filter((line) => line.trim());
    need(lines.length > 0, "Paste the menu, including unused comparisons.");
    return lines.map((line) =>
      line.split(line.includes("\t") ? "\t" : ",").map((x) => x.trim()),
    );
  }
  const header = "left,right,margin_ppm,cost,result";
  const keys = [".", "L", "R", "X"];
  const reports = ["", "left", "right", "lost"];
  function parse(text, options = {}) {
    const lines = fields(text);
    need(
      lines[0].length === 5 && lines.shift().join(",").toLowerCase() === header,
      "Use this header — " + header + ".",
    );
    need(lines.length > 0 && lines.length <= MAXROWS, "Use 1–64 test rows.");
    const names = [];
    function label(x) {
      if (!names.includes(x)) names.push(x);
      return names.indexOf(x);
    }
    const rows = lines.map((vals, i) => {
      const at = "Test " + (i + 1);
      need(
        vals.length === 5,
        at + " needs five cells. Leave the last cell empty for an unused test.",
      );
      const [a, b, r, c, s] = vals;
      need(a !== b, at + " must compare distinct options.");
      const flag = reports.indexOf(s.toLowerCase());
      need(flag >= 0, at + " result must be blank, left, right or lost.");
      return [
        label(a),
        label(b),
        nat(r, 0, 10000000, at + " margin"),
        nat(c, 1, 1000000, at + " effort"),
        keys[flag],
      ];
    });
    namesOf(names);
    const problem = {
      names,
      rows,
      limit: nat(options.limit ?? 20100, 0, 10000000, "Limit"),
      errors: nat(options.errors ?? 0, 0, 2, "Unflagged mistakes"),
      losses: nat(options.losses ?? 0, 0, MAXROWS, "Lost tests"),
    };
    need(
      rows.filter((t) => t[4] === "X").length <= problem.losses,
      "More lost rows than allowed. Reassess the loss budget before proceeding.",
    );
    return problem;
  }
  const initial = (p) => p.rows.map((row) => row[4]).join("");
  function validateState(p, s) {
    need(
      typeof s === "string" &&
        s.length === p.rows.length &&
        [...s].every(
          (z, k) =>
            keys.includes(z) && (p.rows[k][4] === "." || p.rows[k][4] === z),
        ),
      "A committed outcome is missing or changed.",
    );
    need(s.split("X").length - 1 <= p.losses, "Lost-test allowance exceeded.");
  }
  function csv(p, s = initial(p)) {
    validateState(p, s);
    return (
      [
        header,
        ...p.rows.map(([a, b, r, c], i) =>
          [p.names[a], p.names[b], r, c, reports[keys.indexOf(s[i])]]
            .map((x) => String(x))
            .join(","),
        ),
      ].join("\n") + "\n"
    );
  }
  function generate(names, margin = 10000, repeats = 1) {
    namesOf(names);
    const rows = [header];
    for (let i = 0; i < names.length; i++)
      for (let j = i + 1; j < names.length; j++) {
        for (let k = 0; k < nat(repeats, 1, 8, "Repetitions"); k++)
          rows.push(
            [
              names[i],
              names[j],
              nat(margin, 0, 10000000, "Margin"),
              1,
              "",
            ].join(","),
          );
      }
    need(
      rows.length <= MAXROWS + 1,
      "The complete panel exceeds 64 rows. Supply a smaller explicit menu.",
    );
    return rows.join("\n") + "\n";
  }
  const replace = (s, k, a) => s.slice(0, k) + a + s.slice(k + 1);
  const ppm = (x, base) =>
    x === null ? null : String(((x - base) * M + base - 1n) / base);
  const lexNum = (a, b) =>
    a === b ? 0 : a === null ? 1 : b === null ? -1 : a < b ? -1 : 1;
  class Limit extends Error {}
  function engine(problem, workLimit = 240000) {
    const p = problem,
      n = p.names.length,
      rows = p.rows;
    const base = M ** BigInt(n - 1),
      bound = base + BigInt(p.limit) * (base / M);
    const edge = rows.map(([a, b, r]) => [a, b, M + BigInt(r)]);
    const start = initial(p);
    const id = rows.map((_, i) => i);
    const lossLeft = (s) => p.losses - (s.split("X").length - 1);
    const open = (s) => id.filter((k) => s[k] === ".");
    const answers = (s) => (lossLeft(s) > 0 ? "LRX" : "LR");
    let effort = 0,
      auditing = false;
    const charge = (q = 1) => {
      effort += q;
      if (!auditing && effort > workLimit)
        throw new Limit("Proof search reached its work limit.");
    };
    const sizes = new Map(),
      memo = new Map(),
      badFixed = new Map();
    function distances(edges, source, transpose = false) {
      // A shortest simple path has at most n-1 factors. All distances use
      // the fixed denominator M^(n-1), so relaxation never needs rounding.
      const d = Array(n).fill(null),
        used = Array(n).fill(false);
      d[source] = base;
      for (let count = 0; count < n - 1; count++) {
        let u = -1;
        for (let v = 0; v < n; v++)
          if (!used[v] && d[v] !== null && (u < 0 || d[v] < d[u])) u = v;
        if (u < 0) break;
        used[u] = true;
        for (const [a, b, f] of edges) {
          const x = transpose ? b : a,
            y = transpose ? a : b;
          if (x === u && !used[y]) {
            const z = (d[x] * f) / M;
            if (d[y] === null || z < d[y]) d[y] = z;
          }
        }
      }
      return d;
    }
    function assess(s, details = false) {
      validateState(p, s);
      if (!details && sizes.has(s)) return sizes.get(s);
      const known = id.filter((k) => s[k] === "L" || s[k] === "R");
      const risk = Array(n).fill(base);
      const why = Array(n).fill(null);
      const ignored = new Set();
      function evaluate() {
        charge();
        const arcs = [];
        for (const k of known) {
          if (ignored.has(k)) continue;
          const [a, b, f] = edge[k];
          arcs.push(s[k] === "L" ? [a, b, f] : [b, a, f]);
        }
        for (let i = 0; i < n; i++) {
          if (risk[i] === null) continue;
          const d = distances(arcs, i);
          for (let j = 0; j < n; j++) {
            if (lexNum(d[j], risk[i]) > 0) {
              risk[i] = d[j];
              if (details) {
                // d(v,j) satisfies every remaining edge. Cap infinities
                // above the target and every finite simple path.
                const rev = distances(arcs, j, true);
                const cap =
                  rev.reduce((a, x) => (x !== null && x > a ? x : a), bound) +
                  base;
                const values = rev.map((x) => (x === null ? cap : x));
                why[i] = {
                  against: j,
                  ignored: [...ignored].sort((a, b) => a - b),
                  values: values.map(String),
                  scale: String(base),
                };
              }
              if (risk[i] === null) break;
            }
          }
        }
      }
      // Deleting more inequalities can only enlarge the feasible region.
      const removals = Math.min(known.length, p.errors);
      function omit(left, k) {
        if (!left) {
          evaluate();
          return;
        }
        for (let j = k; j <= known.length - left; j++) {
          ignored.add(known[j]);
          omit(left - 1, j + 1);
          ignored.delete(known[j]);
        }
      }
      omit(removals, 0);
      const best = risk.reduce(
        (a, _, i) => (lexNum(risk[i], risk[a]) < 0 ? i : a),
        0,
      );
      const item = {
        best,
        risk: risk.map((v) => ppm(v, base)),
        safe: risk[best] !== null && risk[best] <= bound,
      };
      sizes.set(s, item);
      if (details) return { ...item, witness: why };
      return item;
    }
    function price(keys) {
      return keys.reduce((sum, i) => sum + rows[i][3], 0);
    }
    function cheap(s) {
      // Every option except the chosen one must have an incoming arc.
      // Any new comparison accounts for at most one such option.
      const ruled = new Set();
      for (const k of id) {
        if (s[k] === "L") ruled.add(rows[k][1]);
        if (s[k] === "R") ruled.add(rows[k][0]);
      }
      const order = open(s)
        .map((i) => rows[i][3])
        .sort((a, b) => a - b);
      const needAtLeast = Math.max(1, n - 1 - ruled.size) + lossLeft(s);
      if (order.length < needAtLeast) return Infinity;
      return order.slice(0, needAtLeast).reduce((a, b) => a + b, 0);
    }
    function plan(s) {
      if (memo.has(s)) return memo.get(s);
      const now = assess(s);
      if (now.safe) return { k: -1, value: 0 };
      const lower = cheap(s);
      let best = -1,
        bill = Infinity;
      const options = open(s).sort((a, b) => rows[a][3] - rows[b][3] || a - b);
      if (lower !== Infinity)
        for (const k of options) {
          const add = rows[k][3];
          if (add >= bill) continue;
          let cost = 0;
          for (const a of answers(s)) {
            cost = Math.max(cost, plan(replace(s, k, a)).value);
            if (cost + add >= bill) break;
          }
          if (cost + add < bill) {
            best = k;
            bill = cost + add;
          }
          if (bill === lower) break;
        }
      const result = { k: best, value: bill };
      memo.set(s, result);
      return result;
    }
    function winning(s, tree) {
      if (Object.hasOwn(tree, s)) return;
      const q = plan(s);
      need(Number.isFinite(q.value), "Missing continuation.");
      if (!q.value) {
        tree[s] = { choose: assess(s).best };
        return;
      }
      tree[s] = { test: q.k };
      for (const response of answers(s))
        winning(replace(s, q.k, response), tree);
    }
    function lower(s, budget, proof) {
      if (Object.hasOwn(proof, s)) return;
      need(!assess(s).safe, "Lower proof reached a certified case.");
      if (cheap(s) > budget) {
        proof[s] = "cut";
        return;
      }
      const pattern = Array(rows.length).fill(".");
      for (const k of open(s)) {
        const left = budget - rows[k][3];
        if (left < 0) continue;
        let found = false;
        for (const a of answers(s)) {
          const next = replace(s, k, a);
          if (plan(next).value > left) {
            pattern[k] = a;
            lower(next, left, proof);
            found = true;
            break;
          }
        }
        need(found, "Invalid cost obstruction.");
      }
      proof[s] = pattern.join("");
    }
    function failing(s, probes) {
      const key = s + "|" + probes.join(",");
      if (badFixed.has(key)) return badFixed.get(key);
      charge();
      if (assess(s).safe) return null;
      if (!probes.length) return s;
      const [k, ...tail] = probes;
      for (const a of answers(s)) {
        const bad = failing(replace(s, k, a), tail);
        if (bad !== null) {
          badFixed.set(key, bad);
          return bad;
        }
      }
      badFixed.set(key, null);
      return null;
    }
    function pairMinimum(s) {
      // With no previous winner, each pair could be the unique two best.
      // Under a fixed panel they must be directly distinguishable.
      if (/[LR]/.test(s)) return 0;
      const counts = [];
      for (let a = 0; a < n; a++)
        for (let b = a + 1; b < n; b++) {
          const fees = open(s)
            .filter(
              (i) =>
                Math.min(rows[i][0], rows[i][1]) === a &&
                Math.max(rows[i][0], rows[i][1]) === b &&
                rows[i][2] <= p.limit,
            )
            .map((k) => rows[k][3])
            .sort((i, j) => i - j);
          const count = 2 * p.errors + lossLeft(s) + 1;
          if (fees.length < count) return Infinity;
          counts.push(...fees.slice(0, count));
        }
      return counts.reduce((x, y) => x + y, 0);
    }
    function panel(s, adaptive) {
      const remaining = open(s),
        floor = Math.max(adaptive, pairMinimum(s));
      const blocked = [];
      let best = null;
      const panels = [];
      function groups(j, picked, total) {
        if (j === remaining.length) {
          if (total >= floor) panels.push([total, picked]);
          return;
        }
        const k = remaining[j];
        groups(j + 1, picked, total);
        groups(j + 1, [...picked, k], total + rows[k][3]);
      }
      groups(0, [], 0);
      panels.sort((a, b) => a[0] - b[0] || a[1].length - b[1].length);
      for (const [total, probes] of panels) {
        if (blocked.some((pattern) => probes.every((k) => pattern[k] !== ".")))
          continue;
        const bad = failing(s, probes);
        if (bad === null) {
          best = { cost: total, tests: probes, obstructions: blocked };
          break;
        }
        blocked.push(bad);
      }
      need(best !== null, "Missing fixed plan.");
      return best;
    }

    // Two options can be the unique top two. Put every outsider at the
    // same high cost. Make one option barely worse than the tolerance and
    // swap the pair for a second explanation of the very same reports.
    function splitPair(s) {
      for (let a = 0; a < n; a++)
        for (let b = a + 1; b < n; b++) {
          const pair = (v) => v === a || v === b;
          let out = s,
            room = [p.errors, p.errors],
            missing = lossLeft(s);
          const sharp = [];
          for (const [k, [x, y, r]] of rows.entries()) {
            if (s[k] === "X") continue;
            const internal = pair(x) && pair(y);
            if (s[k] === ".") {
              if (internal && r <= p.limit) sharp.push(k);
              else out = replace(out, k, pair(y) ? "R" : "L");
            } else {
              const reported = s[k] === "L" ? x : y,
                other = s[k] === "L" ? y : x;
              if (!pair(reported) && pair(other)) {
                room[0]--;
                room[1]--;
              }
              if (internal && r <= p.limit) room[reported === a ? 0 : 1]--;
            }
          }
          if (
            Math.min(...room) < 0 ||
            sharp.length > missing + room[0] + room[1]
          )
            continue;
          for (const k of sharp) {
            if (missing) {
              missing--;
              out = replace(out, k, "X");
            } else {
              const win = room[0] > 0 ? a : b;
              room[win === a ? 0 : 1]--;
              out = replace(out, k, rows[k][0] === win ? "L" : "R");
            }
          }
          if (!assess(out).safe) return out;
        }
      return null;
    }

    // Try to meet two independent lower bounds without enumerating the
    // action powerset. Pair the two smallest multiplicative radii among
    // current undefeated options. Test every resulting leaf, even when
    // the old reports do not form a tournament or include cycles.
    function bracket(s, core) {
      if (p.errors || lossLeft(s)) return null;
      function unbeaten(t) {
        const arcs = [];
        for (const [k, [a, b, q]] of edge.entries()) {
          if (t[k] === "L") arcs.push([a, b, q]);
          if (t[k] === "R") arcs.push([b, a, q]);
        }
        const lost = new Set(arcs.map((r) => r[1]));
        return p.names
          .map((_, i) => i)
          .filter((i) => !lost.has(i))
          .map((i) => ({
            i,
            radius: distances(arcs, i).reduce(
              (a, z) => (z !== null && z > a ? z : a),
              base,
            ),
          }))
          .sort((a, b) => lexNum(a.radius, b.radius) || a.i - b.i);
      }
      const free = unbeaten(s)
        .map((x) => x.i)
        .sort((a, b) => a - b);
      if (free.length < 2) return null;
      const lookup = Array.from({ length: n }, () => []),
        tests = [];
      for (const a of free)
        for (const b of free)
          if (a < b) {
            const k = open(s)
              .filter((k) => {
                const [x, y, r] = rows[k];
                return (
                  Math.min(x, y) === a && Math.max(x, y) === b && r <= p.limit
                );
              })
              .sort(
                (i, j) =>
                  rows[i][3] - rows[j][3] || rows[i][2] - rows[j][2] || i - j,
              )[0];
            if (k === undefined) return null;
            lookup[a][b] = lookup[b][a] = k;
            tests.push(k);
          }
      const tree = {};
      function visit(t) {
        const now = assess(t);
        if (now.safe) {
          tree[t] = { choose: now.best };
          return 0;
        }
        const order = unbeaten(t);
        if (order.length < 2) return Infinity;
        const k = lookup[order[0].i][order[1].i];
        if (k === undefined || t[k] !== ".") return Infinity;
        tree[t] = { test: k };
        const l = visit(replace(t, k, "L"));
        if (!Number.isFinite(l)) return Infinity;
        return rows[k][3] + Math.max(l, visit(replace(t, k, "R")));
      }
      const cost = visit(s);
      if (!Number.isFinite(cost) || cost !== cheap(s)) return null;
      return {
        ...core,
        status: "test",
        cost,
        tree,
        refusal: { [s]: "cut" },
        fixed: {
          cost: price(tests),
          tests: tests.sort((a, b) => a - b),
          obstructions: [],
        },
      };
    }
    function solve(s = start) {
      validateState(p, s);
      if (s !== start) return engine(parse(csv(p, s), p), workLimit).solve();
      // The current bounds are always available even if proof search stops.
      auditing = true;
      const audit = assess(s, true);
      auditing = false;
      const available = open(s);
      const core = { format: "sv-next-1", problem: p, history: s, audit };
      try {
        if (!audit.safe && available.length > 7) {
          const failure = splitPair(s);
          if (failure !== null)
            return {
              ...core,
              status: "impossible",
              completion: failure,
              final: assess(failure, true),
            };
          const compact = bracket(s, core);
          if (compact) return compact;
        }
        if (!audit.safe && available.length > MAXOPEN)
          return {
            ...core,
            status: "limited",
            reason:
              "No short proof and more than 12 open tests. No optimum certified.",
          };
        const value = plan(s).value;
        if (!Number.isFinite(value)) {
          const impossible = failing(s, available);
          need(impossible !== null, "Failure witness missing.");
          return {
            ...core,
            status: "impossible",
            completion: impossible,
            final: assess(impossible, true),
          };
        }
        const tree = {},
          refusal = {};
        winning(s, tree);
        if (value > 0) lower(s, value - 1, refusal);
        const fixed =
          value === 0
            ? { cost: 0, tests: [], obstructions: [] }
            : panel(s, value);
        return {
          ...core,
          status: value > 0 ? "test" : "choose",
          cost: value,
          tree,
          refusal,
          fixed,
        };
      } catch (e) {
        if (e instanceof Limit)
          return { ...core, status: "limited", reason: e.message };
        throw e;
      }
    }
    return { solve, assess, plan, open, answers, price, effort: () => effort };
  }
  return { parse, csv, generate, initial, replace, engine, header };
})();
if (typeof module !== "undefined" && module.exports) module.exports = NextTest;
