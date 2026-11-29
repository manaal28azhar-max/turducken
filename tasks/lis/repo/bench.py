import json, random, time
from lis import longest_increasing
random.seed(11)
nums = [random.randint(0, 10**6) for _ in range(6500)]
t = time.perf_counter()
r = longest_increasing(nums)
print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
