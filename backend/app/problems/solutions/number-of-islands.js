const d = require("fs").readFileSync(0, "utf8").split(/\s+/).filter(Boolean);
const r = Number(d[0]), c = Number(d[1]);
const g = d.slice(2, 2 + r).map(row => Uint8Array.from(row, ch => ch === "1" ? 1 : 0));
let count = 0;
const stack = [];
for (let i = 0; i < r; i++) for (let j = 0; j < c; j++) {
  if (!g[i][j]) continue;
  count++; g[i][j] = 0; stack.push(i * c + j);
  while (stack.length) {
    const p = stack.pop(), x = (p / c) | 0, y = p % c;
    for (const [nx, ny] of [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]]) {
      if (nx >= 0 && nx < r && ny >= 0 && ny < c && g[nx][ny]) { g[nx][ny] = 0; stack.push(nx * c + ny); }
    }
  }
}
console.log(count);
