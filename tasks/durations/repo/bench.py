import json, time
from durations import parse_duration
t = time.perf_counter()
for _ in range(20000):
    parse_duration("1h30m")
print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
