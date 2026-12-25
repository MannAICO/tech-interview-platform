import sys
d = list(map(int, sys.stdin.read().split()))
a = d[1:]
for i in range(len(a)):
    if a[i] in a[i + 1:]:
        print(a[i]); break
