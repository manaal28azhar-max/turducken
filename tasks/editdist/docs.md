# Levenshtein distance in Python
- The plain recursion is exponential. Memoising it helps, but recursion depth explodes on long
  strings (Python's default limit is 1000), so it crashes on inputs longer than a few hundred characters.
- The Wagner-Fischer dynamic programme is O(n*m) and needs no recursion. Keep only two rows.
- Constant-factor wins: strip the common prefix and suffix first, put the shorter string in the
  inner loop, and use local variables inside the loop.
