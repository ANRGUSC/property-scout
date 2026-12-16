"""Sufficient observability test. A successful traversal constructs a
label-preserving ordered bisimulation, not merely matching graph counts."""

from collections import deque
from .engine import check_graph


def compare(g, h):
    check_graph(g)
    check_graph(h)
    if (
        g["atoms"] != h["atoms"]
        or g["mode"] != h["mode"]
        or len(g["initial"]) != len(h["initial"])
    ):
        raise ValueError("different signature, completion or root count")
    todo = deque((s, t, []) for s, t in zip(g["initial"], h["initial"]))
    visited = set()
    while todo:
        i, j, path = todo.popleft()
        if (i, j) in visited:
            continue
        visited.add((i, j))
        u, v = g["rows"][i], h["rows"][j]

        def mismatch(why):
            return dict(
                equivalent=False,
                detail=why,
                matched_pairs=len(visited) - 1,
                left=i,
                right=j,
                path=path,
            )

        if set(u["truth"]) != set(v["truth"]):
            return mismatch(
                "different state atoms: "
                + ", ".join(sorted(set(u["truth"]) ^ set(v["truth"])))
            )
        if len(u["actions"]) != len(v["actions"]):
            return mismatch("different successor counts")
        for a, b in zip(u["actions"], v["actions"]):
            if set(a["truth"]) != set(b["truth"]):
                return mismatch("different action atoms")
            todo.append((a["to"], b["to"], path + [a["name"]]))
    return dict(
        equivalent=True,
        matched_pairs=len(visited),
        relation=sorted(visited),
        detail="Ordered bisimulation for these observations, including service classes. Raw action text is not an atom.",
    )
