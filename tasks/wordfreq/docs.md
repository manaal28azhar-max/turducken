# Word frequency
- collections.Counter(words) counts in one pass (C implementation).
- Counter.most_common breaks ties by first occurrence, NOT alphabetically —
  sort with key=(-count, word) or use heapq.nsmallest(k, items, key=...).
