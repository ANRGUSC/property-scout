"""Hand-specified predictions. This module never imports a checker or solver."""

# The reference always has a finite positive path to the goal. From a
# triggered edge until the goal it has no cycle. Parity duplicates states
# without changing observations or enabled choices. A shortcut bypasses
# only the required immediate state. A retry can repeat indefinitely
# while allowing progress. The last control admits a terminal non-goal.
LABELS = {
    "reference":  ("Verified", "Verified", "Verified"),
    "equivalent": ("Verified", "Verified", "Verified"),
    "shortcut":   ("Violated", "Verified", "Verified"),
    "retry":      ("Verified", "Violated", "Verified"),
    "stop":       ("Verified", "Violated", "Violated"),
}
CLAIMS = ("post", "progress", "possible")


def answers(assignments):
    return {label: dict(zip(CLAIMS, LABELS[role], strict=True)) for label, role in assignments.items()}
