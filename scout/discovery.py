"""Read-only inventory of approved campaign graphs and requirement bindings."""

from collections import Counter, defaultdict

from .adapters import fingerprint
from .campaign import plan
from .coverage import structural_warnings


_AXES = ("machine", "representation", "configuration")
_MAX_STATE_FACTS = 32
_MAX_EVENTS = 32
_MAX_CANDIDATES = 8


def _leaves(formula):
    if isinstance(formula, str):
        yield formula
    else:
        for child in formula[1:]:
            yield from _leaves(child)


def _goal(kind, formula):
    """Recognize direct positive goals only, never guess under negation."""
    if kind == "recover":
        return formula
    if isinstance(formula, list) and formula[0] == "always":
        body = formula[1]
        if isinstance(body, list) and body[0] == "implies":
            formula = body[2]
    if (isinstance(formula, list) and formula[0] == "eventually"
            and isinstance(formula[1], str)):
        return formula[1]
    return None


def _bindings(requirements):
    roles = defaultdict(lambda: dict(formulas=[], triggers=[], fairness=[]))
    for req in requirements:
        for atom in req["observables"]:
            roles[atom]["formulas"].append(req["id"])
        if req.get("trigger") is not None:
            roles[req["trigger"]]["triggers"].append(req["id"])
        for assumption in req.get("fairness", []):
            roles[assumption["step"]]["fairness"].append(req["id"])
    return roles


def _describe(graph, roles):
    """Count positions, not visits or schedules. Action labels may repeat."""
    hits = Counter()
    actions = {}
    edges = terminals = 0
    for state, row in enumerate(graph["rows"]):
        hits.update(set(row["truth"]))
        terminals += not row["actions"]
        for slot, edge in enumerate(row["actions"]):
            edges += 1
            events = set(edge["truth"])
            hits.update(events)
            action = actions.setdefault(edge["name"], dict(
                name=edge["name"], edges=0, unbound=0, without_property=0, events=set()))
            action["edges"] += 1
            action["events"].update(events)
            if not events:
                action["unbound"] += 1
                action.setdefault("example_unbound", dict(state=state, slot=slot))
            if not any(roles[a]["formulas"] for a in events):
                action["without_property"] += 1
    for action in actions.values():
        action["events"] = sorted(action["events"])
    observations = []
    for atom, kind in sorted(graph["atoms"].items()):
        positions = len(graph["rows"]) if kind == "state" else edges
        observations.append(dict(atom=atom, kind=kind, hits=hits[atom], positions=positions,
                                 **roles[atom]))
    return dict(states=len(graph["rows"]), initial_states=len(set(graph["initial"])),
                terminal_states=terminals, edges=edges, observables=observations,
                actions=[actions[name] for name in sorted(actions)])


def _gaps(info, checks):
    hit = {}
    for obs in info["observables"]:
        name = obs["atom"]
        hit[name] = obs["hits"]
        if not obs["formulas"]:
            yield dict(issue="observable-without-property", atom=name)
        if not obs["positions"]:
            yield dict(issue="no-real-steps", atom=name)
        elif obs["hits"] in (0, obs["positions"]):
            yield dict(issue="constant-on-recorded-positions", atom=name,
                       value=bool(obs["hits"]))
    for action in info["actions"]:
        if action["unbound"]:
            yield dict(issue="unbound-action", action=action["name"],
                       edges=action["unbound"], example=action["example_unbound"])
        uncovered = action["without_property"] - action["unbound"]
        if uncovered:
            yield dict(issue="event-without-property", action=action["name"], edges=uncovered)
    for key, req, kind, _, exposure, _ in checks:
        if exposure == 0:
            yield dict(issue="trigger-unreached", requirement=key, atom=req["trigger"])
        goal = _goal(kind, req["formula"])
        if goal is not None and not hit[goal]:
            yield dict(issue="goal-unreached", requirement=key, atom=goal)


def _suggest(graph, observations):
    """Mine local event effects and ask recovery questions about unused facts.

    Bound the vocabulary of the search while retaining *all* graph edges.
    Intersections over successor labels are exact for the selected facts.
    """
    def select(kind, limit):
        choices = [o for o in observations if o["kind"] == kind and o["hits"]
                   and (kind == "step" or o["hits"] < o["positions"])]
        choices.sort(key=lambda o: (bool(o["formulas"]), -o["hits"], o["atom"]))
        return choices[:limit]

    facts = select("state", _MAX_STATE_FACTS)
    events = select("step", _MAX_EVENTS)
    bits = {o["atom"]: 1 << i for i, o in enumerate(facts)}
    masks = [sum(bits.get(a, 0) for a in set(row["truth"])) for row in graph["rows"]]
    all_bits = (1 << len(facts)) - 1
    effects = {e["atom"]: dict(always_true=all_bits, always_false=all_bits, changed=0)
               for e in events}
    for state, row in enumerate(graph["rows"]):
        for edge in row["actions"]:
            after = masks[edge["to"]]
            for event in edge["truth"]:
                if event in effects:
                    effect = effects[event]
                    effect["always_true"] &= after
                    effect["always_false"] &= ~after
                    effect["changed"] |= masks[state] ^ after

    suggested = set()
    for event in events:
        step = event["atom"]
        effect = effects[step]
        for fact in facts:
            atom = fact["atom"]
            if event["formulas"] and fact["formulas"]:
                continue
            bit = bits[atom]
            if not effect["changed"] & bit:
                continue
            if effect["always_true"] & bit:
                post = atom
            elif effect["always_false"] & bit:
                post = ["not", atom]
            else:
                continue
            suggested.add(atom)
            yield dict(kind="ltl", trigger=step,
                       formula=["always", ["implies", step, ["next", post]]],
                       question=f"After {step}, must {atom} be {str(post == atom).lower()}?",
                       basis=dict(event_edges=event["hits"], observed_change=True))
            break
    for fact in facts:
        atom = fact["atom"]
        if not fact["formulas"] and atom not in suggested:
            yield dict(kind="recover", formula=atom,
                       question=f"Should every reachable state allow a path to {atom}?",
                       basis=dict(goal_states=fact["hits"], total_states=fact["positions"]))


def inventory(manifest_path, approved):
    """Describe only approved models. Never launch a checker or amend the manifest."""
    manifest, selected = plan(manifest_path, approved)
    requirements = [dict(r, observables=sorted(set(_leaves(r["formula"]))))
                    for r in manifest["requirements"]]
    roles = _bindings(requirements)
    axes = {axis: defaultdict(list) for axis in _AXES}
    models, candidates = [], []
    gaps = [dict(issue="no-negative-control-confirmed",
                 detail="Check external review records for an intentional failing control.")]
    for req in requirements:
        gaps.extend(dict(requirement=req["id"], **warning)
                    for warning in structural_warnings(req["formula"]))
    kinds = defaultdict(set)
    for name, spec, bounds, revision, graph, checks in selected:
        labels = {axis: spec.get(axis, name) for axis in _AXES}
        for axis, label in labels.items():
            axes[axis][label, axis not in spec].append(name)
        info = _describe(graph, roles)
        for obs in info["observables"]:
            kinds[obs["atom"]].add(obs["kind"])
        models.append(dict(id=name, **labels, revision=revision, bounds=bounds,
                           termination_mode=graph["mode"], evidence_sha256=spec["sha256"],
                           graph_sha256=fingerprint(graph), **info))
        gaps.extend(dict(model=name, **gap) for gap in _gaps(info, checks))
        for i, candidate in enumerate(_suggest(graph, info["observables"])):
            if i == _MAX_CANDIDATES:
                break
            candidates.append(dict(model=name, status="review-only", **candidate))

    for name in sorted(kinds):
        if len(kinds[name]) > 1:
            gaps.append(dict(issue="observable-kind-mismatch", atom=name))
    dimensions = {
        axis: [dict(label=label, defaulted=defaulted, models=ids)
               for (label, defaulted), ids in sorted(groups.items())]
        for axis, groups in axes.items()
    }
    dimensions["requirements"] = requirements
    return dict(schema="scout-inventory/1", component=manifest["component"],
                manifest_sha256=fingerprint(manifest), dimensions=dimensions,
                models=models, gaps=gaps, candidates=candidates,
                candidate_limits=dict(per_model=_MAX_CANDIDATES, state_facts=_MAX_STATE_FACTS,
                                      events=_MAX_EVENTS),
                scope="Only approved finite graphs and declared bindings were inspected. "
                      "Gaps are review prompts. Candidates require independent human justification. "
                      "No requirement was adopted or checked.")
