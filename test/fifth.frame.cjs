"use strict";
// A static frame check also exercises the no-script explanation.
const { chromium } = require("playwright");
const { readFileSync, writeFileSync, mkdirSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const area = "fpga/stopped/sites/pairs/adaptive/fifth";
const out = "build/ui/fifth";

function snapshot(name, bytes) {
  writeFileSync(out + "/" + name + ".png", bytes);
  const hash = createHash("sha256").update(bytes).digest("hex");
  const pieces = bytes.toString("base64").match(/.{1,3456}/g);
  console.log(name, bytes.length, hash, pieces.length);
  for (const [i, data] of pieces.entries()) {
    // Separate console lines also preserve the data if a site limits notices.
    const line = ["FifthPreview", name, hash, i + 1, pieces.length, data].join(" ");
    console.log(line);
    if (i < 8) console.log("::notice title=Offline viewer::" + line);
  }
}

async function check() {
  mkdirSync(out, { recursive: true });
  const html = readFileSync(area + "/base.html", "utf8")
    .replace("@@STYLE@@", readFileSync(area + "/style.css", "utf8"))
    .replace("@@VIEWS@@", "").replace("@@DATA@@", "{}").replace("@@CODE@@", "");
  const file = resolve(out + "/frame.html");
  writeFileSync(file, html);
  const engine = await chromium.launch({ executablePath: process.env.SV_CHROMIUM, headless: true });
  try {
    const disabled = await engine.newContext({ offline: true, javaScriptEnabled: false });
    const fallback = await disabled.newPage();
    await fallback.goto(pathToFileURL(file).href);
    assert.match(await fallback.locator("main").innerText(), /Enable JavaScript/);
    await disabled.close();
    const context = await engine.newContext({ offline: true });
    const page = await context.newPage();
    await page.goto(pathToFileURL(file).href);
    for (const width of [1440, 768, 390, 320]) {
      await page.setViewportSize({ width, height: 832 });
      assert.equal(await page.locator("h1").count(), 1);
      assert.equal(await page.locator("#rail button").count(), 4);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      assert(overflow <= 1, "frame overflows at " + width);
      if (width === 1440 || width === 390) {
        const shot = await page.screenshot({ animations:"disabled", clip:{x:0,y:0,width,height:width===1440?400:460} });
        snapshot("frame"+width,shot);
      }
    }
  } finally {
    await engine.close();
  }
}
check().catch((e) => { console.error(e); process.exitCode = 1; });
