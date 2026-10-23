const fs = require("node:fs");
const assert = require("node:assert/strict");
const receipt = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const failures = [];
for (const state of receipt.states) {
  for (const link of state.links) {
    if (link.height < 44) failures.push(`${state.label}: anchor height ${link.height} < 44`);
  }
  if (state.label.startsWith("phone")) {
    if (Number.parseFloat(state.bodyFont) < 17) failures.push(`${state.label}: body ${state.bodyFont} < 17px`);
    if (state.pageWidth > state.width) failures.push(`${state.label}: page overflow ${state.pageWidth} > ${state.width}`);
  }
}
console.log(JSON.stringify({source: process.argv[2], failures}, null, 2));
assert.equal(failures.length, 0, "actual browser primitive dimensions violate the report contract");
