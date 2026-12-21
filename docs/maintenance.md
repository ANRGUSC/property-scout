# Install, diagnose and recover Property Scout

Property Scout 2.2.0 supports Python 3.11 or newer.
The portable checker uses the Python standard library. From a checkout, build
the source distribution and its wheel, then install the wheel in a fresh
environment. These shell examples use POSIX paths.

```sh
python -m venv build/tools
build/tools/bin/python -m pip install build twine
build/tools/bin/python -m build
build/tools/bin/python -m twine check --strict dist/*
python -m venv .venv
.venv/bin/python -m pip install --no-index dist/property_scout-2.2.0-py3-none-any.whl
.venv/bin/python -m pip check
. .venv/bin/activate
property-scout doctor
```

On Windows, use the executables in each environment's `Scripts` directory.
The distribution workflow tests clean installs outside the checkout on Linux,
macOS and Windows, including migration from the CLI at commit
`2ac67c9e5fae06c3ebf16d131f1372cbd843532d`.

## Upgrading from 2.1.0

Back up your database before upgrading. The existing portable requirements
workflow retains its command meanings. The distribution test builds the wheel,
resumes a 2.1.0 checkpoint, and checks the old run history after migration.
The pinned native engine is still Frontends v0.4.0.

## Upgrading from 2.0.0

Back up the database first. The schema and the portable checker are unchanged.
The new native tools use Stateright Frontends v0.4.0. Finish any active
native or dual batch with the original binaries before switching, or start
a fresh batch after the switch. Keep the original evidence for review.
The existing `history DATABASE` command is unchanged.

## Upgrading from rc1 or rc2

The portable checker changed after each release candidate. Before upgrading, back up the project
and finish any active portable or dual batch with its original wheel and
native binaries. An interrupted batch pins checker identities and refuses
to mix versions. To rerun with 2.1.0, keep the old records, choose a fresh
batch name and explicitly select the models to check.

## Run the bundled example offline

The wheel contains the queue models, campaign, charter, contract and Python
model generator. Use a new directory and a new database filename.

```sh
property-scout example queue
property-scout init queue.db queue/campaign.json --model drain --model stalled
property-scout batch queue.db --name first --budget 2
property-scout charter queue.db queue/charter.json
property-scout report queue.db -o latest.html
```

Four of the six charter targets have current evidence. One raw violation
comes from the intentionally stalled worker. Two API replay targets are
missing. All six targets still need review. The HTML report shows the latest
individual batch run.

## Read a health report

```sh
property-scout doctor
property-scout doctor queue.db
property-scout doctor queue.db --require-native
```

All three commands check the installed assets and run positive and negative
LTL and recovery queries with the portable checker. JSON includes the package,
Python and SQLite versions, checker digests and which backends were tested.
A missing native checker is reported without failing a portable installation.
Use `--require-native` to execute the same checks with both native binaries.
Set `SR_HOME` to the trusted Frontends checkout and `SCOUT_ENGINE` and
`SCOUT_UPSTREAM` to the corresponding executables first. Projects containing
Frontends evidence packets also need its validator for full replay.

With a database, doctor opens a read-only transaction, checks SQLite integrity,
foreign keys, schema, stored content digests and batch checkpoints, remounts
each frozen version, replays recorded violations and recomputes both audits,
repeat agreement and gates. A healthy database may contain violated claims or
inconclusive decisions. Health does not certify source fidelity, reviewer
identity or positive verdicts. Doctor never grants an approval. A detected
problem exits with code 2 and a diagnostic on standard error.

## Upgrade a schema-1 project and rehearse recovery

The database version is independent of the application version. The core
schema remains at SQLite `user_version=1`. Existing revisions, evidence,
reviews, timestamps and run IDs retain their values. Starting the first
batch adds two tables in the same transaction as its frozen plan. No bulk
conversion is needed. Unknown core versions and incompatible table layouts
fail the maintenance checks.

1. Keep the original file and environment. For a cutover, stop writers before
   the last backup so that no later committed run is left behind.
2. From the new environment, back up the original. Save the JSON receipt in a
   trusted location separate from the snapshot.
3. Restore to a **new** filename and check the digest from the receipt.
4. Run doctor and compare the history and any critical run exports with the
   originals. Point future commands at the verified copy. Keep the original
   available for rollback.

```sh
property-scout backup queue.db queue-backup.db > receipt.json
digest=$(python -c 'import json, sys; print(json.load(sys.stdin)["sha256"])' < receipt.json)
property-scout restore queue-backup.db queue-v2.db --sha256 "$digest"
property-scout doctor queue-v2.db
property-scout history queue-v2.db
property-scout export queue-v2.db --run-id 1
```

For a project with a partially completed batch, inspect its handoff and resume
with the original checker builds and model revision. For example, a batch
named `night` can continue with these commands.

```sh
property-scout handoff queue-v2.db --name night
property-scout resume queue-v2.db --name night
```

If recovery fails, preserve the files and receipt. Restore a known good
snapshot to another fresh path. A rollback to the original database excludes
any work committed after cutover. Back up the newer database before switching
back. Keep source code, external reports, checker builds and Frontends
checkouts separately for reproducibility.

## What a snapshot contains

- Backup uses the SQLite online backup API to capture a consistent committed
  snapshot, including committed WAL changes, every table and partial batch
  progress. Uncommitted changes stay out. For live projects always use backup.
  Copying the main file alone can lose committed changes.
- Both commands check storage integrity, content digests, evidence links and
  checkpoint consistency before publication. Restore accepts a standalone
  snapshot and preserves its bytes. Supply `--sha256` to detect a different
  snapshot. Use doctor for complete evidence replay before relying on a copy.
- Choose an existing private destination directory on a filesystem supporting
  hard links. Each command stages and verifies a private copy there, then
  links it into place without replacing an existing file. Existing SQLite
  sidecars also block publication. A forced process kill can leave temporary
  files. Reserve free space for a full copy and for WAL growth during backup.
- Treat database files, snapshots and receipts as sensitive. They can include
  evidence, traces and human reviews. They are unencrypted. Checksums detect
  changes relative to a trusted receipt. Only open files from trusted sources.
