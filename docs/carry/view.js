"use strict";
(() => {
  const data = globalThis.SV_CARRY;
  const repo = "https://github.com/nazeeh111/Silicon-Verdict";
  const $ = (k) => document.getElementById(k);
  const names = {
    default: "Direct",
    neural: "Neural",
    linear: "Linear",
    depth: "Depth rule",
    random: "Random",
    brent: "Brent",
    ks: "KS",
    stagger: "Stagger",
    skip2: "Skip 2",
    skip4: "Skip 4",
    skip8: "Skip 8",
    ripple: "Ripple",
    product: "Mapped product",
    period: "Mapped period",
    ticks: "Settling ticks",
    logic_depth: "Logic depth",
    inverse_fpga: "FPGA frequency",
    fitted: "Fitted product",
    area: "Mapped area",
  };
  const op = {
    add: "Addition",
    sub: "Subtraction",
    addsub: "Add / subtract",
    cin: "Add with carry",
    fir3: "FIR · A + 3B",
    fir5: "FIR · A + 5B",
  };
  const sets = {
    reference: "Reference",
    stress: "Stress",
    remainder: "Remainder",
  };
  const rules = [
    "fitted",
    "product",
    "period",
    "area",
    "ticks",
    "logic_depth",
    "inverse_fpga",
  ];
  const desc = {
    product:
      "Mapped product multiplies mapped cell area by the worst ideal-wire setup period.",
    fitted:
      "The fit adds a correction learned from 14 earlier tasks to the mapped product, in units of direct synthesis cost.",
    period:
      "Mapped period is the longest required setup period across three ideal-wire library views.",
    area: "Mapped area counts the registers and cells before routing.",
    ticks:
      "The simulation counts the last output change in a unit-delay gate model across the applied vectors.",
    logic_depth:
      "Logic depth counts the longest path through generic gates before technology mapping.",
    inverse_fpga:
      "The FPGA proxy favors the higher median routed frequency over three seeds of a serial iCE40 fixture.",
  };
  const known = (dict, key) => Object.hasOwn(dict, key);
  const fmt = (number, digits = 2) =>
    number.toLocaleString("en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
  const fmtPct = (n) =>
    n === 0 ? "0%" : n < 0.001 ? "<0.001%" : fmt(n, 3) + "%";
  const choiceName = (k) => names[k] || k;
  const caseLabel = (c) => c.n + "-bit " + op[c.op];
  let task = "addsub-23",
    rule = "fitted",
    side = "cost",
    program = "skip8",
    arm = "reference";
  const groups = data.groups;
  function option(root, v, s) {
    const t = document.createElement("option");
    t.value = v;
    t.textContent = s;
    root.append(t);
  }
  const taskNames = Object.keys(data.cases);
  for (const k of Object.keys(op)) {
    const group = document.createElement("optgroup");
    group.label = op[k];
    for (const id of taskNames
      .filter((x) => data.cases[x].op === k)
      .sort((a, b) => data.cases[a].n - data.cases[b].n)) {
      const c = data.cases[id];
      option(group, id, caseLabel(c));
    }
    $("case").append(group);
  }
  for (const r of rules) option($("predict"), r, names[r]);
  for (const [label, r] of [
    ["winsFit", "fitted"],
    ["winsTime", "period"],
  ]) {
    for (const id of groups.reference.all.ids) {
      const c = data.cases[id],
        win = c.after.cost.best.includes(c.choices[r]);
      const tile = document.createElement("i");
      tile.className = win ? "win" : "";
      tile.title = caseLabel(c) + (win ? " · minimum" : " · higher cost");
      $(label).append(tile);
    }
  }
  function press(root, key, value) {
    for (const n of $(root).querySelectorAll("button"))
      n.setAttribute("aria-pressed", String(n.dataset[key] === value));
  }
  function state() {
    return {
      task,
      rule,
      side,
      program,
      arm,
      checked: $("clean").checked,
      sort: $("sort").value,
    };
  }
  function url() {
    const value = new URL(location.href);
    value.hash = new URLSearchParams(state());
    return value.href;
  }
  function reflect() {
    const link = url();
    $("share").href = link;
    try {
      history.replaceState(null, "", link);
    } catch {
      /* file URLs may prevent history changes */
    }
  }
  function apply() {
    const q = new URLSearchParams(location.hash.slice(1));
    if (!q.has("task") && location.hash) return;
    task = known(data.cases, q.get("task")) ? q.get("task") : "addsub-23";
    const c = data.cases[task];
    rule = rules.includes(q.get("rule")) ? q.get("rule") : "fitted";
    side = known(c.after, q.get("side")) ? q.get("side") : "cost";
    program = c.names.includes(q.get("program"))
      ? q.get("program")
      : c.choices[rule];
    arm = known(sets, q.get("arm")) ? q.get("arm") : c.arm;
    $("clean").checked = q.get("checked") === "true";
    $("sort").value = ["0", "1", "2"].includes(q.get("sort"))
      ? q.get("sort")
      : "1";
  }
  function selectTask(id, show) {
    task = id;
    const c = data.cases[id];
    program = show || c.choices[rule];
    arm = c.arm;
    $("clean").checked = false;
    draw();
    cohort();
  }
  function score(c, p) {
    const a = c.after[side];
    return (
      (100 * Number(BigInt(a.value[p]) - BigInt(a.value[a.best[0]]))) /
      Number(a.value[a.best[0]])
    );
  }
  function unit(c, p) {
    const v = c.before[rule].value[p];
    switch (rule) {
      case "fitted":
        return fmt(v, 4) + " × direct";
      case "area":
        return fmt(v / 1e6, 2) + " µm²";
      case "product":
        return fmt(v / 1e12, 2) + " µm²·ns";
      case "period":
        return fmt(v / 1e6, 4) + " ns";
      case "inverse_fpga":
        return fmt(1 / v / 1000, 3) + " MHz";
      case "ticks":
        return v + " ticks";
      default:
        return v + " gates";
    }
  }
  function inspect(id, focus) {
    program = id;
    draw();
    if (focus)
      $(focus)
        .querySelector('[data-method="' + program + '"]')
        .focus({ preventScroll: true });
  }
  function rail(root, rank, optimal, c) {
    const list = $(root);
    const buttons = rank.order.map((k) => {
      const button = document.createElement("button");
      button.dataset.method = k;
      button.type = "button";
      button.className =
        k === program ? "current" : optimal.includes(k) ? "best" : "";
      button.setAttribute("aria-pressed", String(k === program));
      const value =
        root === "before"
          ? unit(c, k)
          : fmt(Number(rank.value[k]) / 1e12) + " µm²·ns";
      const tied =
        Object.values(rank.rank).filter((n) => n === rank.rank[k]).length > 1;
      const order = (tied ? "=" : "") + rank.rank[k];
      button.innerHTML = "<b>" + order + "</b><span>" + names[k] + "</span>";
      button.title = names[k] + " · " + value;
      button.setAttribute(
        "aria-label",
        (root === "before" ? "Predicted" : "Routed") +
          " rank " +
          (tied ? "tied " : "") +
          rank.rank[k] +
          ", " +
          button.title,
      );
      button.addEventListener("click", (e) =>
        inspect(k, e.detail === 0 ? root : null),
      );
      button.addEventListener("keydown", (e) => {
        const index = rank.order.indexOf(k);
        const target = {
          ArrowDown: Math.min(rank.order.length - 1, index + 1),
          ArrowUp: Math.max(0, index - 1),
          Home: 0,
          End: rank.order.length - 1,
        }[e.key];
        if (target !== undefined) {
          e.preventDefault();
          inspect(rank.order[target], root);
        }
      });
      return button;
    });
    list.replaceChildren(...buttons);
  }
  function connections(early, late) {
    const svg = $("lines"),
      height = early.order.length * 10;
    svg.style.setProperty("--count", String(early.order.length));
    svg.replaceChildren();
    svg.setAttribute("viewBox", "0 0 100 " + height);
    function path(css, d) {
      const shape = document.createElementNS(
        "http://www.w3.org/2000/svg",
        "path",
      );
      shape.setAttribute("d", d);
      shape.setAttribute("class", "wire " + css);
      svg.append(shape);
      return shape;
    }
    const priority = (k) => (k === program ? 2 : late.best.includes(k) ? 1 : 0);
    early.order.forEach((_, i) => path("guide", "M0 " + (5 + i * 10) + "h100"));
    for (const name of [...early.order].sort(
      (a, b) => priority(a) - priority(b),
    )) {
      const l = 5 + early.order.indexOf(name) * 10,
        r = 5 + late.order.indexOf(name) * 10;
      const d = "M0 " + l + " C38 " + l + " 62 " + r + " 100 " + r;
      path(["", "best", "current"][priority(name)], d);
      const target = path("hit", d);
      const title = document.createElementNS(svg.namespaceURI, "title");
      title.textContent =
        names[name] + " · " + early.rank[name] + " → " + late.rank[name];
      target.append(title);
      target.addEventListener("click", () => inspect(name));
    }
  }
  function difference(c, early, late) {
    let opposite = 0,
      ties = 0;
    for (let j = 0; j < c.names.length; j++) {
      for (let i = 0; i < j; i++) {
        const a = c.names[i],
          b = c.names[j],
          s = (early.rank[a] - early.rank[b]) * (late.rank[a] - late.rank[b]);
        if (s === 0) ties++;
        else if (s < 0) opposite++;
      }
    }
    $("conflicts").textContent =
      opposite + " of " + c.total + " pairs reverse · " + ties + " tied";
    $("rankNote").textContent =
      "Select a name or line. Lower ranks are better. An equals sign marks tied values. " +
      (late.best.includes(program)
        ? "The selection is a minimum."
        : "The minimum is shown in green.");
  }
  function detail(c, early, late) {
    const meta = c.meta[program],
      regret = score(c, program);
    $("current").textContent = names[program];
    $("place").textContent =
      "Rank " + early.rank[program] + " → " + late.rank[program];
    $("regret").textContent = regret ? "+" + fmtPct(regret) : "0%";
    const src = names[program],
      leaders = late.best.map(choiceName).join(" and ");
    const absolute = Number(late.value[program]) / 1e12;
    $("reason").textContent =
      fmt(absolute, 2) +
      " µm²·ns. " +
      (regret
        ? leaders +
          " costs " +
          fmt(
            Number(
              BigInt(late.value[program]) - BigInt(late.value[late.best[0]]),
            ) / 1e12,
            2,
          ) +
          " µm²·ns less."
        : late.best.length > 1
          ? "Tied for the lowest routed cost."
          : "Lowest routed cost for this task.");
    const tags = [
      ["Area · µm²", (x) => fmt(x.area / 1e6, 2)],
      ["TT · ns", (x) => fmt(x.period.tt / 1e6, 4)],
      ["SS · ns", (x) => fmt(x.period.ss / 1e6, 4)],
      ["FF · ns", (x) => fmt(x.period.ff / 1e6, 4)],
      ["Hold · ps", (x) => fmt(x.hold / 1000, 2)],
      [
        "Checks",
        (x) =>
          x.clean
            ? '<span class="ok">Pass</span>'
            : x.antenna
              ? '<span class="flag">Antenna</span>'
              : '<span class="flag">Timing</span>',
      ],
    ];
    $("compareTable").tBodies[0].innerHTML = tags
      .map(
        ([label, v]) =>
          '<tr><th scope="row">' +
          label +
          "</th><td>" +
          v(meta.left) +
          "</td><td>" +
          v(meta.right) +
          "</td></tr>",
      )
      .join("");
    $("check").textContent =
      names[rule] +
      " for " +
      src +
      " · " +
      unit(c, program) +
      ". " +
      (c.flags.length === 0
        ? "Every layout for this task passed."
        : c.flags.length +
          " of " +
          c.names.length +
          " programs have flagged layouts. This task is excluded by the strict filter.");
    $("aliases").textContent =
      "Proposed by " + meta.alias.map(choiceName).join(", ") + ".";
    $("sha").textContent = meta.sha;
    $("archive").href = repo + "/tree/" + c.evidence + "/audit/trace/records";
    $("receipt").textContent = "";
    $("pick").title = names[early.order[0]];
    $("opt").title = leaders;
    $("pick").setAttribute(
      "aria-label",
      "Show forecast pick, " + names[early.order[0]],
    );
    $("opt").setAttribute("aria-label", "Show routed minimum, " + leaders);
    $("explain").textContent =
      desc[rule] +
      " Routed cost is all placed cell area times the slowest setup estimate across three libraries. Worst keeps the larger of the two orientation products. Regret is the percentage paid above the best for the selected orientation.";
  }
  function draw() {
    const c = data.cases[task],
      early = c.before[rule],
      late = c.after[side];
    $("case").value = task;
    $("predict").value = rule;
    press("sides", "end", side);
    press("quick", "case", task);
    $("setTag").textContent = sets[c.arm];
    $("taskCode").textContent = caseLabel(c);
    $("metricHead").textContent = names[rule];
    rail("before", early, late.best, c);
    rail("after", late, late.best, c);
    connections(early, late);
    difference(c, early, late);
    detail(c, early, late);
    reflect();
  }
  function cohort() {
    press("arms", "arm", arm);
    const checked = $("clean").checked,
      sort = Number($("sort").value);
    const g = groups[arm][checked ? "checked" : "all"];
    const note = {
      reference:
        "Two widths per operation were drawn before seeing performance.",
      stress:
        "The higher disagreement count among two reserved widths per operation.",
      remainder: "The other reserved width from each operation.",
    }[arm];
    $("armText").textContent =
      g.size +
      " of " +
      groups[arm].all.size +
      " tasks shown. " +
      note +
      (checked
        ? " The filter excludes a whole task if any program has a flagged layout."
        : " Numerical results include flagged layouts.");
    const rows = Object.entries(g.policy).sort(
      ([m, a], [n, b]) =>
        (sort === 0 ? -1 : 1) * (a[sort] - b[sort]) ||
        a[1] - b[1] ||
        names[m].localeCompare(names[n], "en"),
    );
    const max = Math.max(...rows.map((r) => r[1][1]));
    $("policies").tBodies[0].innerHTML = rows
      .map(([id, [wins, mean, peak]]) => {
        const pct = (100 * mean) / max;
        return (
          '<tr data-policy="' +
          id +
          '" class="' +
          (id === rule ? "featured" : "") +
          '"><th scope="row">' +
          names[id] +
          "</th><td>" +
          wins +
          '</td><td><div class="barspace" aria-hidden="true"><i style="width:' +
          pct +
          '%"></i></div><strong>' +
          fmtPct(mean).replace("<", "&lt;") +
          "</strong></td><td>" +
          fmtPct(peak).replace("<", "&lt;") +
          "</td></tr>"
        );
      })
      .join("");
    reflect();
  }
  function download(name, content, type) {
    const href = URL.createObjectURL(new Blob([content], { type }));
    const link = document.createElement("a");
    link.href = href;
    link.download = name;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(href), 5000);
  }
  $("case").addEventListener("change", (e) => selectTask(e.target.value));
  $("predict").addEventListener("change", (e) => {
    rule = e.target.value;
    program = data.cases[task].choices[rule];
    draw();
    cohort();
  });
  $("sides").addEventListener("click", (e) => {
    if (e.target.dataset.end) {
      side = e.target.dataset.end;
      draw();
    }
  });
  $("arms").addEventListener("click", (e) => {
    if (e.target.dataset.arm) {
      arm = e.target.dataset.arm;
      cohort();
    }
  });
  $("clean").addEventListener("change", cohort);
  $("sort").addEventListener("change", cohort);
  $("quick").addEventListener("click", (e) => {
    const t = e.target.dataset;
    if (t.case) {
      side = "cost";
      rule = "fitted";
      selectTask(t.case, t.name);
    }
  });
  $("pick").addEventListener("click", () =>
    inspect(data.cases[task].choices[rule]),
  );
  $("opt").addEventListener("click", () =>
    inspect(data.cases[task].after[side].best[0]),
  );
  $("save").addEventListener("click", () => {
    const selected = data.cases[task];
    const result = {
      physical: false,
      approved: false,
      evidence: "simulated_asic_and_fpga_route_estimates",
      view: state(),
      link: url(),
      unit: "nm2_fs",
      forecast: data.forecasts,
      observations: data.outcomes,
      case: selected,
      source: repo + "/tree/" + selected.evidence,
    };
    download(
      task + "-" + program + "-results.json",
      JSON.stringify(result, null, 2) + "\n",
      "application/json",
    );
    $("receipt").textContent =
      "Task data exported with the original report link.";
  });
  $("rtl").addEventListener("click", async () => {
    const key = task,
      m = program,
      button = $("rtl");
    button.disabled = true;
    try {
      const zip = Uint8Array.from(atob(globalThis.SV_CARRY_SOURCE[key]), (v) =>
        v.charCodeAt(0),
      );
      const payload = await new Response(
        new Blob([zip]).stream().pipeThrough(new DecompressionStream("gzip")),
      ).json();
      const bytes = new TextEncoder().encode(payload[m]);
      const digest = new Uint8Array(
        await crypto.subtle.digest("SHA-256", bytes),
      );
      if (
        Array.from(digest, (v) => v.toString(16).padStart(2, "0")).join("") !==
        data.cases[key].meta[m].sha
      )
        throw Error("RTL checksum");
      download(key + "-" + m + ".v", bytes, "text/plain");
      if (key === task && m === program)
        $("receipt").textContent = "RTL verified against its frozen SHA-256.";
    } catch (e) {
      $("receipt").textContent =
        "Unable to verify the source here. Use the archive link below.";
    } finally {
      button.disabled = false;
    }
  });
  $("freeze").href =
    repo + "/tree/" + data.prediction_commit + "/benchmark/trace";
  window.addEventListener("hashchange", () => {
    if (location.hash.startsWith("#task=")) {
      apply();
      draw();
      cohort();
    }
  });
  apply();
  draw();
  cohort();
})();
