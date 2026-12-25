import sys
d = list(map(int, sys.stdin.read().split()))
nums = d[1:]
slow = fast = nums[0]
while True:
    slow, fast = nums[slow], nums[nums[fast]]
    if slow == fast:
        break
slow = nums[0]
while slow != fast:
    slow, fast = nums[slow], nums[fast]
print(slow)
