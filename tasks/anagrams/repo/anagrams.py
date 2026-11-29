def group_anagrams(words):
    """Groups of anagrams; each group sorted, groups sorted."""
    groups = []
    for w in words:
        for g in groups:
            if sorted(g[0]) == sorted(w):
                g.append(w)
                break
        else:
            groups.append([w])
    return sorted(sorted(g) for g in groups)
