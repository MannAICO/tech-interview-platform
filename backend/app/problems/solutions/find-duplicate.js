const d = require("fs").readFileSync(0, "utf8").split(/\s+/).filter(Boolean).map(Number);
const seen = new Set();
for (const x of d.slice(1)) { if (seen.has(x)) { console.log(x); break; } seen.add(x); }
