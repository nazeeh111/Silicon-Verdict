"use strict";
(() => {
  const get = (id) => document.getElementById(id);
  const controls = get("study");
  const crash = () => {
    controls.hidden = true;
    get("fault").hidden = false;
  };
  try {
    const app = globalThis.choiceModel(globalThis.SV_CHOICES);
    const { tasks, tie, through, ticks, policies } = app.data;
    const { names, ids, changed } = app;
    const mean = (t) => t / (ticks * ids.length);
    const plain = (x, n = 3) =>
      x
        .toFixed(n)
        .replace(/^-0\.000$/, "0.000")
        .replace("-", "−");
    const signed = (x) => (x > 0 ? "+" : "") + plain(x);
    const amount = (r) => Number((r / ticks).toFixed(5)).toString();
    const labels = {
      free: "Each source can have a different error at every pin side and corner.",
      side: "For a source, one error covers all three corners on each pin side.",
      corner:
        "Each source has one error per corner, shared across left and right pins.",
      shared: "For each source, the same error applies in all six settings.",
    };
    let cfg = app.state(location.hash);
    const presetButtons = [...document.querySelectorAll("[data-ps]")];
    const taskButtons = [];
    function buttonText(id) {
      const { votes, delta } = tasks[id];
      return (
        "<small>" +
        id +
        "</small><strong>" +
        plain(delta / 1000) +
        " ps</strong><span>" +
        names[votes.mapped] +
        " → " +
        names[votes.fitted] +
        "</span>"
      );
    }
    function init() {
      for (const id of changed) {
        const button = document.createElement("button");
        button.dataset.task = id;
        button.innerHTML = buttonText(id);
        button.addEventListener("click", () => set({ id }));
        taskButtons.push(button);
        get("changed").append(button);
      }
      for (const id of ids) {
        const task = tasks[id];
        get("task").add(
          new Option(
            id +
              " · " +
              Object.keys(task.menu).length +
              " sources" +
              (changed.includes(id) ? " · changed" : ""),
            id,
          ),
        );
      }
      const max = Math.max(...Object.values(policies).map((p) => p.sum_fs));
      const ordered = Object.keys(policies).sort(
        (a, b) => policies[a].sum_fs - policies[b].sum_fs,
      );
      get("ranking").innerHTML =
        '<div role="row" class="rank"><span role="columnheader">Rule</span><span aria-hidden="true"></span><span role="columnheader">Mean, ps</span><span role="columnheader">Optimal</span></div>' +
        ordered
          .map((rule) => {
            const p = policies[rule];
            return (
              '<div class="rank" role="row" data-rule="' +
              rule +
              '"><span role="rowheader">' +
              app.rules[rule] +
              '</span><span aria-hidden="true"><i style="--scale:' +
              (100 * p.sum_fs) / max +
              '%"></i></span><span role="cell">' +
              plain(p.sum_fs / 24000) +
              '</span><span role="cell">' +
              p.minimax_choices +
              "/24</span></div>"
            );
          })
          .join("");
    }
    let geom = null;
    const svg = get("band");
    function chart() {
      const w = svg.clientWidth,
        h = svg.clientHeight;
      if (w < 180 || h < 135) return;
      const left = w < 420 ? 29 : 39,
        top = 27,
        right = w - 12,
        bottom = h - 27;
      const { mode, r } = cfg;
      const series = app.curve(mode);
      const x = (u) => left + ((right - left) * u) / through;
      const y = (v) => bottom - ((v + 20) * (bottom - top)) / 50;
      geom = { left, right };
      const draw = (p, kind) =>
        p.map((i) => x(i.r) + "," + y(kind(i))).join(" ");
      const trace = (fn, cls) =>
        '<polyline class="boundary" stroke="' +
        cls +
        '" points="' +
        draw(series, fn) +
        '"/>';
      const fill = (upper, lower, color) =>
        '<polygon fill="' +
        color +
        '" points="' +
        draw(series, upper) +
        " " +
        draw(series.slice().reverse(), lower) +
        '"/>';
      const text = (u, v, anchor, value, cls = "") =>
        '<text x="' +
        u +
        '" y="' +
        v +
        '" text-anchor="' +
        anchor +
        '" class="' +
        cls +
        '">' +
        value +
        "</text>";
      const line = (a, b, c, d, k) =>
        '<line x1="' +
        a +
        '" y1="' +
        b +
        '" x2="' +
        c +
        '" y2="' +
        d +
        '" class="' +
        k +
        '"/>';
      const circle = (u, v, col, z) =>
        '<circle cx="' +
        u +
        '" cy="' +
        v +
        '" r="' +
        z +
        '" fill="' +
        col +
        '" stroke="#fff" stroke-width="1.7"/>';
      const lo = (i) => mean(i.low),
        hi = (i) => mean(i.high),
        positive = (i) => Math.max(0, lo(i)),
        negative = (i) => Math.min(0, lo(i));
      const l = mean(app.sum(mode, r, "low")),
        u = mean(app.sum(mode, r, "high"));
      const tx = x(tie[mode]),
        tickY = y(0),
        narrow = w < 410;
      let out =
        "<title>Possible mean reduction at ±" +
        amount(r) +
        " ps ranges from " +
        plain(l) +
        " to " +
        plain(u) +
        " ps</title>";
      out +=
        '<defs><linearGradient id="positive" x2="0" y2="1"><stop stop-color="#82dbb9"/><stop offset="1" stop-color="#d9f4e7"/></linearGradient><linearGradient id="negative" x2="0" y2="1"><stop stop-color="#ffebda"/><stop offset="1" stop-color="#ffbe8b"/></linearGradient></defs>';
      for (const v of [-20, -10, 0, 10, 20, 30]) {
        out +=
          line(left, y(v), right, y(v), "tick") +
          text(left - 8, y(v) + 4, "end", String(v).replace("-", "−"));
      }
      for (const v of [0, 10, 20, 30, 40, 50]) {
        out +=
          line(x(v * ticks), top, x(v * ticks), bottom, "tick") +
          text(x(v * ticks), bottom + 18, "middle", v);
      }
      out +=
        fill(hi, positive, "url(#positive)") +
        fill(() => 0, negative, "url(#negative)");
      out += line(left, tickY, right, tickY, "zero");
      out += trace(hi, "#00755b");
      const parts = [
        series.filter((i) => i.r <= tie[mode]),
        series.filter((i) => i.r >= tie[mode]),
      ];
      for (const [i, seg] of parts.entries())
        out +=
          '<polyline class="boundary" stroke="' +
          (i ? "#a74c1b" : "#00755b") +
          '" points="' +
          draw(seg, lo) +
          '"/>';
      out +=
        line(tx, tickY, tx, tickY + 20, "zero") +
        circle(tx, tickY, "#142e32", 4);
      out += line(x(r), top - 3, x(r), bottom, "cursor");
      const lx = narrow ? tx + 2 : tx - 7;
      out += text(
        lx,
        tickY + 33,
        narrow ? "middle" : "end",
        narrow ? "First tie" : "Tie at " + plain(tie[mode] / ticks) + " ps",
        "marker",
      );
      const cap = Math.min(right - 32, Math.max(left + 28, x(r)));
      out += text(
        cap,
        14,
        "middle",
        "±" + plain(r / ticks, r === tie[mode] ? 3 : 2) + " ps",
        "marker",
      );
      out +=
        circle(x(r), y(u), "#00644f", 5) +
        circle(x(r), y(l), l < 0 ? "#a74c1b" : "#00644f", 5);
      svg.setAttribute("viewBox", "0 0 " + w + " " + h);
      svg.innerHTML = out;
      svg.setAttribute(
        "aria-label",
        "At ±" +
          amount(r) +
          " ps, the mean reduction ranges from " +
          plain(l) +
          " to " +
          plain(u) +
          " ps. The first possible tie occurs at " +
          plain(tie[mode] / ticks, 5) +
          " ps.",
      );
    }
    function panel() {
      const { mode, r } = cfg;
      const l = mean(app.sum(mode, r, "low")),
        u = mean(app.sum(mode, r, "high"));
      get("amount").textContent = "±" + amount(r) + " ps";
      get("radius").value = r;
      get("radius").setAttribute("aria-valuetext", amount(r) + " picoseconds");
      get("sharing").value = mode;
      get("model-reading").textContent = labels[mode];
      get("threshold").textContent = "±" + plain(tie[mode] / ticks, 5) + " ps";
      get("range").textContent = r
        ? signed(l) + " to " + signed(u) + " ps"
        : signed(l) + " ps";
      get("range").parentElement.dataset.risk =
        l < 0 ? "both" : l === 0 ? "tie" : "fitted";
      get("reading").textContent =
        r === 0
          ? "Original mean reduction across 24 tasks."
          : l > 0
            ? "The fitted rule leads throughout this range."
            : l === 0
              ? "The two rules can just tie on average."
              : "Either rule can lead on average.";
      for (const b of presetButtons)
        b.setAttribute(
          "aria-pressed",
          String(r === Number(b.dataset.ps) * ticks),
        );
      chart();
    }
    function details() {
      const { mode, id, r, view, metric } = cfg;
      const t = tasks[id];
      const { votes } = t;
      const { rows, losses, oracle, reduction } = app.table(id, mode, r, view);
      const active = changed.includes(id);
      for (const b of taskButtons)
        b.setAttribute("aria-pressed", String(id === b.dataset.task));
      for (const k of ["view", "metric"]) get(k).value = cfg[k];
      get("task").value = id;
      const p = Number(id[1]),
        m = Number(id[3]);
      const bits = ["A", "B", "C"].filter((_, j) => (m >> j) & 1);
      get("task-desc").textContent =
        p +
        " bitwise product" +
        (p === 1 ? "" : "s") +
        " · " +
        (bits.length ? "Complement " + bits.join(", ") : "No complements");
      get("scenario").textContent = !active
        ? "Same choice · Original periods"
        : view === "base"
          ? "Original periods"
          : (view === "low" ? "Lower" : "Upper") +
            " bound · ±" +
            amount(r) +
            " ps";
      const body = document.querySelector("#timings tbody");
      const alias = [];
      body.innerHTML = rows
        .sort((a, b) => a.loss - b.loss || a.k.localeCompare(b.k))
        .map((q) => {
          const a = q.k === votes.mapped,
            b = q.k === votes.fitted;
          const badges =
            (a ? '<b class="badge mapped" aria-label="Mapped">M</b>' : "") +
            (b ? '<b class="badge fitted" aria-label="Fitted">F</b>' : "");
          const cells = q[metric]
            .map((v, i) => {
              const peak = q.gap[i] === q.loss;
              const role = peak ? "peak" : "";
              const heading = [
                "Typical L",
                "Typical R",
                "Slow L",
                "Slow R",
                "Fast L",
                "Fast R",
              ][i];
              return (
                '<td data-setting="' +
                heading +
                '" class="' +
                role +
                '">' +
                (metric === "offset" ? signed : plain)(v / ticks) +
                "</td>"
              );
            })
            .join("");
          if (q.aliases.length > 1)
            alias.push(
              names[q.k] +
                " shares source text with " +
                q.aliases
                  .filter((x) => x !== q.k)
                  .map((x) => names[x])
                  .join(", ") +
                ".",
            );
          return (
            '<tr class="' +
            (b ? "selected" : a ? "chosen" : "") +
            '" data-job="' +
            q.k +
            '"><th scope="row">' +
            names[q.k] +
            badges +
            "</th>" +
            cells +
            "<td>" +
            plain(q.loss / ticks) +
            "</td></tr>"
          );
        })
        .join("");
      get("alias-note").textContent = alias.length
        ? alias.join(" ")
        : "All available source labels are distinct on this task.";
      const who =
        reduction > 0
          ? "Fitted leads by " + plain(reduction / ticks) + " ps."
          : reduction < 0
            ? "Mapped leads by " + plain(-reduction / ticks) + " ps."
            : active
              ? "The two choices tie."
              : "Both rules selected " + names[votes.fitted] + ".";
      get("difference").textContent =
        who +
        " The mapped choice loses " +
        plain(losses.mapped / ticks) +
        " ps and the fitted choice loses " +
        plain(losses.fitted / ticks) +
        " ps. The minimum possible worst loss is " +
        plain(oracle / ticks) +
        " ps.";
    }
    function render() {
      try {
        panel();
        details();
      } catch (err) {
        crash();
        throw err;
      }
    }
    function set(next) {
      cfg = { ...cfg, ...next };
      const link = app.encode(cfg);
      if (location.hash !== link) {
        try {
          history.replaceState(null, "", link);
        } catch {
          location.hash = link;
        }
      }
      render();
    }
    function fromPointer(e) {
      if (!geom) return;
      const pct =
        (e.clientX - svg.getBoundingClientRect().left - geom.left) /
        (geom.right - geom.left);
      set({ r: Math.max(0, Math.min(through, Math.round(1000 * pct) * 1400)) });
    }
    svg.addEventListener("click", fromPointer);
    get("radius").addEventListener("input", (e) =>
      set({ r: Math.min(through, Math.round(+e.target.value / 1400) * 1400) }),
    );
    get("radius").addEventListener("keydown", (e) => {
      const changes = {
        ArrowDown: -0.25,
        ArrowUp: 0.25,
        ArrowLeft: -0.25,
        ArrowRight: 0.25,
        PageUp: 5,
        PageDown: -5,
      };
      if (!Object.hasOwn(changes, e.key)) return;
      e.preventDefault();
      set({
        r: Math.min(
          through,
          Math.max(
            0,
            (Math.round(cfg.r / (ticks / 4)) * ticks) / 4 +
              changes[e.key] * ticks,
          ),
        ),
      });
    });
    get("sharing").addEventListener("change", (e) =>
      set({ mode: e.target.value }),
    );
    get("task").addEventListener("change", (e) => set({ id: e.target.value }));
    for (const k of ["view", "metric"])
      get(k).addEventListener("change", (e) => set({ [k]: e.target.value }));
    for (const b of presetButtons)
      b.addEventListener("click", () =>
        set({ r: Number(b.dataset.ps) * ticks }),
      );
    get("tie").addEventListener("click", () =>
      set({ r: tie[cfg.mode], view: "low" }),
    );
    get("reset").addEventListener("click", () => set(app.start));
    get("save").addEventListener("click", () => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(
        new Blob([app.csv(cfg)], { type: "text/csv;charset=utf-8" }),
      );
      a.download =
        "silicon-verdict-" +
        cfg.id +
        "-" +
        cfg.mode +
        "-" +
        cfg.view +
        "-" +
        cfg.r +
        ".csv";
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    });
    get("share").addEventListener("click", async () => {
      const link = location.href.split("#")[0] + app.encode(cfg);
      const btn = get("share");
      try {
        await navigator.clipboard.writeText(link);
        btn.textContent = "Copied";
        setTimeout(() => (btn.textContent = "Copy view link"), 2300);
      } catch {
        window.prompt("Copy the link to these settings", link);
      }
    });
    addEventListener("hashchange", () => {
      cfg = app.state(location.hash);
      render();
    });
    init();
    controls.hidden = false;
    render();
    new ResizeObserver(chart).observe(svg);
  } catch (err) {
    crash();
    console.error(err);
  }
})();
