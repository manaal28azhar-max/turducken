# Pair counting
- One pass with a Counter of values seen so far: add seen[target - x], then record x. O(n).
- Pairs are by INDEX (i < j): duplicates count separately, but an element never pairs with itself.
