from lru import LRUCache

def test_basic():
    c = LRUCache(2)
    c.put(1, 1); c.put(2, 2)
    assert c.get(1) == 1
    c.put(3, 3)          # evicts 2 because 1 was just used
    assert c.get(2) == -1
    assert c.get(3) == 3

def test_update():
    c = LRUCache(1)
    c.put(1, 1); c.put(1, 10)
    assert c.get(1) == 10
