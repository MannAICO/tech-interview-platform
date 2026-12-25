import sys
d = sys.stdin.read().split()
r, c = int(d[0]), int(d[1])
g = [bytearray(row, "ascii") for row in d[2:2 + r]]
count = 0
for i in range(r):
    row = g[i]
    for j in range(c):
        if row[j] == 49:
            count += 1
            stack = [(i, j)]
            row[j] = 48
            while stack:
                x, y = stack.pop()
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < r and 0 <= ny < c and g[nx][ny] == 49:
                        g[nx][ny] = 48
                        stack.append((nx, ny))
print(count)
