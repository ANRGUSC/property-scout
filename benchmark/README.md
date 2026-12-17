# From records to requirements

[Research note (PDF)](report.pdf) · [Download the offline dashboard](https://raw.githubusercontent.com/ANRGUSC/property-scout/cve-benchmark/benchmark/dashboard.html) · [Register](records.csv) · [Annotations](annotations.csv) · [Results](results.json) · [CI](https://github.com/ANRGUSC/property-scout/actions/workflows/cve-benchmark.yml?query=branch%3Acve-benchmark)

A retrospective study of **1,000 published CVE IDs** linked to historical maintainer records. Save the dashboard as HTML and open it locally. The register distinguishes publication evidence from a formally verified requirement. No affected programs are built or executed.

| Evidence | Development through 2020 | Evaluation 2021–25 | Total |
|---|---:|---:|---:|
| Published records with a fix reference or fixed release | 650 | 350 | 1,000 |
| Distinct repair commits with interpreted obligations | 50 Django | 50 curl | 100 |
| Selected test file changed with the repair | 47 | 11 | 58 |
| Added named Python test method observed in that change | 28 | 2 | 30 |
| Finite policy or history label | 7 | 8 | 15 |
| Validated bindings to historical implementations | 0 | 0 | 0 |

Seven of the fifteen finite candidates also have a test link. This intersection is a measure of available documentation. The test-file rule favors Python suites. Missing paths mean that the selected change had no file matching the rule. They say nothing about the existence of tests elsewhere. A selected path can contain supporting tests or unrelated changes. No before/after test result has been verified here.

## Replay from the repository root

Use Linux and Python 3.11 or newer. The primary replay uses the standard library and imports the repository's own Scout modules. It is offline and requires no accounts.

```bash
python3 -m unittest discover -s benchmark -v
python3 -m benchmark.study --check
python3 -m benchmark.study --profile
python3 -m benchmark.study --write
python3 -m pip install reportlab==4.4.10
python3 -m benchmark.report
```

The check validates frozen hashes, replays the document baselines and Scout word controls, recomputes the earlier study from its per-change ranks and byte-compares results and HTML. Write mode regenerates both outputs. The report reads the archived [cost measurement](cost.json). Profiling runs 31 in-process replays and reports the median, nearest-rank p95 and Linux process peak RSS. It excludes imports from timing, network collection, human effort, rendering, native checkers and model tokens. RSS includes interpreter startup. Timing is illustrative and is never a CI threshold.

For the separate native print-job checks, follow the [workflow](../.github/workflows/cve-benchmark.yml) to build the pinned Stateright Frontends engine. With SR_HOME and SCOUT_ENGINE set as in that file, run the following commands.

```bash
python3 -m benchmark.calibration
elan run leanprover/lean4:v4.36.0 lean -DwarningAsError=true benchmark/PrintJob.lean
```

### Provenance and collection

The [source revisions](pins.json) identify the CVE List and the Django, curl, Mozilla and Jenkins archives. [Checksums](lock.json) protect the frozen inputs against accidental drift. The release dates of the archives need not equal CVE publication dates. A repair is evidence of a historical fix in at least one line of development. It makes no claim about every version, duplicate root causes or current exposure.

* Django supplied its first listed repair per entry for IDs from 2010–20. curl supplied a fixed-in commit in a maintainer advisory from its 2021–25 frame. Records required PUBLISHED status, English text, a project mention and an eligible publication date. The newest 50 different commit IDs per project were retained in descending timestamp and ID order. Candidate counts were 75 and 78 before filtering.
* Mozilla contributed 600 of 635 eligible entries from 2016–20 advisory files listing a Firefox fix first. Jenkins contributed 300 of 376 from 2021–25 issue blocks with a numeric fixed plugin release. The first listed ID per Jenkins block was used. Repeated IDs use the first document in path order. Selection within each archive uses ascending SHA-256 of the literal ID. These 900 are release-only rows. There are no inferred requirements for this tier.
* Publication date uses the date prefix of cveMetadata.datePublished. The optional CWE field is the first CWE number recognized in the assigning authority's problemTypes. Only 62 records had a match. Enrichment providers were excluded. Treat blank fields as unknown.
* The initial extraction used GitHub's file and commit APIs. Matching test paths under tests/ included files with Python test names, selected legacy test modules and numbered curl fixtures. One matching path was retained, preferring a file with a test method added on a single line. Symbol references are evidence pointers. The study does not infer test intent from a filename.
* The annotation sheet is a separate, AI-assisted interpretation of maintainer descriptions and public records. Neither the paraphrases nor their primary labels were independently adjudicated. The same annotator saw both splits. Even different publishers can rely on a common underlying report. This snapshot is for reproducible comparisons, with no claim of preregistration or absence of model memorization.

To audit the raw sources, place Git archives under a common directory using the exact owner/repository paths below. They need the objects in pins.json, the selected commits and their parents. The curl repair repository needs full history for abbreviated SHA resolution. Git working trees are unnecessary. The CVE archive can be large. Most users only need the offline replay.

```text
CVEProject/cvelistV5
django/django
curl/curl-www
curl/curl
mozilla/foundation-security-advisories
jenkins-infra/jenkins.io
```

```bash
python3 -m benchmark.harvest /archives /tmp/frame.csv
python3 -m benchmark.corpus /archives /tmp/records.csv
cmp benchmark/records.csv /tmp/records.csv
```

Harvest enumerates maintainer records, filters publication metadata and compares a new candidate frame with the six frozen provenance columns. Corpus rebuilds metadata for the fixed manifest and checks cited test paths and symbols against Git. Both commands fail if required objects are absent. The connector-based collection and offline checks ran in this study. End-to-end reconstruction with six full local archives has not been run. The archive commands do not generate or independently validate the human-readable judgments.

### Formalization rubric

Each entry gets one primary domain. The choice is about what semantics a reader would have to supply to interpret the requirement. A case may fit multiple domains.

| Code | Requirement | Scout and Stateright-TL assessment | Lean modeling prerequisite |
|---|---|---|---|
| F | Finite policy | Potential finite state/action interpretation | State and action semantics |
| H | History or progress | Conditional on a finite lifetime and scheduling interpretation | Transition system and temporal assumptions |
| D | Data interpretation | Value semantics outside the template language | Reference functions or data refinement |
| Q | Resource cost | Fixed caps differ from general resource bounds | Explicit cost and workload model |
| M | Memory | Needs an independent memory model | Storage semantics and ownership |
| E | Environment | Needs an external contract | Model of the external platform or service |
| R | Relational or statistical | Multiple executions or distributions exceed a single-trace template | Relations on traces or a probability space |

The first two labels are a provisional fit judgment. The other five require additional semantics. A formal statement in Lean may exist even when no translation or proof is available. No archived program is connected to a Lean statement in this release.

| Evaluation stage | Historical evidence | Reason for missing rate |
|---|---|---|
| Observation | 0 validated bindings | Documentation does not define executable predicates |
| Modeling | 0 validated models | No independently reviewed transition system |
| Expressiveness | 15 conditional candidates, 85 need richer semantics | The labels do not certify representability |
| Generation | Unmeasured | No validated target formulas |
| Ranking | Unmeasured | No validated candidate relevance judgments |
| Verification | 0 historical proofs | No verified translation or negative-control set |

These are overlapping limitations. Never sum them into a count of misses. The JSON stores undefined rates as null.

### Separate measurements

**Document classification.** On 50 evaluation paraphrases, development frequency scored 17 at rank one and 30 by rank three. Maximum token-set overlap scored 21 and 35. MRR at three was 0.44 and 0.54. The score measures agreement with a single annotator. Both baselines saw the same development labels. There were no exact phrase matches across splits. Eleven evaluation cases have a memory label absent from development. Project and date effects are inseparable.

**Neutral print job.** Four targets ranked 1, 2, 3 and 10 in Scout's 113 initial proposals. Stateright-TL verified each good chain and returned a violation for each altered chain. Two exact targets survived in the first 30 contrast-ranked candidates, at 5 and 27. The other two were absent from that shortlist. Four Lean theorems for an abstract job checked without axioms. The print guard follows from the definition of printing. None of this proves equivalence between the encodings. See the [native logs](https://github.com/ANRGUSC/property-scout/actions/runs/49919753958/job/153854900785) and [Lean logs](https://github.com/ANRGUSC/property-scout/actions/runs/49919753958/job/153854899556).

**Prior independent-agent experiment.** The [earlier study](../evaluation/README.md) used three other projects, 18 planted edits and three equivalent rewrites. Ten checks per system yielded 18, 18 and 8 covered changes for the direct-agent, assisted-agent and automatic arms. No arm signaled on the three rewrites. One driver error counted as an automatic miss. The study did not match wall time or token budgets. Those numbers are excluded from CVE results.

### Independent document baseline protocol

The independent LLM arm remains open. Use an isolated participant without access to the repository, annotated CSV or prior responses. Provide only the following packet and instruction. No code, project identifiers, test names or external browsing are needed.

```bash
python3 -m benchmark.study --packet > /tmp/packet.json
python3 -m benchmark.study --score /tmp/submission.json
```

> For each phrase choose the three most plausible domains in order from the provided codebook. Return JSON keyed by the supplied opaque IDs with three different code letters per ID. Omit explanations.

Run each participant once with at most 8,192 input tokens, 2,048 output tokens and 300 seconds. Use the same packet and instruction, record the model version and anonymized runner, and preserve the prompt digest. The runner wraps the returned object in a JSON record with fields `model`, `runner`, `prompt_sha256`, `input_tokens`, `output_tokens`, `seconds` and `predictions`. The scorer checks shape, completeness and reported cost ceilings. It cannot certify independence, token accounting or prior exposure. Compare paired cases and publish exclusions. There are no new independent submissions in this release.

### Sources and attribution

The [CVE List](https://github.com/CVEProject/cvelistV5) is maintained by the CVE Program. See the [CVE terms of use](https://www.cve.org/Legal/TermsOfUse). This repository distributes identifiers, selected factual metadata, project links and original annotations. It does not redistribute complete CVE records. The [dashboard](dashboard.html) constructs pinned links to original sources. Temporal specification terminology follows [Dwyer, Avrunin and Corbett](https://doi.org/10.1145/302405.302672) and the [Scout semantics guide](../docs/method.md).

## Driver coverage audit

The earlier CLI recognized only specific Go and Rust interfaces. The [six additional drivers](../docs/finite-machines.md) cover a restricted class of self-contained finite state machines. The following counts apply to different inputs and answer different questions.

| Question | Django | curl | All detailed records |
|---|---:|---:|---:|
| Had a Rust source or Go module file in the pinned repair tree | 0/50 | 0/50 | 0/100 |
| Had a primary-language file with a new adapter for that language | 50/50 | 50/50 | 100/100 |
| Produced a driver from the supplied record alone | 0/50 | 0/50 | 0/100 |
| Historical implementations checked | 0 | 0 | 0 |
| Share of historical implementations with a matching interface | Unknown | Unknown | Unknown |

The data include historical references and inferred obligations. They contain no executable models. Passing record JSON to the planner is an input availability check. A metadata record alone cannot establish the signature of the transition function or the initial state. The same limitation applies to all 15 provisional finite candidates. The filename counts tell us only that the language barrier has changed. Implementation coverage and vulnerability detection rates remain unmeasured.

The [frozen counts](language_counts.csv) come from the complete recursive Git trees at the 100 repair SHAs in [records.csv](records.csv). The counts cover 467,382 regular file entries across snapshots, with shared files counted once per snapshot. The project languages are Python (.py) for Django and C (.c) for curl. Symlinks and submodules are excluded. The default [audit](availability.py) consumes those counts and the original metadata. It does not fetch or execute any subject project. To regenerate counts from existing filename manifests, use --manifests with a directory of newline-delimited regular-file lists, one per commit, named by its full SHA.

```bash
python3 -m benchmark.study --check
python3 -m benchmark.availability --cli --check
```

The first command replays the frozen study. The second checks all 100 detailed packets with the same read-only planner used by the CLI and reproduces [availability.json](availability.json). Unknown rates are null.

**Separate positive controls.** In the [native SDK run](https://github.com/ANRGUSC/property-scout/actions/runs/49954472400/job/153974144639), six implementations of one print job produced an identical three-state graph. For each language the checker evaluated 187 candidate properties with zero inconclusive outcomes. The generated SDK driver independently rechecked 13 temporal verdicts and three reachability queries against the exported table. The C and Python comparison runs each flagged two of ten shortlisted checks when the transition was deliberately changed. The cross-language suite also exercises a behavior-preserving edit. These controls measure the integration on a known finite model, with no implication for the historical cases.
