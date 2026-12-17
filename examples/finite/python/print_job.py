from enum import Enum, auto


class Phase(Enum):
    Draft = auto()
    Queued = auto()
    Done = auto()


class Event(Enum):
    Submit = auto()
    Print = auto()
    Pause = auto()


def advance(s: Phase, a: Event) -> Phase | None:
    if s == Phase.Draft and a == Event.Submit:
        return Phase.Queued
    if s == Phase.Queued and a == Event.Print:
        return Phase.Done
    if s == Phase.Queued and a == Event.Pause:
        return s
    return None
