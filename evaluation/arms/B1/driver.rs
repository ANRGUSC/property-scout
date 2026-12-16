#[path="source.rs"]
mod pc;
use std::collections::BTreeMap;
// Stable tab-separated snapshot exporter, restricted to these known labels.
fn export<T: Copy>(
    root: T,
    key: impl Fn(T) -> String,
    labels: impl Fn(T) -> Vec<String>,
    next: impl Fn(T) -> Vec<(String, T)>,
) {
    let mut ids = BTreeMap::from([(key(root), 0)]);
    let mut states = vec![root];
    let mut i = 0;
    while i < states.len() {
        let s = states[i];
        println!("S\t{i}\t{}", labels(s).join(","));
        for (name, t) in next(s) {
            let j = *ids.entry(key(t)).or_insert_with(|| {
                assert!(states.len() < 10000, "state cap reached"); states.push(t);
                states.len() - 1
            });
            println!("A\t{name}\t{j}");
        }
        i += 1;
        assert!(i <= 10000);
    }
}
#[derive(Clone, Copy)]
struct Network {
    nodes: [pc::State; 4],
    // Single outstanding packet of each kind for each participant.
    fired: bool,
    received: u8,
    emitted: u8,
    reported_yes: u8,
    prep: u8,
    vote: u8,
    yes: u8,
    willing: u8,
    reported: u8,
    result: u8,
    payload: bool,
}
fn protocol(loss: bool) {
    use pc::*;
    let init = Network {
        nodes: [State::fresh(); 4],
        fired: false, received: 0, emitted: 0, reported_yes: 0,
        prep: 0,
        vote: 0,
        yes: 0,
        willing: 0,
        reported: 0,
        result: 0,
        payload: false,
    };
    let key = |n: Network| {
        let parts = n.nodes.map(|s| (s.started, s.p, s.q, s.r, s.decision));
        format!("{:?}", ((n.fired,n.received,n.emitted,n.reported_yes),parts, n.prep, n.vote, n.willing, n.reported, n.yes, n.result, n.payload))
    };
    export(
        init,
        key,
        |n| {
            let c = n.nodes[0];
            let votes = [c.p, c.q, c.r];
            let mut bits = vec![
                ("started", c.started),
                ("conflictingReports",n.nodes[1..].iter().any(|s|s.decision.is_some() && s.decision!=c.decision)),
                ("unanimityViolation",c.decision==Some(true) && (n.yes!=7 || n.willing!=7)),
                ("prematureDecision",c.decision.is_some() && !votes.iter().all(Option::is_some)) ,
                ("allVoted", votes.iter().all(Option::is_some)),
                ("allYes", votes == [Some(true); 3]),
                ("noVote", votes.contains(&Some(false))),
                ("commit", c.decision == Some(true)),
                ("abort", c.decision == Some(false)),
                ("decided", c.decision.is_some()),
                (
                    "allReported",
                    n.reported == 7,
                ),
                (
                    "participantCommit",
                    n.nodes[1..].iter().any(|s| s.decision == Some(true)),
                ),
                (
                    "participantAbort",
                    n.nodes[1..].iter().any(|s| s.decision == Some(false)),
                ),
            ];
            bits.push(("reported_p",n.reported & 1 != 0));
bits.push(("reported_q",n.reported & 2 != 0));
bits.push(("reported_r",n.reported & 4 != 0));
            let prepared = if n.fired { 7 ^ n.prep } else { 0 };
            let ledger = std::array::from_fn::<_,3,_>(|i| {
                let b = 1 << i;
                (n.received & b != 0).then_some(n.yes & b != 0)
            });
            bits.extend([
                ("receivedAll", n.received==7),
                ("willingAll", n.willing==7),
                ("faithfulLedger", votes==ledger),
                ("faithfulVotes", n.emitted==prepared && n.yes==n.willing),
                ("faithfulDecision", n.result==0 || Some(n.payload)==c.decision),
                ("faithfulReports", (0..3).all(|i| {
                    let b = 1 << i;
                    n.reported & b == 0 || n.nodes[i+1].decision==Some(n.reported_yes & b != 0)
                })),
                ("startedAsExpected", c.started==n.fired && (0..3).all(|i|
                    n.nodes[i+1].started==(prepared & (1<<i)!=0))),
            ]);
            bits.retain(|(_, b)| *b);
            bits.into_iter().map(|(k, _)| k.to_owned()).collect()
        },
        |n| {
            let mut out = vec![];
            if !n.fired {
                let mut t = n;
                let (s, plan) = on_timer(COORDINATOR, t.nodes[0], START);
                t.fired=true;
                t.nodes[0] = s;
                if matches!(plan, Plan::Prepare) { t.prep=7; }
                out.push(("start".into(), t));
            }
            for (i, id) in [P, Q, R].into_iter().enumerate() {
                let bit = 1 << i;
                let who = id as char;
                if n.prep & bit != 0 {
                    // Willingness selected once per participant at prepare.
                    for willing in [false, true] {
                        let mut t = n;
                        t.prep &= !bit;
                        if willing {t.willing |= bit;}
                        let (s, plan) =
                            on_frame(id, willing, n.nodes[i + 1], COORDINATOR, &prepare_frame());
                        t.nodes[i + 1] = s;
                        if let Plan::Vote(y) = plan {
                            t.emitted |= bit; t.vote |= bit;
                            if y {
                                t.yes |= bit;
                            }
                        }
                        out.push((format!("prepare {who} {willing}"), t));
                    }
                }
                if n.vote & bit != 0 {
                    let mut t = n;
                    t.received |= bit; t.vote &= !bit;
                    let (s, plan) = on_frame(
                        COORDINATOR,
                        true,
                        n.nodes[0],
                        id,
                        &vote_frame(n.yes & bit != 0),
                    );
                    t.nodes[0] = s;
                    if let Plan::Decide(b) = plan {
                        t.result = 7;
                        t.payload = b;
                    }
                    out.push((format!("vote {who}"), t));
                }
                if n.result & bit != 0 {
                    let mut t = n;
                    t.result &= !bit;
                    let (s, plan) = on_frame(
                        id,
                        n.willing & bit != 0,
                        n.nodes[i + 1],
                        COORDINATOR,
                        &decision_frame(n.payload),
                    );
                    t.nodes[i + 1] = s;
                    if let Plan::Report(value) = plan {if value {t.reported_yes |= bit;}t.reported |= bit;}
                    out.push((format!("decision {who}"), t));
                    if loss {
                        let mut l = n;
                        l.result &= !bit;
                        out.push((format!("lose {who}"), l));
                    }
                }
            }
            out
        },
    );
}
fn main(){ protocol(false); }
