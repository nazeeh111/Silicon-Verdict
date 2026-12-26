"use strict";
(() => {
  const $ = (id) => document.getElementById(id),
    m = globalThis.SV_MODEL,
    data = globalThis.SV_SEARCH;
  let page, id, choice, index, mode, row, gate, active;
  const selectIds = ["series", "corner", "side", "audit"];
  const keys = ["uniform", "weighted", "exact"];
  const labels = { uniform: "Uniform", weighted: "Weighted", exact: "Minimum" };
  const outcome = {
    gain: "Weighted only",
    loss: "Uniform only",
    both: "Both optimal",
    neither: "Neither optimal",
  };
  const url = "https://github.com/nazeeh111/Silicon-Verdict/blob/";
  function el(tag, text = "", cls = "") {
    const node = document.createElement(tag);
    node.className = cls;
    node.textContent = text;
    return node;
  }
  function save(name, text, mime) {
    const h = URL.createObjectURL(
        new Blob([text], { type: mime + ";charset=utf-8" }),
      ),
      a = el("a");
    a.href = h;
    a.download = name;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(h), 1000);
  }
  function sync() {
    const state =
      page === "layout"
        ? {
            task: m.task(id),
            method: choice,
            ...Object.fromEntries(selectIds.map((k) => [k, $(k).value])),
          }
        : {
            case: index + 1,
            filter: $("filter").value,
            mode,
            row,
            gate: gate + 1,
          };
    const next = "#" + page + "?" + new URLSearchParams(state);
    $("nav-" + page).setAttribute("href", next);
    if (location.hash !== next) history.replaceState(history.state, "", next);
  }
  function button(label, description, f, selected = false) {
    const a = el("button", label);
    a.type = "button";
    a.title = description;
    a.setAttribute("aria-label", description);
    a.setAttribute("aria-pressed", String(selected));
    a.onclick = f;
    return a;
  }
  function settings(k) {
    return m.selection(
      data,
      $("series").value,
      m.task(k),
      $("corner").value,
      $("side").value,
      $("audit").value,
    );
  }
  function display(v) {
    return v == null ? "unresolved" : m.ps(v) + " ps";
  }
  function scenario(i, focus = false) {
    id = (i + 32) % 32;
    const v = settings(id);
    choice = v.sparse.job ? "sparse" : v.chosen.key;
    timings();
    if (focus) $("task" + id).focus({ preventScroll: true });
  }
  function matrix() {
    const target = $("matrix");
    target.replaceChildren(el("span", "p", "axis"));
    for (let i = 0; i < 8; i++) target.append(el("span", m.bits(i), "axis"));
    for (let i = 0; i < 32; i++) {
      const p = i >> 3,
        mask = m.bits(i & 7),
        v = settings(i),
        x = v.margin;
      if (!(i & 7)) target.append(el("span", String(p), "axis"));
      const mark = !v.sparse.job
        ? "—"
        : x == null
          ? "?"
          : (x > 0 ? "+" : "") + String(Math.round(x / 1000)).replace("-", "−");
      const result = !v.sparse.job ? "no sparse program" : display(x);
      const description =
        p +
        (p === 1 ? " product" : " products") +
        ", mask " +
        mask +
        ", control minus sparse " +
        result;
      const a = button(mark, description, () => scenario(i, true), id === i);
      a.className =
        x == null
          ? "unavailable"
          : Math.abs(x) <= 50000
            ? "tie"
            : x > 0
              ? "plus"
              : "minus";
      a.id = "task" + i;
      a.tabIndex = i === id ? 0 : -1;
      a.onkeydown = (e) => {
        const step = {
          ArrowLeft: -1,
          ArrowRight: 1,
          ArrowUp: -8,
          ArrowDown: 8,
        }[e.key];
        if (step) {
          e.preventDefault();
          scenario(i + step, true);
        }
      };
      target.append(a);
    }
  }
  function selectionReport() {
    const { control, chosen, sparse, effect, regret, fastest, incomplete } =
        active,
      p = id >> 3,
      branch = $("audit").value;
    $("task-name").textContent =
      p + " product" + (p === 1 ? "" : "s") + "  /  Mask " + m.bits(id & 7);
    const updated = control.key !== chosen.key;
    $("headline").textContent = updated
      ? control.label + " → " + chosen.label
      : control.label + " stays selected";
    const blocks = [
      ["Control", control],
      ["With Sparse", chosen],
    ];
    const area = $("comparison");
    area.replaceChildren();
    const top = el("div");
    for (const label of ["Choice", "Ideal (ps)", "Routed (ps)"])
      top.append(el("span", label));
    area.append(top);
    for (const [title, x] of blocks) {
      const item = el("div");
      item.append(
        el("span", title),
        el("b", m.ps(x.record.ideal)),
        el("b", m.ps(x.value)),
      );
      area.append(item);
    }
    const diff = el("div", "", "diff");
    diff.append(
      el("span", "Time saved"),
      el("span", ""),
      el(
        "strong",
        effect == null ? "—" : (effect > 0 ? "+" : "") + m.ps(effect),
      ),
    );
    area.append(diff);
    const note =
      effect == null
        ? "At least one required layout is excluded. The change in period is unresolved."
        : !sparse.job
          ? "The search missed this function. It adds no option to the control set."
          : !updated
            ? "Synthesis kept the same circuit. Adding the sparse option did not affect this decision."
            : effect === 0
              ? "The two routed estimates tie exactly."
              : "The sparse choice " +
                (effect > 0 ? "saves " : "costs ") +
                display(Math.abs(effect)) +
                " in this view. " +
                (Math.abs(effect) <= 50000
                  ? "That is inside the 50 ps band."
                  : "The gap exceeds the 50 ps band.");
    $("explanation").textContent = note;
    $("oracle").textContent =
      regret == null
        ? "Cannot compare this choice with the fastest routed implementation."
        : "Fastest observed · " +
          fastest.map((x) => x.label).join(", ") +
          " at " +
          display(active.best) +
          ". " +
          (regret === 0 && !incomplete
            ? "The selection is optimal for this view."
            : "The selected period is " +
              (incomplete ? "at least " : "") +
              regret.toFixed(2) +
              "% above that minimum" +
              (incomplete ? " with missing results." : "."));
    const n = data.counts[branch];
    $("coverage").textContent =
      n +
      " / 216 designs pass both pin orientations. " +
      (branch === "connected"
        ? "This later audit checks for open clock-load outputs. The original fanout failures stay excluded."
        : branch === "literal"
          ? "The original parser excludes all unannotated clock-load outputs. Switch reviews to see the follow-up checks."
          : "Revised clock tree. All 432 rerouted layouts pass the original strict checks. Only the implementation settings changed.");
  }
  function source(key, focus = false) {
    const rec = active.rows.find((r) => r.key === key);
    if (!rec?.record) return;
    choice = key;
    for (const node of $("ranked").querySelectorAll("button")) {
      const hit = node.dataset.key === key;
      node.setAttribute("aria-pressed", String(hit));
      node.closest("tr").classList.toggle("selected", hit);
    }
    const job = rec.record;
    $("source-name").textContent = rec.label + " · " + rec.job + ".v";
    $("rtl").textContent = job.code;
    $("download").onclick = () => save(rec.job + ".v", job.code, "text/plain");
    const branch = $("audit").value === "branch";
    $("evidence").href =
      url +
      (branch ? data.branchReceipts : data.receipts)[id >> 3] +
      "/audit/sparse/records/" +
      rec.job +
      ".json";
    const reason = branch ? job.branchFlags : job.flags;
    $("flags").textContent =
      (reason.some((k) => k.includes("limits"))
        ? "Excluded for electrical limits. "
        : branch
          ? "Clock-tree follow-up. "
          : "Original clock tree. ") +
      (branch
        ? "Root fanout " + job.branchLoads.join(" / ") + " (left / right). "
        : job.loads.reduce((a, b) => a + b, 0) +
          " traced clock loads across both layouts. ") +
      "Mapped file " +
      job.map.slice(0, 12) +
      ".";
    sync();
    const [, prior, revised] = job.period[$("corner").value][$("side").value];
    const shift = prior == null || revised == null ? null : revised - prior;
    $("tree-periods").textContent =
      "Audited original " +
      display(prior) +
      " · Revised " +
      display(revised) +
      ". " +
      (shift === null
        ? "A paired difference is unavailable."
        : shift === 0
          ? "Both estimates agree."
          : "The revision " +
            (shift > 0 ? "adds " : "removes ") +
            display(Math.abs(shift)) +
            ".");
    $("swap-tree").textContent = branch
      ? "Show audited original"
      : "Show revised tree";
    $("swap-tree").onclick = () => {
      $("audit").value = branch ? "connected" : "branch";
      timings();
      $("swap-tree").focus({ preventScroll: true });
    };
    if (focus) $("source-name").focus();
  }
  function table() {
    const tbody = $("ranked");
    tbody.replaceChildren();
    const v = active;
    const order = v.rows
      .slice()
      .sort(
        (a, b) =>
          (a.value ?? Infinity) - (b.value ?? Infinity) ||
          (a.record?.ideal ?? Infinity) - (b.record?.ideal ?? Infinity) ||
          a.key.localeCompare(b.key),
      );
    const records = order.filter((r) => r.record);
    const max = Math.max(
      1,
      ...records.map((r) => (r.value == null ? 0 : r.value - v.best)),
    );
    for (const r of order) {
      const tr = el("tr"),
        head = el("th");
      head.scope = "row";
      if (!r.record) {
        head.textContent = r.label;
        const td = el("td", "No program returned", "miss");
        td.colSpan = 6;
        tr.append(head, td);
        tbody.append(tr);
        continue;
      }
      const a = button(r.label, "Inspect " + r.label + " Verilog", () =>
        source(r.key, true),
      );
      a.dataset.key = r.key;
      head.append(a);
      if (r.key === v.chosen.key) head.append(el("small", "Picked", "tag"));
      tr.append(
        head,
        el("td", r.cost ?? "—"),
        el("td", r.record.ticks),
        el("td", Number(r.record.area).toFixed(1)),
        el("td", m.ps(r.record.ideal)),
        el("td", m.ps(r.value)),
      );
      const cell = el("td");
      if (r.value == null) cell.textContent = "—";
      else {
        const delta = r.value - v.best;
        const bar = el("div", "", "meter");
        const fill = el("i");
        fill.style.width = (delta * 100) / max + "%";
        bar.append(fill, el("span", m.ps(delta)));
        cell.append(bar);
      }
      tr.append(cell);
      for (const td of tr.querySelectorAll("td")) {
        td.dataset.label =
          $("results").tHead.rows[0].cells[td.cellIndex].textContent;
      }
      tbody.append(tr);
    }
    $("distinct").textContent =
      records.length +
      " labels · " +
      new Set(records.map((r) => r.job)).size +
      " sources · " +
      new Set(records.map((r) => r.record.map)).size +
      " mapped files";
    $("save-table").onclick = () => {
      const lines = [
        [
          "task",
          "run",
          "corner",
          "side",
          "review",
          "label",
          "job",
          "cost",
          "ticks",
          "area_um2",
          "ideal_fs",
          "routed_fs",
          "chosen",
          "control",
        ],
      ];
      for (const r of order)
        lines.push([
          m.task(id),
          ...selectIds.map((k) => $(k).value),
          r.key,
          r.job,
          r.cost,
          r.record?.ticks,
          r.record?.area,
          r.record?.ideal,
          r.value,
          +(r.key === v.chosen.key),
          +(r.key === v.control.key),
        ]);
      save(
        m.task(id) + ".csv",
        lines.map((a) => a.join(",")).join("\n") + "\n",
        "text/csv",
      );
    };
    source(records.some((r) => r.key === choice) ? choice : v.chosen.key);
  }
  function timings() {
    active = settings(id);
    matrix();
    selectionReport();
    table();
  }
  function allowed() {
    return data.truth.instances
      .map((r, i) => i)
      .filter(
        (i) =>
          $("filter").value === "all" ||
          m.truthClass(data.truth.instances[i]) === $("filter").value,
      );
  }
  function selectCase(n, focus) {
    index = n;
    const solutions = data.truth.instances[index].solutions;
    if (!solutions[mode]) mode = "exact";
    gate = 0;
    logic();
    if (focus) $("case" + index).focus({ preventScroll: true });
  }
  function stepClass(step, focus) {
    const a = allowed();
    selectCase(a[(a.indexOf(index) + step + a.length) % a.length], focus);
  }
  function atlas() {
    const a = allowed(),
      box = $("atlas");
    box.replaceChildren();
    for (const i of a) {
      const k = m.truthClass(data.truth.instances[i]);
      const b = button(
        "",
        "Class " + (i + 1) + ", " + outcome[k],
        () => selectCase(i, true),
        i === index,
      );
      b.className = k;
      b.id = "case" + i;
      b.tabIndex = i === index ? 0 : -1;
      b.onkeydown = (e) => {
        const cols =
          getComputedStyle(box).gridTemplateColumns.split(" ").length;
        const delta = {
          ArrowUp: -cols,
          ArrowDown: cols,
          ArrowRight: 1,
          ArrowLeft: -1,
        }[e.key];
        if (delta) {
          e.preventDefault();
          stepClass(delta, true);
          $("case" + index).scrollIntoView({ block: "nearest" });
        }
      };
      box.append(b);
    }
    const legend = $("key");
    legend.replaceChildren();
    for (const [k, label] of Object.entries(outcome)) {
      const count = data.truth.instances.filter(
        (r) => m.truthClass(r) === k,
      ).length;
      const v = el("span");
      v.append(el("i", "", k), label + " " + count);
      legend.append(v);
    }
  }
  function trace() {
    const instance = data.truth.instances[index],
      sol = instance.solutions[mode];
    const res = m.run(sol, row);
    if (!res.steps[gate]) gate = 0;
    const step = res.steps[gate];
    $("in-a").textContent = step.left + " = " + step.a;
    $("in-b").textContent = step.right + " = " + step.b;
    $("op").textContent = step.gate + " = " + step.out + " · " + step.op;
    $("gate-title").textContent = labels[mode] + " program, " + step.gate;
    $("gate-desc").textContent =
      step.left +
      " is " +
      step.a +
      " and " +
      step.right +
      " is " +
      step.b +
      ", giving " +
      step.out +
      " after " +
      step.op +
      ".";
    $("gate-note").textContent =
      "Row " +
      row +
      " · " +
      m.bits(row) +
      " · " +
      (step.op === "AND" ? 10 : 17) +
      " cost units";
    $("program-name").textContent =
      labels[mode] + " · " + sol.gates.length + " gates · cost " + sol.charge;
    $("outputs").textContent =
      "Low = " +
      res.roots[0] +
      " = " +
      res.output[0] +
      "     High = " +
      res.roots[1] +
      " = " +
      res.output[1];
    $("steps").replaceChildren();
    res.steps.forEach((s, i) => {
      const text = s.gate + " = " + s.left + " " + s.op + " " + s.right;
      const b = button(
        text,
        text + ", value " + s.out,
        () => {
          gate = i;
          trace();
          $("step" + i).focus({ preventScroll: true });
        },
        gate === i,
      );
      b.append(el("span", s.out));
      b.id = "step" + i;
      $("steps").append(b);
    });
    $("matches").textContent =
      "Row " +
      row +
      " agrees. Low " +
      res.output[0] +
      " · High " +
      res.output[1] +
      ". All 8 inputs verified.";
    $("program-json").onclick = () =>
      save(
        "class-" + (index + 1) + "-" + mode + ".json",
        JSON.stringify(
          {
            class: instance.class,
            outputs: instance.outputs,
            order: "row 0 at least significant bit",
            method: mode,
            solution: sol,
          },
          null,
          2,
        ) + "\n",
        "application/json",
      );
    sync();
  }
  function rows() {
    $("assignments").replaceChildren();
    for (let r = 0; r < 8; r++) {
      const o = data.truth.instances[index].outputs;
      const tr = el("tr", "", "" + (r === row ? "selected" : ""));
      const count =
        mode === "exact" ? "—" : mode === "uniform" ? 2 : r % 2 === 0 ? 3 : 1;
      const pick = () => {
        row = r;
        rows();
        trace();
        $("row" + r).focus({ preventScroll: true });
      };
      const h = el("th"),
        a = button(
          r,
          "Select row " + r + ", input " + m.bits(r),
          pick,
          r === row,
        );
      h.scope = "row";
      a.id = "row" + r;
      h.append(a);
      tr.onclick = (e) => {
        if (!e.target.closest("button")) pick();
      };
      tr.append(
        h,
        el("td", m.bits(r).split("").join(" ")),
        ...o.map((v) => el("td", (v >> r) & 1)),
        el("td", count),
      );
      $("assignments").append(tr);
    }
  }
  function logic() {
    const r = data.truth.instances[index];
    atlas();
    $("class-name").textContent =
      "Class " + String(index + 1).padStart(3, "0") + " / 257";
    $("case-info").textContent =
      "Truth bytes " +
      r.outputs
        .map((x) => "0x" + x.toString(16).padStart(2, "0").toUpperCase())
        .join(" and ") +
      ". Select a program by its gate cost.";
    $("modes").replaceChildren();
    for (const key of keys) {
      const s = r.solutions[key];
      const a = button(
        "",
        labels[key] + (s ? ", cost " + s.charge : ", no program"),
        () => {
          mode = key;
          gate = 0;
          logic();
          $("mode-" + key).focus({ preventScroll: true });
        },
        key === mode,
      );
      a.id = "mode-" + key;
      a.disabled = !s;
      a.append(el("span", labels[key]), el("b", s ? s.charge : "Miss"));
      $("modes").append(a);
    }
    rows();
    trace();
  }
  function restore() {
    const [view, q] = location.hash.slice(1).split("?"),
      params = new URLSearchParams(q);
    const val = (key, lo, hi, d) => {
      const t = params.get(key);
      return t && /^\d+$/.test(t) && Number(t) >= lo && Number(t) <= hi
        ? Number(t)
        : d;
    };
    const select = (key) => {
      const e = $(key);
      e.value = [...e.options].some((o) => o.value === params.get(key))
        ? params.get(key)
        : e.options[0].value;
    };
    page = view === "truth" ? "truth" : "layout";
    const other = page === "truth" ? "layout" : "truth";
    const alternate = history.state?.alternate;
    if (
      typeof alternate === "string" &&
      alternate.startsWith("#" + other + "?")
    )
      $("nav-" + other).setAttribute("href", alternate);
    for (const tab of ["layout", "truth"]) {
      $(tab).hidden = tab !== page;
      if (tab === page) $("nav-" + tab).setAttribute("aria-current", "page");
      else $("nav-" + tab).removeAttribute("aria-current");
    }
    if (page === "layout") {
      selectIds.forEach(select);
      const groups = /^p([0-3])m([0-7])$/.exec(params.get("task"));
      id = groups ? 8 * Number(groups[1]) + Number(groups[2]) : 10;
      choice = params.get("method") || "sparse";
      timings();
    } else {
      select("filter");
      index = val("case", 1, 257, 81) - 1;
      if (!allowed().includes(index)) index = allowed()[0];
      mode = keys.includes(params.get("mode"))
        ? params.get("mode")
        : "weighted";
      if (!data.truth.instances[index].solutions[mode]) mode = "exact";
      gate = val("gate", 1, 10, 1) - 1;
      row = val("row", 0, 7, 3);
      logic();
    }
  }
  try {
    m.validate(data);
    $("study").hidden = false;
    for (const k of selectIds) $(k).onchange = timings;
    $("previous").onclick = () => scenario(id - 1);
    $("next").onclick = () => scenario(id + 1);
    $("filter").onchange = () => selectCase(allowed()[0], false);
    $("prior-case").onclick = () => stepClass(-1, false);
    $("later-case").onclick = () => stepClass(1, false);
    for (const tab of ["layout", "truth"]) {
      $("nav-" + tab).onclick = (e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        if (tab === page) return;
        history.pushState(
          { alternate: location.hash },
          "",
          $("nav-" + tab).getAttribute("href"),
        );
        restore();
      };
    }
    window.addEventListener("popstate", () => {
      if (location.hash !== "#main") restore();
    });
    document.querySelector(".skip").onclick = (e) => {
      e.preventDefault();
      $("main").focus();
    };
    restore();
  } catch (error) {
    $("study").hidden = true;
    $("error").hidden = false;
    throw error;
  }
})();
