const s = require("fs").readFileSync(0, "utf8").trim();
const pairs = { ")": "(", "]": "[", "}": "{" }, st = [];
let ok = true;
for (const ch of s) {
  if ("([{".includes(ch)) st.push(ch);
  else if (!st.length || st.pop() !== pairs[ch]) { ok = false; break; }
}
console.log(ok && !st.length ? "true" : "false");
