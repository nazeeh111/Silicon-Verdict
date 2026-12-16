/* Pure replay of every supported cohort choice and recorded local comparison. */
"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("../docs/lab/trials.js");
require("../docs/lab/analysis.js");
const api = window.SV_LAB,
  data = window.SV_TRIALS;
assert.equal(data.physical, false);
assert.equal(data.approved, false);
function close(a, b) {
  assert.ok(Math.abs(a - b) < 1e-8, [a, b]);
}
let plans = 0,
  rows = 0,
  queries = 0;
for (const key of [
  "initial",
  "repeat",
  "future",
  ...(data.extension ? ["extension"] : []),
]) {
  const items = api.costData(data, key);
  const choices = [...Object.keys(items[0].policies), "signed", "oracle"];
  for (const trial of items) {
    const candidates = Object.values(trial.options);
    const ready = candidates.every((z) => Number.isInteger(z.period));
    if (key === "extension") {
      assert.deepEqual(trial.policies.split.members, ["signed", "split"]);
      assert.equal(trial.policies.adaptive.members[0], "split");
      assert.equal(ready, trial.best !== null);
    } else assert.equal(ready, !(key === "initial" && trial.task === "k33x49"));
    for (const policy of choices) {
      const result = api.costChoice(trial, policy);
      if (ready) {
        const best = Math.min(
          ...result.via.map((k) => trial.options[k].period),
        );
        assert.equal(result.available, best);
        close(result.menu + result.choice, result.regret);
        assert.ok(result.menu >= 0 && result.choice >= 0);
      } else {
        assert.equal(result.menu, null);
        assert.equal(result.choice, null);
      }
      const selected = trial.options[result.selected];
      assert.equal(
        selected.ideal,
        Math.min(...result.via.map((k) => trial.options[k].ideal)),
      );
      if (ready)
        close(
          result.regret,
          100 *
            (selected.period / Math.min(...candidates.map((z) => z.period)) -
              1),
        );
      else assert.equal(result.regret, null);
      rows++;
    }
  }
  for (const one of choices)
    for (const two of choices) {
      const a = api.costs(data, key, one, two),
        b = api.costs(data, key, two, one);
      assert.deepEqual(
        [a.counts.lower, a.counts.higher],
        [b.counts.higher, b.counts.lower],
      );
      assert.equal(a.changed, b.changed);
      assert.equal(a.counts.lower + a.counts.tied + a.counts.higher, a.ready);
      if (a.ready) close(a.change, -b.change);
      plans++;
    }
}
const first = api.costs(data, "future", "corrected", "analytic");
assert.deepEqual(first.counts, { lower: 2, tied: 25, higher: 5 });
close(first.change, 0.8243189190891558);
const old = api.costs(data, "repeat", "learned", "conventional");
close(old.change, -1.0200361139198169);
assert.equal(old.changed, 17);
assert.equal(api.costs(data, "initial", "learned", "conventional").ready, 87);
for (const side of ["product", "filter"])
  for (const label of [
    "worst",
    "target",
    ...Array.from({ length: 8 }, (_, i) => "draw" + i),
  ])
    for (const c of ["ff", "tt", "ss"]) {
      const answer = api.layout(data, side, label, c);
      for (const x of answer.views)
        if (x.status === "complete") {
          assert.equal(
            Math.max(x.periods[0], x.periods[1]) -
              Math.max(x.periods[2], x.periods[3]),
            x.delta,
          );
        } else {
          assert.equal(x.delta, null);
        }
      for (const t of answer.views) {
        const p = data.placement[t.layout];
        const group = api.footprints(p, t, "all");
        const union = new Set();
        for (let at = 0; at < 4; at++) {
          const selected = api.footprints(p, t, String(at));
          assert.equal(selected.selected.length, 1);
          assert.equal(selected.selected[0], t.lanes[at]);
          assert.equal(selected.lit.size === 0, t.periods[at] === null);
          if (selected.paths)
            assert.equal(!!selected.supported, t.periods[at] !== null);
          for (const number of selected.lit) {
            assert.ok(!union.has(number));
            union.add(number);
            const [x, y, width, method, lane] = p.cells[number];
            assert.ok(
              0 <= x &&
                x + width <= p.extent[0] &&
                0 <= y &&
                y + p.row <= p.extent[1],
            );
            assert.equal(lane, t.lanes[at]);
            assert.equal(
              method,
              Math.floor(at / 2) + (side === "product" ? 0 : 2),
            );
          }
        }
        assert.deepEqual(union, group.lit);
      }
      for (let n = 0; n < 4; n++) {
        const boxes = api.focusWindows(data.placement, answer.views, String(n));
        const extents = new Set();
        for (const row of answer.views) {
          const target = boxes[row.layout];
          assert.equal(
            Boolean(target),
            label !== "worst" && row.periods[n] !== null,
          );
          if (!target) continue;
          const [x, y, w, h] = target;
          extents.add(w);
          const p = data.placement[row.layout];
          assert.equal(w, h);
          assert.ok(
            x >= 0 && x + w <= p.extent[0] && y >= 0 && y + h <= p.extent[1],
          );
          for (const index of p.paths[label][row.lanes[n]]) {
            const [u, v, dx] = p.cells[index],
              t = p.extent[1] - v;
            assert.ok(
              u >= x && u + dx <= x + w && t - p.row >= y && t <= y + h,
            );
          }
        }
        assert.ok(extents.size <= 1);
      }
      queries += 2;
    }
assert.equal(queries, 120);
for (const kind of ["random", "stress"])
  for (const f of ["all", "filter", "product"])
    for (const m of ["midpoint", "corrected", "interval"])
      for (const distinct of [true, false]) {
        const result = api.ties(data, kind, f, m, distinct);
        for (const row of result.all) {
          assert.equal(
            row.uniform === null,
            !row.diffs.every((v) => v > 0) && !row.diffs.every((v) => v < 0),
          );
          if (row.changed) assert.equal(row.forecast.tie, true);
          if (row.original.index !== row.raw.index)
            close(
              row.original.cost + row.raw.cost,
              api.mean(row.diffs.map(Math.abs)),
            );
          queries++;
        }
      }
const prospect = api.costs(data, "extension", "split", "learned");
assert.deepEqual(prospect.counts, { lower: 41, tied: 28, higher: 19 });
close(prospect.change, -2.112142587565947);
close(
  api.mean(prospect.all.map((r) => r.a.menu - r.b.menu)),
  -2.159231164254144,
);
close(
  api.mean(prospect.all.map((r) => r.a.choice - r.b.choice)),
  0.04708857668819713,
);
assert.equal(prospect.all.filter((r) => r.b.via[1] === "joint").length, 41);
const loadCases = {
  mixed: {
    target_data: [111, 82, 23, 6, 1, 0, 3],
    draws_data: [463, 372, 76, 15, 1, 1, 9],
    target_clocks: [11, 10, 1, 0, 0, 0, 0],
    draws_clocks: [29, 25, 4, 0, 0, 0, 0],
  },
  swapped: {
    target_data: [107, 85, 16, 6, 0, 0, 5],
    draws_data: [461, 357, 79, 25, 1, 0, 16],
    target_clocks: [9, 9, 0, 0, 0, 0, 0],
    draws_clocks: [23, 22, 1, 0, 0, 0, 0],
  },
};
let selectedWires = 0;
for (const [layout, groups] of Object.entries(loadCases)) {
  const seen = new Set();
  for (const [group, checks] of Object.entries(groups)) {
    const u = api.loading(data, layout, group, "cut"),
      v = api.loading(data, layout, group, "grounded");
    assert.deepEqual(
      [
        u.values.length,
        u.lower,
        u.higher,
        u.equal,
        u.opposite,
        v.opposite,
        u.open,
      ],
      checks,
    );
    assert.equal(u.missing.length, group.startsWith("draws") ? 3 : 0);
    assert.equal(new Set(u.values.map((x) => x.net)).size, u.values.length);
    for (const x of u.values) {
      seen.add(x.net);
      for (const [lo, hi, y] of [x.bare, x.filler])
        assert.ok(lo <= y && y <= hi);
      assert.ok(x.window[0] <= x.delta && x.delta <= x.window[1]);
      assert.ok(Math.abs(x.filler[2] - x.bare[2] - x.delta) < 0.001);
    }
  }
  selectedWires += seen.size;
}
assert.equal(selectedWires, 1041);
const review = api
  .loading(data, "mixed", "target_data", "cut")
  .values.find((x) => x.opposite);
assert.equal(review.net, "bank0.z131");
assert.equal(review.contrast, 2420000);
close(review.delta / 1e6, -2.78898387040659);
const tiny = api
  .loading(data, "swapped", "target_data", "grounded")
  .values.find((x) => x.net === "net526");
assert.equal(tiny.original, "open");
assert.equal(tiny.tieChange, true);
assert.ok(tiny.delta < 0);
console.log(
  "OK",
  selectedWires,
  "distinct wire records, 16 boundary and population checks",
);

const main = api.ties(data, "random", "all", "midpoint", false);
assert.deepEqual(
  [main.n, main.changed, main.uniform, main.ties, ...main.wrong],
  [256, 46, 59, 76, 0, 0, 4],
);
close(main.average[0] - main.average[1], 15097.237630208333);
assert.equal(api.ties(data, "random", "all", "midpoint", true).n, 233);
for (const c of ["ff", "tt", "ss"]) {
  const study = api.bank(data, c);
  assert.equal(study.rows.length, 9);
  assert.deepEqual(
    [10, 11, 12, 13].map((j) => api.groupRead(study.rows[0], j).value),
    [30, 4, 0, 30],
  );
  for (const j of [10, 11, 12, 13]) {
    assert.equal(api.groupRead(study.rows.at(-1), j).word, true);
    assert.equal(api.groupRead(study.rows[0], j).word, false);
    for (const x of study.rows)
      if (x.kind === "pending") assert.equal(api.groupRead(x, j).word, null);
  }
}
console.log(
  "OK",
  plans,
  "policy pairs",
  rows,
  "selections",
  queries,
  "path comparisons",
);

let reads = 0;
const tally = { a: [0, 0, 0], b: [0, 0, 0], c: [0, 0, 0], d: [0, 0, 0] };
for (const layout of ["four", "exchange4"]) {
  for (const trial of ["short", "original", "full"]) {
    for (const key of Object.keys(tally)) {
      const point = api.probes(data, layout, trial, key);
      assert.equal(
        point.goal,
        (21 * point.a + 25 * ((21 * point.a + 25 * point.q) & 255)) & 255,
      );
      assert.equal(point.lanes.length, 8);
      const row = tally[key];
      row[0] += point.bytes[0];
      row[1] += point.bytes[1];
      row[2] += point.matches[0];
      for (const [i, l] of point.lanes.entries()) {
        reads++;
        assert.equal(l.id, 6 + i);
        assert.equal(
          l.byte,
          l.value === null || !point.qualified ? null : point.goal === l.value,
        );
        assert.equal(
          l.bit,
          !point.qualified ? null : ((point.goal >> 3) & 1) === l.probe,
        );
        assert.equal(l.match, key === "b" ? true : null);
      }
    }
  }
}
assert.equal(reads, 192);
assert.deepEqual(tally, {
  a: [8, 32, 0],
  b: [15, 48, 48],
  c: [26, 46, 0],
  d: [48, 48, 0],
});
for (const solver of ["probe", "refined"]) {
  const sweep = api.spacings(data, solver);
  assert.deepEqual(
    Array.from(sweep, (x) => x.period),
    [1575, 1640, 1670, 1700, 1730, 1760, 1825],
  );
  assert.equal(sweep.filter((x) => x.shared).length, 1);
  assert.equal(sweep[3].delta, 0);
  assert.equal(sweep[0].delta, solver === "probe" ? -11750 : -11699);
  for (const row of sweep) {
    for (const key of ["fixed", "half"]) {
      const values = row[key];
      const [h, lo] = values.clocks_fs;
      assert.ok(Math.abs(h + lo - values.pin_fs) <= 1);
      assert.deepEqual(
        Array.from(values.bytes),
        row.period === 1575
          ? [30, 12, 4, 30]
          : row.period === 1825
            ? [28, 28, 28, 28]
            : [28, 12, 12, 28],
      );
    }
  }
}
for (const setting of ["base", "fine"]) {
  const rail = api.integrals(data, setting);
  assert.equal(rail.length, 12);
  for (const x of rail) {
    if (x.mask === "idle") assert.equal(x.paired_aJ, null);
    else assert.equal(x.absolute_aJ - x.idle_aJ, x.paired_aJ);
  }
  for (const layout of ["four", "exchange4"]) {
    const pick = (m) => rail.find((r) => r.layout === layout && r.mask === m);
    assert.equal(
      pick("direct").paired_aJ > pick("signed").paired_aJ,
      layout === "four",
    );
  }
}
console.log(
  "OK",
  reads,
  "lane observations, both width policies and 24 rail integrals",
);
