import json, time
from lru import LRUCache
t = time.perf_counter()
c = LRUCache(2000)
for i in range(30000):
    c.put(i % 3000, i)
    c.get((i * 7) % 3000)
print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
