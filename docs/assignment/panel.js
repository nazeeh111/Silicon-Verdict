"use strict";
(() => {
  const names = ["binary", "direct", "signed", "skew"];
  const order = [2, 1, 0, 3];
  const corners = { ff: "Fast", tt: "Typical", ss: "Slow" };
  const keys = Object.keys(corners).flatMap((c) => [
    "four/" + c,
    "exchange4/" + c,
  ]);
  const pin =
    "0597dab369bc02d453c109263fa0bb63ca86398438304b5b6c97c4eacd634e5c";
  const title = (n) => n[0].toUpperCase() + n.slice(1);
  const ps = (q) =>
    (q / 4000)
      .toFixed(5)
      .replace(/(\.\d{3})0+$/, "$1")
      .replace(/(\.\d{4})0$/, "$1");
  const label = (key) =>
    (key.startsWith("four/") ? "Primary" : "Exchanged") +
    " · " +
    corners[key.split("/")[1]];
  const cases = (scope) =>
    keys.filter((key) => scope === "full" || key.endsWith("/" + scope));
  function table(data, scope, aim, radius) {
    const rows = cases(scope).map((key) => {
      const base = data.costs[key],
        shift = aim.shifts[key].map((d) => d * radius);
      const costs = base.map((w, j) => w + shift[j]);
      const min = Math.min(...costs);
      return { key, base, shift, costs, losses: costs.map((c) => c - min) };
    });
    const losses = names.map((_, j) =>
      Math.max(...rows.map((r) => r.losses[j])),
    );
    const best = Math.min(...losses);
    const winners = names.filter((n, j) => losses[j] === best);
    return { rows, losses, winners };
  }
  function shortlist(data, scope, pair, radius) {
    const selected = pair.split(",").map((n) => names.indexOf(n));
    const other = order.filter((j) => !selected.includes(j));
    const difference = Math.max(
      ...cases(scope).map((key) => {
        const cost = data.costs[key];
        return (
          Math.min(...selected.map((j) => cost[j])) -
          Math.min(...other.map((j) => cost[j]))
        );
      }),
    );
    return { difference, worst: Math.max(0, difference + 2 * radius) };
  }
  function validate(data) {
    if (
      !data ||
      data.physical !== false ||
      data.decision !== "HOLD" ||
      data.evidence !== pin ||
      data.unit !== "quarter_fs" ||
      data.names?.join() !== names.join() ||
      Object.keys(data.costs).length !== 6
    )
      return false;
    const vector = (v, f) => Array.isArray(v) && v.length === 4 && v.every(f);
    for (const key of keys)
      if (
        !vector(
          data.costs[key],
          (v) => Number.isSafeInteger(v) && v > 1200000 && v < 40000000,
        )
      )
        return false;
    for (const scope of ["full", ...Object.keys(corners)]) {
      for (const mode of ["cell", "shared"]) {
        const list = data.plans[scope][mode];
        if (Object.keys(list).sort().join() !== "binary,direct,skew")
          return false;
        for (const [rival, plan] of Object.entries(list)) {
          const q = plan.threshold;
          if (!Number.isSafeInteger(q) || q < 1 || q > 1200000) return false;
          const rows = cases(scope);
          if (Object.keys(plan.shifts).length !== rows.length) return false;
          for (const k of rows) {
            const v = plan.shifts[k];
            if (!vector(v, (x) => x === 1 || x === -1)) return false;
            if (mode === "shared" && v.join() !== plan.shifts[rows[0]].join())
              return false;
          }
          const j = names.indexOf(rival);
          const below = table(data, scope, plan, q - 1).losses;
          const at = table(data, scope, plan, q).losses;
          if (below[2] >= below[j] || at[2] !== at[j]) return false;
          if (table(data, scope, plan, 0).winners.join() !== "signed")
            return false;
        }
      }
    }
    return true;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = { validate, table, shortlist, ps, cases };
    return;
  }
  const data = window.SV_ASSIGNMENT;
  try {
    if (!validate(data)) return;
  } catch {
    return;
  }
  const by = (id) => document.getElementById(id);
  const write = (id, s) => {
    by(id).textContent = s;
  };
  const make = (tag, text = "", style = "") => {
    const n = document.createElement(tag);
    n.textContent = text;
    if (style) n.className = style;
    return n;
  };
  const pairs = names.flatMap((n, i) => names.slice(i + 1).map((m) => [n, m]));
  for (const pair of pairs)
    by("pair").add(new Option(pair.map(title).join(" and "), pair.join()));
  by("pair").value = "binary,signed";
  let selected = "exchange4/ss",
    loss = false;
  function experiment() {
    const scope = by("scope").value,
      mode = by("model").value;
    const plans = data.plans[scope][mode];
    const first = Object.keys(plans).sort(
      (a, b) => plans[a].threshold - plans[b].threshold,
    )[0];
    const chosen = by("rival").value;
    const rival = chosen === "auto" ? first : chosen;
    return {
      scope,
      mode,
      first,
      rival,
      aim: plans[rival],
      limit: plans[first].threshold,
    };
  }
  function choose(key, rows) {
    selected = key;
    for (const r of by("rows").children) {
      const match = r.dataset.key === key;
      r.classList.toggle("selected", match);
      r.querySelector("button").setAttribute("aria-pressed", String(match));
    }
    const row = rows.find((r) => r.key === key);
    by("formula").replaceChildren(
      ...order.map((i) => {
        const part = make("span", title(names[i]));
        const v = row.shift[i];
        part.append(
          make(
            "strong",
            ps(row.base[i]) + (v < 0 ? " − " : " + ") + ps(Math.abs(v)),
          ),
        );
        return part;
      }),
    );
    write(
      "which",
      label(key) +
        " in ps. Original period plus its signed timing error. Each adjusted period is compared with the fastest in the same row.",
    );
  }
  function render() {
    const { scope, mode, first, rival, aim, limit } = experiment();
    const radius = Number(by("radius").value);
    const { rows, losses, winners } = table(data, scope, aim, radius);
    write("read", ps(radius) + " ps");
    by("radius").setAttribute("aria-valuetext", ps(radius) + " picoseconds");
    const pct = aim.threshold / 1200000;
    by("marker").style.left =
      "calc(" + pct * 100 + "% + " + (8 - 16 * pct) + "px)";
    write(
      "method",
      mode === "shared"
        ? "Apply the same signed offset to a program in every row. The example follows the shifts that let " +
            title(rival) +
            " tie Signed at the marked bound."
        : "Each period can move up or down separately. The example uses directions that let " +
            title(rival) +
            " tie Signed at the marked bound.",
    );
    write("critical", title(first) + " at " + ps(limit) + " ps");
    write("target", title(rival) + " at " + ps(aim.threshold) + " ps");
    const verdict =
      radius < limit
        ? "Signed is uniquely optimal for every allowed table."
        : radius === limit
          ? "The first tie is possible."
          : "The error range includes a table that changes the choice or permits a tie.";
    write(
      "meaning",
      verdict +
        " The bars show one allowed table." +
        (rival !== first
          ? " Your chosen competitor may tie after another program has already won."
          : ""),
    );
    const ol = make("ol");
    const max = Math.max(...losses, 4000);
    for (const i of order) {
      const m = names[i];
      const item = make("li", "", winners.includes(m) ? "leader" : "");
      item.dataset.method = m;
      const head = make("div", "", "line");
      const active = rows
        .filter((r) => r.losses[i] === losses[i])
        .map((r) => label(r.key));
      head.append(
        make("strong", title(m), "rowname"),
        make("span", active.join(" / "), "condition"),
        make("span", ps(losses[i]) + " ps", "amount"),
      );
      const track = make("div", "", "track"),
        bar = make("b");
      bar.style.width = (100 * losses[i]) / max + "%";
      track.append(bar);
      item.append(head, track);
      ol.append(item);
    }
    by("bars").replaceChildren(ol);
    write(
      "winner",
      (winners.length === 1 ? "Least loss · " : "Tied for least loss · ") +
        winners.map(title).join(" and ") +
        " · " +
        ps(Math.min(...losses)) +
        " ps",
    );
    write(
      "tabletitle",
      loss ? "Excess over row winner (ps)" : "Required periods (ps)",
    );
    by("period").setAttribute("aria-pressed", String(!loss));
    by("loss").setAttribute("aria-pressed", String(loss));
    const csv = [
      "evidence,scope,error_model,comparison,bound_ps,layout,corner,program,nominal_ps,change_ps,period_ps,regret_ps",
    ];
    by("rows").replaceChildren(
      ...rows.map((r) => {
        const tr = make("tr"),
          h = make("th"),
          button = make("button", label(r.key));
        tr.dataset.key = r.key;
        h.scope = "row";
        button.addEventListener("click", () => choose(r.key, rows));
        h.append(button);
        tr.append(h);
        for (const i of order) {
          const cell = make(
            "td",
            ps(loss ? r.losses[i] : r.costs[i]),
            r.losses[i] === 0 ? "best" : "",
          );
          cell.dataset.name = title(names[i]);
          tr.append(cell);
          csv.push(
            [
              "modeled_asic",
              scope,
              mode,
              rival,
              ps(radius),
              ...r.key.split("/"),
              names[i],
              ps(r.base[i]),
              ps(r.shift[i]),
              ps(r.costs[i]),
              ps(r.losses[i]),
            ].join(","),
          );
        }
        return tr;
      }),
    );
    if (!rows.some((r) => r.key === selected)) selected = rows.at(-1).key;
    choose(selected, rows);
    by("download").download =
      "assignment-" +
      scope +
      "-" +
      mode +
      "-" +
      rival +
      "-" +
      radius +
      "qfs.csv";
    by("download").href =
      "data:text/csv;charset=utf-8," +
      encodeURIComponent(csv.join("\n") + "\n");
    const { worst, difference } = shortlist(
      data,
      scope,
      by("pair").value,
      radius,
    );
    write(
      "listResult",
      "Largest possible loss at this bound is " +
        ps(worst) +
        " ps. " +
        (difference <= 0
          ? "At least one winner stays on the list through " +
            ps(-difference / 2) +
            " ps of error per score, including a tie."
          : "Even the original table has a missed opportunity of " +
            ps(difference) +
            " ps."),
    );
  }
  for (const key of ["scope", "model", "rival", "pair"])
    by(key).addEventListener("change", render);
  by("radius").addEventListener("input", render);
  for (const key of ["reset", "before", "tie"]) {
    by(key).addEventListener("click", () => {
      by("radius").value = String(
        key === "reset"
          ? 0
          : experiment().aim.threshold - Number(key === "before"),
      );
      render();
    });
  }
  for (const key of ["period", "loss"])
    by(key).addEventListener("click", () => {
      loss = key === "loss";
      render();
    });
  render();
  by("app").hidden = false;
  by("fallback").hidden = true;
})();
