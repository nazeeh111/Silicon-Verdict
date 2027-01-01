"use strict";
// Integer picoseconds and reduced rational comparisons. All display conversion
// occurs in the controller after the proof and critical witness are known.
const Margins = (() => {
  function demand(ok, msg) {
    if (!ok) throw new Error(msg);
  }
  const checkInt = (x, lo, hi) => Number.isSafeInteger(x) && x >= lo && x <= hi;
  function q(n, d = 1) {
    n = BigInt(n);
    d = BigInt(d);
    demand(d !== 0n, "Zero denominator");
    if (d < 0) {
      n = -n;
      d = -d;
    }
    let a = n < 0n ? -n : n,
      b = d;
    while (b !== 0n) [a, b] = [b, a % b];
    return [n / a, d / a];
  }
  const compare = (a, b) => {
    const z = a[0] * b[1] - a[1] * b[0];
    return z < 0n ? -1 : z > 0n ? 1 : 0;
  };
  const mul = (a, b) => q(a[0] * b[0], a[1] * b[1]);
  const over = (a, b) => q(a[0] * b[1], a[1] * b[0]);
  const sub = (a, b) => q(a[0] * b[1] - b[0] * a[1], a[1] * b[1]);
  const add = (a, b) => q(a[0] * b[1] + b[0] * a[1], a[1] * b[1]);
  const show = (a) => (a[1] === 1n ? String(a[0]) : a.join("/"));
  const parse = (s) => q(...String(s).split("/"));
  const num = (a) => Number(a[0]) / Number(a[1]);
  const one = q(1),
    zero = q(0);
  const higher = (a, b) => (compare(a, b) < 0 ? b : a);
  const lower = (a, b) => (compare(a, b) > 0 ? b : a);
  function validate(doc) {
    demand(
      Array.isArray(doc) && doc.length === 6 && doc[0] === "wire-1",
      "Use a wire-1 report from the placement tool",
    );
    const [, labels, seeds, points, history, options] = doc;
    demand(
      Array.isArray(labels) &&
        checkInt(labels.length, 2, 10) &&
        new Set(labels.map((n) => String(n).toLowerCase())).size ===
          labels.length &&
        labels.every(
          (s) =>
            typeof s === "string" && /^[a-zA-Z][a-zA-Z0-9_-]{0,38}$/.test(s),
        ),
      "Expected 2–10 distinct design names",
    );
    demand(
      Array.isArray(seeds) &&
        checkInt(seeds.length, 1, 8) &&
        new Set(seeds).size === seeds.length &&
        seeds.every((s) => checkInt(s, 1, 2147483647)),
      "Expected 1–8 distinct positive seeds",
    );
    demand(
      Array.isArray(points) && points.length === seeds.length * labels.length,
      "Keep a slot for every required placement",
    );
    const known = [];
    points.forEach((cell, i) => {
      demand(
        Array.isArray(cell) &&
          cell.length <= 16 &&
          cell.every(
            (item) =>
              Array.isArray(item) &&
              item.length === 2 &&
              checkInt(item[0], 1, 100000000) &&
              checkInt(item[1], 0, 100000000),
          ),
        "Expected up to 16 paths per placement with integer picosecond delays",
      );
      if (cell.length) known.push(i);
    });
    demand(
      Array.isArray(history) &&
        history.length === 2 &&
        Array.isArray(history[0]) &&
        history[0].length === known.length &&
        new Set(history[0]).size === known.length &&
        history[0].every((i) => known.includes(i)) &&
        checkInt(history[1], 0, known.length),
      "Invalid placement history",
    );
    demand(
      Array.isArray(options) &&
        options.length === 3 &&
        checkInt(options[0], 0, 500000) &&
        checkInt(options[1], 0, 500000) &&
        checkInt(options[2], 0, 1000000),
      "Settings exceed the viewer range",
    );
    return doc;
  }
  function options([spread, local, allow]) {
    const c = q(spread, 1000000),
      r = q(local, 1000000),
      e = q(allow, 1000000);
    return {
      lo: sub(one, c),
      hi: add(one, c),
      up: add(one, r),
      down: sub(one, r),
      limit: add(one, e),
    };
  }
  function columns(doc, keep) {
    const [, labels, seeds, points] = doc;
    const use = new Set(keep);
    return labels.map((label, i) => {
      const all = seeds.map((s, j) => i * seeds.length + j);
      const ids = all.filter((id) => use.has(id));
      const lines = ids.flatMap((id) =>
        points[id].map(([a, b]) => ({ a: BigInt(a), b: BigInt(b), id })),
      );
      return { label, i, ids, all, lines, complete: ids.length === all.length };
    });
  }
  function top(lines, x) {
    let score = -1n,
      path = null;
    for (const line of lines) {
      const ps = line.a * x[1] + line.b * x[0];
      if (ps > score) {
        score = ps;
        path = line;
      }
    }
    demand(path, "No observed path");
    return { ps: q(score, x[1]), path };
  }
  const cross = (a, b) => (a.b === b.b ? null : q(b.a - a.a, a.b - b.b));
  const between = (x, lo, hi) => compare(lo, x) < 0 && compare(x, hi) < 0;
  function hull(lines) {
    const ordered = lines
      .slice()
      .sort((a, b) => (a.b === b.b ? Number(b.a - a.a) : Number(a.b - b.b)));
    const seen = [];
    for (const line of ordered) {
      if (seen.length && line.b === seen.at(-1).path.b) continue;
      let t = zero;
      while (seen.length) {
        t = cross(seen.at(-1).path, line);
        if (compare(t, seen.at(-1).start) > 0) break;
        seen.pop();
      }
      seen.push({ path: line, start: seen.length ? t : zero });
    }
    return seen;
  }
  function peak(a, b, p) {
    const tests = [p.lo, p.hi];
    for (const piece of hull(b)) {
      const x = over(piece.start, p.down);
      if (between(x, p.lo, p.hi)) tests.push(x);
    }
    let best = null;
    for (const x of tests.sort(compare)) {
      const high = top(a, mul(x, p.up)),
        low = top(b, mul(x, p.down));
      const factor = over(high.ps, low.ps);
      if (!best || compare(factor, best.factor) > 0)
        best = { factor, x, high, low };
    }
    return best;
  }
  function boundary(lines, other, p) {
    // Every candidate line must be covered by some competitor line. In
    // reciprocal scale each permissible local radius is an affine bound.
    const rivals = hull(other).map((v) => v.path);
    const lo = over(one, p.hi),
      hi = over(one, p.lo);
    let value = one;
    for (const { path } of hull(lines)) {
      const bank = [];
      let always = false;
      for (const v of rivals) {
        const den = add(q(path.b), mul(p.limit, q(v.b)));
        const a = sub(mul(p.limit, q(v.b)), q(path.b)),
          b = sub(mul(p.limit, q(v.a)), q(path.a));
        if (compare(den, zero) === 0) {
          if (compare(b, zero) >= 0) always = true;
        } else bank.push([over(a, den), over(b, den)]);
      }
      if (always) continue;
      if (!bank.length) return null;
      const samples = [lo, hi];
      for (const [i, [a, b]] of bank.entries())
        for (const [c, d] of bank.slice(i + 1)) {
          if (compare(b, d) === 0) continue;
          const t = over(sub(c, a), sub(b, d));
          if (between(t, lo, hi)) samples.push(t);
        }
      for (const t of samples) {
        const cap = bank.map(([a, b]) => add(a, mul(b, t))).reduce(higher);
        value = lower(value, cap);
        if (compare(value, zero) < 0) return null;
      }
    }
    return value;
  }
  function emptyBound(a, b, all) {
    return !a.complete || !all || a === b;
  }
  function size(mask) {
    let z = 0;
    while (mask) {
      mask &= mask - 1;
      z++;
    }
    return z;
  }
  function minSet(pool, ok) {
    let best = null;
    for (let bits = 1; bits < 2 ** pool.length; bits++) {
      if (best && size(bits) >= best.length) continue;
      const keep = pool.filter((v, j) => (bits >> j) & 1);
      if (ok(keep)) best = keep;
    }
    demand(best, "No sufficient witness");
    return best;
  }
  function minimum(rows, target, p) {
    if (target) {
      const keep = target.ids.slice();
      for (const row of rows) {
        if (row === target) continue;
        const used = minSet(
          row.ids,
          (ids) =>
            compare(
              peak(
                target.lines,
                row.lines.filter((v) => ids.includes(v.id)),
                p,
              ).factor,
              p.limit,
            ) <= 0,
        );
        keep.push(...used);
      }
      return keep.sort((a, b) => a - b);
    }
    const complete = rows.filter((row) => row.complete);
    const keep = minSet(complete, (pool) =>
      rows.every((row) => row.blockers.some((c) => pool.includes(c.rival))),
    );
    const ids = rows.flatMap((row) =>
      keep.includes(row)
        ? row.ids
        : [row.blockers.find((c) => keep.includes(c.rival)).high.path.id],
    );
    return ids.sort((a, b) => a - b);
  }
  function certificate(doc, settings, keep) {
    validate(doc);
    validate([...doc.slice(0, 5), settings]);
    const known = doc[4][0];
    demand(
      new Set(keep).size === keep.length &&
        keep.every((id) => known.includes(id)),
      "Only observed jobs may be used",
    );
    const p = options(settings),
      rows = columns(doc, keep);
    const all = rows.every((row) => row.lines.length);
    let pick = null;
    for (const row of rows) {
      row.blockers = [];
      row.compare = [];
      row.limit = null;
      if (!row.lines.length) continue;
      for (const rival of rows) {
        if (row === rival || !rival.lines.length) continue;
        const e = { ...peak(row.lines, rival.lines, p), rival };
        row.compare.push(e);
        if (rival.complete && compare(e.factor, p.limit) > 0)
          row.blockers.push(e);
        if (
          !emptyBound(row, rival, all) &&
          (!row.limit || compare(e.factor, row.limit.factor) > 0)
        )
          row.limit = e;
      }
      if (row.limit) {
        row.loss = higher(zero, sub(row.limit.factor, one));
        if (!pick || compare(row.loss, pick.loss) < 0) pick = row;
      }
    }
    const possible = rows.filter((v) => !v.blockers.length),
      bound = pick?.loss ?? null;
    const best = pick && compare(pick.limit.factor, p.limit) <= 0 ? pick : null;
    const status = best
      ? "certified"
      : possible.length
        ? "continue"
        : "impossible";
    let next = null;
    if (status === "continue") {
      let row = rows.find((r) => !r.ids.length);
      if (!row) {
        const done = possible.filter((v) => v.complete);
        if (done.length)
          row = done.reduce((a, b) =>
            compare(a.limit.factor, b.limit.factor) <= 0 ? a : b,
          ).limit.rival;
        else
          row = possible.reduce((a, b) =>
            compare(top(a.lines, one).ps, top(b.lines, one).ps) <= 0 ? a : b,
          );
      }
      const ask = row.all.find((i) => !row.ids.includes(i));
      demand(ask !== undefined, "Invalid next job");
      next = [row.label, String(doc[2][ask % doc[2].length])];
    }
    const proof = status === "continue" ? [] : minimum(rows, best, p);
    const outcomes = rows.map((row) => {
      if (!row.limit) return null;
      const v = row.limit;
      let radius = one;
      for (const other of rows)
        if (other !== row) {
          const cap = boundary(row.lines, other.lines, p);
          if (!cap) {
            radius = null;
            break;
          }
          radius = lower(radius, cap);
        }
      const at = (term) => [
        term.path.id,
        Number(term.path.a),
        Number(term.path.b),
        show(term.ps),
      ];
      return {
        loss: show(row.loss),
        factor: show(v.factor),
        rival: v.rival.label,
        scale: show(v.x),
        high: at(v.high),
        low: at(v.low),
        radius: radius ? show(radius) : null,
      };
    });
    return {
      status,
      choice: best?.label ?? null,
      next,
      proof,
      best: pick?.label ?? null,
      excess: bound ? show(bound) : null,
      eligible: possible.map((v) => v.label),
      outcomes,
    };
  }
  function margin(left, right, p) {
    // The graph is a display projection. Include every affine break in
    // either path, both original and stressed, before drawing each line.
    const samples = new Map([
      [show(p.lo), p.lo],
      [show(p.hi), p.hi],
    ]);
    for (const [a, b] of [
      [left, one],
      [right, one],
      [left, p.up],
      [right, p.down],
      [left, p.down],
      [right, p.up],
    ]) {
      for (const seg of hull(a)) {
        const x = over(seg.start, b);
        if (between(x, p.lo, p.hi)) samples.set(show(x), x);
      }
    }
    const at = (x) => {
      const diff = (u, v) =>
        num(sub(top(left, mul(x, u)).ps, top(right, mul(x, v)).ps));
      return [num(x), diff(one, one), diff(p.up, p.down), diff(p.down, p.up)];
    };
    return [...samples.values()].sort(compare).map(at);
  }
  return {
    q,
    num,
    parse,
    show,
    validate,
    certificate,
    options,
    columns,
    margin,
    compare,
    top,
    mul,
  };
})();
if (typeof module !== "undefined") module.exports = Margins;
