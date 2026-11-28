import re


def top_words(text, k):
    words = re.findall(r"[a-z']+", text.lower())
    uniq = []
    for w in words:
        if w not in uniq:
            uniq.append(w)
    counts = [(w, words.count(w)) for w in uniq]
    counts.sort(key=lambda p: (-p[1], p[0]))
    return counts[:k]
