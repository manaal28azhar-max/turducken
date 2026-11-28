class LRUCache:
    def __init__(self, capacity):
        self.capacity = capacity
        self.items = []  # list of [key, value], most recent last

    def get(self, key):
        for i, (k, v) in enumerate(self.items):
            if k == key:
                return v
        return -1

    def put(self, key, value):
        for i, (k, v) in enumerate(self.items):
            if k == key:
                self.items[i] = [key, value]
                return
        if len(self.items) >= self.capacity:
            self.items.pop(0)
        self.items.append([key, value])
