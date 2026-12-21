"""Original Scout for both LTL jobs, plus a finite-graph recover check.
Usage: PYTHONPATH=../legacy SR_HOME=../../stateright-frontends PATH=../../native:$PATH python -B solve.py
First invocation pauses, second resumes. Use --out NEWDIR for a clean rerun.
"""
import argparse
import hashlib
import json
import os
import time
from collections import Counter, deque
from pathlib import Path

from scout import engine


def require(ok, message):
    if not ok:
        raise ValueError(message)


def freeze(f):
    return tuple(map(freeze, f)) if isinstance(f, list) else f


def save(path, data):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w') as f:
        json.dump(data, f, indent=2)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    d = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(d)
    finally:
        os.close(d)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cases():
    for manifest in sorted((Path(__file__).resolve().parent.parent / 'inputs').glob('*/campaign.json')):
        raw = manifest.read_bytes()
        campaign = json.loads(raw)
        req = {q['id']: q for q in campaign['requirements']}
        for m in campaign['models']:
            data = (manifest.parent / m['path']).read_bytes()
            require(m['machine'] == campaign['component'] and digest(json.dumps(json.loads(data), sort_keys=True, separators=(",", ":")).encode()) == m['sha256'], 'bad input')
            graph = engine.check_graph(json.loads(data))
            require(graph['mode'] == 'Terminal', 'unsupported mode')
            identity = dict(machine=m['machine'], model=m['id'], graph_sha256=m['sha256'],
                            manifest_sha256=digest(raw), solver_sha256=digest(Path(__file__).read_bytes()))
            yield identity, graph, req


def recover(g, target):
    """Compute all shortest distances to a goal. Unmarked rows form a closed set."""
    rows = g['rows']
    require(g['atoms'][target] == 'state', 'invalid goal')
    pred = [[] for _ in rows]
    dist = [0 if target in r['truth'] else None for r in rows]
    for i, r in enumerate(rows):
        for a in r['actions']:
            pred[a['to']].append(i)
    todo = deque(i for i, d in enumerate(dist) if d == 0)
    while todo:
        v = todo.popleft()
        for p in pred[v]:
            if dist[p] is None:
                dist[p] = dist[v] + 1
                todo.append(p)
    if None not in dist:
        return dict(verdict='Verified', distance=dist)
    # check_graph establishes that every row is reachable. Exhibit a shortest prefix.
    queue = deque((s, s, []) for s in g['initial'])
    seen = set(g['initial'])
    while queue:
        start, s, prefix = queue.popleft()
        if dist[s] is None:
            return dict(verdict='Violated', distance=dist, trap=[i for i,d in enumerate(dist) if d is None],
                        trace=dict(start=start, prefix=prefix, cycle=[]))
        for k, a in enumerate(rows[s]['actions']):
            if a['to'] not in seen:
                seen.add(a['to'])
                hop = dict(slot=k, action=a['name'], to=a['to'])
                queue.append((start, a['to'], prefix + [hop]))
    raise ValueError('unreachable trap')


def validate_trace(g, q, result):
    tr = result['trace']
    s = tr['start']
    require(s in g['initial'], 'bad start')
    hops = tr['prefix'] + tr['cycle']
    positions = []
    for h in hops:
        row = g['rows'][s]['actions']
        k = h['slot']
        if k == -1:
            require(not row, 'nonterminal stutter')
            a = dict(name='', to=s, truth=[])
        else:
            require(0 <= k < len(row), 'invalid slot')
            a = row[k]
        require((a['name'], a['to']) == (h['action'], h['to']), 'bad hop')
        s = a['to']
        positions.append((a['truth'], g['rows'][s]['truth']))
    if q['id'] == 'possible':
        trap = set(result['trap'])
        require(not tr['cycle'] and s in trap, 'invalid trap prefix')
        for i in trap:
            row = g['rows'][i]
            require(q['formula'] not in row['truth'] and all(a['to'] in trap for a in row['actions']),
                    'trap reaches goal')
        return
    n = len(tr['prefix'])
    require(tr['cycle'] and s == (hops[n-1]['to'] if n else tr['start']), 'lasso not closed')
    outcome = q['formula'][1][2][1]
    if q['id'] == 'post':
        bad = any(q['trigger'] in a and outcome not in t for a,t in positions)
    else:
        bad = any(q['trigger'] in a and all(outcome[1] not in t for _,t in positions[min(i,n):])
                  for i,(a,_) in enumerate(positions))
    require(bad, 'trace does not falsify requirement')


def main():
    start = time.perf_counter()
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--replay', action='store_true', help='check saved witnesses without engine calls')
    args = parser.parse_args()
    out = args.out
    evidence = out / 'evidence'
    evidence.mkdir(parents=True, exist_ok=True)
    log = out / 'runs.json'
    runs = json.loads(log.read_text()) if log.exists() else []
    submitted, skipped, rows = [], [], []
    replayed = 0
    for identity, g, req in cases():
        name = identity['machine'] + '-' + identity['model']
        path = evidence / (name + '.json')
        if path.exists():
            item = json.loads(path.read_text())
            require(identity == item['identity'], 'stale checkpoint')
            answers = item['answers']
            skipped.append(name)
        else:
            require(not args.replay, 'missing evidence')
            require(req['possible']['kind'] == 'recover', 'expected recover')
            jobs = {key: (freeze(req[key]['formula']), ()) for key in ('post', 'progress')}
            submitted.append(name)
            raw = engine.run(g, list(jobs.values()), seconds=10)
            answers = {key: raw[job] for key, job in jobs.items()}
            answers['possible'] = recover(g, req['possible']['formula'])
        require(set(answers) == set(req), 'requirement coverage')
        for key, answer in answers.items():
            if answer['verdict'] == 'Violated':
                validate_trace(g, req[key], answer)
                replayed += 1
            rows.append(dict(machine=identity['machine'], model=identity['model'],
                             requirement=key, status=answer['verdict']))
        if not path.exists():
            save(path, dict(identity=identity, requirements=req, answers=answers))
        if not args.replay and not runs and len(submitted) == 2:
            break
    counts = Counter(r['status'] for r in rows)
    if args.replay:
        require(rows == json.loads((out / 'results.json').read_text()), 'results differ')
        print('Witnesses replayed:', replayed, counts)
        return
    if len(rows) == 60:
        save(out / 'results.json', rows)
    seen = {name for run in runs for name in run['submitted']}
    run = dict(submitted=submitted, skipped=skipped, resubmissions=len(set(submitted) & seen),
               completed=len(rows)//3, counts=counts, elapsed_seconds=time.perf_counter()-start)
    save(log, runs + [run])
    print(run)


if __name__ == '__main__':
    main()
