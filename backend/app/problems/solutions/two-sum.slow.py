import sys
d = sys.stdin.read().split()
n, t = int(d[0]), int(d[1])
a = list(map(int, d[2:2 + n]))
for i in range(n):
    for j in range(i + 1, n):
        if a[i] + a[j] == t:
            print(i, j); sys.exit()
