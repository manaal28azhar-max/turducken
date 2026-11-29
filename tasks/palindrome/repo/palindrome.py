def longest_palindrome(s):
    """Longest palindromic substring; leftmost on ties."""
    best = s[:1]
    for i in range(len(s)):
        for j in range(i + 1, len(s) + 1):
            t = s[i:j]
            if t == t[::-1] and len(t) > len(best):
                best = t
    return best
