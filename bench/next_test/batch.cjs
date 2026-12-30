"use strict";
// Local protocol adapter for the cross-language and corpus checks.
const fs = require("node:fs");
const nt = require("./next.cjs");
const lines = fs.readFileSync(0, "utf8").trimEnd().split("\n");
for (const line of lines) {
  try {
    const { csv, limit, errors, losses, work } = JSON.parse(line);
    const p = nt.parse(csv, { limit, errors, losses });
    const result = nt.engine(p, work).solve();
    process.stdout.write(JSON.stringify(result) + "\n");
  } catch (e) {
    process.stdout.write(JSON.stringify({ error: e.message }) + "\n");
  }
}
