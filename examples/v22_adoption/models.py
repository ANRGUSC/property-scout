"""Small, project-owned state machines and their public observations."""

from dataclasses import dataclass, replace

from scout.adapters import graph


VARIANTS = ("baseline", "control", "comparison")
STATE_LIMIT = 256
JOB_COUNT = 3
WORKER_LIMIT = 2
QUEUE_CAPACITY = 2
ITEMS = (1, 2, 3)
REVISIONS = (1, 2)
HISTORY_DEPTH = 12
HISTORY_PATHS = 1000


@dataclass(frozen=True)
class Claim:
    id: str
    kind: str
    formula: str | tuple
    statement: str


@dataclass(frozen=True)
class Scenario:
    case: str
    variant: str
    policy: str
    bounds: str
    graph: dict
    checks: tuple[Claim, ...]
    history_mapping: dict | None = None


def scheduler(variant):
    """Each job starts once and finishes once. The scheduler admits any queued job."""
    slots = {"baseline": 2, "control": 1, "comparison": 3}[variant]

    def actions(jobs):
        for job, status in enumerate(jobs, 1):
            if status == "queued" and jobs.count("running") < slots:
                yield f"launch {job}", change(jobs, job, "running")
            if status == "running":
                yield f"finish {job}", change(jobs, job, "done")

    def change(jobs, job, new):
        index = job - 1
        return jobs[:index] + (new,) + jobs[index + 1:]

    observations = {
        "within_worker_limit": lambda jobs: jobs.count("running") <= WORKER_LIMIT,
        "at_worker_limit": lambda jobs: jobs.count("running") == WORKER_LIMIT,
        "all_jobs_complete": lambda jobs: all(status == "done" for status in jobs),
    }
    return Scenario(
        "scheduler", variant, f"{slots} open slots",
        f"{JOB_COUNT} jobs; stated worker limit {WORKER_LIMIT}; each job launches and finishes once",
        graph([("queued",) * JOB_COUNT], actions, observations, {}, bound=STATE_LIMIT),
        (Claim("worker-limit", "ltl", ("always", "within_worker_limit"),
               "At most two jobs run at the same time."),
         Claim("scheduler-finishes", "ltl", ("eventually", "all_jobs_complete"),
               "Every execution finishes all three jobs.")),
    )


@dataclass(frozen=True)
class Queue:
    buffer: tuple = ()
    delivered: tuple = ()
    produced: int = 0
    worker: str = "ready"


def queue(variant):
    """A producer publishes a fixed sequence; a consumer can take one break."""
    policy = {"baseline": "staffed resume", "control": "automatic resume",
              "comparison": "maintenance hold"}[variant]

    def actions(state):
        if state.produced < len(ITEMS) and len(state.buffer) < QUEUE_CAPACITY:
            item = ITEMS[state.produced]
            yield f"put {item}", replace(state, produced=state.produced + 1,
                                          buffer=state.buffer + (item,))
        if state.buffer and state.worker != "waiting":
            item, *remaining = state.buffer
            yield f"take {item}", replace(state, buffer=tuple(remaining),
                                           delivered=state.delivered + (item,))
            if state.worker == "ready":
                yield "pause", replace(state, worker="waiting")
        if state.worker == "waiting":
            if policy != "automatic resume":
                yield "wait", state
            if policy != "maintenance hold":
                yield "resume", replace(state, worker="resumed")

    observations = {
        "fifo_within_capacity": lambda s: (
            len(s.buffer) <= QUEUE_CAPACITY and s.delivered + s.buffer == ITEMS[:s.produced]
        ),
        "waiting": lambda s: s.worker == "waiting",
        "all_items_delivered": lambda s: len(s.delivered) == len(ITEMS),
    }
    return Scenario(
        "queue", variant, policy, f"{len(ITEMS)} items; capacity {QUEUE_CAPACITY}; one pause",
        graph([Queue()], actions, observations, {}, bound=STATE_LIMIT),
        (Claim("queue-fifo-capacity", "ltl", ("always", "fifo_within_capacity"),
               "Delivery follows publication order and never exceeds the queue capacity."),
         Claim("delivery-remains-possible", "recover", "all_items_delivered",
               "From every reachable state there is a route to complete delivery."),
         Claim("delivery-is-inevitable", "ltl", ("eventually", "all_items_delivered"),
               "Every execution eventually delivers all items.")),
    )


@dataclass(frozen=True)
class Register:
    revision: int = 0
    writer_step: int = 0
    reader_step: int = 0
    sampled: int = 0


def document(variant):
    """A single writer commits two revisions. A separate reader reads twice."""
    policy = {"baseline": "sample on read step", "control": "sample on invocation",
              "comparison": "pin to revision zero"}[variant]
    mapping = {}

    def actions(state):
        def edge(name, event, delta):
            mapping[name] = event
            return name, replace(state, **delta)

        writer = state.writer_step
        if writer < 3 * len(REVISIONS):
            index, stage = divmod(writer, 3)
            revision = REVISIONS[index]
            delta = {"writer_step": writer + 1}
            if stage == 0:
                yield edge(f"write call {revision}", {"invoke": 0, "op": "write",
                                                       "value": revision}, delta)
            elif stage == 1:
                yield edge(f"apply revision {revision}", None, dict(delta, revision=revision))
            else:
                yield edge(f"write return {revision}", {"return": 0}, delta)

        reader = state.reader_step
        if reader < 6:
            index, stage = divmod(reader, 3)
            call = index + 1
            delta = {"reader_step": reader + 1}
            if stage == 0:
                if policy == "sample on invocation":
                    delta["sampled"] = state.revision
                yield edge(f"read call {call}", {"invoke": 1, "op": "read"}, delta)
            elif stage == 1:
                if policy == "sample on read step":
                    delta["sampled"] = state.revision
                yield edge(f"sample revision {call}", None, delta)
            else:
                value = state.sampled
                yield edge(f"read return {call} {value}", {"return": 1, "value": value},
                           dict(delta, sampled=0))

    observations = {
        "operations_complete": lambda s: s.writer_step == 6 and s.reader_step == 6,
    }
    return Scenario(
        "document", variant, policy,
        "two sequential writes and two sequential reads in separate sessions; "
        "three steps per operation; initial revision zero",
        graph([Register()], actions, observations, {}, bound=STATE_LIMIT),
        (Claim("operations-complete", "ltl", ("eventually", "operations_complete"),
               "Both sessions complete their operations."),),
        {"kind": "register", "initial": 0, "actions": mapping},
    )


CASES = {"scheduler": scheduler, "queue": queue, "document": document}
