import sys
from collections import Counter
d = list(map(int, sys.stdin.read().split()))
n, k = d[0], d[1]
c = Counter(d[2:2 + n])
print(*[v for v, _ in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[:k]])
