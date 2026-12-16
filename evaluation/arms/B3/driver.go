// Generated bounded driver for the discovered RawNode interface.
// One logical write. Drain with deterministic FIFO delivery after each action.
package main

import (
	"encoding/json"
	"fmt"
	r "go.etcd.io/raft/v3"
	p "go.etcd.io/raft/v3/raftpb"
	"io"
	"log"
	"os"
	"sort"
)

const count = 3
const corrupt = false

type node struct {
	id        uint64
	raw       *r.RawNode
	db        *r.MemoryStorage
	delivered []p.Entry
}
type sim struct {
	nodes                         [count]node
	blocked                       uint64
	events                        []event
	elected, partition, restarted uint64
	proposed, ticked, unsafe      bool
}
type event struct {
	Action string
	Facts  map[string]bool
}

func must(err error) {
	if err != nil {
		panic(err)
	}
}
func (n *node) boot() {
	n.delivered = nil
	var err error
	n.raw, err = r.NewRawNode(&r.Config{ID: n.id, ElectionTick: 10, HeartbeatTick: 1, Storage: n.db, MaxSizePerMsg: 1 << 20, MaxInflightMsgs: 16, Logger: &r.DefaultLogger{Logger: log.New(io.Discard, "", 0)}})
	must(err)
}
func (s *sim) drain() {
	var q []p.Message
	for rounds := 0; rounds < 1000; rounds++ {
		ready := false
		for i := range s.nodes {
			n := &s.nodes[i]
			if !n.raw.HasReady() {
				continue
			}
			ready = true
			rd := n.raw.Ready()
			if !r.IsEmptySnap(rd.Snapshot) {
				panic("unexpected snapshot")
			}
			must(n.db.Append(rd.Entries))
			if !r.IsEmptyHardState(rd.HardState) {
				must(n.db.SetHardState(rd.HardState))
			}
			n.delivered = append(n.delivered, rd.CommittedEntries...)
			// Ready is visible to the application before any of its outbound
			// messages can earn additional acknowledgments.
			if rd.HardState.Commit >= 3 {
				copies := 0
				for j := range s.nodes {
					es := entries(&s.nodes[j])
					if len(es) >= 2 && es[1].Index == 3 && es[1].Term == 2 && string(es[1].Data) == "A" {
						copies++
					}
				}
				if copies < 2 {
					s.unsafe = true
				}
			}
			sort.SliceStable(rd.Messages, func(i, j int) bool { return rd.Messages[i].To < rd.Messages[j].To })
			for _, m := range rd.Messages {
				if m.From != s.blocked && m.To != s.blocked {
					data, err := m.Marshal()
					must(err)
					var clone p.Message
					must(clone.Unmarshal(data))
					q = append(q, clone)
				}
			}
			n.raw.Advance(rd)
		}
		if len(q) == 0 {
			if !ready {
				return
			}
			continue
		}
		m := q[0]
		q = q[1:]
		must(s.nodes[m.To-1].raw.Step(m))
	}
	panic("drain bound exceeded")
}
func entries(n *node) []p.Entry {
	last, err := n.db.LastIndex()
	must(err)
	if last < 2 {
		return nil
	}
	es, err := n.db.Entries(2, last+1, ^uint64(0))
	must(err)
	return es
}
func (s *sim) observe(a string) {
	s.drain()
	f := map[string]bool{}
	for _, key := range []string{"logMismatch", "commitMismatch", "deliveryMismatch", "diskMismatch", "voteMismatch", "leadMismatch", "matchMismatch", "termMismatch", "applyMismatch"} {
		f[key] = false
	}
	f["unsafe"] = s.unsafe
	leaders, stored, committed, applied := 0, 0, 0, 0
	for _, n := range s.nodes {
		status := n.raw.BasicStatus()
		// This schedule has a single election and no further campaigning.
		term, last, commit := uint64(1), uint64(1), uint64(1)
		if s.elected != 0 {
			term = 2
			last = 2
			commit = 2
		}
		connected := s.ticked || (s.partition != s.elected && s.partition != n.id)
		if s.proposed {
			if connected || n.id == s.elected {
				last = 3
			}
			if connected {
				commit = 3
			}
		}
		if status.Applied != commit {
			f["applyMismatch"] = true
		}
		if status.Commit != commit {
			f["commitMismatch"] = true
		}
		if status.Term != term {
			f["termMismatch"] = true
		}
		if status.Vote != s.elected {
			f["voteMismatch"] = true
		}
		hs, _, err := n.db.InitialState()
		must(err)
		if hs != status.HardState {
			f["diskMismatch"] = true
		}
		wantLeader := s.elected
		if n.id == s.restarted {
			wantLeader = 0
		}
		if status.Lead != wantLeader {
			f["leadMismatch"] = true
		}
		matches := func(es []p.Entry, end uint64) bool {
			if uint64(len(es))+1 != end {
				return false
			}
			for j, e := range es {
				data := ""
				if j == 1 {
					data = "A"
				}
				if e.Type != p.EntryNormal || e.Term != 2 || e.Index != uint64(2+j) || string(e.Data) != data {
					return false
				}
			}
			return true
		}
		if !matches(entries(&n), last) {
			f["logMismatch"] = true
		}
		if !matches(n.delivered, status.Commit) {
			f["deliveryMismatch"] = true
		}
		if s.elected != 0 && s.restarted != s.elected {
			progress := s.nodes[s.elected-1].raw.Status().Progress
			if progress[n.id].Match != uint64(len(entries(&n)))+1 {
				f["matchMismatch"] = true
			}
		}
		if status.RaftState == r.StateLeader {
			leaders++
		}
		seen := false
		for _, e := range entries(&n) {
			if string(e.Data) == "A" {
				stored++
				if e.Index <= status.Commit {
					committed++
					seen = true
				}
				if e.Index <= status.Applied {
					applied++
				}
			} else if len(e.Data) > 0 && e.Index <= status.Commit {
				f["unexpectedCommittedValue"] = true
			}
		}
		f[fmt.Sprintf("committedA_%d", n.id)] = seen
	}
	f["unexpectedCommittedValue"] = f["unexpectedCommittedValue"]
	f["multipleLeaders"] = leaders > 1
	f["hasLeader"] = leaders > 0
	f["majorityStoredA"] = stored > count/2
	f["anyCommittedA"] = committed > 0
	f["allCommittedA"] = committed == count
	f["allAppliedA"] = applied == count
	f["partitioned"] = s.blocked != 0
	s.events = append(s.events, event{a, f})
}
func run(cut, lead, reboot uint64) []event {
	var s sim
	var voters []uint64
	for i := range s.nodes {
		voters = append(voters, uint64(i+1))
	}
	for i := range s.nodes {
		n := &s.nodes[i]
		n.id = uint64(i + 1)
		n.db = r.NewMemoryStorage()
		must(n.db.ApplySnapshot(p.Snapshot{Metadata: p.SnapshotMetadata{Index: 1, Term: 1, ConfState: p.ConfState{Voters: voters}}}))
		must(n.db.SetHardState(p.HardState{Term: 1, Commit: 1}))
		n.boot()
	}
	s.observe("")
	leader := &s.nodes[lead-1]
	s.elected = lead
	must(leader.raw.Campaign())
	s.observe(fmt.Sprint("campaign ", lead))
	s.partition = cut
	s.blocked = cut
	s.observe(fmt.Sprint("partition ", cut))
	s.proposed = true
	_ = leader.raw.Propose([]byte("A"))
	s.observe("propose A")
	s.blocked = 0
	s.observe("heal")
	for i := 0; i < 3; i++ {
		s.ticked = true
		leader.raw.Tick()
		s.observe("tick")
	}
	n := &s.nodes[reboot-1]
	if corrupt {
		for _, e := range entries(n) {
			if string(e.Data) == "A" {
				e.Data = []byte("X")
				must(n.db.Append([]p.Entry{e}))
				break
			}
		}
	}
	s.restarted = reboot
	n.boot()
	s.observe(fmt.Sprint("restart ", reboot))
	return s.events
}
func main() {
	enc := json.NewEncoder(os.Stdout)
	for lead := uint64(1); lead <= count; lead++ {
		for cut := uint64(0); cut <= count; cut++ {
			for reboot := uint64(1); reboot <= count; reboot++ {
				must(enc.Encode(run(cut, lead, reboot)))
			}
		}
	}
}
