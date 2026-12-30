#!/usr/bin/env node
"use strict";

const fs = require("node:fs");
const { parse, generate, engine } = require("./next.cjs");
const usage =
  "node bench/next_test/plan.cjs [--limit PPM] [--errors N] [--losses N] [--repair] [--proof PATH] MENU.csv\n" +
  "node bench/next_test/plan.cjs --new Direct Signed Binary Skew > menu.csv\n" +
  "Use - for stdin. Costs, legal conditions and limits must be set before observing results.";
function run(argv) {
  if (argv[0] === "--new") {
    process.stdout.write(generate(argv.slice(1)));
    return;
  }
  if (argv[0] === "--help") {
    console.log(usage);
    return;
  }
  const options = {};
  let file;
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--repair" && !options.repair) {
      options.repair = true;
      continue;
    }
    if (["--limit", "--errors", "--losses", "--proof"].includes(arg)) {
      const key = arg.slice(2);
      if (Object.hasOwn(options, key) || i + 1 === argv.length)
        throw Error(usage);
      options[key] = argv[++i];
    } else {
      if (file || arg.startsWith("--")) throw Error(usage);
      file = arg;
    }
  }
  if (!file) throw Error(usage);
  const p = parse(fs.readFileSync(file === "-" ? 0 : file, "utf8"), options);
  const result = engine(p).solve();
  const repair =
    options.repair && result.status === "impossible"
      ? require("./remedy.cjs").explore(result)
      : null;
  if (options.proof)
    fs.writeFileSync(options.proof, JSON.stringify(repair || result) + "\n", {
      flag: "wx",
      mode: 0o600,
    });
  const { status, history, audit } = result;
  console.log(
    "Conditional choice only. No devices accessed or operating instructions.",
  );
  console.log(
    "Maximum excess",
    p.limit,
    "ppm. Unflagged mistakes",
    p.errors,
    "and lost rows",
    p.losses,
    "allowed in total.",
  );
  for (const [j, label] of p.names.entries())
    console.log(
      label,
      audit.risk[j] === null
        ? "no finite bound"
        : audit.risk[j] + " ppm upper bound",
    );
  if (status === "choose") {
    console.log(
      "Choose",
      p.names[audit.best],
      "within the declared assumptions. No further tests.",
    );
  } else if (status === "test") {
    const k = result.tree[history].test;
    const [a, b, margin, fee] = p.rows[k];
    console.log(
      "Next test",
      k + 1,
      p.names[a],
      "vs",
      p.names[b],
      "with",
      margin,
      "ppm margin. Effort",
      fee,
    );
    console.log(
      "Minimum worst remaining effort",
      result.cost,
      "versus",
      result.fixed.cost,
      "for fixed tests",
      result.fixed.tests.map((i) => i + 1).join(", "),
    );
    console.log(
      "Record left, right or lost in the selected result cell and rerun.",
    );
  } else {
    process.exitCode = 2;
    if (status === "impossible") {
      console.log(
        "Abstain. Even all remaining tests can end at",
        result.completion,
        "without an acceptable choice.",
      );
      console.log(
        "L and R are reported sides. X is an unavailable test. Check the example cost vectors in the proof file.",
      );
      if (repair) {
        console.log(
          "Counterfactuals only. All old reports and their original bounds remain fixed.",
        );
        for (const [what, detail] of require("./remedy.cjs").lines(repair))
          console.log(what, "—", detail);
      }
    } else console.log("Abstain. Optimum unresolved.", result.reason);
  }
}
try {
  run(process.argv.slice(2));
} catch (err) {
  console.error(
    err.code ? "Check the input file and use a new output path." : err.message,
  );
  process.exitCode = 1;
}
