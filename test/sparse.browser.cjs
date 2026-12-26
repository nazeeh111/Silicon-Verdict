"use strict";
// Run on the clean Linux checkout, then repeat against the HTTPS deployment.
const assert = require("node:assert/strict");
const { mkdirSync, readFileSync, writeFileSync } = require("node:fs");
const { createHash } = require("node:crypto");
const { chromium } = require("playwright");
require("../docs/sparse/data.js");
const data = globalThis.SV_SEARCH;
const live = process.argv.includes("--live");
const root = live
  ? "https://nazeeh111.github.io/Silicon-Verdict/"
  : "https://silicon-verdict.test/";
const url = root + "sparse/?rev=" + (process.env.GITHUB_SHA || "check");
const tag = "build/ui/sparse-" + (live ? "public" : "checkout");
const widths = [
  320, 330, 360, 375, 390, 410, 411, 435, 480, 525, 600, 710, 711, 750, 768,
  820, 905, 906, 912, 979, 980, 1024, 1050, 1110, 1111, 1180, 1280, 1440, 1600,
];
const sha = (b) => createHash("sha256").update(b).digest("hex");
const published = [
  "index.html",
  "study.css",
  "study.js",
  "model.js",
  "data.js",
];
async function inspect() {
  mkdirSync("build/ui", { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 910 },
      acceptDownloads: true,
    });
    const issues = [],
      assets = {},
      shots = {},
      downloads = {};
    const el = (s) => page.locator(s),
      click = (s) => el(s).click({ timeout: 6000 }),
      txt = (s) => el(s).innerText(),
      choose = (k, v) => el(k).selectOption(v);
    // Hermetic asset fixture. Serve only published docs and refuse network dependencies.
    if (!live)
      await page.route("**/*", async (route) => {
        const u = new URL(route.request().url());
        let path = u.pathname.slice(1);
        if (path === "sparse/") path += "index.html";
        if (
          u.origin + "/" === root &&
          [...published.map((s) => "sparse/" + s), "mark.svg"].includes(path)
        ) {
          return route.fulfill({ path: "docs/" + path });
        }
        issues.push(["unexpected dependency", u.href]);
        return route.abort();
      });
    page.on("pageerror", (e) => issues.push(e.message));
    page.on("console", (msg) => {
      if (msg.type() === "error") issues.push(msg.text());
    });
    page.on("response", (r) => {
      if (!r.ok() && r.status() >= 400) issues.push([r.status(), r.url()]);
    });
    async function download(id, key) {
      const [res] = await Promise.all([
        page.waitForEvent("download", { timeout: 8000 }),
        click(id),
      ]);
      assert.equal(res.suggestedFilename(), key);
      const body = readFileSync(await res.path(), "utf8");
      downloads[key] = sha(body);
      return body;
    }
    async function fit(view) {
      for (const width of widths) {
        await page.setViewportSize({ width, height: 910 });
        const bad = await page.evaluate(() => {
          const problems = [];
          for (const e of document.querySelectorAll(
            "html, main, .wrap, .tabs, .split, .box, .options, .caption, .matrix, button, #comparison, .pager, .legend, #atlas, #steps, #changed-tree, .modes, #op, .drawing, .gate-detail, .truth-table, .tier, .analysis, .report, .scroll, #files, #key, #matches, #outputs, #circuit",
          )) {
            if (e.clientWidth && e.scrollWidth > e.clientWidth + 2)
              problems.push([
                e.id || e.className || e.tagName,
                e.clientWidth,
                e.scrollWidth,
              ]);
          }
          for (const q of [
            ".tabs a",
            ".options label",
            ".split article",
            ".matrix button",
            "#atlas button",
            ".modes button",
            ".links > *",
          ]) {
            const rects = [...document.querySelectorAll(q)]
              .filter((e) => e.offsetWidth)
              .map((e) => e.getBoundingClientRect());
            for (let i = 0; i < rects.length; i++) {
              const a = rects[i];
              if (a.x < 0 || a.right > innerWidth + 1)
                problems.push([q, i, "cut off"]);
              for (let j = 0; j < i; j++) {
                const b = rects[j];
                if (
                  Math.min(a.right, b.right) > Math.max(a.left, b.left) + 1 &&
                  Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top) + 1
                )
                  problems.push([q, i, j, "overlap"]);
              }
            }
          }
          return problems;
        });
        if (bad.length) issues.push([view, width, bad.slice(0, 6)]);
        if ([375, 1440].includes(width)) {
          const path = tag + "-" + view + "-" + width + ".png";
          shots[path] = sha(await page.screenshot({ path, fullPage: true }));
        }
      }
    }
    await page.goto(url, { waitUntil: "load", timeout: 60000 });
    await el("#task10").waitFor({ timeout: 8000 });
    if (live)
      for (const name of published) {
        const u = new URL(name, url);
        u.search = new URL(url).search;
        const response = await page.request.get(u.href);
        assert(response.ok(), name);
        assets[name] = sha(await response.body());
        assert.equal(
          assets[name],
          sha(readFileSync("docs/sparse/" + name)),
          name + " stale on Pages",
        );
      }
    assert.equal(await el("#matrix button").count(), 32);
    assert.equal(await el("#ranked tr").count(), 8);
    assert.match(await txt("#coverage"), /150 \/ 216/);
    assert.equal(await txt("#headline"), "Split → Sparse");
    assert.match(await txt("#explanation"), /23\.894 ps/);
    assert.match(await txt("#oracle"), /Compatibility.*5\.56%/);
    const csv = (await download("#save-table", "p1m2.csv")).trim().split("\n");
    assert.equal(csv.length, 9);
    assert.equal(csv[0].split(",").length, 14);
    const rows = csv.slice(1).map((l) => l.split(","));
    for (const a of rows) {
      assert.deepEqual(a.slice(0, 5), [
        "p1m2",
        "first",
        "tt",
        "both",
        "connected",
      ]);
      assert.equal(a[6], data.tables.first.p1m2.jobs[a[5]]);
      assert.equal(+a[11], data.jobs[a[6]].period.tt.both[1]);
    }
    assert.deepEqual(
      rows.filter((a) => a[12] === "1").map((a) => a[5]),
      ["sparse"],
    );
    assert.equal(
      await download("#download", "p1m2-sparse.v"),
      data.jobs["p1m2-sparse"].code,
    );
    assert(
      (await el("#evidence").getAttribute("href")).includes(
        data.receipts[1] + "/audit/sparse/records/p1m2-sparse.json",
      ),
    );
    await fit("timing");
    await click("#swap-tree");
    assert.equal(await el("#audit").inputValue(), "branch");
    assert.match(await txt("#explanation"), /saves 25\.158 ps/);
    assert.match(await txt("#flags"), /Root fanout 2 \/ 2/);
    await fit("revision");
    await click("#swap-tree");
    assert.equal(await el("#audit").inputValue(), "connected");
    await el("#task10").press("ArrowRight");
    await el("#task11").press("ArrowRight");
    assert.match(await txt("#explanation"), /costs 13\.773 ps/);
    await click("#task0");
    assert.match(await txt("#explanation"), /missed/);
    await click("#task31");
    assert.match(await txt("#explanation"), /unresolved/);
    await choose("#series", "replay");
    await choose("#corner", "ss");
    await choose("#side", "right");
    await choose("#audit", "literal");
    assert.match(await txt("#coverage"), /^0 \/ 216/);
    assert.equal(await el(".matrix .unavailable").count(), 32);
    {
      await choose("#audit", "branch");
      assert.match(
        await txt("#tree-periods"),
        /paired difference is unavailable/,
      );
      assert((await txt("#coverage")).startsWith(data.counts.branch + " /"));
      assert(
        (await el("#evidence").getAttribute("href")).includes(
          data.branchReceipts[3],
        ),
      );
    }
    await choose("#audit", "connected");
    await click("#task10");
    await click("#ranked [data-key=direct]");
    const saved = page.url();
    assert.equal(await el("#rtl").textContent(), data.jobs["p1m2-direct"].code);
    await page.reload({ waitUntil: "load" });
    assert.equal(page.url(), saved);
    assert.equal(await el("#audit").inputValue(), "connected");
    assert.match(await txt("#source-name"), /p1m2-direct/);
    await click("#nav-truth");
    assert.equal(await el("#atlas button").count(), 257);
    assert.equal(await el("#assignments tr").count(), 8);
    assert.match(await txt("#program-name"), /weighted.*cost 57/i);
    await fit("truth");
    for (const [kind, count] of Object.entries({
      gain: 12,
      loss: 21,
      both: 116,
      neither: 108,
      all: 257,
    })) {
      await choose("#filter", kind);
      assert.equal(await el("#atlas button").count(), count);
    }
    await choose("#filter", "gain");
    const first = await txt("#class-name");
    await el("#atlas button[aria-pressed=true]").press("ArrowLeft");
    assert.notEqual(await txt("#class-name"), first);
    await click("#later-case");
    assert.equal(await txt("#class-name"), first);
    await click("#mode-exact");
    await click("#row7");
    await click("#step1");
    assert.match(await txt("#matches"), /Row 7 agrees/);
    assert.match(await el("#op").textContent(), /G2/);
    const cls = Number((await txt("#class-name")).match(/\d+/)[0]);
    const pkg = JSON.parse(
      await download("#program-json", "class-" + cls + "-exact.json"),
    );
    assert.deepEqual(
      pkg.solution,
      data.truth.instances[cls - 1].solutions.exact,
    );
    assert.deepEqual(pkg.outputs, data.truth.instances[cls - 1].outputs);
    const trace = page.url();
    await page.reload({ waitUntil: "load" });
    assert.equal(page.url(), trace);
    assert.match(await el("#op").textContent(), /G2/);
    await click("#nav-layout");
    assert.equal(page.url(), saved);
    await page.goBack();
    assert.equal(page.url(), trace);
    assert.match(await el("#op").textContent(), /G2/);
    await page.goForward();
    assert.equal(page.url(), saved);
    await page.goto(
      url + "#truth?case=6000&mode=zzz&filter=unknown&gate=90&row=99",
    );
    await el("#case80").waitFor({ timeout: 3000 });
    assert.match(await txt("#matches"), /Row 3 agrees/);
    const result = { widths, live, assets, shots, downloads, issues };
    writeFileSync(tag + ".json", JSON.stringify(result, null, 2) + "\n");
    console.log(JSON.stringify(result));
    assert.deepEqual(issues, []);
  } finally {
    await browser.close();
  }
}
inspect().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
