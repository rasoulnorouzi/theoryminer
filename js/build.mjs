// Build theoryminer/data/sigma-bundle.min.js and its licence file.
// Run from this folder: npm ci, then npm run build.
import { build } from "esbuild";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const DATA = join("..", "theoryminer", "data");
const BUNDLE = join(DATA, "sigma-bundle.min.js");
const LICENSES = join(DATA, "sigma-bundle-LICENSES.md");
// The packages that end up in the bundle: the three libraries and the two helpers that they import.
const PACKAGES = ["sigma", "graphology", "graphology-layout-forceatlas2", "graphology-utils", "events"];

function packageInfo(name) {
  const folder = join("node_modules", name);
  const meta = JSON.parse(readFileSync(join(folder, "package.json"), "utf8"));
  const licenceFile = readdirSync(folder).find(file => /^licen[cs]e/i.test(file));
  const text = licenceFile ? readFileSync(join(folder, licenceFile), "utf8").trim() : "";
  const copyright = text.split("\n").filter(line => /^\s*copyright\b/i.test(line)).map(line => line.trim());
  return { name, version: meta.version, licence: meta.license, text, copyright };
}

const infos = PACKAGES.map(packageInfo);
for (const info of infos) {
  if (info.licence !== "MIT") throw new Error(`${info.name} has the licence ${info.licence}, not MIT`);
}

// The short header goes into every map page: the copyright lines and the MIT permission notice.
const mit = readFileSync(join("node_modules", "graphology", "LICENSE.txt"), "utf8")
  .split("\n").slice(4).join("\n").trim();
const header = ["/*!", " * The map page of theoryminer: sigma.js, graphology and ForceAtlas2. MIT licence.",
  ...infos.map(info => ` * ${info.name} ${info.version}: ${info.copyright.join("; ") || "MIT licence"}`),
  " *", ...mit.split("\n").map(line => ` * ${line}`), " */"].join("\n");

await build({
  entryPoints: ["entry.js"], bundle: true, minify: true, format: "iife", platform: "browser",
  legalComments: "none", banner: { js: header }, outfile: BUNDLE,
});

const sections = infos.map(info => `## ${info.name} ${info.version} (${info.licence})\n\n\`\`\`text\n${info.text}\n\`\`\``);
writeFileSync(LICENSES, ["# Licences of sigma-bundle.min.js",
  "`sigma-bundle.min.js` holds these packages. `js/build.mjs` in the repository writes this file.",
  ...sections].join("\n\n") + "\n");
console.log(`wrote ${BUNDLE} and ${LICENSES}`);
