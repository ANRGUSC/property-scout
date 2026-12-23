# Extracting contract hints

From the checkout, create a small example and choose a fresh output path.

```sh
printf 'def test_stop():\n    stop()\n    assert stopped\n' > test_queue.py
printf 'After stop, eventually empty.\n' > queue.txt
python -m scout hints examples/requirements/drain.json test_queue.py queue.txt -o hints.json
```

The first candidate is `G(stop → X stopped)`. The second is
`G(stop → X F empty)`. Here “after” excludes the triggering position.
The command validates the graph but does not check the formulas. It does
not import source files or run tests.

## Recognized forms

Names must match declared graph atoms exactly. Use step atoms for events
and state atoms for predicates. Action names alone do not bind events.

| Source | Example | Proposed formula |
| --- | --- | --- |
| Python assertion | `assert not empty or stopped` | `G(¬empty ∨ stopped)` |
| Python test | `self.assertFalse(empty)` | `G ¬empty` |
| Step call immediately before assertion | `stop()` followed by `assert stopped` | `G(stop → X stopped)` |
| Function docstring for `stop` | `Requires: not stopped` | `G(stop → ¬stopped)` |
| Function docstring for `stop` | `Ensures: stopped` | `G(stop → X stopped)` |
| Text | `Always empty.` or `Never empty.` | `G empty` or `G ¬empty` |
| Text | `Before stop, not stopped.` | `G(stop → ¬stopped)` |
| Text | `After stop, immediately stopped.` | `G(stop → X stopped)` |
| Text | `After stop, eventually empty.` | `G(stop → X F empty)` |

Use UTF-8 files. For `.py`, write assertions directly in a module or
function body. Predicates accept names, parentheses, `and`, `or`, and
`not`. Both `self.assertTrue` and `self.assertFalse` take one positional
argument. Only the immediately preceding statement can supply a step
call, which must be a bare name with no arguments. Use one plain
triple-quoted function docstring without escapes for API clauses.
Each clause occupies a separate line. For `.md`, `.txt`, and `.rst`,
use one clause per line, optionally prefixed by `- ` and ending in a
period. Event clauses and API clauses allow `not` before the state name.

## Review and limits

`scout.contract_hints.report(graph, sources)` accepts a graph and paths.
The `scout-hints/1` result records the graph fingerprint, raw file SHA-256
digests, and candidates with formulas, display text, optional triggers and
source excerpts with one-based line numbers. Keep this report private if
the source contains sensitive data. The CLI accepts a gzipped graph and
writes gzip for a new output ending in `.gz`.

Review `refused` for recognized forms with unsupported syntax, ambiguous
timing or mismatched names. Other text and test idioms are ignored.
Invalid Python syntax aborts extraction. The parser does not resolve
bindings, determine reachability, understand Markdown context or infer
test setup. A local assertion may apply only to one fixture. Generalizing
it to all states or every occurrence of a step can be wrong. Confirm
scope, timing, observer meanings and intent before adopting any candidate.
