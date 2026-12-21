"""Command line for the finite control benchmark."""

import argparse
import json
from pathlib import Path

from . import fixtures, suite
from .measure import measure


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in [
        ("export", "Write exercises without answer keys"),
        ("charters", "Write separate evaluator charters WITH answer keys"),
    ]:
        command = commands.add_parser(name, help=description)
        command.add_argument("destination", type=Path, help="New directory")
        command.add_argument("--split", choices=("dev", "heldout", "all"), default="all")
    run = commands.add_parser("run", help="Check the frozen exercises")
    run.add_argument("--split", choices=("dev", "heldout", "all"), default="all")
    run.add_argument("--native", action="store_true", help="Also run direct Frontends and dual campaigns")
    run.add_argument("--evidence", type=Path, help="Retain inputs and raw results in a new directory")
    run.add_argument("-o", "--output", type=Path, help="New summary file (default stdout)")
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            suite.verify()
            fixtures.export(args.destination, args.split)
        elif args.command == "charters":
            suite.charters(args.destination, args.split)
        else:
            report = measure(args.split, args.native, args.evidence)
            data = json.dumps(report, indent=2, sort_keys=True)
            if args.output:
                with args.output.open("x", encoding="utf-8") as target:
                    print(data, file=target)
            else:
                print(data)
            return 0 if report["passed"] else 1
    except (ValueError, RuntimeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
