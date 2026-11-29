# Interval merging
- Sort by start, then sweep once, extending the last interval while start <= last end. O(n log n).
- Touching closed intervals ([1,2],[2,3]) merge. Copy intervals; never mutate the input.
