"use strict";
(() => {
  const db = window.SVQueries;
  if (
    !db ||
    db.physical !== false ||
    db.approved !== false ||
    db.tasks.length !== 88
  )
    return;
  const get = (s) => document.getElementById(s);
  const text = (key, str) => {
    get(key).textContent = str;
  };
  const make = (tag, content) => {
    const n = document.createElement(tag);
    if (content !== undefined) n.textContent = content;
    return n;
  };
  const selectors = {
    adaptive: "Adaptive",
    one_shot: "One prediction",
    historical: "Fitted fixed",
    canonical: "Original order",
    witness: "Minimum proof",
  };
  const names = db.methods.map((s) => s[0].toUpperCase() + s.slice(1));
  const readable = (t) =>
    t
      .slice(1)
      .split("x")
      .map((x, k) => x + (k ? "B" : "A"))
      .join(" + ");
  const title = (i) =>
    ["original left", "original right", "renamed left", "renamed right"][i];
  const ps = (q) => (q / 1000).toFixed(3);
  const removed = new Set();
  const current = () => db.byTask[get("task").value];
  const policy = () => get("strategy").value;
  const sequence = () => current().queries[policy()];
  let result;
  function evaluate() {
    const trial = sequence(),
      n = Number(get("step").value);
    const table = Array.from({ length: 5 }, () => Array(4).fill(null));
    const checked = [];
    for (let i = 0; i < n; i++) {
      const cell = trial[i],
        r = Math.floor(cell / 4),
        j = cell % 4;
      const value = removed.has(cell) ? null : current().periods[r][j];
      table[r][j] = { cell, step: i + 1, value };
      if (value !== null) checked.push([db.methods[r], j, value]);
    }
    const ends = (fill) =>
      table.map((row) => Math.max(...row.map((obs) => obs?.value ?? fill)));
    const small = ends(1),
      large = ends(20000000);
    const lo = Math.min(...small),
      hi = Math.min(...large);
    const ready = lo === hi && hi > 1 && hi < 20000000;
    const winner = ready
      ? current().order.find((i) => small[i] === hi && large[i] === hi)
      : undefined;
    const proved = winner !== undefined;
    return { table, lo, hi, n, winner, checked, proved };
  }
  function grid(state) {
    const { n, proved, table, hi, winner } = state;
    const before = document.activeElement?.dataset?.cell;
    const area = get("grid");
    area.replaceChildren();
    for (const i of current().order) {
      const tr = make("tr"),
        head = make("th", names[i]);
      head.scope = "row";
      tr.dataset.method = db.methods[i];
      if (proved && winner === i) head.setAttribute("aria-current", "true");
      tr.append(head);
      const stop =
        proved && winner !== i
          ? Math.min(
              ...table[i]
                .filter((v) => v && v.value !== null && v.value >= hi)
                .map((v) => v.step),
            )
          : -1;
      table[i].forEach((item, j) => {
        const td = make("td");
        if (!item) {
          td.textContent = "·";
          td.setAttribute("aria-label", "Unseen " + title(j));
        } else {
          const gone = item.value === null;
          const b = make("button");
          b.type = "button";
          b.dataset.cell = item.cell;
          b.setAttribute("aria-pressed", String(gone));
          b.setAttribute(
            "aria-label",
            (gone ? "Restore " : "Hide ") +
              names[i] +
              " " +
              title(j) +
              (gone ? "" : " " + ps(item.value) + " ps"),
          );
          b.append(
            make("small", "Query " + item.step),
            make("span", gone ? "Hidden" : ps(item.value)),
          );
          td.className = gone ? "removed" : "active";
          if (proved && !gone && i === winner) td.classList.add("winner");
          if (stop === item.step) td.classList.add("stop");
          if (item.step === n && !proved) td.classList.add("just");
          b.addEventListener("click", () => {
            if (removed.has(item.cell)) removed.delete(item.cell);
            else removed.add(item.cell);
            render();
          });
          td.append(b);
        }
        tr.append(td);
      });
      area.append(tr);
    }
    if (before !== undefined)
      area
        .querySelector('button[data-cell="' + before + '"]')
        ?.focus({ preventScroll: true });
  }
  function render() {
    const s = evaluate();
    result = s;
    grid(s);
    const n = s.n,
      max = sequence().length;
    get("prev").disabled = get("start").disabled = n === 0;
    get("next").disabled = get("finish").disabled = n === max;
    get("restore").disabled = removed.size === 0;
    get("download").disabled = !s.proved;
    text("stepCount", n + " / " + max + " queries");
    text("low", ps(s.lo) + " ps");
    text("high", ps(s.hi) + " ps");
    get("state").classList.toggle("done", s.proved);
    text(
      "state",
      s.proved
        ? names[s.winner] + " at " + ps(s.hi) + " ps"
        : "More evidence needed",
    );
    const complete = s.table.filter((r) => r.every((z) => z?.value > 0)).length;
    const below = s.table.filter((r) =>
      r.every((z) => !z?.value || z.value < s.hi),
    ).length;
    text(
      "detail",
      s.proved
        ? "All four periods for " +
            names[s.winner] +
            " are visible. Each rival has at least one observed period at or above that maximum."
        : !complete
          ? "No program has all four periods visible. Any unobserved layout could still require the full 20 ns."
          : below +
            " " +
            (below === 1 ? "program could" : "programs could") +
            " still beat the best fully observed choice.",
    );
    const k = sequence()[n - 1];
    text(
      "message",
      removed.size
        ? s.checked.length +
            " observations remain visible. Moving the slider restores the original trace."
        : n === 0
          ? "No query has been revealed. Press Next to start."
          : "Query " +
            n +
            " checks " +
            names[Math.floor(k / 4)] +
            ", " +
            title(k % 4) +
            ".",
    );
    const descriptions = {
      witness:
        "This is the smallest proof after seeing all costs. Try removing any one of the eight values.",
      historical:
        "Each program has one fixed order fitted on 32 development functions.",
      adaptive:
        "Eight nearby development profiles suggest which layout to test. Each surviving result updates that prediction.",
      canonical:
        "Always check original left, original right, renamed left and renamed right, stopping on an observed cutoff.",
      one_shot:
        "Predict the order once for each challenger. Only the adaptive policy updates this order after a query.",
    };
    text("intent", descriptions[policy()]);
    const hash = [
      get("task").value,
      policy(),
      n,
      Array.from(removed)
        .sort((a, b) => a - b)
        .join("."),
    ].join("/");
    if (location.hash !== "#" + hash)
      history.replaceState(null, "", "#" + hash);
  }
  function selectStep(n, hide = []) {
    const trial = sequence(),
      slider = get("step");
    slider.max = trial.length;
    slider.value = Math.min(trial.length, Math.max(0, n));
    removed.clear();
    for (const cell of hide)
      if (trial.slice(0, Number(slider.value)).includes(cell))
        removed.add(cell);
    render();
  }
  function overview() {
    const totals = {};
    for (const k of Object.keys(selectors))
      totals[k] = db.tasks.reduce(
        (s, t) => s + db.byTask[t].queries[k].length,
        0,
      );
    const diff = totals.adaptive - totals.historical;
    const count = db.tasks.filter(
      (t) =>
        db.byTask[t].queries.adaptive.length <
        db.byTask[t].queries.historical.length,
    ).length;
    text(
      "summary",
      "Adaptive used " +
        totals.adaptive +
        " calls and the fitted fixed order used " +
        totals.historical +
        ". Adaptive needed fewer on " +
        count +
        " tasks. " +
        (diff < 0
          ? "The prediction of fewer calls overall held."
          : "The prediction of fewer calls overall failed."),
    );
    text(
      "ties",
      "There were " +
        db.tied.toLocaleString("en-US") +
        " equally good fitted orders in development. On these 88 tasks their totals range from " +
        db.range[0] +
        " to " +
        db.range[1] +
        ". The published tie-break was fixed before layout.",
    );
    for (const id of [
      "adaptive",
      "historical",
      "one_shot",
      "canonical",
      "witness",
      "all",
    ]) {
      const v = id === "all" ? db.tasks.length * 20 : totals[id];
      const line = make("div");
      if (id === "adaptive" || id === "historical") line.className = "primary";
      const bar = make("span"),
        ink = make("i");
      ink.style.setProperty(
        "--percentage",
        (v / (db.tasks.length * 20)) * 100 + "%",
      );
      bar.append(ink);
      line.append(
        make("label", selectors[id] || "Full table"),
        bar,
        make("strong", v),
      );
      get("volume").append(line);
    }
  }
  get("task").replaceChildren(
    ...db.tasks.map((t) => new Option(readable(t), t)),
  );
  for (const id of ["strategy", "task"])
    get(id).addEventListener("change", () => selectStep(20));
  get("step").addEventListener("input", () =>
    selectStep(Number(get("step").value)),
  );
  for (const [id, d] of [
    ["prev", -1],
    ["next", 1],
    ["start", -20],
    ["finish", 20],
    ["restore", 0],
  ])
    get(id).addEventListener("click", () =>
      selectStep(Number(get("step").value) + d),
    );
  get("longest").addEventListener("click", () => {
    get("strategy").value = "adaptive";
    get("task").value = db.tasks.reduce((a, b) =>
      db.byTask[a].queries.adaptive.length >=
      db.byTask[b].queries.adaptive.length
        ? a
        : b,
    );
    selectStep(20);
  });
  get("minimum").addEventListener("click", () => {
    get("strategy").value = "witness";
    selectStep(8);
  });
  get("download").addEventListener("click", () => {
    if (!result.proved) return;
    const proof = {
      calls: result.checked.length,
      winner: db.methods[result.winner],
      optimum: result.hi,
      trace: result.checked,
      task: get("task").value,
      source: db.source,
      strategy: policy(),
      physical: false,
      approved: false,
      unit: "fs",
    };
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(proof, null, 2) + "\n"], {
        type: "application/json",
      }),
    );
    const a = make("a");
    a.href = url;
    a.download = proof.task + "-" + proof.strategy + "-proof.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  const [task, strategy, n, mask] = location.hash.slice(1).split("/");
  if (db.tasks.includes(task)) get("task").value = task;
  if (Object.hasOwn(selectors, strategy)) get("strategy").value = strategy;
  overview();
  selectStep(
    /^\d{1,2}$/.test(n) ? Number(n) : 20,
    /^\d{1,2}(\.\d{1,2})*$/.test(mask) ? mask.split(".").map(Number) : [],
  );
  get("fallback").hidden = true;
  get("app").hidden = false;
})();
