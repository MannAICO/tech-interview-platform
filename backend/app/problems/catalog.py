"""The problem bank. Each problem has a reference solution; expected outputs are computed from it, never typed by hand.

Input and output use stdin/stdout, so every language is judged the same way. Hidden tests include edge cases and
large inputs where a slow (for example O(n²)) solution runs out of time.
"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Spec:
    id: str
    title: str
    difficulty: str
    tags: list[str]
    statement: str
    solve: Callable[[str], str]                  # reference solution: input text -> output text
    public: list[str]                            # example inputs shown to the candidate
    hidden: list[tuple[str, str]]                # (label, input)
    starter: dict[str, str]
    follow_ups: list[str] = field(default_factory=list)
    expected_complexity: str = ""
    time_limit_ms: int = 2000
    memory_mb: int = 128


def _py(fn: str, parse: str, call: str) -> str:
    return f"""import sys


def {fn}:
    # write your solution here
    pass


def main():
    data = sys.stdin.read().split()
{parse}
    {call}


main()
"""


def _js(fn: str, parse: str, call: str) -> str:
    return f"""const data = require("fs").readFileSync(0, "utf8").split(/\\s+/).filter(Boolean);

function {fn} {{
  // write your solution here
}}

{parse}
{call}
"""


# --- 1. Two Sum ------------------------------------------------------------------------------------------
def two_sum(text: str) -> str:
    d = text.split()
    n, target = int(d[0]), int(d[1])
    nums = list(map(int, d[2:2 + n]))
    seen: dict[int, int] = {}
    for i, x in enumerate(nums):
        if target - x in seen:
            return f"{seen[target - x]} {i}"
        seen[x] = i
    return "-1 -1"


def _two_sum_input(n: int, rng: random.Random) -> str:
    nums = rng.sample(range(-10**9, 10**9), n)
    i, j = sorted(rng.sample(range(n), 2))
    target = nums[i] + nums[j]
    # make the pair unique: remove any other pair summing to target
    seen = set()
    for k, x in enumerate(nums):
        if k not in (i, j) and (target - x in seen or target - x in (nums[i], nums[j])):
            nums[k] = x + 3 * 10**9          # far outside the range, can't pair with anything
        seen.add(nums[k])
    return f"{n} {target}\n{' '.join(map(str, nums))}\n"


# --- 2. Valid Parentheses ----------------------------------------------------------------------------------
def valid_parens(text: str) -> str:
    s = text.strip()
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[str] = []
    for ch in s:
        if ch in "([{":
            stack.append(ch)
        elif not stack or stack.pop() != pairs[ch]:
            return "false"
    return "true" if not stack else "false"


def _balanced(n: int, rng: random.Random) -> str:
    out, stack = [], []
    for _ in range(n // 2):
        if stack and rng.random() < 0.5:
            out.append({"(": ")", "[": "]", "{": "}"}[stack.pop()])
        else:
            c = rng.choice("([{")
            stack.append(c)
            out.append(c)
    while stack:
        out.append({"(": ")", "[": "]", "{": "}"}[stack.pop()])
    return "".join(out)


# --- 3. Find the Duplicate Number --------------------------------------------------------------------------
def find_duplicate(text: str) -> str:
    d = list(map(int, text.split()))
    n, nums = d[0], d[1:]
    seen = set()
    for x in nums:
        if x in seen:
            return str(x)
        seen.add(x)
    return "-1"


def _dup_input(n: int, rng: random.Random) -> str:
    nums = list(range(1, n + 1))
    dup = rng.randint(1, n)
    nums.append(dup)
    rng.shuffle(nums)
    return f"{n}\n{' '.join(map(str, nums))}\n"


# --- 4. Longest Substring Without Repeating Characters ----------------------------------------------------
def longest_unique(text: str) -> str:
    s = text.strip()
    last: dict[str, int] = {}
    best = start = 0
    for i, ch in enumerate(s):
        if ch in last and last[ch] >= start:
            start = last[ch] + 1
        last[ch] = i
        best = max(best, i - start + 1)
    return str(best)


# --- 5. Merge Intervals -----------------------------------------------------------------------------------
def merge_intervals(text: str) -> str:
    d = list(map(int, text.split()))
    n = d[0]
    iv = sorted(zip(d[1:2 * n + 1:2], d[2:2 * n + 2:2]))
    out: list[list[int]] = []
    for a, b in iv:
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return "\n".join(f"{a} {b}" for a, b in out)


def _intervals(n: int, rng: random.Random, span: int) -> str:
    lines = []
    for _ in range(n):
        a = rng.randint(0, span)
        lines.append(f"{a} {a + rng.randint(0, span // max(1, n // 4))}")
    return f"{n}\n" + "\n".join(lines) + "\n"


# --- 6. Top K Frequent Elements ---------------------------------------------------------------------------
def top_k(text: str) -> str:
    d = list(map(int, text.split()))
    n, k, nums = d[0], d[1], d[2:]
    c = Counter(nums)
    best = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
    return " ".join(str(v) for v, _ in best)


def _topk_input(n: int, k: int, rng: random.Random, distinct: int) -> str:
    nums = [int(rng.paretovariate(1.2)) % distinct - distinct // 2 for _ in range(n)]
    return f"{n} {k}\n{' '.join(map(str, nums))}\n"


# --- 7. Number of Islands ---------------------------------------------------------------------------------
def islands(text: str) -> str:
    lines = text.split()
    r, c = int(lines[0]), int(lines[1])
    grid = [list(row) for row in lines[2:2 + r]]
    count = 0
    for i in range(r):
        for j in range(c):
            if grid[i][j] == "1":
                count += 1
                stack = [(i, j)]
                grid[i][j] = "0"
                while stack:
                    x, y = stack.pop()
                    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if 0 <= nx < r and 0 <= ny < c and grid[nx][ny] == "1":
                            grid[nx][ny] = "0"
                            stack.append((nx, ny))
    return str(count)


def _grid(r: int, c: int, rng: random.Random, p: float) -> str:
    rows = ["".join("1" if rng.random() < p else "0" for _ in range(c)) for _ in range(r)]
    return f"{r} {c}\n" + "\n".join(rows) + "\n"


def _snake(r: int, c: int) -> str:
    """One long winding island: deep recursion overflows the stack, so an iterative search is needed."""
    rows = []
    for i in range(r):
        if i % 2 == 0:
            rows.append("1" * c)
        elif i % 4 == 1:
            rows.append("0" * (c - 1) + "1")
        else:
            rows.append("1" + "0" * (c - 1))
    return f"{r} {c}\n" + "\n".join(rows) + "\n"


def build() -> list[Spec]:
    rng = random.Random(20261225)          # fixed seed: the same tests every time
    return [
        Spec("two-sum", "Two Sum", "easy", ["arrays", "hash-map"],
             """Given `n` integers and a `target`, print the indices `i j` (0-based, `i < j`) of the two numbers that
add up to `target`. Exactly one pair exists.

**Input:** the first line has `n target`; the second line has the `n` numbers.

**Output:** `i j`

**Limits:** `2 ≤ n ≤ 200,000`, values between −10⁹ and 10⁹.

**Example:** input `4 9` / `2 7 11 15` → output `0 1`""",
             two_sum, ["4 9\n2 7 11 15\n", "3 6\n3 2 4\n", "2 6\n3 3\n"],
             [("negative numbers", "5 -8\n-1 -3 -5 4 9\n"), ("pair at the ends", "6 10\n1 20 30 40 50 9\n"),
              ("zeros", "4 0\n0 4 3 0\n"), ("medium input (2,000)", _two_sum_input(2000, rng)),
              ("large input (200,000)", _two_sum_input(200_000, rng)),
              ("large input, pair at the end", _two_sum_input(200_000, rng))],
             {"python": _py("two_sum(nums, target)",
                            "    n, target = int(data[0]), int(data[1])\n    nums = list(map(int, data[2:2 + n]))",
                            "i, j = two_sum(nums, target)\n    print(i, j)"),
              "javascript": _js("twoSum(nums, target)",
                                "const n = Number(data[0]), target = Number(data[1]);\nconst nums = data.slice(2, 2 + n).map(Number);",
                                "const [i, j] = twoSum(nums, target);\nconsole.log(i, j);")},
             ["What is the time and space complexity of your solution?",
              "Can you do it in one pass?",
              "What if the input were sorted? Can you use O(1) extra space?",
              "How would you return all pairs instead of one?"], "O(n) time, O(n) space"),

        Spec("valid-parentheses", "Valid Parentheses", "easy", ["stack", "strings"],
             """Given a string made of `()[]{}`, print `true` if every bracket is closed by the same type in the right
order, otherwise `false`.

**Input:** one line, the string (length 1 to 500,000).

**Output:** `true` or `false`

**Example:** `([]{})` → `true`, `(]` → `false`""",
             valid_parens, ["()[]{}\n", "(]\n", "([{}])\n"],
             [("only opening", "(((\n"), ("closing first", ")(\n"), ("interleaved", "([)]\n"),
              ("single", "{\n"), ("large balanced (500,000)", _balanced(500_000, rng) + "\n"),
              ("large, broken at the end", _balanced(499_998, rng) + "(]\n")],
             {"python": _py("is_valid(s)", "    s = data[0] if data else ''", "print('true' if is_valid(s) else 'false')"),
              "javascript": _js("isValid(s)", "const s = data[0] || '';", "console.log(isValid(s) ? 'true' : 'false');")},
             ["Why is a stack the right structure here?", "What changes if there were only one bracket type?",
              "How would you report the position of the first error?"], "O(n) time, O(n) space"),

        Spec("find-duplicate", "Find the Duplicate Number", "medium", ["arrays", "two-pointers", "hash-set"],
             """An array has `n + 1` integers, each between `1` and `n`. Exactly one value appears more than once.
Print it.

**Input:** the first line has `n`; the second line has the `n + 1` numbers.

**Output:** the repeated number

**Limits:** `1 ≤ n ≤ 300,000`

**Example:** `4` / `1 3 4 2 2` → `2`""",
             find_duplicate, ["4\n1 3 4 2 2\n", "4\n3 1 3 4 2\n"],
             [("smallest", "1\n1 1\n"), ("duplicate is n", "5\n5 1 2 3 4 5\n"),
              ("medium (5,000)", _dup_input(5000, rng)), ("large (300,000)", _dup_input(300_000, rng))],
             {"python": _py("find_duplicate(nums)", "    n = int(data[0])\n    nums = list(map(int, data[1:n + 2]))",
                            "print(find_duplicate(nums))"),
              "javascript": _js("findDuplicate(nums)", "const n = Number(data[0]);\nconst nums = data.slice(1, n + 2).map(Number);",
                                "console.log(findDuplicate(nums));")},
             ["Can you solve it without changing the array and with O(1) extra space?",
              "Explain Floyd's cycle detection and why it works here.",
              "What if the duplicate could appear more than twice?"], "O(n) time; O(1) space with Floyd's algorithm"),

        Spec("longest-unique-substring", "Longest Substring Without Repeating Characters", "medium",
             ["strings", "sliding-window", "hash-map"],
             """Print the length of the longest substring with no repeated characters.

**Input:** one line, a string of printable characters without spaces (length 0 to 200,000).

**Output:** a number

**Example:** `abcabcbb` → `3` (`abc`)""",
             longest_unique, ["abcabcbb\n", "bbbbb\n", "pwwkew\n"],
             [("empty", "\n"), ("all unique", "abcdefghijklmnopqrstuvwxyz\n"), ("repeat far back", "abba\n"),
              ("large random (200,000)", "".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(200_000)) + "\n"),
              ("large, long answer", "".join(chr(33 + (i % 90)) for i in range(200_000)) + "\n")],
             {"python": _py("longest(s)", "    s = data[0] if data else ''", "print(longest(s))"),
              "javascript": _js("longest(s)", "const s = data[0] || '';", "console.log(longest(s));")},
             ["Walk me through the sliding window. When does the left side move?",
              "What if the input were Unicode text?", "How would you return the substring itself?"], "O(n) time"),

        Spec("merge-intervals", "Merge Intervals", "medium", ["sorting", "intervals"],
             """Merge all overlapping intervals and print them sorted by start, one per line. Intervals that touch
(`[1,3]` and `[3,5]`) overlap.

**Input:** the first line has `n`; then `n` lines `start end`.

**Output:** the merged intervals, one `start end` per line.

**Limits:** `1 ≤ n ≤ 100,000`, `0 ≤ start ≤ end ≤ 10⁹`

**Example:** `1 3`, `2 6`, `8 10`, `15 18` → `1 6`, `8 10`, `15 18`""",
             merge_intervals, ["4\n1 3\n2 6\n8 10\n15 18\n", "2\n1 4\n4 5\n"],
             [("single", "1\n5 5\n"), ("nested", "3\n1 10\n2 3\n4 5\n"), ("unsorted", "3\n8 9\n1 2\n2 4\n"),
              ("large (100,000)", _intervals(100_000, rng, 10**9)), ("large, mostly overlapping", _intervals(100_000, rng, 10**6))],
             {"python": _py("merge(intervals)",
                            "    n = int(data[0])\n    nums = list(map(int, data[1:2 * n + 1]))\n    intervals = [[nums[2 * i], nums[2 * i + 1]] for i in range(n)]",
                            "for a, b in merge(intervals):\n        print(a, b)"),
              "javascript": _js("merge(intervals)",
                                "const n = Number(data[0]);\nconst intervals = [];\nfor (let i = 0; i < n; i++) intervals.push([Number(data[1 + 2 * i]), Number(data[2 + 2 * i])]);",
                                "console.log(merge(intervals).map(([a, b]) => `${a} ${b}`).join(\"\\n\"));")},
             ["Why do you sort first, and what does sorting cost?", "How would you insert one new interval into an already merged list?",
              "What if intervals arrive as a stream?"], "O(n log n) time"),

        Spec("top-k-frequent", "Top K Frequent Elements", "medium", ["hash-map", "heap", "sorting"],
             """Print the `k` most frequent numbers, most frequent first. Break ties by the smaller number first.

**Input:** the first line has `n k`; the second line has the `n` numbers.

**Output:** `k` numbers separated by spaces.

**Limits:** `1 ≤ k ≤ distinct values`, `n ≤ 300,000`

**Example:** `6 2` / `1 1 1 2 2 3` → `1 2`""",
             top_k, ["6 2\n1 1 1 2 2 3\n", "1 1\n1\n", "5 2\n4 4 5 5 6\n"],
             [("ties", "6 3\n3 1 2 3 1 2\n"), ("negatives", "5 1\n-1 -1 2 2 -1\n"),
              ("large (300,000)", _topk_input(300_000, 10, rng, 50_000)),
              ("large, many distinct", _topk_input(300_000, 25, rng, 200_000))],
             {"python": _py("top_k(nums, k)", "    n, k = int(data[0]), int(data[1])\n    nums = list(map(int, data[2:2 + n]))",
                            "print(*top_k(nums, k))"),
              "javascript": _js("topK(nums, k)", "const n = Number(data[0]), k = Number(data[1]);\nconst nums = data.slice(2, 2 + n).map(Number);",
                                "console.log(topK(nums, k).join(\" \"));")},
             ["Can you beat O(n log n)? What about bucket sort or a heap of size k?",
              "How would this work on a stream that never ends?", "How would you shard this across machines?"],
             "O(n log k) with a heap, or O(n) with buckets"),

        Spec("number-of-islands", "Number of Islands", "medium", ["graphs", "bfs", "dfs", "grid"],
             """A grid has `1` for land and `0` for water. Print how many islands there are. An island is land
connected up, down, left or right.

**Input:** the first line has `rows cols`; then `rows` lines of `0`s and `1`s with no spaces.

**Output:** a number

**Limits:** up to 800 × 800

**Example:** `11000`, `11000`, `00100`, `00011` → `3`""",
             islands, ["4 5\n11000\n11000\n00100\n00011\n", "1 1\n0\n"],
             [("all land", "3 3\n111\n111\n111\n"), ("diagonal is not connected", "3 3\n101\n010\n101\n"),
              ("random large (800 × 800)", _grid(800, 800, rng, 0.45)),
              ("one long winding island (800 × 800)", _snake(800, 800))],
             {"python": _py("count_islands(grid)", "    rows = int(data[0])\n    grid = [list(row) for row in data[2:2 + rows]]",
                            "print(count_islands(grid))"),
              "javascript": _js("countIslands(grid)", "const rows = Number(data[0]);\nconst grid = data.slice(2, 2 + rows).map(r => r.split(\"\"));",
                                "console.log(countIslands(grid));")},
             ["Recursive DFS can hit the recursion limit on the winding island. Why, and how would you avoid it?",
              "BFS or DFS: which uses less memory here?", "How would you count islands if the grid didn't fit in memory?",
              "How would you handle land being added one cell at a time (union-find)?"], "O(rows × cols) time",
             time_limit_ms=3000, memory_mb=256),
    ]
