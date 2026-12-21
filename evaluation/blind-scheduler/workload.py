"""Synthetic local scheduler, four service-policy configurations."""
CONFIGS = ("cedar", "maple", "pine", "birch")
BOUNDS = "one request; one recovery/disconnect epoch; every declared event; Terminal"
REQUIREMENTS = {
  "R1": "Every accepted request is eventually delivered.",
  "R2": "A request is never delivered twice.",
  "R3": "From every reachable state, a delivered state is reachable.",
}
INITIAL = (0, 0, 0)

def transition(config, state):
    phase, deliveries, epoch = state
    if phase == 0:
        if config == "maple":
            return [("wait", state)]
        return [("accept", (1, 0, 0))]
    if phase == 1:
        if config == "birch" and epoch == 0:
            return [("deliver", (2, 1, 0)), ("disconnect", (3, 0, 1))]
        return [("deliver", (2, 1, epoch))]
    if phase == 3:
        return [("wait", state), ("retry", (1, 0, 1))]
    if config == "pine" and deliveries == 1:
        return [("deliver", (2, 2, epoch))]
    return [("wait", state)]
