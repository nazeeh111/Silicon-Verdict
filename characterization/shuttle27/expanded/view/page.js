"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const data = JSON.parse($("data").textContent);
  const fmt = (n) => n.toLocaleString("en-US");
  const numberPrice = (x) => "€" + fmt(x);
  const hex = (n) => n.toString(16).padStart(2, "0").toUpperCase();
  const active = (id, on) => $(id).setAttribute("aria-pressed", String(on));
  let current = "latest",
    tiles = 14,
    mirror = true,
    exclude = -1,
    index = 0,
    model,
    g;
  function clear(node) {
    node.replaceChildren();
  }
  function append(parent, tag, value, css = "") {
    const e = document.createElement(tag);
    if (value != null) e.textContent = String(value);
    if (css) e.className = css;
    parent.append(e);
    return e;
  }
  const svg = (parent, type, props, value) => {
    const el = document.createElementNS("http://www.w3.org/2000/svg", type);
    for (const [k, v] of Object.entries(props)) el.setAttribute(k, String(v));
    if (value !== undefined) el.textContent = value;
    parent.append(el);
    return el;
  };
  const labels = { F: "available", R: "reserved", U: "occupied" };
  const colors = { F: "#76d4bc", R: "#607788", U: "#2e495e" };
  let plane,
    layoutKey = "";
  function draw(pairs) {
    const m = $("map"),
      marked = ShuttleGrid.selected(pairs);
    const ids = ShuttleGrid.addresses(pairs);
    const width = 462 / g.w,
      height = 424 / g.h;
    const left = (x) => 40 + x * width + (x >= g.w / 2 ? 9 : 0);
    const top = (y) =>
      25 + (g.h - 1 - y) * height + ((g.h - 1 - y) >> 1) * (14 / (g.h / 2 - 1));
    function text(parent, x, y, str, fill = "#bcd1df", size = 12) {
      return svg(
        parent,
        "text",
        {
          x,
          y,
          "font-size": size,
          "font-weight": 600,
          "text-anchor": "middle",
          fill,
          "font-family": "ui-monospace,Menlo,Consolas,monospace",
        },
        str,
      );
    }
    const id = current + "." + exclude;
    if (id !== layoutKey) {
      layoutKey = id;
      clear(m);
      svg(m, "title", { id: "svgTitle" }, "IHP 27a candidate layout");
      svg(m, "desc", { id: "svgDesc" });
      const base = svg(m, "g", { "aria-hidden": "true" });
      for (let x = 0; x < g.w; x++) text(base, left(x) + width / 2, 15, x);
      for (let y = 0; y < g.h; y++)
        if (y % 2 === 1 || y === 0) text(base, 19, top(y) + height / 2 + 4, y);
      for (const p of g.cells) {
        const x = left(p.x),
          y = top(p.y);
        const cell = svg(
          base,
          "g",
          p.free || p.removed ? { class: "hit", "data-address": p.addr } : {},
        );
        const info =
          p.addr === null ? "no digital address" : "address " + p.addr;
        svg(
          cell,
          "title",
          {},
          "(" +
            p.x +
            ", " +
            p.y +
            ") · " +
            (p.removed ? "removed" : labels[p.state]) +
            " · " +
            info,
        );
        svg(cell, "rect", {
          x: x + 1,
          y: y + 1,
          width: width - 2,
          height: height - 2,
          rx: 1.9,
          fill: p.removed ? "#ea928d" : colors[p.state],
        });
        if (p.removed)
          svg(cell, "path", {
            d:
              "M" +
              (x + 5) +
              " " +
              (y + 3) +
              " L" +
              (x + width - 5) +
              " " +
              (y + height - 3) +
              " M" +
              (x + width - 5) +
              " " +
              (y + 3) +
              " L" +
              (x + 5) +
              " " +
              (y + height - 3),
            "pointer-events": "none",
            stroke: "#4a2220",
            "stroke-width": 1.7,
          });
      }
      plane = svg(m, "g", { "pointer-events": "none", "aria-hidden": "true" });
    }
    clear(plane);
    $("svgDesc").textContent =
      g.w +
      " columns, " +
      g.h +
      " rows, " +
      g.free.length +
      " usable tile positions on this screen. " +
      (ids.length
        ? "Selected addresses " + ids.join(", ")
        : "No selected placement.");
    for (const [i, block] of marked) {
      const p = g.cells[i],
        x = left(p.x),
        y = top(p.y);
      svg(plane, "rect", {
        x: x + 0.8,
        y: y + 0.8,
        width: width - 1.6,
        height: height - 1.6,
        rx: 1.5,
        fill: "#ffbc70",
        stroke: "#1e1810",
        "stroke-width": 0.6,
      });
      if (block.anchor)
        text(
          plane,
          x + width / 2,
          y + height / 2 + 4,
          block.group,
          "#3b2711",
          12,
        );
    }
  }
  function choose(n) {
    index = Math.min(model.count - 1, Math.max(0, n));
    const ok = model.count > 0;
    const pairs = ok ? model.at(index) : [];
    $("step").value = ok ? index + 1 : 1;
    $("prev").disabled = !ok || index === 0;
    $("next").disabled = !ok || index === model.count - 1;
    $("position").textContent = ok
      ? "Option " +
        fmt(index + 1) +
        " of " +
        fmt(model.count) +
        " · Selector addresses"
      : "No valid placement on this drawing.";
    const box = $("addresses");
    clear(box);
    for (const [i, [a, b]] of pairs.entries()) {
      const row = append(box, "div", null, "route");
      append(row, "b", String(i + 1));
      append(row, "span", a.addr + " / " + b.addr);
      append(
        row,
        "small",
        "· " +
          (a.members.length === 4
            ? "2×2"
            : a.members.length === 2
              ? "1×2"
              : "1×1"),
      );
    }
    const matches =
      current === "latest" &&
      tiles === 14 &&
      JSON.stringify(ShuttleGrid.addresses(pairs)) ===
        JSON.stringify(data.panel);
    $("evidence").textContent = !ok
      ? current === "old"
        ? "All 14 openings were on one row across two branches. Try two single tiles."
        : "Change the tile constraint to try another placement."
      : matches
        ? "These eight addresses were tested in the digital simulation below."
        : "This option shows geometric fit only. It has no allocation or signoff.";
    $("mapTitle").textContent = !ok
      ? "No fit"
      : matches
        ? "Simulated positions"
        : "Example positions";
    draw(pairs);
  }
  function refresh(reset = false) {
    const item = ShuttleGrid.sizes[tiles];
    const record = data[current];
    active("early", current === "old");
    active("late", current === "latest");
    $("tiles").value = tiles;
    if (reset) {
      exclude = -1;
      clear($("omit"));
      $("omit").add(new Option("None", "-1"));
      for (const t of ShuttleGrid.grid(record).free)
        $("omit").add(
          new Option(
            "Address " + t.addr + " · (" + t.x + ", " + t.y + ")",
            t.addr,
          ),
        );
    }
    $("omit").value = exclude;
    const locked = !item.shape;
    $("sym").disabled = locked;
    $("sym").checked = locked || mirror;
    g = ShuttleGrid.grid(record, exclude);
    model = ShuttleGrid.plan(g, tiles, locked || mirror);
    $("count").textContent = fmt(model.count);
    $("unit").textContent =
      model.unit === "footprint pairs" ? "Footprint pairs" : "Address sets";
    $("price").textContent = numberPrice(data.costs[tiles]);
    $("priceLabel").textContent =
      tiles === 14 ? "Extrapolated cost" : "Estimated cost";
    $("intent").textContent = item.intent;
    $("available").textContent =
      g.free.length + " / " + g.cells.length + " free";
    $("removed").hidden = exclude === -1;
    const loss =
      exclude !== -1
        ? ShuttleGrid.plan(ShuttleGrid.grid(record), tiles, locked || mirror)
            .count - model.count
        : 0;
    $("filterNote").textContent =
      exclude !== -1
        ? fmt(loss) +
          " " +
          model.unit +
          " lost by removing address " +
          exclude +
          ". Select it again on the drawing to restore it."
        : locked
          ? "Reflection is fixed for this experiment. Each block needs its own branch."
          : "Try the same block index on opposite sides, or allow any two different branches.";
    $("step").max = Math.max(1, model.count);
    $("step").disabled = model.count < 2;
    choose(0);
  }

  let moment = "after";
  function compare() {
    const row = data.trials[$("trial").value];
    const outputs = $("reply");
    clear(outputs);
    active("before", moment === "before");
    active("after", moment === "after");
    $("rx").textContent =
      "Command · " +
      hex(row[291].clean.cmd) +
      " → " +
      hex(row[291].swapped.cmd) +
      " hex";
    for (const addr of [291, 355]) {
      const r = row[addr],
        wrap = append(outputs, "div", null, "board");
      const bar = append(wrap, "div", null, "boardTitle");
      append(bar, "h3", "Selector " + addr);
      const changed = r.clean[moment] !== r.swapped[moment];
      append(
        bar,
        "span",
        changed ? "Swap visible" : "Swap hidden",
        "verdict" + (changed ? "" : " hidden"),
      );
      const method = addr === 291 ? "Neural" : "Direct";
      const mask = r.clean.mode & 15;
      const overwritten =
        !!(r.clean.mode & 128) && !!(mask & (addr === 291 ? 2 : 1));
      append(
        wrap,
        "p",
        method +
          " occupies both affected lanes. " +
          (overwritten
            ? "Bypass replaces their data."
            : "Both lanes hold their data."),
      );
      const table = append(wrap, "table");
      table.setAttribute("aria-label", "Byte values at selector " + addr);
      const header = append(append(table, "thead"), "tr");
      for (const s of ["Q address", "Correct", "Swapped"])
        append(header, "th", s).scope = "col";
      const rows = append(table, "tbody");
      for (const dst of [4, 10]) {
        const v = (t) =>
          Number.parseInt(t[moment].slice(2 * dst, 2 * dst + 2), 16);
        const line = append(rows, "tr");
        append(line, "th", dst + " · lane " + Math.floor(dst / 4)).scope =
          "row";
        append(line, "td", v(r.clean));
        append(
          line,
          "td",
          v(r.swapped),
          v(r.swapped) === v(r.clean) ? "" : "difference",
        );
      }
    }
    const lost = [291, 355].filter(
      (k) => row[k].clean.after === row[k].swapped.after,
    );
    $("issue").textContent =
      moment === "before"
        ? "The private command changed two bytes in both blocks. The stopped read catches the swap before the next clock pulses."
        : lost.length === 2
          ? "Both designs now store the bypass value in the affected lanes. The final scans agree with the healthy simulation."
          : lost.length === 1
            ? "At " +
              lost[0] +
              " the same two bytes look correct after capture. The earlier read exposes the fault."
            : "The swap is visible at both addresses.";
  }
  try {
    if (
      data.decision !== "HOLD" ||
      data.assigned !== false ||
      data.devices !== 0
    )
      throw new Error("invalid scope");
    $("early").onclick = () => {
      current = "old";
      refresh(true);
    };
    $("late").onclick = () => {
      current = "latest";
      refresh(true);
    };
    $("tiles").onchange = (e) => {
      tiles = +e.target.value;
      refresh();
    };
    $("omit").onchange = (e) => {
      exclude = +e.target.value;
      refresh();
    };
    $("sym").onchange = (e) => {
      mirror = e.target.checked;
      refresh();
    };
    $("step").oninput = (e) => choose(e.target.valueAsNumber - 1);
    $("prev").onclick = () => choose(index - 1);
    $("next").onclick = () => choose(index + 1);
    $("map").onclick = (e) => {
      const t = e.target.closest("[data-address]");
      if (t) {
        const addr = Number(t.dataset.address);
        exclude = addr === exclude ? -1 : addr;
        refresh();
      }
    };
    $("reset").onclick = () => {
      tiles = 14;
      mirror = true;
      current = "latest";
      refresh(true);
    };
    for (const label of Object.keys(data.trials))
      $("trial").add(new Option(label, label));
    $("before").onclick = () => {
      moment = "before";
      compare();
    };
    $("after").onclick = () => {
      moment = "after";
      compare();
    };
    $("trial").onchange = compare;
    refresh(true);
    compare();
    $("message").hidden = true;
    $("tool").hidden = false;
  } catch (error) {
    $("message").textContent =
      "The embedded records could not be checked. Reopen the original page.";
    $("write").hidden = true;
    throw error;
  }
})();
