import sys
d = sys.stdin.read().split()
n, t = int(d[0]), int(d[1])
seen = {}
for i, x in enumerate(map(int, d[2:2 + n])):
    if t - x in seen:
        print(seen[t - x], i)
        break
    seen[x] = i
