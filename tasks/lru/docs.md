# O(1) LRU in Python
- collections.OrderedDict keeps insertion order and supports move_to_end(key)
  and popitem(last=False), both O(1).
- Hand-rolled alternative: dict + doubly linked list with sentinel nodes.
- Remember: get() must refresh recency, and put() on an existing key too.
