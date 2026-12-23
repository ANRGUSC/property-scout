"""Bounded public API observations. No reference data enters capture."""

from collections import ChainMap, Counter
from configparser import ConfigParser, DuplicateSectionError, NoSectionError
from contextlib import ExitStack, contextmanager
from decimal import Context, DivisionByZero, Inexact, InvalidOperation, Rounded
from email.message import EmailMessage
from graphlib import TopologicalSorter
from heapq import heappop, heappush, heapreplace
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import Element

from evaluation.v23.capture import capture

CASES = {}


def facts(**conditions):
    return [key for key, value in conditions.items() if value]


def case(*operations, depth=4):
    def register(factory):
        def build(index):
            if index not in range(3):
                raise ValueError("configuration must be 0, 1 or 2")

            def replay(path):
                with ExitStack() as cleanup:
                    observe, perform = factory(index, cleanup)
                    initial = observe()
                    history = []
                    for operation in path:
                        outcome = perform(operation)
                        history.append(([operation, outcome], observe()))
                    return initial, history

            return capture(operations, depth, replay)

        CASES[factory.__name__] = build
        return factory

    return register


@case("increment", "subtract", "normalize", "erase")
def counter(i, cleanup):
    counts = Counter(x=i - 1)

    def observe():
        return facts(stored="x" in counts, positive=counts["x"] > 0,
                     negative=counts["x"] < 0, zero=counts["x"] == 0)

    def perform(op):
        nonlocal counts
        if op == "increment":
            counts.update("x")
        elif op == "subtract":
            counts.subtract("x")
        elif op == "normalize":
            counts = +counts
        else:
            return "missing" if counts.pop("x", None) is None else "popped"
        return "completed"

    return observe, perform


@case("add", "remove", "write", "delete")
def config(i, cleanup):
    parser = ConfigParser()
    if i:
        parser.add_section("app")
    if i == 2:
        parser.set("app", "color", "blue")

    def observe():
        return facts(section=parser.has_section("app"),
                     option=parser.has_option("app", "color"))

    def perform(op):
        try:
            if op == "add":
                parser.add_section("app")
            elif op == "remove":
                return "removed" if parser.remove_section("app") else "missing"
            elif op == "write":
                parser.set("app", "color", "red")
            else:
                return "deleted" if parser.remove_option("app", "color") else "unset"
        except DuplicateSectionError:
            return "duplicate"
        except NoSectionError:
            return "no_section"
        return "accepted"

    return observe, perform


@case("title", "untitle", "compose", "clear_content")
def mail(i, cleanup):
    message = EmailMessage()
    if i == 1:
        message["Subject"] = "Initial"
    if i == 2:
        message.set_content("Initial")

    def observe():
        return facts(subject="Subject" in message, payload=bool(message.get_payload()),
                     media_type="Content-Type" in message,
                     mime="MIME-Version" in message)

    def perform(op):
        if op == "title":
            try:
                message["Subject"] = "News"
            except ValueError:
                return "duplicate"
            return "titled"
        if op == "untitle":
            del message["Subject"]
        elif op == "compose":
            message.set_content("Hello")
        else:
            message.clear_content()
        return "completed"

    return observe, perform


@case("poll", "finish", depth=8)
def dependency(i, cleanup):
    sorter = TopologicalSorter({"sink": tuple(range(i + 1))})
    sorter.prepare()
    pending = []

    def observe():
        return facts(active=sorter.is_active(), issued=pending,
                     sink_issued="sink" in pending)

    def perform(op):
        if op == "poll":
            ready = sorter.get_ready()
            pending.extend(ready)
            if not ready:
                return "idle"
            return "sink_ready" if "sink" in ready else "roots_ready"
        if not pending:
            try:
                sorter.done("sink")
            except ValueError:
                return "rejected"
            raise AssertionError("unissued node completed")
        sorter.done(pending.pop())
        return "advanced" if sorter.is_active() else "finished"

    return observe, perform


@case("mkdir", "touch", "unlink", "rmdir")
def filesystem(i, cleanup):
    path = Path(cleanup.enter_context(TemporaryDirectory())) / "entry"
    if i == 1:
        path.touch()
    if i == 2:
        path.mkdir()

    def observe():
        return facts(exists=path.exists(), regular=path.is_file(), directory=path.is_dir())

    def perform(op):
        try:
            getattr(path, op)()
        except FileExistsError:
            return "occupied"
        except FileNotFoundError:
            return "missing"
        except IsADirectoryError:
            return "is_directory"
        except NotADirectoryError:
            return "not_directory"
        return op + "_ok"

    return observe, perform


@case("third", "zero_divisor", "undefined", "clear", "quarter", "eighth", depth=3)
def decimal(i, cleanup):
    ctx = Context(prec=i + 1, traps=[])
    operands = {"third": (1, 3), "zero_divisor": (1, 0),
                "undefined": (0, 0), "quarter": (1, 4), "eighth": (1, 8)}

    def observe():
        return facts(inexact=ctx.flags[Inexact], rounded=ctx.flags[Rounded],
                     division_error=ctx.flags[DivisionByZero],
                     invalid=ctx.flags[InvalidOperation])

    def perform(op):
        if op == "clear":
            ctx.clear_flags()
            return "cleared"
        result = ctx.divide(*operands[op])
        if result.is_nan():
            return "nan"
        return "infinite" if result.is_infinite() else "finite"

    return observe, perform


@case("assign", "delete", "lookup", "flush", "toggle_parent", depth=3)
def chainmap(i, cleanup):
    mapping = ChainMap({"x": 2} if i == 2 else {}, {"x": 1} if i else {})

    def observe():
        return facts(local="x" in mapping.maps[0], visible="x" in mapping,
                     inherited=mapping.get("x") == 1)

    def perform(op):
        if op == "assign":
            mapping["x"] = 2
        elif op == "delete":
            try:
                del mapping["x"]
            except KeyError:
                return "delete_error"
            return "deleted"
        elif op == "toggle_parent":
            if "x" in mapping.parents:
                del mapping.parents["x"]
            else:
                mapping.parents["x"] = 1
        elif op == "lookup":
            try:
                return "fallback" if mapping["x"] == 1 else "override"
            except KeyError:
                return "lookup_error"
        else:
            mapping.clear()
        return "completed"

    return observe, perform


@case("push_low", "push_high", "pop", "replace")
def heap(i, cleanup):
    items = [-1, 1][:i]

    def observe():
        return facts(nonempty=items, low_first=items and items[0] < 0,
                     multiple=len(items) > 1, high_present=1 in items)

    def perform(op):
        if op.startswith("push"):
            heappush(items, -1 if op == "push_low" else 1)
            return "inserted"
        try:
            removed = heappop(items) if op == "pop" else heapreplace(items, 1)
        except IndexError:
            return "underflow"
        return "removed_low" if removed < 0 else "removed_high"

    return observe, perform


@case("append", "remove", "label", "clear")
def element(i, cleanup):
    root = Element("root")
    child = Element("item")
    for _ in range(i):
        root.append(child)

    def observe():
        return facts(has_child=root.find("item") is not None, repeated=len(root) > 1,
                     labeled=root.get("name") is not None)

    def perform(op):
        if op == "append":
            root.append(child)
        elif op == "remove":
            try:
                root.remove(child)
            except ValueError:
                return "missing"
            return "removed"
        elif op == "label":
            root.set("name", "group")
        else:
            root.clear()
        return "completed"

    return observe, perform


@case("enter_red", "enter_blue", "arm", "close")
def exits(i, cleanup):
    stack = ExitStack()
    live = Counter()

    @contextmanager
    def resource(color):
        live[color] += 1
        try:
            yield
        finally:
            live[color] -= 1

    def fail():
        raise RuntimeError("callback")

    def close():
        try:
            stack.close()
        except RuntimeError:
            return "close_error"
        return "closed"

    cleanup.callback(close)
    for color in ("red", "blue")[:i]:
        stack.enter_context(resource(color))

    def observe():
        return facts(red_live=live["red"], blue_live=live["blue"],
                     multiple=live.total() > 1)

    def perform(op):
        if op == "close":
            return close()
        if op == "arm":
            stack.callback(fail)
            return "registered"
        stack.enter_context(resource(op.removeprefix("enter_")))
        return "entered"

    return observe, perform
