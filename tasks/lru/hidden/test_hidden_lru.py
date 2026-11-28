from lru import LRUCache

def test_get_refreshes():
    c = LRUCache(2)
    c.put("a", 1); c.put("b", 2)
    c.get("a")
    c.put("c", 3)
    assert c.get("b") == -1 and c.get("a") == 1

def test_put_refreshes():
    c = LRUCache(2)
    c.put(1, 1); c.put(2, 2); c.put(1, 5)
    c.put(3, 3)
    assert c.get(2) == -1 and c.get(1) == 5

def test_many():
    c = LRUCache(100)
    for i in range(1000):
        c.put(i, i)
    assert c.get(899) == -1 and c.get(900) == 900
