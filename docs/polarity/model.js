"use strict";
globalThis.polarityStudy = (data) => {
  const check = (ok) => {
    if (!ok) throw new Error("The signed timing records failed validation.");
  };
  const labels = {
    direct: "Direct",
    balanced: "Balanced",
    folded: "Folded",
    digits: "Digits",
    csa: "CSA",
    majority: "Majority",
    coupled: "Coupled",
    weave: "Weave",
    contract: "Compatibility",
    sparse: "Sparse",
  };
  const rules = {
    mapped: "Mapped",
    agreement: "Agreement",
    arithmetic: "Arithmetic",
    filter: "Filter",
    pooled: "Pooled",
  };
  const studies = {
    all: "Full census",
    pilot: "Pilot",
    selective: "Selective",
    consensus: "Later census",
  };
  const orders = {
    scenarios: "Scenarios",
    margin: "Margin",
    simulation: "Simulation",
    reference: "Reference",
  };
  const models = {
    routed: "Routed only",
    separate: "Separate errors",
    persistent: "Shared shift",
  };
  const contexts = [
    "Typical L",
    "Typical R",
    "Slow L",
    "Slow R",
    "Fast L",
    "Fast R",
  ];
  const { tasks } = data,
    names = Object.keys(tasks);
  check(
    !data.approved &&
      data.physical === false &&
      names.length === 64 &&
      data.source === "c7371b72fb9c19c528f8e7bdc3ccb845a0e6dd49",
  );
  const total = (values) => values.reduce((s, x) => s + x, 0);
  const maps = new Map();
  for (const [key, task] of Object.entries(tasks)) {
    const rows = Object.values(task.candidates);
    check(
      /^p[0-7]v[0-7]$/.test(key) &&
        Object.hasOwn(studies, task.group) &&
        rows.length === 10,
    );
    const best = contexts.map((_, i) => Math.min(...rows.map((c) => c.fs[i])));
    for (const m of Object.keys(labels)) {
      const c = task.candidates[m];
      check(
        c.fs.length === 6 &&
          [c.mapped, ...c.fs].every((n) => Number.isSafeInteger(n) && n > 0) &&
          /^[0-9a-f]{64}$/.test(c.hash) &&
          c.loss === Math.max(...best.map((x, j) => c.fs[j] - x)),
      );
      let signature = [c.mapped, ...c.fs].join(",");
      check(!maps.has(c.hash) || maps.get(c.hash) === signature);
      maps.set(c.hash, signature);
    }
    check(
      Object.keys(rules).every((rule) =>
        Object.hasOwn(labels, task.votes[rule]),
      ) &&
        task.candidates[task.votes.mapped].mapped ===
          Math.min(...rows.map((r) => r.mapped)),
    );
    task.floor = best;
  }
  check(maps.size === 627);
  const typical = (c) => Math.max(c.fs[0], c.fs[1]);
  const pairs = data.pairs.map(([task, a, b, votes, nominations, distinct]) => {
    const methods = Object.keys(nominations);
    const menu = tasks[task];
    check(
      menu.group === "consensus" &&
        a !== b &&
        Number.isInteger(votes) &&
        votes >= 0 &&
        votes <= 64 &&
        methods.every((m) => Object.hasOwn(orders, m)) &&
        methods.every((m) => [1, 2, 3].includes(nominations[m])),
    );
    const left = menu.candidates[a],
      right = menu.candidates[b];
    const x = left.mapped - right.mapped,
      y = typical(left) - typical(right);
    const kind =
      !x || !y ? "tie" : Math.sign(x) !== Math.sign(y) ? "flip" : "same";
    return {
      task,
      a,
      b,
      id: [task, a, b].join("-"),
      votes,
      methods,
      nominations,
      distinct: !!distinct,
      left,
      right,
      x,
      y,
      kind,
      weak: Math.min(Math.abs(x), Math.abs(y)),
    };
  });
  const flips = pairs.filter((p) => p.kind === "flip");
  const example = flips.filter((p) => p.weak > 50000);
  check(
    pairs.length === 1665 &&
      new Set(pairs.map((p) => p.id)).size === 1665 &&
      flips.length === 118 &&
      pairs.filter((p) => p.kind === "tie").length === 46 &&
      example.length === 1 &&
      example[0].id === "p3v0-digits-csa",
  );
  const featured = example[0];
  const rank = { flip: 0, same: 1, tie: 2 };
  pairs.sort(
    (a, b) =>
      rank[a.kind] - rank[b.kind] ||
      b.weak - a.weak ||
      a.id.localeCompare(b.id, "en"),
  );
  const search = (
    method = "all",
    outcome = "all",
    task = "all",
    first = false,
  ) =>
    pairs.filter(
      (p) =>
        (method === "all" || p.methods.includes(method)) &&
        (outcome === "all" || p.kind === outcome) &&
        (task === "all" || task === p.task) &&
        (!first || p.distinct),
    );
  function score(method, first = false) {
    const list = search(method, "all", "all", first);
    const found = list.filter((p) => p.kind === "flip");
    return {
      size: list.length,
      found: found.length,
      tasks: new Set(found.map((p) => p.task)).size,
      large: found.filter((p) => p.weak > 50000).length,
    };
  }
  for (const k of Object.keys(orders)) {
    const set = search(k);
    check(
      set.length === 111 &&
        new Set(set.map((p) => p.task)).size === 37 &&
        set.every(
          (p) =>
            p.x &&
            set
              .filter((r) => r.task === p.task)
              .map((r) => r.nominations[k])
              .sort()
              .join(",") === "1,2,3",
        ),
    );
  }
  const boundary = (code) => ({
    at: ((code - (code % 2)) * 5) / 2,
    open: code % 2 === 1,
  });
  function range(mode, tick) {
    check(
      Object.hasOwn(models, mode) &&
        Number.isInteger(tick) &&
        tick >= 0 &&
        tick <= 250000,
    );
    const table = data.models[mode],
      scores = Object.entries(table.scores)
        .filter(([, code]) => {
          const { at, open } = boundary(code);
          return open ? tick > at : tick >= at;
        })
        .map(([n]) => Number(n))
        .sort((a, b) => a - b);
    check(scores.length > 0);
    return {
      scores,
      low: scores[0],
      high: scores.at(-1),
      tie: boundary(table.first_tie),
      negative: boundary(table.first_negative),
    };
  }
  for (const k of Object.keys(models)) {
    const t = data.models[k];
    check(
      t.scores["0"] === t.first_tie &&
        Math.min(
          ...Object.keys(t.scores)
            .filter((s) => Number(s) < 0)
            .map((s) => t.scores[s]),
        ) === t.first_negative,
    );
    for (const [r, [a, b]] of Object.entries(t.range_at_ps)) {
      const v = range(k, +r * 10000);
      check(v.low === a && v.high === b);
    }
  }
  const group = (study) =>
    names.filter((n) => study === "all" || tasks[n].group === study);
  function inspect(key, rule) {
    const t = tasks[key],
      chosen = t.votes[rule],
      baseline = t.votes.mapped;
    const map = t.candidates[baseline],
      pick = t.candidates[chosen];
    const people = Object.entries(t.candidates)
      .map(([name, c]) => ({ name, ...c }))
      .sort((a, b) => a.loss - b.loss || a.mapped - b.mapped);
    return {
      key,
      t,
      people,
      chosen,
      baseline,
      pick,
      gain: map.loss - pick.loss,
      switched: chosen !== baseline,
      changed: map.hash !== pick.hash,
      optimal: pick.loss === people[0].loss,
    };
  }
  function summary(study, rule) {
    const decisions = group(study).map((k) => inspect(k, rule));
    const loss = total(decisions.map((d) => d.pick.loss)),
      gain = total(decisions.map((d) => d.gain));
    return {
      decisions,
      loss,
      gain,
      count: decisions.length,
      optima: decisions.filter((d) => d.optimal).length,
      average: loss / decisions.length,
      switches: decisions.filter((d) => d.switched).length,
      changes: decisions.filter((d) => d.changed).length,
    };
  }
  function csv(rows) {
    const field = (v) => '"' + String(v).replaceAll('"', '""') + '"';
    return rows.map((r) => r.map(field).join(",")).join("\r\n") + "\r\n";
  }
  const comparisonCsv = (list) =>
    csv([
      [
        "task",
        "first",
        "second",
        "mapped_first_fs",
        "mapped_second_fs",
        "routed_first_tt_fs",
        "routed_second_tt_fs",
        "delta_mapped_fs",
        "delta_routed_fs",
        "outcome",
        "predictions_of_64",
        "nominations",
        "first_per_map",
      ],
      ...list.map((p) => [
        p.task,
        p.a,
        p.b,
        p.left.mapped,
        p.right.mapped,
        typical(p.left),
        typical(p.right),
        p.x,
        p.y,
        p.kind,
        p.votes,
        p.methods.map((k) => k + "-" + p.nominations[k]).join(" "),
        +p.distinct,
      ]),
    ]);
  const timingCsv = (study, rule) =>
    csv([
      [
        "task",
        "sample",
        "rule",
        "candidate",
        "map_hash",
        "settling_ticks",
        "mapped_fs",
        "mapped_violations",
        ...contexts.map((c) => c.toLowerCase().replace(" ", "_") + "_fs"),
        "loss_fs",
        "selected",
        "baseline",
      ],
      ...summary(study, rule).decisions.flatMap((d) =>
        d.people.map((c) => [
          d.key,
          d.t.group,
          rule,
          c.name,
          c.hash,
          c.ticks,
          c.mapped,
          c.limits,
          ...c.fs,
          c.loss,
          +(d.chosen === c.name),
          +(d.baseline === c.name),
        ]),
      ),
    ]);
  return {
    labels,
    rules,
    studies,
    orders,
    models,
    contexts,
    group,
    names,
    tasks,
    pairs,
    featured,
    typical,
    search,
    score,
    range,
    inspect,
    summary,
    comparisonCsv,
    timingCsv,
  };
};
