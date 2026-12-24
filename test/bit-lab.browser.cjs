"use strict";
// Check both offline reproduction and the explicit public deployment.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync, mkdirSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
const live = process.argv.includes("--live");
const url = live
  ? "https://nazeeh111.github.io/Silicon-Verdict/bit-lab/?rev=" +
    process.env.GITHUB_SHA
  : pathToFileURL(resolve("docs/bit-lab/index.html")).href;
const tag = "build/ui/bit-lab-" + (live ? "public" : "offline");
const widths = [
  320, 350, 375, 390, 420, 475, 476, 550, 675, 710, 711, 768, 820, 930, 931,
  969, 1024, 1090, 1091, 1180, 1280, 1440, 1620,
];
const sha = (b) => createHash("sha256").update(b).digest("hex");
async function inspect() {
  mkdirSync("build/ui", { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 960 },
      acceptDownloads: true,
    });
    const errors = [];
    const el = (k) => page.locator(k),
      content = (k) => el(k).textContent(),
      choose = (k, v) => el("#" + k).selectOption(String(v));
    const click = (k) => el(k).click({ timeout: 7000 });
    const shot = async (name) => {
      const path = tag + "-" + name + ".png";
      const image = await page.screenshot({ path, fullPage: true });
      console.log(path, sha(image));
    };
    const checkCSV = async (n, expected) => {
      const [resource] = await Promise.all([
        page.waitForEvent("download"),
        click("#export"),
      ]);
      assert.match(
        resource.suggestedFilename(),
        /^silicon-verdict-[a-z0-9-]+\.csv$/,
      );
      const csv = readFileSync(await resource.path(), "utf8")
        .trimEnd()
        .split(/\r?\n/);
      if (n) assert.equal(csv.length, n);
      assert.ok(csv.length > 22 && csv[0].includes(expected));
      assert.ok(
        csv.every((row) => row.split(",").length === csv[0].split(",").length),
      );
      return csv;
    };
    page.on("pageerror", (x) => errors.push(x.message));
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push([r.status(), r.url()]);
    });
    async function fit(name, w) {
      await page.setViewportSize({ width: w, height: 900 });
      if (name === "signals" || name === "gate") await page.waitForTimeout(135);
      const issues = await page.evaluate(() => {
        const bad = [];
        for (const area of document.querySelectorAll(
          "html, main, .wrap, .desk, .bench, .page, .wordbar, .policies, .instrument, .regrow, #bitbar, #legend, .wave, .wave-controls, .coverage, #compare, .compareline, .signal-grid, .coverage-row, .pages, .settings, .intro, .tools, .census, .narrow, button, .mono, .grouphead, #chart, .extra, #crossing, .endpoint-panel, #pin-matrix, #gap-rows, .wave-tour, .wave-controls label, .cell-board, .cell-controls, .cell-options, .cell-value, .cell-explain, .cell-plot, #cell-matrix, .cell-plots figure",
        )) {
          if (area.clientWidth && area.scrollWidth > area.clientWidth + 2)
            bad.push([
              area.id || area.className || area.tagName,
              area.clientWidth,
              area.scrollWidth,
            ]);
        }
        const headline = document.querySelector("h1").getBoundingClientRect();
        const controls = document
          .querySelector(".tools")
          .getBoundingClientRect();
        if (
          headline.top < controls.bottom &&
          headline.bottom > controls.top &&
          controls.left < headline.right
        )
          bad.push(["overlap"]);
        return bad;
      });
      if (issues.length) errors.push([name, w, issues]);
    }
    await page.goto(url, { waitUntil: "load", timeout: 65000 });
    await el("#result h2").waitFor({ timeout: 9000 });
    if (live)
      for (const file of [
        "index.html",
        "engine.js",
        "cell-data.js",
        "lab.js",
        "lab.css",
        "readbacks.js",
        "signals.js",
      ]) {
        const u = new URL(file, url);
        u.searchParams.set("rev", process.env.GITHUB_SHA);
        const response = await page.request.get(u.href);
        assert(response.ok(), file + " unavailable");
        assert.equal(
          sha(await response.body()),
          sha(readFileSync(resolve("docs/bit-lab", file))),
          file + " stale on Pages",
        );
      }
    assert.match(await content("#result"), /hidden/);
    assert.equal(await el("#register .regrow").count(), 5);
    await shot("desktop");
    await click("#policies [data-policy=applied]");
    assert.match(await content("#words"), /3FFFFFFF/);
    assert.match(await content("#result"), /catches/);
    await page.reload({ waitUntil: "load" });
    assert.equal(
      await el("#policies [aria-pressed=true]").getAttribute("data-policy"),
      "applied",
    );
    const reads = await checkCSV(649, "address");
    assert.equal(
      reads.filter(
        (x) =>
          x.includes("applied,30,1,held,forward") &&
          x.endsWith(",3,63," + x.split(",").at(-1)),
      ).length,
      1,
    );
    for (const w of widths) {
      await fit("read", w);
      if (w === 390) await shot("phone");
      if (w === 930) await shot("tablet");
    }
    await click("#more summary");
    await choose("layout", 1);
    await choose("lane", 1);
    assert.match(await content("#selection"), /Direct/);
    await choose("ones", 0);
    assert.match(await content("#result"), /No bit/);
    const ordinary = await checkCSV(325, "address");
    assert.equal(ordinary.filter((line) => line.includes(",held,")).length, 0);
    await choose("family", 2);
    await choose("edge", 0);
    await choose("corner", "ff");
    await choose("ones", 32);
    await click("#read .extra summary");
    assert.equal(await el("#scan tbody tr").count(), 27);
    for (const w of [320, 390, 710, 931, 1300]) await fit("all controls", w);
    await click("[data-page=signals]");
    assert.match(await content("#deltas"), /0.019/);
    assert.match(await content("#chart"), /0\.60 V/);
    await shot("edge");
    await click("[data-zoom=zoom]");
    await click("#next");
    await el("#point").focus();
    await page.keyboard.press("ArrowLeft");
    await choose("adder", "neural");
    await choose("signal-ones", 32);
    assert.equal((await el("#chart svg .trace").count()) >= 2, true);
    for (const w of widths) {
      await fit("signals", w);
      if (w === 390) await shot("zoom");
    }
    const size = await el("#model option").count();
    for (let view = 0; view < size; view++) {
      await choose("model", view);
      const trace = await checkCSV(null, "node_uV");
      assert.ok(trace[1].startsWith("branch_segment,"));
    }
    await click("#outlier-example");
    assert.match(await content("#deltas"), /−8\.899/);
    await page.reload({ waitUntil: "load" });
    assert.match(await content("#deltas"), /Outside 5 ps/);
    assert.equal(await el("#pin-matrix button").count(), 6);
    await fit("signals", 1300);
    await shot("outlier");
    const both = await checkCSV(285, "printed_sha256");
    assert.equal(
      new Set(both.slice(1).map((line) => line.split(",")[9])).size,
      2,
    );
    await click("#pin-matrix [data-pin='61']");
    assert.equal(await el("#adder").inputValue(), "default");
    await click("#tie-example");
    assert.match(await content("#gap-note"), /includes zero/);
    assert.match(await content("#gap-rows"), /37\.245/);
    await fit("signals", 390);
    await shot("tie");
    await choose("compare-policy", "targets");
    await choose("end-bit", 29);
    await choose("signal-ones", 32);
    await choose("adder", "neural");
    for (const w of [
      320, 360, 410, 475, 710, 711, 820, 821, 930, 931, 1090, 1091, 1280,
    ]) {
      await fit("signals", w);
      assert.equal(await el("#chart .trace").count(), 2);
    }
    await click("#original-example");
    await fit("signals", 1300);
    await click("#cell-tour");
    assert.match(await content("#cell-gap"), /−7\.777/);
    await choose("cell-case", "clamp-byte");
    await click("[data-compare=short]");
    await fit("gate", 1320);
    await shot("gate");
    assert.match(await content("#cell-gap"), /−3\.499/);
    assert.equal(await el("#gate .cell-plot svg").count(), 2);
    assert.equal(await el("#gate .cell-line").count(), 4);
    const gateRows = await checkCSV(181, "time_from_input_fs");
    assert.ok(gateRows[1].startsWith("isolated_nor,clamp-byte,tt,short,"));
    for (const w of widths) await fit("gate", w);
    await fit("gate", 360);
    await shot("gate-small");
    await click("[data-compare=long]");
    assert.match(await content("#cell-gap"), /−3\.981/);
    await click("[data-compare=ramp]");
    await choose("cell-case", "slow-32");
    assert.match(await content("#cell-gap"), /−8\.146/);
    assert.ok(page.url().includes("mode=ramp"));
    await page.reload({ waitUntil: "load" });
    assert.match(await content("#cell-gap"), /−8\.146/);
    await choose("cell-case", "fast-31");
    await click("[data-compare=original]");
    assert.match(await content("#cell-gap"), /−4\.943/);
    await fit("gate", 1300);
    await click("[data-page=panel]");
    assert.match(await content("#bars"), /620/);
    await checkCSV(199, "distinct_targets");
    await click("[data-unit=views]");
    assert.match(await content("#bars"), /6,076/);
    for (const w of widths) await fit("census", w);
    await fit("census", 1280);
    await shot("panel");
    await click("#forward");
    assert.match(await content("#page-info"), /Page 2/);
    await choose("filter", "missing");
    assert.equal(await el("#rows tr").count(), 3);
    await click("#rows tr:first-child button");
    assert.match(await content("#result"), /No bit/);
    console.log(JSON.stringify({ errors }));
    assert.deepEqual(errors, []);
    console.log(
      "Checked all four screens, scan polarity, raw CSVs and",
      widths.length,
      "widths",
      live ? "public" : "offline",
    );
  } finally {
    await browser.close();
  }
}
inspect().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
