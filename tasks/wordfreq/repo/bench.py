import json, random, time
from wordfreq import top_words
random.seed(7)
vocab = ["w%d" % i for i in range(1500)]
text = " ".join(random.choice(vocab).replace("w", "x" * (i % 3 + 1)) for i in range(12000))
text = "".join(c if not c.isdigit() else "abcdefghij"[int(c)] for c in text)
t = time.perf_counter()
r = top_words(text, 10)
print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
