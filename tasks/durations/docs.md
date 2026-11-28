# Parsing durations
- A full-match regex such as ^\s*(?:(\d+)\s*([dhms])\s*)+$ validates the whole string.
- Then use re.finditer(r"(\d+)\s*([dhms])", text, re.I) to sum the pieces.
- Reject empty strings and trailing bare numbers explicitly.
