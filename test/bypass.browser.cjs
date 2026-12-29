"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");

// Uses the same isolated Chromium context as the public study-directory test.
module.exports = async function bypass(page, live) {
  const home = page.url();
  const url = new URL("bypass/index.html", home);
  const stored = JSON.parse(
    fs.readFileSync(resolve("asic/carrytile/early/analysis/outcomes.json")),
  );
  const id = (s) => page.locator("#" + s);
  await page.goto(url.href);
  await id("choices").waitFor();
  const icon = await page.locator('link[rel="icon"]').getAttribute("href");
  const mark = fs.readFileSync(resolve("docs/mark.svg")).toString("base64");
  assert.equal(icon, "data:image/svg+xml;base64," + mark);
  const checkWidth = async (w) => {
    await page.setViewportSize({ width: w, height: 870 });
    const broken = await page.evaluate(() => {
      const errors = [];
      if (document.documentElement.scrollWidth > innerWidth)
        errors.push("root");
      for (const e of document.querySelectorAll(
        "div,article,h1,table,p,figure,nav,output,th,td",
      )) {
        if (e.clientWidth && e.scrollWidth > e.clientWidth + 2)
          errors.push(e.className || e.tagName);
      }
      return errors;
    });
    assert.deepEqual(broken, [], "bad width " + w + " " + broken);
  };
  for (const width of [
    320, 360, 375, 390, 412, 530, 650, 800, 801, 950, 1024, 1280, 1440,
  ])
    await checkWidth(width);
  const radio = (name, value) =>
    page.locator('input[name="' + name + '"][value="' + value + '"]').check();
  const value = async (selector) => page.locator(selector).allTextContents();
  for (const corner of ["ff", "ss", "tt"]) {
    await radio("corner", corner);
    for (const order of ["carryfliptile", "carrytile"])
      for (const c of [1, 0]) {
        await radio("order", order);
        await radio("carry", c);
        for (const method of ["transfer", "pooled", "fitted", "linear"]) {
          await page.locator('select[name="rule"]').selectOption(method);
          const cells = await value("#rows tr td:nth-child(3)");
          assert.equal(cells.length, 2);
          [112, 108].forEach((d, i) => {
            const x = Number(cells[i].replaceAll(",", "").replace("−", "-"));
            assert.equal(
              Math.round(1000 * x),
              stored.clearance_fs[order + "-b" + d + "/" + corner + "/" + c],
            );
          });
        }
      }
    for (const clock of ["separate", "common"])
      for (const low of [1, 4, 0]) {
        await radio("clock", clock);
        await radio("floor", low);
        const observed = await value("#coverage tbody tr td:nth-child(2)");
        const expected = [112, 108].flatMap((d) =>
          ["control", "targets", "word"].map(
            (test) =>
              stored.clocks[d + "/" + corner].floors[low][clock][test].fraction,
          ),
        );
        assert.deepEqual(observed, expected);
      }
  }
  const checkP = async (predicate) =>
    assert.match(await id("partial").innerText(), predicate);
  for (const [d, n] of [
    [0, "1 in 8,388,608"],
    [33, "1 in 512"],
    [34, "1 in 256"],
    [223, "1 in 128"],
  ]) {
    await page.locator('[data-point="' + d + '"]').click();
    assert.equal(await id("distance").inputValue(), String(d));
    await checkP(new RegExp(n));
  }
  await id("tolerance").press("End");
  assert.equal(await id("tol").textContent(), "±250 ps");
  await checkP(/No hits/);
  await id("defaults").click();
  await checkP(/1 in 512/);
  await id("distance").press("ArrowRight");
  await checkP(/1 in 256/);
  await radio("clock", "separate");
  await checkWidth(320);
  await checkWidth(768);
  if (!live) {
    const folder = resolve("build/ui");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      id("download").click(),
    ]);
    assert.equal(download.suggestedFilename(), "silicon-verdict-bypass.html");
    const path = resolve(folder, download.suggestedFilename());
    await download.saveAs(path);
    assert.ok(fs.statSync(path).size < 220000);
    await page.goto(pathToFileURL(path).href);
    await id("choices").waitFor();
    await checkP(/1 in 512/);
    await id("distance").press("ArrowRight");
    await checkP(/1 in 256/);
    assert.equal(await id("tol").textContent(), "±25 ps");
  }
  await checkWidth(1440);
  await page.goto(home);
  await id("task").waitFor();
  console.log(
    "Bypass explorer 13 widths, 48 forecasts, 108 rows and clock boundaries",
    live ? "live" : "offline with downloaded copy",
  );
};
