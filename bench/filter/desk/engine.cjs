// Exact arithmetic for a finite table. Reported decimals stay rational through export.
const Timing = (() => {
  "use strict";
  const M = 1000000,
    HEADER = "design,job,effort,period";
  const check = (x, msg) => {
    if (!x) throw Error(msg);
  };
  const token = /^[a-zA-Z0-9][a-zA-Z0-9_ .()+/-]{0,39}$/;
  const score =
    /^(?:[0-9]{1,80}\.[0-9]{1,40}|[0-9]{1,120}(?:\/[1-9][0-9]{0,79})?)$/;
  class Q {
    constructor(n, d = 1n) {
      n = BigInt(n);
      d = BigInt(d);
      check(d > 0n, "The denominator must be positive.");
      let a = n < 0n ? -n : n,
        b = d;
      while (b) [a, b] = [b, a % b];
      this.n = n / a;
      this.d = d / a;
    }
    add(v) {
      return new Q(this.n * v.d + v.n * this.d, this.d * v.d);
    }
    sub(v) {
      return new Q(this.n * v.d - v.n * this.d, this.d * v.d);
    }
    mul(v) {
      return new Q(this.n * v.n, this.d * v.d);
    }
    div(v) {
      return new Q(this.n * v.d, this.d * v.n);
    }
    cmp(v) {
      const a = this.n * v.d - v.n * this.d;
      return a < 0n ? -1 : a > 0n ? 1 : 0;
    }
    toString() {
      return this.d === 1n ? String(this.n) : this.n + "/" + this.d;
    }
    places(k = 3, mode = "round") {
      const a = this.n < 0n ? -this.n : this.n;
      let n = a * 10n ** BigInt(k);
      if (mode === "up") n += this.d - 1n;
      if (mode === "round") n += this.d / 2n;
      const v = String(n / this.d).padStart(k + 1, "0");
      return (
        (this.n < 0 ? "−" : "") + (k ? v.slice(0, -k) + "." + v.slice(-k) : v)
      );
    }
    ppm() {
      return (this.n * 1000000n + this.d - 1n) / this.d;
    }
  }
  const zero = new Q(0),
    one = new Q(1);
  const lesser = (a, b) => (a.cmp(b) <= 0 ? a : b);
  const greater = (a, b) => (a.cmp(b) >= 0 ? a : b);
  function number(s, allowZero = false) {
    check(
      typeof s === "string" && score.test(s),
      "Use a positive whole number, a decimal such as 3.25 or a fraction such as 13/4.",
    );
    let n;
    if (s.includes(".")) {
      const [i, d] = s.split(".");
      n = new Q(i + d, 10n ** BigInt(d.length));
    } else {
      const [a, b] = s.split("/");
      n = new Q(a, b ?? 1n);
    }
    check(
      n.n > 0n || allowZero,
      "A zero reading is invalid. Leave an unknown result blank.",
    );
    return n;
  }
  function parse(input) {
    check(
      typeof input === "string" && input.length <= 3000000,
      "Use a table smaller than 3 MB.",
    );
    const lines = input.replace(/^\uFEFF/, "").split(/\r\n|\r|\n/);
    const sep = lines[0].includes("\t") ? "\t" : ",";
    function fields(l) {
      return l
        .split(sep)
        .map((c) => (/^"[^"]*"$/.test(c) ? c.slice(1, -1) : c));
    }
    check(
      fields(lines[0]).join(",") === HEADER,
      "Use four columns in order. The header is " + HEADER + ".",
    );
    const seen = new Set(),
      names = new Map(),
      rows = new Map();
    for (let i = 1; i < lines.length; i++) {
      if (lines[i] === "") continue;
      const label = "Row " + (i + 1) + ". ";
      const f = fields(lines[i]).map((s) => s.trim());
      check(
        f.length === 4,
        label + "Use four columns, even when period is blank.",
      );
      const [name, key, price, raw] = f;
      check(
        token.test(name) && token.test(key),
        label +
          "Use short codes beginning with an ASCII letter or digit. Allowed punctuation is _ . ( ) + / -",
      );
      check(
        !names.has(name.toLowerCase()) ||
          name === names.get(name.toLowerCase()),
        label + "Keep capitalization of the design consistent.",
      );
      names.set(name.toLowerCase(), name);
      const id = JSON.stringify([name, key.toLowerCase()]);
      check(!seen.has(id), label + "This job already occurs on that design.");
      seen.add(id);
      check(
        /^[1-9][0-9]{0,6}$/.test(price) && +price <= M,
        label + "Effort must be an integer from 1 to 1,000,000.",
      );
      let v = null;
      if (raw) {
        try {
          v = number(raw);
        } catch (e) {
          throw Error(label + e.message);
        }
      }
      if (!rows.has(name)) rows.set(name, new Map());
      rows.get(name).set(key, { w: +price, v });
      check(
        rows.size <= 64 && seen.size <= 4096,
        "Use up to 64 designs and 4,096 jobs.",
      );
    }
    check(rows.size >= 2, "Include at least two designs.");
    return rows;
  }
  function csv(rows) {
    let text = HEADER + "\n";
    for (const [name, jobs] of rows)
      for (const [s, z] of jobs)
        text +=
          [name, s, z.w, z.v === null ? "" : String(z.v)].join(",") + "\n";
    return text;
  }
  function summarize(rows) {
    let total = 0,
      done = 0,
      spent = 0;
    const info = [];
    for (const [id, row] of rows) {
      let low = zero,
        weight = 0,
        cheapest = null;
      const missing = [],
        known = new Map();
      for (const [key, { v, w }] of row) {
        total++;
        if (v !== null) {
          done++;
          spent += w;
          low = greater(low, v);
          known.set(key, { w, v });
        } else {
          missing.push(key);
          weight += w;
          if (!cheapest || cheapest.w > w) cheapest = { w, key };
        }
      }
      info.push({ id, row, missing, known, low, weight, cheapest });
    }
    return { info, total, done, spent };
  }
  function nominal(rows, limit = 20100) {
    check(
      Number.isSafeInteger(limit) && limit >= 0 && limit <= 10 * M,
      "Tolerance must be between 0 and 1,000%.",
    );
    const { info } = summarize(rows),
      q = new Q(M + limit, M);
    const minRow = (list) =>
      list.reduce((a, b) => (!a || b.low.cmp(a.low) < 0 ? b : a), null);
    const best = minRow(info.filter((m) => !m.missing.length));
    const open = info.filter((x) => !best || x.low.mul(q).cmp(best.low) < 0);
    let fav = null,
      min = Infinity;
    for (const t of info) {
      let charge = t.weight;
      for (const j of info) {
        if (t === j || (j.low.n && t.low.cmp(j.low.mul(q)) <= 0)) continue;
        charge += j.cheapest?.w ?? Infinity;
      }
      if (charge < min) {
        min = charge;
        fav = t.id;
      }
    }
    const which = minRow(open),
      lowest = minRow(info).low;
    return {
      format: "filter-race-2",
      menu: csv(rows),
      limit_ppm: limit,
      status: which ? "test" : "choose",
      next: which ? [which.id, which.cheapest.key] : null,
      choice: which ? null : best.id,
      completed_best: best?.id ?? null,
      minimum_stop_ppm:
        best && lowest.n ? best.low.div(lowest).sub(one).ppm() : null,
      lower: Object.fromEntries(info.map((x) => [x.id, String(x.low)])),
      favorable_choice: fav,
      best_case_effort: min,
      worst_case_effort: open.reduce((s, x) => s + x.weight, 0),
      unresolved: open.map((x) => x.id),
    };
  }
  function cap(x) {
    if (x.n < 0n) return null;
    return {
      fraction: String(x),
      max_integer_ppm: Math.min(M - 1, Number((x.n * 1000000n) / x.d)),
      inclusive: x.cmp(one) < 0,
    };
  }
  const limits = (limit, e, r) => {
    check(
      [limit, e, r].every((v) => Number.isSafeInteger(v) && v >= 0) &&
        limit <= 10 * M &&
        e < M &&
        r < M,
      "Each error must be below 100%. Tolerance may be at most 1,000%.",
    );
    return {
      q: new Q(M + limit, M),
      a: new Q(M + e, M - e),
      d: new Q(M - r, M + r),
    };
  };
  function offer(x, y, f, d, split) {
    const order = [...x.known].sort(([, a], [, b]) => b.v.cmp(a.v));
    const rank = new Map(order.map(([s], k) => [s, k]));
    const fees = [0];
    if (!split)
      for (const [s, z] of order) {
        const match = y.known.get(s);
        if (!match || match.v.mul(f).cmp(z.v) < 0) break;
        fees.push(fees.at(-1) + match.w);
      }
    let best = Infinity,
      pivot,
      count = 0;
    for (const [s, z] of y.known) {
      const reaches = z.v.mul(f).mul(d);
      let lo = 0,
        hi = order.length;
      while (lo < hi) {
        const k = (lo + hi) >> 1;
        if (order[k][1].v.cmp(reaches) > 0) lo = k + 1;
        else hi = k;
      }
      if (lo >= fees.length) continue;
      const price = fees[lo] + (rank.get(s) < lo ? 0 : z.w);
      if (price < best) {
        best = price;
        pivot = s;
        count = lo;
      }
    }
    check(Number.isFinite(best), "Missing rival support.");
    const cases = new Set(order.slice(0, count).map(([s]) => s));
    cases.add(pivot);
    return {
      price: best,
      keys: [...y.known.keys()].filter((k) => cases.has(k)),
    };
  }
  function robust(
    rows,
    limit = 20100,
    e = 0,
    r = 0,
    split = true,
    fixed = null,
  ) {
    const { q, a, d } = limits(limit, e, r);
    check(
      typeof split === "boolean" && (fixed === null || rows.has(fixed)),
      "Choose a listed design and a scale model.",
    );
    const { info } = summarize(rows);
    const candidates = Object.create(null);
    let chosen = null,
      minimum = null;
    for (const x of info) {
      const rivals = info.filter((y) => x !== y),
        blank = rivals.filter((y) => !y.known.size).map((y) => y.id);
      if (x.missing.length || blank.length) {
        candidates[x.id] = {
          unbounded: true,
          unfinished: x.missing,
          unobserved_rivals: blank,
        };
        continue;
      }
      let worst = zero,
        witness = null,
        common = one;
      for (const y of rivals) {
        const other = y.low.mul(d),
          peak = q.mul(y.low);
        for (const [s, z] of x.known) {
          const paired = split ? zero : (y.known.get(s)?.v ?? zero);
          const value = z.v.div(greater(other, paired));
          if (value.cmp(worst) > 0) {
            worst = value;
            witness = [y.id, s];
          }
          const needed = a.mul(z.v);
          if (q.mul(paired).cmp(needed) < 0) {
            common = lesser(common, peak.sub(needed).div(peak.add(needed)));
          }
        }
      }
      const excess = greater(zero, worst.mul(a).sub(one)),
        need = excess.ppm();
      const val = {
        unbounded: false,
        excess: String(excess),
        limit_needed_ppm: need,
        local_radius: cap(q.sub(worst).div(q.add(worst))),
        common_radius: cap(common),
        witness_rival_case: excess.n ? witness : null,
      };
      candidates[x.id] = val;
      const eligible = fixed === null || fixed === x.id;
      if (eligible && (minimum === null || need < minimum)) minimum = need;
      if (need > BigInt(limit)) continue;
      const proof = Object.create(null);
      proof[x.id] = [...x.row.keys()];
      let cost = [...x.known.values()].reduce((k, z) => k + z.w, 0),
        n = x.known.size;
      for (const y of rivals) {
        const use = offer(x, y, q.div(a), d, split);
        cost += use.price;
        proof[y.id] = use.keys;
        n += use.keys.length;
      }
      val.effort = cost;
      val.jobs = n;
      if (
        eligible &&
        (!chosen ||
          cost < chosen.cost ||
          (cost === chosen.cost && excess.cmp(chosen.excess) < 0))
      ) {
        chosen = { id: x.id, excess, cost, proof };
      }
    }
    return {
      format: "matched-cases-1",
      limit_ppm: limit,
      local_ppm: e,
      common_ppm: r,
      separate: split,
      fixed,
      candidates,
      minimum_limit_ppm: minimum,
      status: chosen ? "choose" : "abstain",
      choice: chosen?.id ?? null,
      keep: chosen?.proof ?? null,
      menu: csv(rows),
    };
  }
  // Which case alignments does the guarantee actually require? With the chosen
  // row complete, give a one-job threshold for each unresolved rival.
  function explain(rows, id, limit, e, r, split) {
    const { q, a, d } = limits(limit, e, r);
    const { info } = summarize(rows),
      x = info.find((y) => y.id === id);
    check(x, "That design is not on the menu.");
    if (x.missing.length) return { unfinished: x.missing };
    const required = [],
      failures = [],
      cost = a.div(q);
    for (const y of info) {
      if (x === y) continue;
      const bad = [];
      for (const [s, z] of x.known) {
        const target = z.v.mul(cost);
        if (target.cmp(y.low.mul(d)) <= 0) continue;
        if (!split && y.known.has(s) && y.known.get(s).v.cmp(target) >= 0)
          required.push({ rival: y.id, job: s, threshold: target });
        else bad.push([s, target]);
      }
      if (!bad.length) continue;
      bad.sort((a, b) => b[1].cmp(a[1]));
      const tasks = y.missing.map((key) => {
        const paired = !split && key === bad[0][0];
        const other = paired ? (bad[1]?.[1] ?? zero) : bad[0][1];
        const threshold = greater(bad[0][1], other.div(d));
        return { key, threshold, w: y.row.get(key).w };
      });
      tasks.sort((a, b) => a.w - b.w || a.threshold.cmp(b.threshold));
      failures.push({ rival: y.id, blocked: bad.map((row) => row[0]), tasks });
    }
    return {
      required,
      failures,
      effort: failures.some((f) => !f.tasks.length)
        ? null
        : failures.reduce((n, f) => n + f.tasks[0].w, 0),
    };
  }
  function encode(x) {
    if (typeof x === "bigint") return String(x);
    if (Array.isArray(x)) return "[" + x.map(encode).join(",") + "]";
    if (x !== null && typeof x === "object")
      return (
        "{" +
        Object.keys(x)
          .map((k) => JSON.stringify(k) + ":" + encode(x[k]))
          .join(",") +
        "}"
      );
    return JSON.stringify(x);
  }
  return {
    Q,
    M,
    HEADER,
    number,
    parse,
    csv,
    nominal,
    robust,
    explain,
    summarize,
    encode,
  };
})();
if (typeof module !== "undefined") module.exports = Timing;
