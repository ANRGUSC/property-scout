"""Twenty authored, finite teaching models. No target code is loaded or executed."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json

from scout.adapters import fingerprint, graph


@dataclass(frozen=True)
class Machine:
    family: str
    name: str
    # Trigger, success state and other edges of the reference transition system.
    request: str
    goal: str
    routes: str
    # Three independent, explicitly authored changes to the protocol.
    shortcut: str
    retry: str
    stop: str


# Each edge reads "from action to". The first state of request is the initial state.
MACHINES = (
    Machine("work", "print", "ready submit queued", "printed",
            "queued warm heating, heating render raster, queued reuse raster, "
            "raster write printed, printed collect ready",
            "raster", "heating recalibrate queued", "raster discard lost"),
    Machine("work", "laundry", "open pay locked", "clean",
            "open reload open, locked wash wet, wet rinse rinsed, rinsed spin clean, "
            "wet quick_spin clean, clean unlock open",
            "wet", "rinsed wash_again wet", "wet cut_power soaked"),
    Machine("work", "packing", "shelf order reserved", "dispatched",
            "reserved pick picked, picked wrap packed, picked bulk labelled, "
            "packed label labelled, labelled ship dispatched, dispatched restock shelf",
            "picked", "labelled rewrap picked", "reserved cancel void"),
    Machine("work", "build", "idle push pending", "published",
            "pending compile binary, pending cache binary, binary test checked, "
            "binary inspect checked, checked publish published, published clean idle",
            "checked", "binary rebuild pending", "checked archive private"),
    Machine("work", "canteen", "menu select ticket", "served",
            "ticket cold plate, ticket hot stove, stove season pan, pan transfer plate, "
            "plate present served, served clear menu, menu browse menu",
            "stove", "plate reheat stove", "stove spill empty"),

    Machine("home", "thermostat", "cool setpoint heating", "warm",
            "heating stage_two boosting, heating reach warm, boosting reach warm, "
            "warm coast cool, warm maintain warm",
            "boosting", "boosting save_power heating", "boosting switch_off cold"),
    Machine("home", "shutters", "closed raise rising", "open",
            "rising midway half, half finish open, open lower lowering, "
            "lowering finish closed, lowering reverse open",
            "half", "half pause half", "rising jam stuck"),
    Machine("home", "vacuum", "dock start mapping", "charged",
            "mapping sweep cleaning, cleaning finish returning, cleaning low returning, "
            "returning connect plugged, plugged charge charged, charged park dock",
            "cleaning", "returning spot_clean cleaning", "returning flat stranded"),
    Machine("home", "bread", "empty load mixing", "baked",
            "mixing knead dough, dough rest risen, risen bake baked, dough flatbread baked, "
            "baked cool rack, rack slice empty, baked remove empty",
            "dough", "risen fold dough", "mixing eject scraps"),
    Machine("home", "garden", "dry water priming", "moist",
            "priming spray sprinkling, priming drip trickling, sprinkling soak moist, "
            "trickling soak moist, moist sun dry, moist rain moist",
            "trickling", "sprinkling flush priming", "priming drain barren"),

    Machine("travel", "lift", "ground call closing", "upper",
            "closing depart rising, rising stop upper, upper return descending, "
            "descending land ground, ground hold ground",
            "rising", "closing reopen ground", "rising emergency halted"),
    Machine("travel", "shuttle", "depot board seated", "arrival",
            "seated depart outbound, outbound direct arrival, outbound detour bypass, "
            "bypass enter arrival, arrival unload depot, arrival park layover, layover rest depot",
            "outbound", "bypass reroute outbound", "bypass close remote"),
    Machine("travel", "ferry", "port embark aboard", "island",
            "aboard depart sea, sea cross approach, approach berth island, "
            "island return port, island tour island",
            "sea", "approach circle sea", "sea divert mainland"),
    Machine("travel", "bicycle", "stand rent checked_out", "returned",
            "checked_out ride moving, moving station parked, parked lock returned, "
            "checked_out undo returned, returned inspect stand, returned repair shop, shop finish stand",
            "moving", "parked move moving", "parked abandon missing"),
    Machine("travel", "baggage", "desk check_in tagged", "carousel",
            "tagged belt sorting, sorting send loaded, sorting inspect screened, screened clear loaded, "
            "loaded fly destination, destination unload carousel, carousel claim desk",
            "screened", "screened rescan sorting", "loaded offload warehouse"),

    Machine("media", "camera", "ready snap exposed", "saved",
            "exposed develop raw, raw compress jpeg, jpeg store saved, raw store saved, "
            "saved preview review, review exit ready, saved continue ready",
            "jpeg", "jpeg retouch raw", "raw erase discarded"),
    Machine("media", "audio", "idle record capturing", "mixed",
            "capturing finish recorded, recorded combine mixed, recorded edit trimmed, "
            "trimmed normalize normalized, normalized combine mixed, mixed reset idle",
            "trimmed", "normalized undo recorded", "recorded remove deleted"),
    Machine("media", "stream", "catalog play buffering", "playing",
            "buffering decode decoded, decoded display playing, playing pause paused, "
            "paused resume playing, paused quit catalog, playing stop catalog",
            "decoded", "decoded refresh buffering", "buffering abort stopped"),
    Machine("media", "magazine", "draft pitch submitted", "issued",
            "submitted read reviewed, reviewed accept approved, reviewed revise edited, "
            "edited approve approved, approved layout proof, proof print issued, issued next draft",
            "reviewed", "proof amend edited", "reviewed reject refused"),
    Machine("media", "slideshow", "title begin loading", "visible",
            "loading fetch fetched, fetched scale sized, sized draw visible, "
            "loading local sized, visible next_page title, visible zoom enlarged, enlarged back visible",
            "fetched", "sized resize fetched", "sized hide hidden"),
)

HELDOUT = frozenset(("packing", "garden", "shuttle", "magazine"))
ROLES = ("reference", "equivalent", "shortcut", "retry", "stop")


def machine_set(split):
    if split not in ("dev", "heldout", "all"):
        raise ValueError("unknown split")
    return [m for m in MACHINES if split == "all" or (m.name in HELDOUT) == (split == "heldout")]


def assignments(machine):
    # Hide implementation roles and their ordering from a solver seeing only the export.
    def key(role):
        return sha256(f"v2/{machine.name}/{role}".encode()).hexdigest()
    return {f"case{i}": role for i, role in enumerate(sorted(ROLES, key=key), 1)}


def requirements(machine):
    _, event, target = machine.request.split()
    trigger = "do " + event
    common = dict(reference=f"contract.md#{machine.name}")
    return [
        dict(id="post", statement=f"Immediately after {event} the state is {target}.",
             trigger=trigger, formula=["always", ["implies", trigger, ["next", target]]], **common),
        dict(id="progress", statement=f"Every {event} is followed by a visit to {machine.goal}.",
             trigger=trigger, formula=["always", ["implies", trigger,
                                                     ["next", ["eventually", machine.goal]]]], **common),
        dict(id="possible", statement=f"From every reachable state some path reaches {machine.goal}.",
             kind="recover", formula=machine.goal, **common),
    ]


def packet(machine, role):
    initial, event, target = machine.request.split()
    routes = [tuple(edge.split()) for edge in machine.routes.split(",")]
    routes.append((initial, event, machine.shortcut if role == "shortcut" else target))
    if role in ("retry", "stop"):
        routes.append(tuple(getattr(machine, role).split()))
    elif role not in ROLES:
        raise ValueError("unknown control role")
    # The vocabulary is identical across controls, even for an unvisited state.
    universe = [*routes, machine.request.split(), machine.retry.split(), machine.stop.split()]
    names = sorted({name for src, _, dst in universe for name in (src, dst)})
    actions = sorted({act for _, act, _ in universe})

    def steps(state):
        place, bit = state
        for src, act, dst in sorted(routes):
            if src == place:
                # Equivalent encoding remembers parity of accepted requests.
                next_bit = bit ^ (role == "equivalent" and act == event)
                yield act, (dst, next_bit)

    return graph([(initial, False)], steps,
                 {n: lambda s, n=n: s[0] == n for n in names},
                 {"do " + n: lambda s, a, t, n=n: a == n for n in actions})


def task(machine):
    reqs = requirements(machine)
    spec = dict(schema="scout-campaign/1", component=machine.name, models=[], requirements=reqs)
    models = {}
    for label, role in assignments(machine).items():
        models[label] = g = packet(machine, role)
        spec["models"].append(dict(
            id=label, path=label + ".json", machine=machine.name, configuration=label,
            representation="finite-table", revision="v2-suite/1", sha256=fingerprint(g),
            bounds="single object, serial events, all enabled choices, terminal completion, no fairness"))
    return spec, models


def save(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def export(destination, split="all"):
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=False)
    for machine in machine_set(split):
        folder = root / machine.name
        folder.mkdir()
        spec, models = task(machine)
        save(folder / "campaign.json", spec)
        for label, model in models.items():
            save(folder / f"{label}.json", model)
        body = "\n".join("- " + r["statement"] for r in spec["requirements"])
        (folder / "contract.md").write_text(
            f"# {machine.name}\n\n{body}\n\n"
            "The request is the step named in the contract. All enabled choices are permitted. "
            "A terminal state repeats without events. No fairness is assumed.\n", encoding="utf-8")
