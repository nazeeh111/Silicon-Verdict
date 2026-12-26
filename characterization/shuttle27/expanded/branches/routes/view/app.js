"use strict";
(() => {
  const $ = (key) => document.getElementById(key);
  const text = (id, value) => {
    $(id).textContent = value;
  };
  const el = (tag, label, cls = "") => {
    const node = document.createElement(tag);
    if (label !== null) node.textContent = label;
    if (cls) node.className = cls;
    return node;
  };
  const number = (n) => n.toLocaleString("en-US");
  const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
  const titles = {
    fixed: "Frozen addresses",
    ready: "Eleven ready panels",
    previous: "Dec 24 branches",
    preferred: "Best single assignment",
    three: "Three assignments",
    any: "All 120 assignments",
  };
  const samples = {
    no_loss: "No withdrawals",
    preferred_lost: "Selector 420",
    inside_square: "Square interior 545",
    previous_blocked: "Block Dec 24 plan",
    two_lower_strips: "Block lower strips",
    only_upper_route: "Move the squares",
    only_new_lower_route: "Move the first pair",
    only_preferred: "Keep the branches",
    all_blocked: "Block every panel",
  };
  const roles = [
    "Direct / Neural",
    "Neural / Skip 8",
    "Direct / Skip 8",
    "Four methods × 2",
  ];
  const narrow = matchMedia("(max-width: 719px)");
  const source =
    "https://github.com/nazeeh111/Silicon-Verdict/tree/main/characterization/shuttle27/expanded/branches";
  function init() {
    const data = JSON.parse($("data").textContent),
      model = Fallback.catalog(data);
    const home = data.ready[0],
      offered = data.map.tiles.available,
      all = data.map.tiles.total;
    const when = new Date(data.map.observed_minutes_utc[0]),
      stamp = when.toLocaleDateString("en-GB", {
        day: "numeric",
        month: "short",
        year: "numeric",
        timeZone: "UTC",
      });
    const presets = new Map(),
      policyRows = new Map(),
      tiles = new Map(),
      sidePanels = [];
    const history = [];
    let policy = "three",
      lost = [],
      omitted = new Set(),
      side = 0,
      activeId = home[0],
      current,
      selected;
    function pick(label, key) {
      const opt = el("option", label);
      opt.value = key;
      return opt;
    }
    function pressed(button, on) {
      button.setAttribute("aria-pressed", String(on));
    }
    function action(title, fn) {
      const b = el("button", title);
      b.type = "button";
      b.addEventListener("click", fn);
      return b;
    }
    function tell(message) {
      text("invalid", message);
      $("invalid").hidden = !message;
      $("list").setAttribute("aria-invalid", String(!!message));
    }
    function canonical(ids) {
      return ids.join(", ");
    }
    function showScenarios() {
      for (const [id, title] of Object.entries(samples)) {
        const items = data.scenarios[id];
        const item = action(null, () => update(items));
        item.dataset.case = id;
        item.append(el("span", title), el("span", number(items.length)));
        item.setAttribute(
          "aria-label",
          title +
            ", " +
            items.length +
            (items.length === 1 ? " withdrawal" : " withdrawals"),
        );
        presets.set(id, item);
        $("presets").append(item);
        $("scenario").append(pick(title + " · " + items.length, id));
      }
      const manual = pick("Custom withdrawals", "custom");
      manual.disabled = true;
      $("scenario").append(manual);
      $("scenario").addEventListener("change", (e) =>
        update(data.scenarios[e.target.value]),
      );
      for (const key of Fallback.keys) {
        $("policy").append(pick(titles[key], key));
        const row = el("tr", null),
          name = el("th", null),
          value = el("td", null);
        name.scope = "row";
        const button = action(titles[key], () => selectPolicy(key));
        name.append(button);
        row.dataset.policy = key;
        row.append(name, el("td", number(data.guarantees[key])), value);
        $("policies").append(row);
        policyRows.set(key, { row, value, button });
      }
      $("policy").addEventListener("change", (e) =>
        selectPolicy(e.target.value),
      );
    }
    function locator() {
      const svg = (tag, attrs) => {
        const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
        for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
        return n;
      };
      const icon = svg("svg", { viewBox: "0 0 62 86", "aria-hidden": "true" });
      icon.append(
        svg("rect", {
          x: 0,
          y: 0,
          width: 62,
          height: 86,
          fill: "#dce5e4",
          rx: 2,
        }),
      );
      model.grid.cells.forEach((p) =>
        icon.append(
          svg("rect", {
            x: 1 + 3 * p.x,
            y: 1 + 3 * p.y,
            width: 2.2,
            height: 2.2,
            fill: p.free ? "#086c60" : "#bac9ca",
          }),
        ),
      );
      icon.append(
        svg("rect", {
          x: 0.8,
          y: 54.5,
          width: 60.5,
          height: 30.5,
          fill: "none",
          stroke: "#045249",
          "stroke-width": 1.5,
        }),
      );
      $("locator").append(icon);
      text("inventory", offered + " of " + all + " sites free");
      text("scope", "IHP 27a · " + stamp + " · No reservation");
      text(
        "freshness",
        "IHP 27a drawing · " +
          stamp +
          " at " +
          when.toISOString().slice(11, 16) +
          " UTC",
      );
      const c = data.map.calculation;
      text(
        "cost",
        "The " +
          stamp +
          " calculator showed €" +
          number(c.displayed_eur) +
          " for " +
          c.area_tiles +
          " tiles, " +
          c.kits +
          " kits and economy shipping. Request a fresh quote before considering a purchase.",
      );
      text(
        "proof",
        number(data.eligible) +
          " of " +
          number(data.total) +
          " triples survive every set of " +
          data.guarantees.three +
          " losses. Only one of those keeps the preferred arrangement and changes just one pair of branches in each fallback. Fifteen targeted losses block every policy.",
      );
    }
    function mirror(p) {
      return model.grid.cells[p.y * 20 + 19 - p.x];
    }
    function detail(p, member) {
      const peer = mirror(p);
      if (omitted.has(p.addr)) return "Withdrawn · select to restore";
      if (member)
        return (
          "Pair " +
          member.group +
          " · " +
          (member.anchor ? "selector" : "inside square " + member.addr)
        );
      if (!peer.free) return "No free partner on the other half";
      if (omitted.has(peer.addr)) return "Partner " + peer.addr + " withdrawn";
      return "Free · mirror " + peer.addr;
    }
    function hint(p) {
      for (const item of tiles.values()) item.classList.remove("match");
      if (p) {
        const entry = selected.get(p.index);
        for (const q of model.grid.free) {
          const row = selected.get(q.index);
          if (entry ? row && row.group === entry.group : q === mirror(p))
            tiles.get(q.addr).classList.add("match");
        }
        text("tileInfo", p.addr + " · " + detail(p, entry));
      } else
        text(
          "tileInfo",
          number(offered - lost.length) +
            " of " +
            offered +
            " sites remain available",
        );
    }
    function rove(addr) {
      if (!tiles.has(addr)) return;
      tiles.get(activeId).tabIndex = -1;
      activeId = addr;
      tiles.get(addr).tabIndex = 0;
    }
    function setSide(next, focus = false) {
      side = next;
      for (let j = 0; j < 2; j++) {
        pressed($(j === 0 ? "left" : "right"), j === side);
        sidePanels[j].setAttribute(
          "aria-hidden",
          String(narrow.matches && j !== side),
        );
      }
      const p = model.byAddress.get(activeId);
      if (narrow.matches && +(p.x >= 10) !== side) {
        const other = mirror(p);
        rove(
          other.free
            ? other.addr
            : model.grid.free.find((q) => +(q.x >= 10) === side).addr,
        );
      }
      if (focus) tiles.get(activeId).focus();
      hint(null);
    }
    function move(p, event) {
      const delta = {
        ArrowUp: [0, -1],
        ArrowDown: [0, 1],
        ArrowLeft: [-1, 0],
        ArrowRight: [1, 0],
        Home: [1, 0],
        End: [-1, 0],
      }[event.key];
      if (!delta) return;
      event.preventDefault();
      let x = event.key === "Home" ? -1 : event.key === "End" ? 20 : p.x,
        y = p.y;
      for (;;) {
        x += delta[0];
        y += delta[1];
        if (x < 0 || x >= 20 || y < 18 || y >= 28) return;
        const target = model.grid.cells[y * 20 + x];
        if (!target.free) continue;
        if (narrow.matches && side !== +(target.x >= 10))
          setSide(+(target.x >= 10));
        rove(target.addr);
        tiles.get(target.addr).focus();
        return;
      }
    }
    function buildBoard() {
      for (let i = 0; i < 2; i++) {
        const half = el("div", null, "half");
        half.setAttribute("role", "group");
        half.setAttribute("aria-label", i ? "Right half" : "Left half");
        sidePanels.push(half);
        if (i) $("board").append(el("div", null, "spine"));
        $("board").append(half);
        for (const p of model.grid.cells) {
          if (p.y < 18 || +(p.x >= 10) !== i) continue;
          if (!p.free) {
            const blank = el("span", null, "cell vacant");
            blank.setAttribute("aria-hidden", "true");
            half.append(blank);
            continue;
          }
          const key = p.addr;
          const btn = action(String(key), () => {
            rove(key);
            update(
              omitted.has(key) ? lost.filter((k) => k !== key) : [...lost, key],
            );
            hint(p);
          });
          btn.dataset.site = key;
          btn.tabIndex = -1;
          btn.addEventListener("keydown", (e) => move(p, e));
          btn.addEventListener("mouseenter", () => hint(p));
          btn.addEventListener("mouseleave", () => hint(null));
          btn.addEventListener("focus", () => {
            rove(key);
            hint(p);
          });
          btn.addEventListener("blur", () => hint(null));
          half.append(btn);
          tiles.set(key, btn);
        }
      }
      rove(activeId);
      $("left").onclick = () => setSide(0);
      $("right").onclick = () => setSide(1);
      narrow.addEventListener("change", () => setSide(side));
    }
    function drawBoard() {
      for (const p of model.grid.free) {
        const peer = mirror(p),
          node = tiles.get(p.addr),
          item = selected.get(p.index);
        const down = omitted.has(p.addr);
        node.className = "cell";
        if (down) node.classList.add("removed");
        else if (!peer.free || omitted.has(peer.addr))
          node.classList.add("unpaired");
        if (item) {
          node.classList.add(item.anchor ? "anchor" : "partner");
          if (item.group === 4) {
            node.classList.add("support");
            for (const [dx, dy, edge] of [
              [-1, 0, "west"],
              [1, 0, "east"],
              [0, -1, "north"],
              [0, 1, "south"],
            ]) {
              const q =
                p.x + dx >= 0 && p.x + dx < 20
                  ? selected.get(p.index + dx + 20 * dy)
                  : null;
              if (!q || q.group !== 4 || q.side !== item.side)
                node.classList.add(edge);
            }
          }
        }
        const label = "Site " + p.addr + ", " + detail(p, item);
        node.setAttribute("aria-label", label);
        node.title = label;
        pressed(node, down);
      }
      const focus = document.activeElement?.dataset?.site;
      hint(focus ? model.byAddress.get(Number(focus)) : null);
    }

    function showChoice() {
      const row = current[policy],
        winner = row.option;
      selected = row.selected;
      const ids = winner ? winner.rank.slice(3) : null;
      text("count", number(row.count));
      $("count").classList.toggle("zero", !winner);
      text("unit", row.count === 1 ? "eligible panel" : "eligible panels");
      const message = $("explain");
      message.hidden = true;
      const capacity = {
        fixed: 1,
        ready: 1,
        previous: 1,
        preferred: 1,
        three: data.routes.length,
        any: 120,
      }[policy];
      if (winner) {
        const changes = [0, 1, 2, 3].filter((j) => ids[2 * j] !== home[2 * j]);
        if (!changes.length)
          text(
            "finding",
            "The preferred layout fits without a single address change.",
          );
        else if (changes.length === 1) {
          const j = changes[0];
          text(
            "finding",
            "Move " +
              (j === 3 ? "the squares" : "pair " + (j + 1)) +
              " to " +
              ids[2 * j] +
              " and " +
              ids[2 * j + 1] +
              ". Keep the other six addresses.",
          );
        } else
          text(
            "finding",
            "Move " +
              changes.length +
              " pairs. " +
              row.routes.toLocaleString("en-US") +
              " branch " +
              (row.routes === 1 ? "assignment remains" : "assignments remain") +
              " available.",
          );
      } else {
        text(
          "finding",
          current.any.count
            ? "The selected policy has no valid layout. Other policies still fit."
            : "No arrangement fits on the remaining sites.",
        );
        message.hidden = false;
        message.textContent = current.any.count
          ? "Try all 120 assignments to see a surviving panel."
          : "Restore sites or choose another scenario. A loss anywhere in a square blocks its entire footprint.";
      }
      text(
        "extent",
        winner ? selected.size + " tiles · 8 blocks" : "No placement",
      );
      text(
        "nLeft",
        row.routes +
          " of " +
          capacity +
          (capacity === 1 ? " assignment" : " assignments"),
      );
      const budget = data.guarantees[policy];
      text(
        "limit",
        budget
          ? "Guaranteed through " + budget + " losses"
          : "Any selected tile is critical",
      );
      $("roles").replaceChildren();
      for (const [i, name] of roles.entries()) {
        const tr = el("tr", null);
        const heading = el("th", name);
        heading.scope = "row";
        tr.append(heading);
        for (const j of [2 * i, 2 * i + 1])
          tr.append(
            el(
              "td",
              ids ? String(ids[j]) : "—",
              ids && ids[j] !== home[j] ? "moved" : "",
            ),
          );
        tr.append(
          el(
            "td",
            ids ? (ids[2 * i] >> 5) + " / " + (ids[2 * i + 1] >> 5) : "—",
          ),
        );
        $("roles").append(tr);
      }
      text(
        "changes",
        winner
          ? "Changes from preferred · " +
              winner.rank[0] +
              (winner.rank[0] === 1 ? " branch pair, " : " branch pairs, ") +
              winner.rank[1] +
              (winner.rank[1] === 1 ? " address, " : " addresses, ") +
              winner.rank[2] +
              (winner.rank[2] === 1 ? " bit" : " bits")
          : "No selector addresses to program.",
      );
      const detail = $("provenance");
      detail.replaceChildren();
      if (winner) {
        const forced = Object.values(data.trial_inputs).some((v) =>
          same(ids, v),
        );
        const prior = data.earlier.some((v) => same(ids, v));
        const placed = data.ready.some((v) => same(ids, v));
        const label =
          prior || forced
            ? "Digital simulation"
            : placed
              ? "Prepared panel"
              : "Geometry only";
        const link = el("a", label + " ↗");
        link.href =
          source +
          (forced
            ? "/routes#digital-trials"
            : prior || placed
              ? ""
              : "/routes/plan.md");
        detail.append(
          link,
          document.createTextNode(
            prior || forced
              ? " · No physical measurements."
              : placed
                ? " · Recheck before use."
                : " · Verify placement and routing.",
          ),
        );
      }
      for (const [k, { button, value, row: tr }] of policyRows) {
        value.textContent = number(current[k].count);
        pressed(button, k === policy);
        tr.classList.toggle("active", k === policy);
      }
      $("policy").value = policy;
      drawBoard();
    }
    function selectPolicy(k) {
      policy = k;
      showChoice();
    }
    function update(list, remember = true) {
      const next = Fallback.parse(canonical(list), model.available);
      if (remember && !same(next, lost)) {
        history.push(lost.slice());
        if (history.length > 300) history.shift();
      }
      lost = next;
      omitted = new Set(lost);
      current = Fallback.solve(model, lost);
      const sample =
        Object.keys(samples).find((k) => same(lost, data.scenarios[k])) ||
        "custom";
      for (const [id, button] of presets) pressed(button, id === sample);
      $("scenario").value = sample;
      text("quantity", number(lost.length));
      text("lostLabel", number(lost.length) + " withdrawn");
      $("list").value = canonical(lost);
      tell("");
      $("undo").disabled = !history.length;
      $("reset").disabled = !lost.length;
      $("export").disabled = false;
      $("apply").disabled = true;
      if ($("manual").classList.contains("open"))
        text("editList", "Close list");
      text("hint", "Separate IDs with spaces or commas.");
      showChoice();
    }
    function draft() {
      const dirty = $("list").value !== canonical(lost);
      $("apply").disabled = !dirty;
      $("export").disabled = dirty;
      if ($("manual").classList.contains("open"))
        text("editList", dirty ? "Cancel" : "Close list");
      text(
        "hint",
        dirty
          ? "Apply the list to update the map."
          : "Separate IDs with spaces or commas.",
      );
      tell("");
    }
    function exportSelection() {
      const result = Fallback.record(model, lost, policy, current);
      const content = JSON.stringify(result, null, 2) + "\n",
        link = el("a", null);
      link.href = URL.createObjectURL(
        new Blob([content], { type: "application/json" }),
      );
      link.download = "site-loss-" + policy + "-" + lost.length + ".json";
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 5000);
    }
    showScenarios();
    locator();
    buildBoard();
    $("editList").onclick = () => {
      const open = $("manual").classList.toggle("open");
      $("editList").setAttribute("aria-expanded", String(open));
      text("editList", open ? "Close list" : "Edit list");
      if (open) $("list").focus();
      else {
        $("list").value = canonical(lost);
        draft();
      }
    };
    $("manual").addEventListener("submit", (e) => {
      e.preventDefault();
      try {
        update(Fallback.parse($("list").value, model.available));
      } catch (err) {
        tell(err.message);
        $("list").focus();
      }
    });
    $("list").addEventListener("input", draft);
    $("undo").onclick = () => {
      if (history.length) update(history.pop(), false);
    };
    $("reset").onclick = $("clean").onclick = () => update([]);
    $("export").onclick = exportSelection;
    const params = new URLSearchParams(location.search);
    const example = params.get("case") || "only_upper_route";
    if (Fallback.keys.includes(params.get("policy")))
      policy = params.get("policy");
    update(
      data.scenarios[
        Object.hasOwn(samples, example) ? example : "only_upper_route"
      ],
      false,
    );
    setSide(0);
  }
  try {
    init();
  } catch (err) {
    $("failure").hidden = false;
    text(
      "failure",
      "This copy could not verify the map. Reopen a clean download. " +
        err.message,
    );
    $("export").disabled = true;
    throw err;
  }
})();
