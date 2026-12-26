// Use the existing carrier's physical reflection and 2×2 overlap tests.
// A span is one square and three disjoint sets of singleton pairs.
"use strict";
const Fallback = ((carrier) => {
  const orders = [
    [0, 1, 2],
    [0, 2, 1],
    [1, 0, 2],
    [1, 2, 0],
    [2, 0, 1],
    [2, 1, 0],
  ];
  const keys = ["fixed", "ready", "previous", "preferred", "three", "any"];
  const compare = (x, y) => {
    for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return x[i] - y[i];
    return 0;
  };
  const bits = (a) => {
    let n = 0;
    while (a) {
      n++;
      a &= a - 1;
    }
    return n;
  };
  function catalog(data) {
    const grid = carrier.grid(data.grid);
    const available = new Set(grid.free.map((p) => p.addr));
    const byAddress = new Map(grid.free.map((p) => [p.addr, p]));
    if (
      available.size !== data.map.tiles.available ||
      available.size !== grid.free.length
    )
      throw Error("The saved grid does not match its inventory.");
    const anchorSets = [
      [1, 1],
      [2, 2],
    ].map(
      (size) =>
        new Map(
          carrier
            .reflected(grid, carrier.shapes(grid, size))
            .map((pair) => [pair[0].addr, pair]),
        ),
    );
    if (anchorSets[0].size !== 80 || anchorSets[1].size !== 54)
      throw Error("Unexpected reflected positions.");
    const ready = data.ready.map((ids) => {
      const set = [0, 1, 2, 3].map((j) =>
        anchorSets[+(j === 3)].get(ids[2 * j]),
      );
      if (
        set.includes(undefined) ||
        compare(carrier.addresses(set), ids) !== 0 ||
        carrier.selected(set).size !== 14
      )
        throw Error("Check the prepared panel.");
      return set;
    });
    return { grid, available, byAddress, ready, data };
  }

  function parse(raw, available) {
    if (typeof raw !== "string" || raw.length > 4096)
      throw Error("Enter a shorter list of site numbers.");
    const s = raw.trim();
    if (!s) return [];
    if (!/^\d+(?:(?:\s+|\s*,\s*)\d+)*$/.test(s))
      throw Error("Use whole site numbers separated by commas or spaces.");
    const ids = s.split(/[\s,]+/).map(Number);
    const seen = new Set();
    for (const id of ids) {
      if (!Number.isSafeInteger(id) || id > 1023)
        throw Error("Enter a site number from 0 to 1,023.");
      if (!available.has(id))
        throw Error("Site " + id + " was not free on this map.");
      if (seen.has(id)) throw Error("Site " + id + " appears twice.");
      seen.add(id);
    }
    return [...seen].sort((a, b) => a - b);
  }

  const branches = (panel) => panel.map((p) => p[0].branch).join(".");
  function score(panel, base) {
    const ids = carrier.addresses(panel);
    let moves = 0,
      edits = 0,
      flips = 0;
    ids.forEach((a, i) => {
      if (i % 2 === 0 && a >> 5 !== base[i] >> 5) moves++;
      if (a !== base[i]) edits++;
      flips += bits(a ^ base[i]);
    });
    return [moves, edits, flips, ...ids];
  }

  function solve(model, losses) {
    if (
      !Array.isArray(losses) ||
      losses.length !== new Set(losses).size ||
      losses.some((a) => !Number.isSafeInteger(a) || !model.available.has(a))
    )
      throw Error("Invalid withdrawal list.");
    const { data, grid, ready } = model;
    const omitted = new Set(losses);
    const cells = grid.cells.map((p) => ({
      ...p,
      free: p.free && !omitted.has(p.addr),
    }));
    const current = {
      ...grid,
      cells,
      free: grid.free.filter((p) => !omitted.has(p.addr)),
    };
    const best = Object.fromEntries(
      keys.map((k) => [k, { count: 0, routes: new Set(), option: null }]),
    );
    function add(key, panel, n, rank, route) {
      const q = best[key];
      q.count += n;
      q.routes.add(route);
      if (!q.option || compare(rank, q.option.rank) < 0)
        q.option = { panel, rank };
    }
    const base = data.ready[0];
    ready.forEach((panel, i) => {
      const sites = [...carrier.selected(panel).keys()];
      if (sites.some((k) => !cells[k].free)) return;
      const value = score(panel, base),
        route = branches(panel);
      add("ready", panel, 1, value, route);
      if (i === 0) add("fixed", panel, 1, value, route);
    });
    const labels = new Set(data.routes.map((r) => r.join(".")));
    const preferred = branches(ready[0]),
      previous = data.previous.join(".");
    const space = carrier.plan(current, 14, true);
    for (const { x, y, z, square, size } of space.spans) {
      // Local addresses on different branches cannot conflict once
      // the square is fixed. Minimize each additive cost separately.
      const perRole = [x, y, z].map((pool) =>
        [0, 1, 2].map((j) => {
          const a = base[2 * j],
            b = base[2 * j + 1];
          let chosen = null,
            low = Infinity;
          for (const pair of pool) {
            const u = pair[0].addr,
              v = pair[1].addr;
            const value =
              (((u !== a) + (v !== b)) * 21 + bits(u ^ a) + bits(v ^ b)) *
                1024 +
              u;
            if (value < low) {
              low = value;
              chosen = pair;
            }
          }
          return chosen;
        }),
      );
      for (const seq of orders) {
        const panel = [...seq.map((axis, j) => perRole[axis][j]), square];
        const route = branches(panel),
          value = score(panel, base);
        add("any", panel, size, value, route);
        if (labels.has(route)) add("three", panel, size, value, route);
        if (route === preferred) add("preferred", panel, size, value, route);
        if (route === previous) add("previous", panel, size, value, route);
      }
    }
    if (best.any.count !== space.count * 6)
      throw Error("Ordered panel count changed.");
    for (const k of keys) {
      const row = best[k],
        placements = row.option
          ? carrier.selected(row.option.panel)
          : new Map();
      if (
        row.count &&
        (placements.size !== 14 ||
          [...placements.keys()].some((idx) => !cells[idx].free))
      )
        throw Error("Placement touches an unavailable site.");
      row.selected = placements;
      row.routes = row.routes.size;
    }
    return best;
  }

  function record(model, losses, key, state = solve(model, losses)) {
    if (!keys.includes(key)) throw Error("Unknown policy.");
    const rows = {};
    for (const k of keys) {
      const r = state[k];
      rows[k] = {
        panels: r.count,
        branches: r.routes,
        addresses: r.option ? r.option.rank.slice(3) : null,
        sites: [...r.selected.keys()]
          .map((i) => model.grid.cells[i].addr)
          .sort((a, b) => a - b),
      };
    }
    return {
      schema: "sv-branch-export-1",
      map: model.data.map.free_sha256,
      certificate: model.data.certificate,
      selected: key,
      lost: losses.slice().sort((a, b) => a - b),
      policies: rows,
      decision: "HOLD",
      physical: false,
      submitted: false,
      assigned: false,
      approved: false,
    };
  }
  return { catalog, parse, solve, keys, record };
})(
  typeof ShuttleGrid === "undefined"
    ? require("../../../view/logic.js")
    : ShuttleGrid,
);
if (typeof module !== "undefined") module.exports = Fallback;
