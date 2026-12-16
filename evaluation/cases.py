# Mutants + an equivalent rewrite in each group
CASES={
1:('espnow-protocols-rust','protocols/two-phase-commit/src/transition.rs','reliable',[
('drop-vote','from == Q && state.q.is_none()', 'false && from == Q && state.q.is_none()'),
('skip-last','p && q && r;', 'p && q;'),
('invert-wire','Vote(value == 1)', 'Vote(value == 0)'),
('silent-report','Plan::Report(commit)', 'Plan::Idle'),
('flip-decision','state.decision = Some(commit);\n                return','state.decision = Some(!commit);\n                return'),
('constant-no','Plan::Vote(willing)', 'Plan::Vote(false)'),
('equivalent','p && q && r;', 'r && p && q;')]),
2:('sdde','model-check/src/kernel.rs','on',[
('early-refund','deadline && s.time == 2','deadline && s.time >= 1'),
('underfund','s.buyer = true;\n            s.escrow += 5;', 's.buyer = true;\n            s.escrow += 4;'),
('skip-tick','s.time += 1','s.time = 2'),
('refund-missing','if s.seller { 5 } else { 0 }','if s.seller { 4 } else { 0 }'),
('late-approve','if open && s.buyer && s.seller','if s.outcome == 0 && s.buyer && s.seller'),
('disable-buyer','if open && !s.buyer', 'if open && !s.buyer && s.time == 0'),
('equivalent','5 + 2','2 + 5')]),
3:('raft','raft.go','recovery',[
('wrong-data','e := &m.Entries[i]', 'e := &m.Entries[i]\n\t\t\tif len(e.Data)>0 { e.Data=[]byte("X") }'),
('no-retry','if pr.Match < r.raftLog.lastIndex() || pr.State == tracker.StateProbe {','if false {'),
('strict-quorum','pos := n - (n/2 + 1)','pos := 0','quorum/majority.go'),
('weak-quorum','pos := n - (n/2 + 1)','pos := n-1','quorum/majority.go'),
('ignore-peer','a := logSliceFromMsgApp(&m)','if r.id==2 && len(m.Entries)>0 && m.Entries[0].Index>=3 {return}; a := logSliceFromMsgApp(&m)'),
('skip-proposal','if !r.appendEntry(m.Entries...) {','if len(m.Entries)>0 {return nil}; if !r.appendEntry(m.Entries...) {'),
('equivalent','pos := n - (n/2 + 1)','pos := n - 1 - n/2','quorum/majority.go')])}
