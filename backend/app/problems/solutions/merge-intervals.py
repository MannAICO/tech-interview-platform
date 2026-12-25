import sys
d = list(map(int, sys.stdin.read().split()))
n = d[0]
iv = sorted(zip(d[1:2 * n + 1:2], d[2:2 * n + 2:2]))
out = []
for a, b in iv:
    if out and a <= out[-1][1]:
        out[-1][1] = max(out[-1][1], b)
    else:
        out.append([a, b])
sys.stdout.write("\n".join(f"{a} {b}" for a, b in out) + "\n")
