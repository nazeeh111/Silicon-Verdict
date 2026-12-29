"use strict";
// Invoked by the project's public and offline study directory checks.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const model = require("../docs/orders/model.js");
const data = require("../docs/orders/data.js");
module.exports = async function orders(page, live) {
  const home = page.url();
  const one = (id) => page.locator("#" + id);
  const checkWidth = async (width) => {
    await page.setViewportSize({ width, height: 860 });
    assert.deepEqual(
      await page.evaluate(() => {
        const issues = [];
        if (document.documentElement.scrollWidth > innerWidth)
          issues.push("page");
        for (const n of document.querySelectorAll(
          ".choice,.values,.targets,select,.prediction",
        )) {
          if (n.scrollWidth > n.clientWidth + 1)
            issues.push(n.className || n.id);
        }
        return issues;
      }),
      [],
      "order explorer width " + width,
    );
  };
  await one("catalog-open").click();
  await one("catalog-query").fill("trading places");
  const entry = page.locator("#catalog-list a:visible");
  assert.equal(await entry.count(), 1);
  assert.equal(await entry.getAttribute("href"), "orders/index.html");
  await entry.click();
  await page.locator("#plots .choice").first().waitFor();
  const url = new URL(page.url());
  assert.equal(url.hash, model.hash(model.initial));
  if (live) {
    for (const name of [
      "index.html",
      "orders.css",
      "model.js",
      "view.js",
      "data.js",
    ]) {
      const ref = new URL(name, url);
      ref.searchParams.set("build", process.env.GITHUB_SHA);
      const r = await page.request.get(ref.href);
      assert.equal(r.status(), 200);
      assert.ok(
        readFileSync(resolve("docs/orders", name)).equals(await r.body()),
        "deployed " + name,
      );
    }
  }
  assert.match(await one("result").textContent(), /3 of 3/);
  assert.match(await one("share").textContent(), /90\.60%/);
  assert.match(await one("prediction").textContent(), /273\.339 ps/);
  for (const width of [
    320, 375, 390, 540, 768, 781, 820, 940, 1024, 1280, 1440,
  ])
    await checkWidth(width);
  for (const corner of Object.keys(model.corners)) {
    await page.locator('input[value="' + corner + '"] + span').click();
    for (const width of model.widths) {
      await page.locator('[data-width="' + width + '"]').click();
      const expected = model.evaluate(data, {
        ...model.initial,
        corner,
        width,
      }).selected;
      const nodes = page.locator('.choice[aria-pressed="true"] .values span');
      const values = (await nodes.allTextContents()).map((s) =>
        parseFloat(s.replace("−", "-")),
      );
      assert.deepEqual(
        values,
        expected.orders
          .map((o) => Number(o.gap.toFixed(3)))
          .sort((a, b) => a - b),
      );
      for (const name of Object.keys(model.rules)) {
        await one("rule").selectOption(name);
        const s = model.parse(new URL(page.url()).hash);
        assert.deepEqual(s, { ...model.initial, corner, width, rule: name });
        const out = model.evaluate(data, s).selected;
        const costs = await page.locator(".amount strong").allTextContents();
        assert.deepEqual(
          costs,
          out.orders.map((o) => o.cost.toFixed(3) + " ps"),
        );
      }
    }
  }
  await one("length").press("End");
  assert.equal(await one("length").inputValue(), "32");
  await one("isolate").click();
  assert.equal(await one("population").inputValue(), "single");
  await page.locator('input[name=carry][value="1"] + span').click();
  await one("mask").selectOption("full");
  assert.match(await one("probability").textContent(), /100%/);
  await checkWidth(320);
  await one("link").click();
  assert.equal(await one("permalink").inputValue(), page.url());
  assert.ok(
    await one("permalink").evaluate((n) => n === document.activeElement),
  );
  await one("permalink").press("Escape");
  assert.equal(await one("link").getAttribute("aria-expanded"), "false");
  const saved = page.url();
  await page.reload();
  await one("target-title").waitFor();
  assert.equal(page.url(), saved);
  assert.equal(await one("length").inputValue(), "32");
  await one("witness").click();
  assert.match(await one("why").textContent(), /Q\[1\] = 0/);
  assert.match(await one("probability").textContent(), /74\.8277%.*50\.00%/);
  assert.equal(await page.locator(".targets tr").count(), 5);
  await one("reset").click();
  assert.equal(page.url(), url.href);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(home);
  await one("task").waitFor();
  console.log(
    "Order explorer 9 pairs, 54 choices, 11 widths and link round trip",
    live ? "live" : "offline",
  );
};
