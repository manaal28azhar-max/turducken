import json, random, time
from pairs import count_pairs
random.seed(11)
nums = [random.randint(-500, 500) for _ in range(8000)]
t = time.perf_counter()
r = count_pairs(nums, 37)
print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
