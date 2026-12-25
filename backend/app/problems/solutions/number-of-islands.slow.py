import sys
d = sys.stdin.read().split()
r, c = int(d[0]), int(d[1])
g = [list(row) for row in d[2:2 + r]]
sys.setrecursionlimit(10**7)
def dfs(i, j):
    if i < 0 or j < 0 or i >= r or j >= c or g[i][j] != "1":
        return
    g[i][j] = "0"
    dfs(i + 1, j); dfs(i - 1, j); dfs(i, j + 1); dfs(i, j - 1)
n = 0
for i in range(r):
    for j in range(c):
        if g[i][j] == "1":
            n += 1; dfs(i, j)
print(n)
