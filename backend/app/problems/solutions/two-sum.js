const d = require("fs").readFileSync(0, "utf8").split(/\s+/).filter(Boolean).map(Number);
const n = d[0], t = d[1], seen = new Map();
for (let i = 0; i < n; i++) {
  const x = d[2 + i];
  if (seen.has(t - x)) { console.log(seen.get(t - x), i); break; }
  seen.set(x, i);
}
