# Campaign 2.3 study design

Freeze this plan before observing ranked candidates. Evaluate five local implementations
under bounded public API histories. Use SQLite nested savepoints, AnyIO memory
object streams, h11 HTTP cycle reuse, websockets connection closure and asyncio
queue completion. No network service is involved. Record interpreter, library
versions, operation bounds and input fingerprints. Record adapters and assumptions
as shared work. Results apply to the explored scenarios only.

## Quality

A separate evaluator writes reference obligations from API contracts before
seeing the ranked output. Use the same observable vocabulary in both arms.
For each case inspect the first ten suggestions, or all if fewer. No replacement
for rejected or duplicate rows. Credit a distinct reference once per case,
only for a semantic match with exercised antecedent. Report precision at
the observed cutoff and reference recall, plus case-level misses. A second
configuration tests transfer. Report counterexamples to candidates as such.
Do not infer defects in the library. Keep the reference set fixed through scoring.
The evaluator is a separate AI agent. No independent human decisions are implied.

## Work

Compare manual authoring of executable obligations with selection from the
ranked list and manual completion of missing obligations. Charge all ten
reviews including rejects. Report elapsed agent time separately from machine
runtime and counts of formulas requiring manual entry. Where feasible, time
the same agent across both tasks and record order and any reuse. Report shared
capture work separately. Document any difference in scope before computing
a delta. An avoided formula is an editing unit, not a person-minute.
No human labor savings can be inferred without timed human sessions.

Keep failed trials and zero-coverage cases. Freeze candidate generation
before inspecting evaluation scores. Any subsequent tuning is exploratory.
