import json, random, time
from intervals import merge_intervals
random.seed(11)
items = [(lambda a: [a, a + random.randint(0, 5)])(random.randint(0, 40000)) for _ in range(1200)]
t = time.perf_counter()
r = merge_intervals(items)
print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
