"""Model a state by its exact external input prefix and replay it on RawNode."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from functools import lru_cache

here = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(os.environ['SR_HOME']) / 'python'))
import stateright as sr

claims = {
    'quorum': 'Every commit index has durable coverage on a majority',
    'apply': 'Application delivery equals the committed prefix exactly once',
    'partition': 'The write commits precisely on the leader component if it has a majority',
    'heal': 'All replicas apply through the write by the third healed tick',
    'restore': 'Boot restores the persisted hard state',
    'log': 'Every new log entry belongs to the term-two no-op and write sequence',
    'votes': 'A leader has durable votes from a majority in its term',
    'match': 'Leader match indexes never exceed the corresponding durable log ends',
    'campaign': 'The campaign establishes the selected leader cluster-wide',
    'execution': 'Each scheduled operation completes and drains within 1000 rounds',
}
nodes = (1,2,3)
steps = [('campaign',nodes), ('isolate',(0,*nodes)), ('propose A',(0,)), ('heal',(0,)),
         *[('tick',(0,))]*3, ('restart',nodes)]

def successors(prefix):
    if len(prefix)<len(steps):
        action, options = steps[len(prefix)]
        for x in options:
            yield action + (f' {x}' if x else ''), prefix+(x,)

with TemporaryDirectory() as tmp:
    driver = str(Path(tmp)/'probe')
    subprocess.run(['go','build','-mod=readonly','-o',driver,str(here/'driver.go')],
                   cwd=sys.argv[1],check=True)
    with subprocess.Popen([driver], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as worker:
        @lru_cache(None)
        def failures(prefix):
            print(json.dumps(prefix),file=worker.stdin,flush=True)
            return json.loads(worker.stdout.readline())

        try:
            model=sr.Model([()],successors)
            report=model.check(*(sr.invariant(name,lambda s,k=k:k not in failures(s))
                                 for k,name in claims.items()),backend='stateright-tl')
            # 111 tree edges plus 36 synthetic terminal self-loops.
            assert report.complete.states == 112 and report.complete.edges == 147
            assert report.complete and all(r.verdict in ('Verified','Violated') for r in report.results)
            print(json.dumps([dict(name=r.name,verdict=r.verdict) for r in report.results]))
        finally:
            worker.stdin.close()
