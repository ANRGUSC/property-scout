"""Hand predictions frozen before running the coverage study.

A control is (group, model, requirement, expected primary, expected trigger,
              expected leaf outcomes in left-to-right order).
S = sensitive, V = vacuous, '-' = no eligible probe. H = hit, M = missed,
'-' = trigger omitted. These are reasoning-based labels, not solver outputs.
"""

# Original requirements come directly from each source manifest.
# The names below add only synthetic LTL controls, never new observations.
# Each tuple gives a designated trigger and the formula AST.
ADDITIONS = {
    "queue": {
        "impossible-conjunction": ("stop", ["always", ["implies",
            ["and", "stop", "stopped"], ["next", "empty"]]]),
        "duplicate-disjunct": ("stop", ["always", ["implies", "stop",
            ["eventually", ["or", "empty", "empty"]]]]),
        "masked-empty": ("stop", ["always", ["implies", "stop",
            ["next", ["or", "stopped", "empty"]]]]),
        "tautology": ("stopped", ["always", ["implies", "stopped", "stopped"]]),
        "duplicate-conjunct": ("stop", ["always", ["implies", "stop",
            ["eventually", ["and", "empty", "empty"]]]]),
        "nonempty-stop": ("stop", ["always", ["implies",
            ["and", "stop", ["not", "empty"]], ["next", "stopped"]]]),
    },
    "cache": {
        "impossible-hit": ("evict", ["always", ["implies",
            ["and", "evict", "hit"], "correct_victim"]]),
        "masked-victim": ("evict", ["always", ["implies", "evict",
            ["or", "correct_victim", "bounded"]]]),
        "joint-claim": ("evict", ["always", ["implies", "evict",
            ["and", "correct_victim", "bounded"]]]),
        "repeated-clear": ("clear", ["always", ["implies", "clear",
            ["or", ["next", "empty"], "clear"]]]),
    },
}

CONTROLS = {
    "queue": [
        # A worker can alternate between one and two jobs forever without stop.
        # Every stop is issued while running and transitions to stopped.
        ("original", "drain", "drains-after-stop", "Verified", "H", "SS"),
        ("original", "drain", "never-reopens", "Verified", "H", "SS"),
        ("original", "stalled", "drains-after-stop", "Violated", "H", "-"),
        ("original", "stalled", "never-reopens", "Verified", "H", "SS"),
        ("planted", "drain", "impossible-conjunction", "Verified", "H", "SSV"),
        ("planted", "drain", "duplicate-disjunct", "Verified", "H", "SVV"),
        ("planted", "drain", "masked-empty", "Verified", "H", "SSV"),
        # Replacing either tautology occurrence or independently requiring
        # either conjunct to be false is predicted to refute the claim.
        ("planted", "drain", "tautology", "Verified", "H", "SS"),
        ("planted", "drain", "duplicate-conjunct", "Verified", "H", "SSS"),
        # Restricting stop to nonempty queues is unnecessary in this model.
        ("scoped", "drain", "nonempty-stop", "Verified", "H", "SVS"),
    ],
    "scheduler": [
        # Normal completes unconditionally. No-admission has no admit step.
        ("original", "normal", "completion", "Verified", "H", "VS"),
        ("original", "no-admission", "completion", "Verified", "M", "SV"),
        ("original", "defer", "completion", "Violated", "H", "-"),
    ],
    "cache": [
        # A clear step never satisfies correct_victim. At least one read
        # makes the next state nonempty. AG EF is outside LTL coverage.
        ("original", "lru", "capacity", "Verified", "-", "S"),
        ("original", "lru", "eviction", "Verified", "H", "SS"),
        ("original", "lru", "membership", "Verified", "H", "S"),
        ("original", "lru", "clear", "Verified", "H", "SS"),
        ("original", "lru", "recover", "Verified", "-", "-"),
        ("original", "fifo", "capacity", "Verified", "-", "S"),
        ("original", "fifo", "eviction", "Violated", "H", "-"),
        ("original", "fifo", "membership", "Violated", "H", "-"),
        ("original", "fifo", "clear", "Verified", "H", "SS"),
        ("original", "fifo", "recover", "Verified", "-", "-"),
        ("planted", "lru", "impossible-hit", "Verified", "H", "VVV"),
        ("planted", "lru", "masked-victim", "Verified", "H", "VVV"),
        ("scoped", "lru", "joint-claim", "Verified", "H", "SSS"),
        ("planted", "lru", "repeated-clear", "Verified", "H", "SVV"),
    ],
}
