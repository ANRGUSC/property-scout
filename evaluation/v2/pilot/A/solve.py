"""Direct stateright/1 client for the four supplied finite-table campaigns.

Run 'python3 solve.py --pause-after 2' then 'python3 solve.py' to resume.
Use --audit to check saved evidence without sending new queries. Reproduce
engine runs in a fresh directory with --output DIR. Inputs default to ../inputs.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from collections import Counter

HERE = Path(__file__).resolve().parent
VERSION = 'stateright/1'
ENGINES = {
    'ltl': ('SCOUT_ENGINE', 'stateright-engine', 'stateright-tl'),
    'recover': ('SCOUT_UPSTREAM', 'stateright-upstream', 'stateright'),
}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, data):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf8') as f:
        json.dump(data, f, indent=2)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def binary(kind):
    var, name, _ = ENGINES[kind]
    base = Path(os.environ.get('SR_HOME', HERE/'../../stateright-frontends'))
    if os.environ.get(var):
        return Path(shutil.which(os.environ[var]) or os.environ[var]).resolve(strict=True)
    folder = 'engine' if kind == 'ltl' else 'engine-upstream'
    for path in [base/name, base/'bin'/name, base/folder/'target/release'/name,
                 Path(shutil.which(name) or ''), HERE/'../../native'/name]:
        if path.is_file():
            return path.resolve()
    raise FileNotFoundError(name)


def compile_batch(graph, requirements, kind):
    nodes, index = [], {}
    for atom, op in graph['atoms'].items():
        require(op in ('step', 'state'), atom)
        index[atom] = len(nodes)
        nodes.append(dict(op=op, name=atom, left=0, right=0))

    def formula(expr):
        if isinstance(expr, str):
            return index[expr]
        op, *args = expr
        require(len(args) == {'always':1, 'next':1, 'eventually':1, 'implies':2}[op], op)
        children = list(map(formula, args))
        nodes.append(dict(op=op, name='', left=children[0],
                          right=children[1] if len(children)==2 else 0))
        return len(nodes)-1

    queries = [dict(kind=kind, root=formula(req['formula']), fair=[]) for req in requirements]
    require(graph['mode']=='Terminal', 'mode')
    request = dict(version=VERSION, mode=graph['mode'], initial=graph['initial'],
                   limits={}, nodes=nodes, queries=queries)
    def truth(item, op):
        require(all(graph['atoms'][a] == op for a in item['truth']), 'wrong atom type')
        return sorted(index[a] for a in item['truth'])
    rows = []
    order = list(graph['initial'])
    for source in order:
        row = graph['rows'][source]
        actions = []
        for action in row['actions']:
            target = action['to']
            if target not in order:
                order.append(target)
            actions.append(dict(name=action['name'], to=target, truth=truth(action, 'step')))
        rows.append(dict(truth=truth(row,'state'), actions=actions))
    require(order==list(range(len(graph['rows']))), 'expected dense first-seen row IDs')
    return request, rows


def call(exe, request, rows):
    expansions = []
    with subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          encoding='utf8') as proc:
        timer = threading.Timer(15, proc.kill)
        timer.start()
        try:
            print(json.dumps(request), file=proc.stdin, flush=True)
            for line in proc.stdout:
                msg = json.loads(line)
                require(msg.get('version')==VERSION, 'protocol')
                if 'expand' not in msg:
                    break
                i = msg['expand']
                require(type(i) is int and 0 <= i < len(rows), 'row')
                expansions.append(i)
                print(json.dumps(rows[i]), file=proc.stdin, flush=True)
            else:
                raise RuntimeError('engine returned no report')
            proc.stdin.close()
            require(proc.wait()==0, 'engine error')
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
    return dict(expansions=expansions, report=msg)


def replay(trace, graph, req, kind):
    state = trace['start']
    require(state in graph['initial'], 'initial')
    steps = []
    for part in ('prefix', 'cycle'):
        entry = state
        for hop in trace[part]:
            actions = graph['rows'][state]['actions']
            slot = hop['slot']
            if slot == -1:
                require(not actions, 'stutter at nonterminal')
                action = dict(name='', to=state, truth=[])
            else:
                require(0 <= slot < len(actions), 'slot')
                action = actions[slot]
            require((hop['to'],hop['action'])==(action['to'],action['name']), 'hop')
            state = action['to']
            steps.append((action['truth'],graph['rows'][state]['truth']))
    require(bool(trace['cycle'])==(kind=='ltl') and state==entry, 'cycle')
    if kind=='recover':
        seen = [state]
        for i in seen:
            require(req['formula'] not in graph['rows'][i]['truth'], 'goal reachable')
            for action in graph['rows'][i]['actions']:
                if action['to'] not in seen:
                    seen.append(action['to'])
    else:
        # Check a bad occurrence on the lasso for each supplied G(trigger -> X ...) form.
        rhs = req['formula'][1][2][1]
        loop = steps[len(trace['prefix']):]
        def violates(i):
            if isinstance(rhs, str):
                return rhs not in steps[i][1]
            require(rhs[0]=='eventually','expected F')
            return all(rhs[1] not in labels for _,labels in steps[i:]+loop)
        require(any(req['trigger'] in a and violates(i) for i,(a,_) in enumerate(steps)),
                'lasso fails to refute claim')


def validate(batch, graph, reqs, kind):
    response = batch['report']
    require(response['backend']==ENGINES[kind][2] and response['version']==VERSION, 'backend')
    require(len(response['results'])==len(reqs), 'count')
    for req, result in zip(reqs, response['results']):
        verdict = result['verdict']
        trace = result.get('trace')
        if verdict=='Inconclusive':
            require(result.get('reason') and trace is None, 'missing reason')
            continue
        require(response['complete']['states']==len(graph['rows']), 'state count')
        require(set(batch['expansions'])==set(range(len(graph['rows']))), 'missing states')
        require(verdict in ('Verified','Violated') and (trace is not None)==(verdict=='Violated'),
                'verdict or missing witness')
        if trace is not None:
            replay(trace,graph,req,kind)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pause-after',type=int)
    p.add_argument('--inputs',type=Path,default=HERE/'../inputs')
    p.add_argument('--output',type=Path,default=HERE)
    p.add_argument('--audit',action='store_true')
    args = p.parse_args()
    start = time.monotonic()
    output = args.output
    (output/'evidence').mkdir(parents=True,exist_ok=True)
    engines = {k:binary(k) for k in ENGINES}
    binaries = {k:digest(exe.read_bytes()) for k,exe in engines.items()}
    submitted = reused = completed = 0
    results = []
    for file in sorted(args.inputs.glob('*/campaign.json')):
        campaign = json.loads(file.read_bytes())
        for model in campaign['models']:
            machine, mid = model['machine'], model['id']
            raw = (file.parent/model['path']).read_bytes()
            graph = json.loads(raw)
            canonical = json.dumps(graph,sort_keys=True,separators=(',', ':')).encode()
            require(digest(canonical)==model['sha256'], 'input digest mismatch')
            key = dict(machine=machine,model=mid)
            location = output/'evidence'/f'{machine}-{mid}.json'
            origin = dict(**key, descriptor=model, campaign_sha256=digest(file.read_bytes()),
                          requirements=campaign['requirements'], binaries=binaries)
            record = json.loads(location.read_bytes()) if location.exists() else dict(origin=origin, batches={})
            require(record['origin']==origin, 'stale checkpoint')
            by_id = {}
            for kind in ENGINES:
                reqs = [r for r in campaign['requirements'] if r.get('kind','ltl')==kind]
                request, rows = compile_batch(graph,reqs,kind)
                spec = dict(requirements=[r['id'] for r in reqs], request=request, rows=rows)
                previous = record['batches'].get(kind)
                if previous is None:
                    require(not args.audit, 'missing evidence')
                    with (output/'submissions.jsonl').open('a') as log:
                        print(json.dumps(dict(**key,kind=kind)),file=log,flush=True)
                        os.fsync(log.fileno())
                    submitted += 1
                    batch = dict(**spec, **call(engines[kind],request,rows))
                else:
                    require(all(previous[k]==v for k,v in spec.items()), 'checkpoint differs')
                    batch = previous
                    reused += 1
                validate(batch,graph,reqs,kind)
                if previous is None:
                    record['batches'][kind] = batch
                    save(location,record)
                for req,answer in zip(reqs,batch['report']['results']):
                    by_id[req['id']] = answer['verdict']
            results.extend(dict(**key,requirement=r['id'],status=by_id[r['id']])
                           for r in campaign['requirements'])
            completed += 1
            if completed==args.pause_after:
                break
        if completed==args.pause_after:
            break
    if not args.pause_after:
        require(completed==20 and len(results)==60,'incomplete')
        if args.audit:
            require(results==json.loads((output/'results.json').read_bytes()), 'summary mismatch')
        else:
            save(output/'results.json', results)
    submissions = (output/'submissions.jsonl').read_text().splitlines()
    info = dict(configurations=completed, submitted=submitted, reused=reused,
                repeated=len(submissions)-len(set(submissions)),
                counts=Counter(r['status'] for r in results), seconds=time.monotonic()-start)
    print(json.dumps(info))
    if not args.audit:
        with (output/'runs.jsonl').open('a') as f:
            print(json.dumps(info),file=f)

if __name__=='__main__':
    main()
