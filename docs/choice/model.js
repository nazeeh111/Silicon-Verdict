"use strict";
// Every plotted result is an integer multiple of 1/28,000 ps. The scale
// represents the calculated breakpoints, not physical measurement precision.
globalThis.choiceModel = function choiceModel(data) {
  const { tasks, paths, settings, tie, ticks, through, policies } = data;
  const ids = Object.keys(tasks).sort();
  const changed = ids.filter(
    (id) => tasks[id].votes.mapped !== tasks[id].votes.fitted,
  );
  const modes = ["free", "side", "corner", "shared"];
  const names = {
    direct: "Direct",
    balanced: "Balanced",
    generate: "Generate",
    majority: "Majority",
    split: "Split",
    twolevel: "Carry-save",
    sparse: "Sparse",
    dense: "Dense",
    shift: "Shuffle",
    contract: "Compatibility",
  };
  const rules = {
    mapped: "Mapped",
    fitted: "Fitted",
    fixed: "Fixed penalty",
    controls: "Six controls",
    plus_sparse: "Controls + Sparse",
    unit: "Unit delay",
    direct: "Direct only",
    area: "Least area",
  };
  const labels = {
    free: "Independent",
    side: "By pin side",
    corner: "By corner",
    shared: "Fully shared",
  };
  const start = {
    id: "a1m0",
    mode: "free",
    r: 10 * ticks,
    view: "low",
    metric: "gap",
  };
  function need(condition) {
    if (!condition) throw new Error("Choice data failed verification");
  }
  function state(fragment) {
    const p = new URLSearchParams(fragment.replace(/^#/, ""));
    const key = (name, allowed) =>
      allowed.includes(p.get(name)) ? p.get(name) : start[name];
    const tick = p.get("r"),
      r =
        /^\d{1,7}$/.test(tick) && Number(tick) <= through
          ? Number(tick)
          : start.r;
    return {
      id: key("id", ids),
      mode: key("mode", modes),
      r,
      view: key("view", ["base", "low", "high"]),
      metric: key("metric", ["gap", "period", "offset"]),
    };
  }
  const encode = ({ id, mode, r, view, metric }) =>
    "#" + new URLSearchParams({ id, mode, r, view, metric }).toString();
  function segment(id, mode, r, view) {
    return paths[mode][id]?.[view]?.find(([a, b]) => a <= r && r <= b);
  }
  function delta(id, mode, r, view) {
    if (view === "base" || !changed.includes(id)) return tasks[id].delta * 28;
    const [, , intercept, slope] = segment(id, mode, r, view);
    return intercept + slope * r;
  }
  function sum(mode, r, view) {
    need(
      modes.includes(mode) && Number.isSafeInteger(r) && r >= 0 && r <= through,
    );
    return changed.reduce((acc, id) => acc + delta(id, mode, r, view), 0);
  }
  function table(id, mode, r, view) {
    const task = tasks[id],
      keys = Object.keys(task.menu).sort(),
      groups = settings[mode];
    const signature = segment(id, mode, r, view)?.[4];
    const count = Math.max(...groups) + 1;
    need(
      ["low", "high", "base"].includes(view) &&
        Number.isSafeInteger(r) &&
        0 <= r &&
        r <= through,
    );
    if (view !== "base" && changed.includes(id))
      need(
        signature?.length === count * keys.length && /^[+-]+$/.test(signature),
      );
    const rows = keys.map((k, j) => {
      const source = task.menu[k];
      const offset = groups.map((g) =>
        signature ? r * (signature[j * count + g] === "+" ? 1 : -1) : 0,
      );
      const period = source.period.map((x, c) => 28 * x + offset[c]);
      return {
        k,
        offset,
        period,
        aliases: source.aliases,
        mapped: source.mapped * 28,
      };
    });
    const floors = groups.map((_, c) =>
      Math.min(...rows.map((q) => q.period[c])),
    );
    for (const row of rows) {
      row.gap = row.period.map((v, c) => v - floors[c]);
      row.loss = Math.max(...row.gap);
    }
    const losses = Object.fromEntries(
      Object.entries(task.votes).map(([rule, v]) => [
        rule,
        rows.find((q) => q.k === v).loss,
      ]),
    );
    const reduction = losses.mapped - losses.fitted;
    const oracle = Math.min(...rows.map((q) => q.loss));
    need(reduction === delta(id, mode, r, view));
    if (!r || view === "base") need(oracle === 28 * task.oracle);
    return { rows, losses, oracle, floors, reduction };
  }
  function curve(mode) {
    const knots = new Set([0, through, tie[mode]]);
    for (const id of changed)
      for (const view of ["low", "high"])
        for (const seg of paths[mode][id][view]) knots.add(seg[0]);
    return [...knots]
      .sort((a, b) => a - b)
      .map((r) => ({
        r,
        low: sum(mode, r, "low"),
        high: sum(mode, r, "high"),
      }));
  }
  function csv({ id, mode, r, view }) {
    const columns = data.columns.map((k) => k.replace("_fs", ""));
    const fields = [
      "task",
      "model",
      "radius_units",
      "endpoint",
      "implementation",
      "mapped_choice",
      "fitted_choice",
      "corner_pins",
      "base_fs",
      "offset_units",
      "period_units",
      "gap_units",
      "worst_units",
      "units_per_ps",
    ];
    const values = [fields.join(",")];
    const { votes, menu } = tasks[id];
    for (const row of table(id, mode, r, view).rows)
      columns.forEach((col, c) => {
        values.push(
          [
            id,
            mode,
            r,
            view,
            row.k,
            +(votes.mapped === row.k),
            +(votes.fitted === row.k),
            col,
            menu[row.k].period[c],
            row.offset[c],
            row.period[c],
            row.gap[c],
            row.loss,
            ticks,
          ].join(","),
        );
      });
    return values.join("\r\n") + "\r\n";
  }
  need(
    data.version === 1 &&
      data.physical === false &&
      data.approved === false &&
      ticks === 28000 &&
      through === 50 * ticks,
  );
  need(
    ids.length === 24 &&
      changed.length === 4 &&
      ids.every((id) => /^a[012]m[0-7]$/.test(id)),
  );
  need(
    data.columns.join(",") ===
      "tt_left_fs,tt_right_fs,ss_left_fs,ss_right_fs,ff_left_fs,ff_right_fs",
  );
  need(
    ids.reduce((n, id) => n + Object.keys(tasks[id].menu).length, 0) === 190,
  );
  for (const id of ids) {
    const t = tasks[id];
    need(
      Object.entries(t.menu).every(
        ([k, x]) =>
          Object.hasOwn(names, k) &&
          x.period.length === 6 &&
          x.period.every((p) => Number.isSafeInteger(p) && p > 0) &&
          x.aliases.every((k) => Object.hasOwn(names, k)) &&
          /^[0-9a-f]{64}$/.test(x.map),
      ),
    );
    need(
      Object.keys(rules).every((key) => Object.hasOwn(t.menu, t.votes[key])),
    );
  }
  const base = ids.map((id) => table(id, "free", 0, "base"));
  for (const rule of Object.keys(rules)) {
    const policy = policies[rule];
    const costs = base.map((b) => b.losses[rule]);
    const excess = base.map((b) => b.losses[rule] - b.oracle);
    need(
      costs.reduce((a, b) => a + b, 0) === 28 * policy.sum_fs &&
        Math.max(...costs) === 28 * policy.worst_fs &&
        excess.filter((v) => v === 0).length === policy.minimax_choices &&
        excess.reduce((a, b) => a + b, 0) === 28 * policy.sum_excess_fs,
    );
  }
  for (const m of modes) {
    need(
      sum(m, 0, "low") === 179428 * 28 &&
        sum(m, tie[m], "low") === 0 &&
        sum(m, tie[m] - 1, "low") > 0,
    );
    for (const id of changed)
      for (const view of ["low", "high"]) {
        let cursor = 0;
        for (const seg of paths[m][id][view]) {
          need(seg[0] === cursor && seg[1] > cursor);
          for (const x of [cursor, Math.floor((cursor + seg[1]) / 2), seg[1]])
            table(id, m, x, view);
          cursor = seg[1];
        }
        need(cursor === through);
      }
  }
  return {
    data,
    ids,
    changed,
    modes,
    names,
    rules,
    labels,
    start,
    state,
    encode,
    delta,
    sum,
    table,
    curve,
    csv,
  };
};
