"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
const { dir, view, names, score, quarters } = require("./assignment.cjs");
const live = process.argv.includes("--live");
const folder = path.resolve("build/ui");
const source = "https://nazeeh111.github.io/Silicon-Verdict/assignment/";
const order = [2, 1, 0, 3];
(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
    timeout: 150000,
  });
  try {
    fs.mkdirSync(folder, { recursive: true });
    const ctx = await browser.newContext({
      offline: !live,
      acceptDownloads: true,
      viewport: { width: 1350, height: 950 },
    });
    if (live)
      for (const f of [
        "index.html",
        "panel.js",
        "data.js",
        "panel.css",
        "../research.css",
      ]) {
        const response = await ctx.request.get(
          new URL(f + "?revision=" + process.env.GITHUB_SHA, source).href,
        );
        assert.equal(response.status(), 200);
        assert.ok(
          fs.readFileSync(path.join(dir, f)).equals(await response.body()),
          "different file " + f,
        );
      }
    const page = await ctx.newPage(),
      errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(
      live ? source : pathToFileURL(path.join(dir, "index.html")).href,
    );
    const node = (k) => page.locator("#" + k);
    const select = (k, v) => node(k).selectOption(v);
    const tap = (k) => node(k).click();
    assert(await node("app").isVisible());
    let count = 0;
    async function verify(scope, mode, rival, q, loss = false) {
      const example = score(scope, mode, rival, q);
      assert.equal(quarters(await node("read").innerText()), q);
      const list = await page
        .locator("#bars li")
        .evaluateAll((rows) =>
          rows.map((row) => [
            row.dataset.method,
            row.querySelector(".amount").textContent,
            row.classList.contains("leader"),
          ]),
        );
      assert.equal(list.length, 4);
      for (const [name, val, wins] of list) {
        assert.equal(quarters(val), example.worst[name]);
        assert.equal(
          wins,
          example.worst[name] === Math.min(...Object.values(example.worst)),
        );
      }
      const cells = await page
        .locator("#rows tr")
        .evaluateAll((rows) =>
          rows.map((row) => [
            row.dataset.key,
            [...row.querySelectorAll("td")].map((n) => [
              n.textContent,
              n.classList.contains("best"),
            ]),
          ]),
        );
      assert.equal(cells.length, Object.keys(example.results).length);
      for (const [key, row] of cells) {
        const result = example.results[key];
        assert.equal(row.length, 4);
        for (const [j, [v, b]] of row.entries()) {
          const i = order[j];
          assert.equal(quarters(v), result[loss ? "losses" : "point"][i]);
          assert.equal(b, result.losses[i] === 0);
        }
      }
      count++;
    }
    async function shot(width, name) {
      await page.setViewportSize({ width, height: 890 });
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth + 1,
        ),
      );
      assert(
        await page.evaluate(() =>
          [
            ...document.querySelectorAll(
              "td,th button,#formula strong,.focus strong",
            ),
          ].every((v) => v.scrollWidth <= v.clientWidth + 1),
        ),
      );
      await page.screenshot({
        path: path.join(
          folder,
          "assignment-" + (live ? "live" : "offline") + "-" + name + ".png",
        ),
        fullPage: true,
      });
    }
    await verify("full", "cell", "direct", 0);
    await shot(1350, "desktop");
    for (const [scope, panel] of Object.entries(view)) {
      await select("scope", scope);
      for (const mode of ["cell", "shared"]) {
        await select("model", mode);
        const q = (k) =>
          (mode === "cell" ? panel.challenges[k] : panel.challenges[k].shared)
            .radius_quarter_fs;
        for (const value of ["auto", "binary", "direct", "skew"]) {
          const choose =
            value === "auto"
              ? Object.keys(panel.challenges).sort((a, b) => q(a) - q(b))[0]
              : value;
          await select("rival", value);
          await tap("tie");
          await verify(scope, mode, choose, q(choose));
          await tap("before");
          await verify(scope, mode, choose, q(choose) - 1);
          await node("radius").press("ArrowRight");
          await verify(scope, mode, choose, q(choose));
        }
      }
      for (const choice of panel.menus.filter((w) => w.subset.length === 2)) {
        await select("pair", choice.subset.join());
        await tap("reset");
        assert(
          (await node("listResult").innerText()).includes(
            (choice.worst_fs / 1000).toFixed(3) + " ps",
          ),
        );
      }
    }
    await select("scope", "full");
    await select("rival", "auto");
    await tap("tie");
    await tap("loss");
    await verify("full", "shared", "binary", 360285, true);
    await page.locator("#rows tr button").first().click();
    assert((await node("which").innerText()).startsWith("Primary · Fast"));
    await select("pair", "binary,signed");
    const downloaded = page.waitForEvent("download");
    await tap("download");
    const file = await downloaded;
    const lines = fs
      .readFileSync(await file.path(), "utf8")
      .trim()
      .split("\n");
    assert.equal(lines.length, 25);
    const expected = score("full", "shared", "binary", 360285);
    for (const line of lines.slice(1)) {
      const x = line.split(",");
      assert.deepEqual(x.slice(0, 5), [
        "modeled_asic",
        "full",
        "shared",
        "binary",
        "90.07125",
      ]);
      const j = names.indexOf(x[7]),
        target = expected.results[x[5] + "/" + x[6]];
      assert.equal(quarters(x[10]), target.point[j]);
      assert.equal(quarters(x[11]), target.losses[j]);
      assert.equal(quarters(x[8]) + quarters(x[9]), quarters(x[10]));
    }
    await shot(820, "tablet");
    await shot(390, "phone");
    await shot(320, "narrow");
    await tap("period");
    await tap("reset");
    await verify("full", "shared", "binary", 0);
    assert.deepEqual(errors, []);
    console.log(
      count,
      "interactive decisions, 24 sets, all 24 CSV lines and 4 widths verified",
      live ? "live" : "offline",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
