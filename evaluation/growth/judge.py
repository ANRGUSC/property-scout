"""Check bounded queue answers against the frozen predictions and replay lassos."""
import json
from pathlib import Path


def _replay(capacity, trace):
    if not isinstance(trace, dict):
        raise ValueError("missing violation trace")
    if type(trace.get("start")) is not int or trace["start"] != 0:
        raise ValueError("trace must start at length zero")
    prefix, cycle = trace.get("prefix"), trace.get("cycle")
    if not isinstance(prefix, list) or not isinstance(cycle, list) or not cycle:
        raise ValueError("expected a prefix and a nonempty cycle")

    length = 0
    pending = False
    for part, steps in (("prefix", prefix), ("cycle", cycle)):
        entry = length
        visits_empty = entry == 0
        for index, step in enumerate(steps):
            where = f"{part}[{index}]"
            if not isinstance(step, dict):
                raise ValueError(f"{where} must be an action record")
            slot = step.get("slot")
            if type(slot) is not int or not 0 <= slot < 3:
                raise ValueError(f"{where} has invalid slot")
            action = ("push", "pop", "tick")[slot]
            if step.get("action") != action:
                raise ValueError(f"{where} action disagrees with slot")
            if action == "push":
                if length < capacity:
                    length += 1
                pending = True
            elif action == "pop" and length:
                length -= 1
            if type(step.get("to")) is not int or step["to"] != length:
                raise ValueError(f"{where} expected length {length}")
            if length == 0:
                visits_empty = True
                pending = False

        if part == "cycle":
            if length != entry:
                raise ValueError("cycle does not close")
            # Every push is eventually discharged if the loop visits zero.
            # Otherwise a push in the loop or still pending at entry suffices.
            if visits_empty or not pending:
                raise ValueError("lasso does not violate progress")


def audit(answers):
    """Validate a contiguous batch starting at cap01 and count its witnesses."""
    expected = json.loads(Path(__file__).with_name("predictions.json").read_text())
    if not isinstance(answers, dict) or not 1 <= len(answers) <= len(expected):
        raise ValueError("expected a nonempty batch within the frozen capacity range")
    count = 0
    for capacity in range(1, len(answers) + 1):
        name = f"cap{capacity:02d}"
        batch = answers.get(name)
        claims = expected[str(capacity)]
        if not isinstance(batch, dict) or batch.keys() != claims.keys():
            raise ValueError(f"{name} must contain exactly post, progress and possible")
        for claim, verdict in claims.items():
            answer = batch[claim]
            if not isinstance(answer, dict) or answer.get("verdict") != verdict:
                raise ValueError(f"{name} {claim} expected {verdict}")
            if verdict == "Violated":
                if claim != "progress":
                    raise ValueError(f"{name} unsupported violation {claim}")
                try:
                    _replay(capacity, answer.get("trace"))
                except ValueError as exc:
                    raise ValueError(f"{name} {claim} {exc}") from exc
                count += 1
    return count
