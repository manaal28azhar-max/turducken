# LIS
- Patience sorting: keep tails[k] = smallest tail of an increasing run of length k+1.
- For STRICT increase use bisect_left (bisect_right would allow equal values). O(n log n).
