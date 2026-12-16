/* Pure transforms. Durations are integer femtoseconds unless the field says otherwise. */
(function (scope) {
  "use strict";
  const mean = (array) =>
    array.length ? array.reduce((a, b) => a + b, 0) / array.length : null;
  const uniq = (rows) => [...new Set(rows)];
  const methods = {
    product: ["prefix", "wallace"],
    filter: ["learned", "signed"],
  };
  function costData(data, set) {
    if (set === "future") return data.gain;
    if (set === "extension") return data.extension;
    if (set === "repeat") return data.costs;
    if (set !== "initial") throw Error("unknown trial");
    const [task, method] = data.incomplete;
    return data.costs.map((t) => {
      if (t.task !== task) return t;
      const options = {
        ...t.options,
        [method]: { ...t.options[method], period: null, right: null },
      };
      return { ...t, options, best: null };
    });
  }
  function costChoice(t, policy) {
    const proposal = t.policies[policy];
    const label =
      proposal?.selection ||
      (policy === "oracle"
        ? Object.keys(t.options).reduce((a, b) =>
            t.options[a].ideal <= t.options[b].ideal ? a : b,
          )
        : policy);
    const row = t.options[label];
    const values =
      proposal?.members ||
      (proposal
        ? ["signed", proposal.partner]
        : policy === "oracle"
          ? Object.keys(t.options)
          : [label]);
    const valid = t.best !== null && row.period !== null;
    const minimum = valid
      ? Math.min(...values.map((k) => t.options[k].period))
      : null;
    return {
      available: minimum,
      menu: valid ? (100 * (minimum - t.best)) / t.best : null,
      choice: valid ? (100 * (row.period - minimum)) / t.best : null,
      policy,
      selected: label,
      via: values,
      rtl: row.rtl,
      ideal: row.ideal,
      flags: row.flags,
      period: row.period,
      regret: valid ? (100 * (row.period - t.best)) / t.best : null,
    };
  }
  function costs(data, set, pick, reference) {
    const cases = costData(data, set);
    const all = cases.map((t) => {
      const a = costChoice(t, pick),
        b = costChoice(t, reference);
      const diff =
        a.regret === null || b.regret === null ? null : a.regret - b.regret;
      return {
        task: t.task,
        a,
        b,
        best: t.best,
        change: diff,
        different: a.rtl !== b.rtl,
        options: t.options,
      };
    });
    const ready = all.filter((r) => r.change !== null);
    const counts = {
      lower: ready.filter((x) => x.change < 0).length,
      tied: ready.filter((x) => x.change === 0).length,
      higher: ready.filter((x) => x.change > 0).length,
    };
    return {
      all,
      ready: ready.length,
      counts,
      changed: all.filter((x) => x.different).length,
      a: mean(ready.map((x) => x.a.regret)),
      b: mean(ready.map((x) => x.b.regret)),
      change: mean(ready.map((x) => x.change)),
    };
  }
  function layout(data, family, key, corner) {
    const group = data.transfer.filter(
      (x) => x.family === family && x.case === key,
    );
    const views = group.filter((x) => x.corner === corner);
    if (views.length !== 2 || group.length !== 6) throw Error("coverage");
    return {
      group,
      views,
      complete: group.filter((x) => x.delta !== null).length,
      stable: group.every((x) => x.winner && x.winner === group[0].winner),
    };
  }
  function footprints(plate, t, highlight) {
    if (plate.layout !== t.layout) throw Error("different assignment");
    const selected =
      highlight === "all" ? t.lanes : [t.lanes[Number(highlight)]];
    const paths = t.case !== "worst";
    const active = paths ? selected.map((i) => plate.paths[t.case][i]) : [];
    const lit = paths
      ? new Set(active.filter(Boolean).flat())
      : new Set(
          plate.cells.flatMap((cell, k) =>
            selected.includes(cell[4]) ? [k] : [],
          ),
        );
    return {
      lit,
      selected,
      paths,
      active,
      supported: active.filter(Boolean).length,
    };
  }
  // Both insets cover the same physical span. The viewBox uses the SVG top left.
  function focusWindows(placements, views, highlight) {
    if (highlight === "all" || views[0].case === "worst") return {};
    let span = 32000;
    const rows = {};
    for (const t of views) {
      const p = placements[t.layout];
      const { lit } = footprints(p, t, highlight);
      if (!lit.size) continue;
      const cells = Array.from(lit, (i) => p.cells[i]);
      const left = Math.min(...cells.map((a) => a[0])),
        right = Math.max(...cells.map((a) => a[0] + a[2]));
      const top = p.extent[1] - Math.max(...cells.map((a) => a[1] + p.row)),
        bottom = p.extent[1] - Math.min(...cells.map((a) => a[1]));
      span = Math.max(span, right - left + 9850, bottom - top + 9850);
      rows[t.layout] = [(left + right) / 2, (bottom + top) / 2];
    }
    span = Math.ceil(span / 1000) * 1000;
    return Object.fromEntries(
      Object.entries(rows).map(([layout, center]) => {
        const origin = center.map((x, i) =>
          Math.max(
            0,
            Math.min(placements[layout].extent[i] - span, x - span / 2),
          ),
        );
        return [layout, [...origin, span, span]];
      }),
    );
  }
  function decision(command, policy) {
    const r = command.rules[policy];
    const diffs = command.times.map(([a, b]) => b - a);
    const leads = [Math.min(...diffs), -Math.max(...diffs)];
    const uniform = leads[0] > 0 ? 0 : leads[1] > 0 ? 1 : null;
    function choose(index) {
      return {
        index,
        label: methods[command.family][index],
        opposite: uniform !== null && index !== uniform,
        passes: Math.min(leads[index], command.headroom) > 50000,
        cost: mean(command.times.map((t) => t[index] - Math.min(...t))),
      };
    }
    return {
      ...command,
      forecast: r,
      diffs,
      leads,
      uniform,
      changed: r.lead !== r.winner,
      original: choose(r.winner),
      raw: choose(r.lead),
      swapped: choose(r.last),
    };
  }
  function ties(data, kind, family, policy, once) {
    const seen = new Set();
    const all = data.commands
      .filter((x) => {
        if (x.kind !== kind || (family !== "all" && family !== x.family))
          return false;
        if (once && seen.has(x.signature)) return false;
        seen.add(x.signature);
        return true;
      })
      .map((x) => decision(x, policy));
    const count = (test) => all.filter(test).length;
    return {
      all,
      n: all.length,
      uniform: count((x) => x.uniform !== null),
      ties: count((x) => x.forecast.tie),
      changed: count((x) => x.changed),
      qualified: count((x) => x.forecast.score > 50000),
      wrong: [
        count((x) => x.original.opposite),
        count((x) => x.raw.opposite),
        count((x) => x.swapped.opposite),
      ],
      average: [
        mean(all.map((x) => x.original.cost)),
        mean(all.map((x) => x.raw.cost)),
      ],
    };
  }
  function loading(data, layout, population, boundary) {
    const study = data.loading[layout];
    const col = { cut: 0, grounded: 1 }[boundary];
    if (col === undefined || !study.groups.includes(population))
      throw Error("Unknown capacitance comparison");
    const values = Object.entries(study.wires)
      .filter(([, s]) => s.sets.includes(population))
      .map(([net, s]) => {
        const contrast = s.filler[col] - s.bare[col];
        const opposite = contrast * s.delta < 0;
        const tieChange = (contrast === 0) !== (s.delta === 0);
        return { net, ...s, contrast, opposite, tieChange };
      })
      .sort(
        (a, b) =>
          a.delta - b.delta || (a.net < b.net ? -1 : a.net > b.net ? 1 : 0),
      );
    const count = (fn) => values.filter(fn).length;
    return {
      values,
      lower: count((r) => r.delta < 0),
      equal: count((r) => r.delta === 0),
      higher: count((r) => r.delta > 0),
      opposite: count((r) => r.opposite),
      tieChange: count((r) => r.tieChange),
      open: count((r) => r.original === "open"),
      missing: population.startsWith("draws") ? study.unresolved : [],
    };
  }

  function bank(data, corner) {
    const { anchors, extra, plan } = data.stored;
    const { old_short_ps: short, coupled } = anchors[corner];
    const earlier = (key, label, ps, entry) => ({
      key,
      label,
      ps,
      values: entry.values,
      pin: entry.pin_period_fs,
      fine: key === "short" ? coupled.refined.values : null,
      errors: entry.errors.length,
      kind: "anchor",
      flags: [],
    });
    const rows = [earlier("short", "Short probe", short, coupled.probe)];
    for (const [key, ps] of Object.entries(plan[corner])) {
      const point = extra?.[corner]?.points[key];
      const one = point?.measurements?.probe;
      rows.push({
        key,
        label: "Level " + key.toUpperCase(),
        ps,
        values: one?.reads ?? null,
        pin: one?.pin.period_fs ?? null,
        fine: point?.measurements?.refined.reads ?? null,
        errors: one?.wrong.length ?? null,
        kind: point ? "registered" : "pending",
        flags: point?.flags ?? [],
      });
    }
    rows.push(earlier("guard", "Wide guard", 5000, coupled.guard));
    return { rows, summary: extra?.[corner]?.comparison ?? null };
  }
  function groupRead(item, lane) {
    const a = item.values?.[lane] ?? [null, null],
      b = item.fine?.[lane] ?? null;
    if (
      a[0] === null ||
      a[0] !== a[1] ||
      item.flags.length ||
      (b && b.some((x) => x !== a[0]))
    )
      return { value: null, low: null, word: null };
    return { value: a[0], low: (a[0] & 3) === 0, word: a[0] === 28 };
  }
  function probes(data, layout, trial, key) {
    const x = data.pulses.aliases[layout][trial][key];
    const lanes = x.lanes.map((l) => {
      const forecast = ["binary", "signed"].includes(l.method);
      const match = key === "b" && l.bit !== null ? l.bit === forecast : null;
      return { ...l, forecast, match };
    });
    function count(k) {
      return [
        lanes.filter((l) => l[k] === true).length,
        lanes.filter((l) => l[k] != null).length,
      ];
    }
    return {
      ...x,
      lanes,
      bit: count("bit"),
      bytes: count("byte"),
      matches: count("match"),
    };
  }

  function spacings(data, setting) {
    return Object.values(data.pulses.levels)
      .map(({ fixed, half }) => {
        const get = (arm) => {
          const p = arm.pin[setting];
          return {
            high_ps: arm.width,
            pin_fs: p.period,
            clocks_fs: [p.highs[0], p.low, p.highs[1]],
            bytes: arm.values,
            wrong: p.wrong.length,
            prior: arm.previous,
            run: arm.run,
          };
        };
        const a = get(fixed),
          b = get(half);
        return {
          period: fixed.period,
          fixed: a,
          half: b,
          delta: a.pin_fs - b.pin_fs,
          shared: a.run === b.run,
        };
      })
      .sort((a, b) => a.period - b.period);
  }

  function integrals(data, solver) {
    const j = solver === "base" ? 0 : 1;
    const masks = ["idle", "direct", "signed", "binary", "skew", "all"];
    return ["four", "exchange4"].flatMap((layout) => {
      const table = data.pulses.rail[layout];
      return masks.map((mask) => {
        const absolute = table.absolute_aJ[mask][j];
        const idle = table.absolute_aJ.idle[j];
        return {
          layout,
          mask,
          setting: solver,
          absolute_aJ: absolute,
          idle_aJ: idle,
          paired_aJ:
            mask === "idle"
              ? null
              : (table.relative[mask]?.difference_aJ[j] ?? null),
        };
      });
    });
  }
  scope.SV_LAB = {
    probes,
    spacings,
    integrals,
    mean,
    uniq,
    methods,
    costData,
    costs,
    costChoice,
    layout,
    footprints,
    focusWindows,
    decision,
    ties,
    bank,
    groupRead,
    loading,
  };
})(typeof window === "undefined" ? module.exports : window);
