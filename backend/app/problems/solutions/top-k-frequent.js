const d = require("fs").readFileSync(0, "utf8").split(/\s+/).filter(Boolean).map(Number);
const n = d[0], k = d[1], c = new Map();
for (let i = 0; i < n; i++) c.set(d[2 + i], (c.get(d[2 + i]) || 0) + 1);
const best = [...c.entries()].sort((a, b) => b[1] - a[1] || a[0] - b[0]).slice(0, k).map(e => e[0]);
console.log(best.join(" "));
