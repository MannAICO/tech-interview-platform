const d = require("fs").readFileSync(0, "utf8").split(/\s+/).filter(Boolean).map(Number);
const n = d[0], iv = [];
for (let i = 0; i < n; i++) iv.push([d[1 + 2 * i], d[2 + 2 * i]]);
iv.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
const out = [];
for (const [a, b] of iv) {
  if (out.length && a <= out[out.length - 1][1]) out[out.length - 1][1] = Math.max(out[out.length - 1][1], b);
  else out.push([a, b]);
}
console.log(out.map(([a, b]) => a + " " + b).join("\n"));
