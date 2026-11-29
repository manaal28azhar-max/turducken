# Longest palindrome
- Expand around each of the 2n-1 centres: O(n^2) worst case, very fast in practice.
- Manacher's algorithm is O(n). Keep the LEFTMOST on ties: only replace on strictly longer.
