/* Physical coordinates in nanometres. No inferred connection is drawn. */
"use strict";
const SVDrawing = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const W = 202080,
    H = 154980;
  const color = {
    Direct: "#4aedc4",
    Neural: "#ffbb57",
    "Skip 8": "#70bcff",
    shared: "#dbeaf1",
    rising: "#ffbb57",
    falling: "#4aedc4",
  };
  const library = new Map();
  function node(type, attrs) {
    const result = document.createElementNS(NS, type);
    for (const [name, value] of Object.entries(attrs))
      result.setAttribute(name, value);
    return result;
  }
  function pathStrings(mode) {
    if (library.has(mode)) return library.get(mode);
    const background = ["", "", "", ""];
    const plots = SV.geometry(mode).map((segments) => {
      let path = "";
      for (const [x, y, u, v, layer] of segments) {
        const stroke = "M" + x + " " + y + (x === u ? "V" + v : "H" + u);
        background[layer - 1] += stroke;
        path += stroke;
      }
      return path;
    });
    const world = { background, plots };
    library.set(mode, world);
    return world;
  }
  function group(entry, net, load) {
    if (load) {
      const row = entry.filtered.get(net);
      if (!row) return null;
      return row[1].startsWith("-") ? "rising" : "falling";
    }
    if (entry.shared.has(net)) return "shared";
    return entry.lanes.find((l) => l.nets.has(net))?.method || null;
  }
  function visible(entry, load) {
    return load ? entry.changes.map((x) => x[0]) : [...entry.all];
  }
  function picture(entry, s, focus = "all", pick = -1) {
    const { background, plots } = pathStrings(entry.mode);
    const load = s.tab === "loads",
      list = visible(entry, load);
    const svg = node("svg", {
      viewBox: "0 0 " + W + " " + H,
      role: "img",
      xmlns: NS,
      preserveAspectRatio: "xMidYMid meet",
    });
    const title = node("title", {});
    title.textContent =
      entry.mode +
      " · " +
      (load ? "Load direction reversals" : "Selected timing nets") +
      " · Q " +
      SV.hex(SV.bits(s.k)) +
      " · " +
      SV.corners[s.c];
    svg.append(title, node("rect", { width: W, height: H, fill: "#102b32" }));
    const world = node("g", {
      transform: "translate(0 " + H + ") scale(1 -1)",
      fill: "none",
      "stroke-linejoin": "round",
      "stroke-linecap": "round",
    });
    svg.append(world);
    const draw = (d, width, ink, opacity) => {
      if (d)
        world.append(
          node("path", { d, stroke: ink, "stroke-width": width, opacity }),
        );
    };
    const strokes = ["#35535a", "#3e6164", "#4d6c73", "#5b7777"];
    for (const [i, d] of background.entries())
      draw(d, [200, 225, 238, 330][i], strokes[i], 0.75);
    const sets = new Map();
    for (const id of list) {
      const family = group(entry, id, load);
      if (!family || !(focus === "all" || focus === family)) continue;
      sets.set(family, (sets.get(family) || "") + plots[id]);
    }
    const paths = [...sets.entries()].sort(
      ([a], [b]) => Number(b === "shared") - Number(a === "shared"),
    );
    draw(paths.map((a) => a[1]).join(""), 1460, "#071a21", 0.8);
    for (const [label, d] of paths) {
      draw(
        d,
        label === "shared" ? 650 : 970,
        color[label],
        pick >= 0 ? 0.25 : label === "shared" ? 0.93 : 1,
      );
    }
    if (!load) {
      const dot = (pair, fill, r) => {
        const [x, y] = pair;
        world.append(
          node("circle", {
            cx: x,
            cy: y,
            r,
            fill,
            stroke: "#0a242b",
            "stroke-width": 550,
          }),
        );
      };
      if (entry.all.size) dot(entry.board.instances[0], color.shared, 1450);
      for (const lane of entry.lanes)
        if (focus === "all" || focus === lane.method) {
          for (const bit of lane.ends)
            dot(
              entry.board.instances[1 + 32 * lane.lane + bit],
              color[lane.method],
              1750,
            );
        }
    }
    if (pick >= 0) {
      const label = group(entry, pick, load);
      const coords = SV.geometry(entry.mode)[pick];
      draw(plots[pick], 2370, "#05171a", 1);
      draw(plots[pick], 1310, color[label] || "#fff", 1);
      if (coords.length) {
        const [x, y] = coords[0];
        world.append(
          node("circle", {
            cx: x,
            cy: y,
            r: 2770,
            stroke: "#ffffff",
            "stroke-width": 350,
          }),
        );
      }
    }
    return svg;
  }
  function closest(entry, load, x, y) {
    let nearest = -1,
      best = Infinity;
    for (const id of visible(entry, load))
      for (const [a, b, u, v] of SV.geometry(entry.mode)[id]) {
        const dx = Math.max(0, a - x, x - u),
          dy = Math.max(0, b - y, y - v),
          ds = dx * dx + dy * dy;
        if (ds < best) {
          nearest = id;
          best = ds;
        }
      }
    return nearest;
  }
  return { color, picture, visible, closest, group, W, H };
})();
