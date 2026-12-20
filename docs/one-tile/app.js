"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const $all = (s) => [...document.querySelectorAll(s)];
  const text = (id, t) => {
    $(id).textContent = t;
  };
  function el(tag, cls = "", value = "") {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    n.textContent = value;
    return n;
  }
  function button(label, cls, fn) {
    const b = el("button", cls, label);
    b.type = "button";
    b.addEventListener("click", fn);
    return b;
  }
  function setGroup(node, val) {
    for (const b of node.querySelectorAll("button"))
      b.setAttribute("aria-pressed", String(b.dataset.value === String(val)));
  }
  function save(file, body, type) {
    const a = el("a");
    a.download = file;
    const url = URL.createObjectURL(new Blob([body], { type }));
    a.href = url;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function convert(f) {
    const [num, den = "1"] = f.split("/");
    const x = Number(num) / Number(den) / 1e9;
    return (x > 0 ? "+" : "") + x.toPrecision(4) + " fF";
  }
  const pvt = {
    ff: "1.32 V · −40 °C",
    tt: "1.20 V · 25 °C",
    ss: "1.08 V · 125 °C",
  };
  const roles = {
    Direct: "direct",
    Neural: "neural",
    "Skip 8": "skip",
    shared: "shared",
    rising: "neural",
    falling: "direct",
  };
  const labels = {
    rising: "Manual lower, strict higher",
    falling: "Manual higher, strict lower",
    shared: "Shared nets",
  };
  let state = SV.decode(location.hash),
    focus = state.focus,
    fault = state.fault,
    active,
    index = 0;
  const loadView = () => state.tab === "loads";
  const routeColor = (n) => roles[n] || "";
  const urlFor = (s) => location.href.split("#")[0] + SV.encode(s);
  function update(patch) {
    const old = state;
    state = { ...state, ...patch };
    if (state.tab !== old.tab || state.p !== old.p) state.focus = "all";
    if (!Object.hasOwn(patch, "fault")) state.fault = "none";
    focus = state.focus;
    fault = state.fault;
    if ($("detail").open) $("detail").close();
    $("address").hidden = true;
    text("copy-status", "");
    try {
      history.replaceState(null, "", SV.encode(state));
    } catch {
      /* Local files can restrict address changes. */
    }
    render();
  }
  function changedInputs(v) {
    const [a, b] = v.layouts,
      n = v.methods;
    if (a.winner === null || b.winner === null)
      return "An endpoint is missing for this input";
    if (a.winner === -1 || b.winner === -1)
      return "The gap is too small to call";
    return a.winner === b.winner
      ? n[a.winner] + " leads in both layouts"
      : n[a.winner] + " leads first. " + n[b.winner] + " leads after the swap.";
  }
  function heading(v) {
    const { row, layouts, methods } = v;
    const changed = v.layouts.map((t) => t.changes.length);
    switch (state.tab) {
      case "paths":
        text("headline", changedInputs(v));
        text(
          "lead",
          row[3] === "incomplete"
            ? "One or more lanes have no eligible reported path. Missing paths have no timing score."
            : row[3] === "unresolved"
              ? "At least one timing gap falls within the study’s ±50 ps uncertainty band."
              : "Both layouts receive the same operands. The smaller modeled setup period wins.",
        );
        break;
      case "loads": {
        const total = layouts.reduce((n, t) => n + t.panel.loads.count, 0);
        const sum = changed[0] + changed[1];
        text(
          "headline",
          SV.fmt(sum) +
            " of " +
            SV.fmt(total) +
            " wires " +
            (sum === 1 ? "changes" : "change") +
            " direction",
        );
        text(
          "lead",
          "Two diagnostic metal fills change these loads in opposite directions relative to the bare layout.",
        );
        const all = Object.values(svExperiment.panels).map((x) => x.loads);
        const n = all.reduce(
          (n, t) => n + t.opposite.filter((q) => q[3] > state.limit).length,
          0,
        );
        const count = all.reduce((n, t) => n + t.count, 0);
        text(
          "whole",
          SV.fmt(n) + " of " + SV.fmt(count) + " across all six layouts",
        );
        break;
      }
      case "serial":
        text(
          "headline",
          fault === "none"
            ? "Replay the simulated controller replies"
            : fault === "crc"
              ? "The checksum catches a bit error"
              : "The arithmetic check catches a wrong answer",
        );
        text(
          "lead",
          methods.join(" and ") +
            " · Trial " +
            (8 * state.k + 4 * state.carry + 1) +
            " · One simulated frame per image. No board connected.",
        );
    }
    $("board-view").hidden = state.tab === "serial";
    $("serial-view").hidden = state.tab !== "serial";
    $("show-loads").hidden = !loadView();
    $("load-panel").hidden = !loadView();
    $("classes").hidden = state.tab !== "paths";
  }
  function stamp(entries) {
    const root = $("legend");
    root.replaceChildren();
    const names = loadView()
      ? ["rising", "falling"]
      : [...entries.methods, "shared"];
    for (const item of ["all", ...names]) {
      const b = button(
        item === "all" ? "Show all" : labels[item] || item,
        "legend-item",
        () => {
          update({ focus: item === focus ? "all" : item });
          Array.from(root.children)
            .find((t) => t.dataset.group === item)
            ?.focus({ preventScroll: true });
        },
      );
      b.dataset.group = item;
      b.setAttribute("aria-pressed", String(item === focus));
      if (item !== "all") b.prepend(el("span", "swatch " + routeColor(item)));
      root.append(b);
    }
  }
  function laneReadout(l) {
    const r = el("div", "statline");
    const label = el("span", "lane", l.method);
    label.prepend(el("i", "swatch " + routeColor(l.method)));
    const bit = l.ends.length ? "Bit " + l.ends.join(", ") : "No path";
    const n = el(
      "strong",
      "number",
      l.score === null ? "—" : SV.ns(l.score) + " ns",
    );
    r.append(label, el("span", "bit", bit), n);
    return r;
  }
  function tileTitle(j) {
    return j === 0 ? "Original layout" : "Exchanged lanes";
  }
  function diagram(entry, j) {
    const title = tileTitle(j);
    const wrap = el("section", "layout");
    const heading = el("div", "layout-title");
    const caption = el("h2", "", title);
    const detail = el("span", "gap");
    if (loadView()) {
      detail.textContent =
        entry.changes.length + " / " + entry.panel.loads.count + " wires";
    } else if (entry.winner == null) {
      detail.textContent = "Incomplete";
    } else if (entry.winner < 0) {
      detail.textContent = SV.signed(entry.gap) + " ps · Unresolved";
    } else {
      const method = entry.lanes[entry.winner].method;
      detail.classList.add(routeColor(method));
      detail.textContent = method + " by " + SV.ps(entry.gap) + " ps";
    }
    heading.append(caption, detail);
    const figure = button("", "drawing", () => openDetail(j));
    figure.setAttribute(
      "aria-label",
      "Inspect " + title.toLowerCase() + " nets",
    );
    const svg = SVDrawing.picture(entry, state, focus);
    figure.append(svg, el("span", "enlarge", "Inspect ↗"));
    wrap.append(heading, figure);
    if (loadView()) {
      const during = el("div", "row-line");
      const selected = entry.onPath.length;
      during.append(
        el("span", "", "On selected paths"),
        el("strong", "", selected + " / " + entry.all.size),
      );
      const confirmed = entry.changes.filter((x) => x[4] > state.limit).length;
      const bound = el("div", "row-line");
      bound.append(
        el("span", "", "Confirmed by intervals"),
        el("strong", "", confirmed + " / " + entry.changes.length),
      );
      wrap.append(during, bound);
    } else {
      for (const lane of [...entry.lanes].sort((a, b) => a.lane - b.lane))
        wrap.append(laneReadout(lane));
      const note = el("div", "tinyline");
      note.append(
        el("span", "", entry.shared.size + " shared nets"),
        el("span", "", entry.all.size + " on selected paths"),
      );
      wrap.append(note);
    }
    return wrap;
  }
  function drawPanels(v) {
    $("boards").replaceChildren(...v.layouts.map(diagram));
    text(
      "caption",
      loadView()
        ? "The map highlights matching wires on the original routes. The cutoff applies to both absolute changes. Gray routes are outside the highlighted set."
        : "Each map draws archived signal centerlines, including fanout. Dots show register origins. Rows follow physical lane order. A gap of 50 ps or less is unresolved.",
    );
  }
  function classPanel(v) {
    const label = (x) =>
      ({
        first_both: v.methods[0] + " leads both",
        first_then_second: v.methods.join(" → "),
        second_then_first: v.methods.slice().reverse().join(" → "),
        second_both: v.methods[1] + " leads both",
        unresolved: "Within ±50 ps",
        incomplete: "Incomplete",
      })[x];
    text("flips", v.flips.count + " of 66 reverse");
    const strips = $("strips");
    strips.replaceChildren();
    for (const carry of [0, 1]) {
      const track = el("div", "track"),
        cells = el("div", "cells");
      track.append(el("span", "line-label", carry ? "1 → 0" : "0 → 1"), cells);
      for (let k = 0; k <= 32; k++) {
        const row = v.rows[carry * 33 + k];
        const tone = {
          first_both: roles[v.methods[0]],
          second_both: roles[v.methods[1]],
          first_then_second: "change",
          second_then_first: "change",
          incomplete: "missing",
          unresolved: "open",
        }[row[3]];
        const b = button(String(k), "class " + tone, () => {
          update({ k, carry });
          $("strips")
            .querySelector('[aria-pressed="true"]')
            .focus({ preventScroll: true });
        });
        const title =
          (carry ? "Falling" : "Rising") +
          " carry, " +
          k +
          " low ones, " +
          label(row[3]);
        b.title = title;
        b.setAttribute("aria-label", title);
        b.setAttribute(
          "aria-pressed",
          String(carry === state.carry && k === state.k),
        );
        b.tabIndex = k === state.k && carry === state.carry ? 0 : -1;
        b.addEventListener("keydown", (e) => {
          const target = {
            ArrowLeft: Math.max(0, k - 1),
            ArrowRight: Math.min(32, k + 1),
            ArrowUp: k,
            ArrowDown: k,
            Home: 0,
            End: 32,
          }[e.key];
          if (target === undefined) return;
          e.preventDefault();
          update({
            carry: e.key === "ArrowUp" ? 0 : e.key === "ArrowDown" ? 1 : carry,
            k: target,
          });
          $("strips")
            .querySelector('[aria-pressed="true"]')
            .focus({ preventScroll: true });
        });
        cells.append(b);
      }
      strips.append(track);
    }
    const key = $("class-key");
    key.replaceChildren();
    for (const [name, cls] of [
      [v.methods[0] + " twice", roles[v.methods[0]]],
      [v.methods[1] + " twice", roles[v.methods[1]]],
      ["Reversal", "change"],
      ["Unresolved", "open"],
      ["Missing", "missing"],
    ]) {
      const tag = el("span", "key", name);
      tag.prepend(el("span", "sample " + cls));
      key.append(tag);
    }
    text(
      "weighted",
      SV.pct(v.flips.weight, SV.weight) + " of uniform launches reverse",
    );
    const weight = BigInt(v.row[2]);
    text(
      "frequency",
      "Each number selects a low-one count. This class covers " +
        SV.fmt(weight) +
        " of " +
        SV.fmt(SV.weight) +
        " launches, or 1 in " +
        SV.fmt(SV.weight / weight) +
        ". Uniform weighting assumes independent operands and balanced carry directions.",
    );
  }
  function distribution() {
    const holder = $("scales");
    holder.replaceChildren();
    const rows = svExperiment.cutoffs.map((t, i) => {
      const values = Object.values(svExperiment.panels).flatMap(
        (d) => d.loads.opposite,
      );
      return [
        t,
        values.filter((x) => x[3] > i).length,
        values.filter((x) => x[4] > i).length,
      ];
    });
    rows.forEach(([t, n, cert], i) => {
      const b = button("", "scale", () => {
        update({ limit: i });
        $("scales").children[i].focus({ preventScroll: true });
      });
      b.setAttribute("aria-pressed", String(i === state.limit));
      const plot = el("span", "rail"),
        fill = el("span", "fill");
      fill.style.width = (100 * n) / rows[0][1] + "%";
      plot.append(fill);
      b.append(
        el("span", "", t === "0" ? "Sign only" : t + " fF"),
        plot,
        el("strong", "", n + " exact"),
        el("span", "", cert + " confirmed"),
      );
      holder.append(b);
    });
  }
  function serials(v) {
    setGroup($("fault"), fault);
    const parent = $("serials");
    parent.replaceChildren();
    for (const [j, entry] of v.layouts.entries()) {
      const result = SV.inspect(entry.sample, state, fault);
      const t = el("section", "transcript");
      t.append(
        el("h2", "", tileTitle(j)),
        el("strong", fault === "none" ? "ok" : "error", result.status),
      );
      const address = el("div", "bytes");
      for (const [k, x] of result.bank.entries()) {
        const mark = el("div", result.errors.includes(k) ? "changed" : "");
        mark.append(
          el("small", "", SV.hex(k < 8 ? k : k + 8, 2)),
          el("code", "", SV.hex(x, 2)),
        );
        mark.title =
          "Address " +
          mark.firstChild.textContent +
          " · Expected " +
          SV.hex(result.expected[k], 2);
        address.append(mark);
      }
      t.append(
        el("p", "", "Address and returned byte in hexadecimal"),
        address,
      );
      for (const [title, payload] of [
        ["Request", result.tx],
        ["Reply", result.rx],
      ]) {
        t.append(
          el("h3", "", title),
          el("code", "packet", payload.map((x) => SV.hex(x, 2)).join(" ")),
        );
      }
      t.append(
        el("h3", "", "Linux image SHA-256"),
        el("code", "digest", entry.panel.uart.sha256),
      );
      parent.append(t);
    }
  }
  function render() {
    const v = (active = SV.project(state));
    $("pair").value = state.p;
    $("rule").value = state.rule;
    $("ones").value = state.k;
    $("threshold").value = state.limit;
    $("closest").disabled = !v.closest;
    $("minus").disabled = state.k === 0;
    $("plus").disabled = state.k === 32;
    text("bit-count", state.k + (state.k === 1 ? " low one" : " low ones"));
    text("q", SV.hex(SV.bits(state.k)));
    text(
      "toggle",
      state.k === 31
        ? "Set bit 31 to 1"
        : state.k === 32
          ? "Set bit 31 to 0"
          : "Try all 32 ones",
    );
    text("pvt", pvt[state.c]);
    setGroup($("corner"), state.c);
    setGroup($("carry"), state.carry);
    setGroup(document.querySelector(".pages"), state.tab);
    const replay = state.tab === "serial";
    $("corner-control").disabled = replay;
    $("rule").disabled = replay;
    $("closest").hidden = replay;
    $("csv").hidden = replay;
    heading(v);
    if (replay) serials(v);
    else {
      stamp(v);
      drawPanels(v);
      if (loadView()) distribution();
      else classPanel(v);
    }
    const links = $("archives");
    links.replaceChildren();
    for (const [i, x] of v.layouts.entries()) {
      const link = el("a", "", tileTitle(i) + " · Archived DEF");
      link.href =
        "https://github.com/nazeeh111/Silicon-Verdict/blob/" +
        x.board.archive +
        "/final/def/tt_um_silicon_verdict.def";
      links.append(link);
    }
  }
  function netInfo() {
    const t = active.layouts[index],
      id = Number($("net").value || -1);
    $("magnified").replaceChildren(SVDrawing.picture(t, state, "all", id));
    const end = $("net").options.length - 1;
    $("prev-net").disabled = $("net").selectedIndex <= 0;
    $("next-net").disabled = $("net").selectedIndex >= end;
    if (id < 0) {
      text(
        "net-details",
        loadView()
          ? "No wires meet this cutoff."
          : "No reported path qualifies for this input.",
      );
      return;
    }
    const segments = SV.geometry(t.mode)[id];
    const family = SVDrawing.group(t, id, loadView());
    const span = segments.reduce((n, [x, y, u, v]) => n + u - x + v - y, 0);
    let note =
      (labels[family] || family) +
      " · " +
      segments.length +
      " segments · " +
      (span / 1000).toFixed(3) +
      " µm total centerline length including branches";
    if (loadView()) {
      const item = t.filtered.get(id);
      note += " · Manual " + convert(item[1]) + " · Strict " + convert(item[2]);
    }
    text("net-details", note);
  }
  function openDetail(i) {
    index = i;
    const entry = active.layouts[i],
      load = loadView();
    const ids = SVDrawing.visible(entry, load);
    text(
      "detail-title",
      tileTitle(i) + " · " + (load ? "Load changes" : "Selected nets"),
    );
    const select = $("net");
    select.replaceChildren(
      ...ids.map(
        (id, j) =>
          new Option(
            j + 1 + " / " + ids.length + "  " + entry.board.names[id],
            String(id),
          ),
      ),
    );
    if (!ids.length) select.add(new Option("No eligible nets", "-1"));
    select.disabled = !ids.length;
    const start = ids.find(
      (id) => focus === "all" || SVDrawing.group(entry, id, load) === focus,
    );
    if (start != null) select.value = String(start);
    netInfo();
    $("detail").showModal();
  }
  $("magnified").addEventListener("click", (e) => {
    const svg = $("magnified").querySelector("svg"),
      p = svg.createSVGPoint();
    p.x = e.clientX;
    p.y = e.clientY;
    const local = p.matrixTransform(svg.getScreenCTM().inverse());
    const id = SVDrawing.closest(
      active.layouts[index],
      loadView(),
      local.x,
      SVDrawing.H - local.y,
    );
    if (id >= 0) {
      $("net").value = String(id);
      netInfo();
    }
  });
  $("net").addEventListener("change", netInfo);
  for (const [name, step] of [
    ["prev-net", -1],
    ["next-net", 1],
  ])
    $(name).onclick = () => {
      $("net").selectedIndex += step;
      netInfo();
    };
  $("export").onclick = () => {
    const body = new XMLSerializer().serializeToString(
      $("magnified").firstChild,
    );
    save(
      active.layouts[index].mode +
        "-" +
        state.c +
        "-k" +
        state.k +
        "-" +
        state.tab +
        ".svg",
      body,
      "image/svg+xml",
    );
  };
  $("pair").onchange = (e) => update({ p: e.target.value });
  $("rule").onchange = (e) => update({ rule: e.target.value });
  $("ones").oninput = (e) => update({ k: Number(e.target.value) });
  $("threshold").onchange = (e) => update({ limit: Number(e.target.value) });
  $("minus").onclick = () => update({ k: Math.max(0, state.k - 1) });
  $("plus").onclick = () => update({ k: Math.min(32, state.k + 1) });
  $("toggle").onclick = () => update({ k: state.k === 32 ? 31 : 32 });
  $("reset").onclick = () => {
    focus = "all";
    update(SV.start);
  };
  $("closest").onclick = () => {
    if (active.closest)
      update({ carry: active.closest[0], k: active.closest[1] });
  };
  $("csv").onclick = () =>
    save(
      [state.p, state.c, state.rule].join("-") + ".csv",
      SV.csv(active),
      "text/csv",
    );
  $("share").onclick = async () => {
    const link = urlFor(state);
    try {
      await navigator.clipboard.writeText(link);
      text("copy-status", "Link copied");
    } catch {
      $("address").value = link;
      $("address").hidden = false;
      $("address").select();
      text("copy-status", "Select and copy this address.");
    }
  };
  for (const [selector, key] of [
    ["#corner", "c"],
    ["#carry", "carry"],
    [".pages", "tab"],
  ]) {
    for (const b of $all(selector + " button"))
      b.onclick = () =>
        update({
          [key]: key === "carry" ? Number(b.dataset.value) : b.dataset.value,
        });
  }
  for (const b of $all("#fault button"))
    b.onclick = () => update({ fault: b.dataset.value });
  document.querySelector("a.skip").onclick = (event) => {
    event.preventDefault();
    $("results").focus();
    $("results").scrollIntoView();
  };
  window.addEventListener("hashchange", () => {
    state = SV.decode(location.hash);
    focus = state.focus;
    fault = state.fault;
    render();
  });
  render();
})();
