"""Construct LTL at the level of intervals. A string is an observed atom.
A tuple contains the operator and its operands. No text is evaluated as code.
"""

from dataclasses import dataclass


def N(p):
    return ("not", p)


def G(p):
    return ("always", p)


def F(p):
    return ("eventually", p)


def X(p):
    return ("next", p)


def A(p, q):
    return ("and", p, q)


def O(p, q):
    return ("or", p, q)


def I(p, q):
    return ("implies", p, q)


def U(p, q):
    return ("until", p, q)


def W(p, q):
    return ("weak_until", p, q)


SYMBOLS = dict(
    always="G",
    eventually="F",
    next="X",
    until="U",
    weak_until="W",
    implies="→",
    **{"not": "¬", "and": "∧", "or": "∨"},
)


def render(p):
    if isinstance(p, str):
        return p if p.isidentifier() else "[" + p + "]"
    op, *args = p
    if len(args) == 1:
        return SYMBOLS[op] + " " + render(args[0])
    return "(" + render(args[0]) + " " + SYMBOLS[op] + " " + render(args[1]) + ")"


SCOPES = {"global": 0, "before": 1, "after": 1, "between": 2, "after-until": 2}
ARITY = dict(
    absence=1,
    universality=1,
    existence=1,
    bounded=1,
    precedence=2,
    response=2,
    precedence21=3,
    precedence12=3,
    response12=3,
    response21=3,
    constrained=3,
    constrained12=4,
    exclusion=2,
    guard=2,
    stability=1,
    recurrence=1,
    stabilization=1,
)


@dataclass(frozen=True)
class Query:
    family: str
    args: tuple
    scope: str = "global"
    bounds: tuple = ()
    limit: int = 1

    def __post_init__(self):
        if (
            len(self.args) != ARITY[self.family]
            or len(self.bounds) != SCOPES[self.scope]
        ):
            raise ValueError("wrong property or scope arity")
        if (
            self.family in ("stabilization", "recurrence", "stability")
            and self.scope != "global"
        ):
            raise ValueError("global extensions only")
        if not 1 <= self.limit <= 8:
            raise ValueError("unsupported bound")
        if self.family != "bounded" and self.limit != 1:
            raise ValueError("unused limit")

    @property
    def progress(self):
        return self.family in (
            "response",
            "response12",
            "response21",
            "constrained",
            "constrained12",
            "existence",
            "stabilization",
            "recurrence",
        )

    def compile(self, kinds):
        # At position i: state s_i and real edge a_i (if any). State boundaries
        # include their opening position. An event opener starts at i+1.
        for x in self.args + self.bounds:
            if x not in kinds:
                raise ValueError("unknown observation " + x)
        f = self.family
        r = (
            self.bounds[-1]
            if self.scope in ("before", "between", "after-until")
            else None
        )
        q = (
            self.bounds[0]
            if self.scope in ("after", "between", "after-until")
            else None
        )

        def here(b):
            return b if r is None else A(N(r), b)

        def stop(b):
            return b if r is None else O(r, b)

        def every(b):
            return G(b) if r is None else W(b, r)

        def some(b):
            return F(b) if r is None else U(N(r), here(b))

        def seek(b, forbid):
            return U(here(N(forbid)), here(b))

        def wrap(b):
            if self.scope == "global":
                return b
            if self.scope == "before":
                return I(F(r), b)
            if q is not None and kinds[q] == "step":
                b = X(b)
            if self.scope == "after":
                return W(N(q), A(q, b))
            gate = A(q, N(r))
            if self.scope == "between":
                gate = A(gate, F(r))
            return G(I(gate, b))

        # Return a property, a path condition demonstrating exercise, and an
        # optional stricter exercise condition for genuinely delayed service.
        p, *tail = self.args
        s, t, z = (tail + [None] * 3)[:3]
        trigger = None
        delay = None
        if f == "absence":
            body = every(N(p))
        elif f == "universality":
            body = every(p)
        elif f == "existence":
            body = some(p)
        elif f == "bounded":
            # Count contiguous state runs, but count every real step occurrence.
            def at_most(n):
                if not n:
                    return every(N(p))
                rest = at_most(n - 1)
                more = X(rest) if kinds[p] == "step" else W(p, stop(A(N(p), rest)))
                return W(N(p), stop(A(p, more)))

            body = at_most(self.limit)
            trigger = p
        elif f == "exclusion":
            body = every(N(A(p, s)))
            trigger = O(p, s)
        elif f == "guard":
            body = every(I(p, s))
            trigger = p
        elif f == "precedence":
            body = W(N(s), stop(p))
            trigger = s
        elif f == "response":
            body = every(I(p, some(s)))
            trigger = p
            delay = A(p, N(s))
        elif f == "precedence21":
            body = W(N(t), stop(A(A(p, N(t)), X(W(N(t), stop(s))))))
            trigger = t
        elif f == "precedence12":
            pair = A(s, X(some(t)))
            body = W(N(pair), stop(p))
            trigger = pair
        elif f == "response12":
            body = every(I(p, some(A(s, X(some(t))))))
            trigger = p
        elif f == "response21":
            # Each stimulus p with a later s needs a t at/after that first s.
            pair = X(some(s))
            body = every(I(A(p, pair), X(some(A(s, some(t))))))
            trigger = A(p, pair)
        elif f == "constrained":
            body = every(I(p, seek(s, t)))
            trigger = p
            delay = A(p, N(s))
        elif f == "constrained12":
            body = every(I(p, some(A(A(s, N(z)), X(seek(t, z))))))
            trigger = p
        elif f == "stability":
            body = G(I(p, X(G(p))))
            trigger = p
        elif f == "recurrence":
            body = G(F(p))
        elif f == "stabilization":
            body = F(G(p))
        else:
            raise ValueError(f)

        # Failure of "every in-scope position lacks a trigger" is an exact
        # activation witness on the same path, including any required closing.
        # Nonconditional claims need a nonempty interval only.
        def activated(a):
            return N(wrap(every(N(a) if a is not None else A(p, N(p)))))

        return (
            wrap(body),
            activated(trigger),
            activated(delay) if delay is not None else None,
        )
