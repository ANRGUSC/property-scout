# Recording the container campaign

From the checkout root, run `python -m evaluation.real.capture NEW_DIR` with
Python 3.11+, g++ (C++17) and rustc (Rust 2021 edition). The interpreter runs
the Python wrapper and the compilers on PATH build the other two wrappers in
a temporary directory. Use a new destination for each run. The command writes
`campaign.json` last, so a failed capture can leave partial evidence without a
manifest.

Each process receives 60 blocks of 781 lines. Each line starts a fresh container
and requests its ordered contents and last removed value after one word. Words
include the empty word (wire spelling `-`) and all words of length one through
four in product order over A, B, C, T (take), X (clear). The second process
receives the entire batch in reverse order. Each pair of corresponding replies
must match byte for byte apart from line endings. This gives 140,580 histories
across three implementations and 281,160 replies including repeats.

* `histories/<id>.json` stores the first pass as a JSON array of raw
  `[contents, removed]` pairs in the word order above. Array index zero is reset.
* `<id>.json` stores the observed graph. Each distinct ordered list receives
  an ID on first appearance. For each nonempty word the state at its proper
  prefix of length one less supplies the source and the final letter supplies
  the command. Repeated source and command pairs must agree on both the target
  and the returned value. Every observed state must have all five successors.
  This checks closure under the assumption that ordered contents capture all
  state. A depth-four sample cannot exclude hidden longer-term dependencies.
* `campaign.json` gives formulas, dimensions, source revisions and graph
  digests. Graph files are canonical compact JSON with sorted object keys.
  Position atoms use one-based indexing from the front, minimum atoms describe
  the current state and removal atoms describe the actual reply. The recovery
  claim uses reachability from every state with no fairness condition.
* `provenance.json` records the capture script and wrapper source SHA-256
  digests, compiler and interpreter versions, build flags, history digests
  and pass order. Toolchain details stay outside the timestamp-free graphs.

Run `python -m unittest discover -s tests -p test_real_capture.py` for synthetic
capture checks that require no compilers.
