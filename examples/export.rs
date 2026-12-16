// Build with rustc --edition 2021. Paths point to pinned checkouts.
#[path = "KERNEL_PATH"]
mod escrow;
#[path = "PROTOCOL_PATH"]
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
                states.push(t);
                states.len() - 1
            });
            println!("A\t{name}\t{j}");
        }
        i += 1;
        assert!(i < 10000);
    }
}
fn sdde(deadline: bool) {
    use escrow::{step, Action::*, State};
    export(
        State::default(),
        |s| format!("{s:?}"),
        |s| {
            let bits = [
                ("buyer", s.buyer),
                ("seller", s.seller),
                ("pending", s.buyer && s.seller && s.outcome == 0),
                (
                    "fundedExpired",
                    s.time == 2 && (s.buyer || s.seller) && s.outcome == 0,
                ),
                ("settled", s.outcome == 1),
                ("refunded", s.outcome == 2),
                ("closed", s.outcome != 0),
                ("fundsHeld", s.escrow > 0),
                ("receivedPrice", s.seller_paid == 7),
                ("change", s.buyer_paid == 3),
                (
                    "balanced",
                    s.escrow + s.buyer_paid + s.seller_paid
                        == 5 * ((s.buyer as u8) + (s.seller as u8)),
                ),
            ];
            bits.into_iter()
                .filter(|(_, v)| *v)
                .map(|(k, _)| k.to_owned())
                .collect()
        },
        |s| {
            [Idle, Tick, BuyerFunds, SellerFunds, BuyerApproves, Refund]
                .into_iter()
                .filter_map(|a| step(deadline, s, a).map(|t| (format!("{a:?}"), t)))
                .collect()
        },
    );
}
#[derive(Clone, Copy)]
struct Network {
    nodes: [pc::State; 4],
    // Single outstanding packet of each kind for each of P, Q, R.
    prep: u8,
    vote: u8,
    yes: u8,
    result: u8,
    payload: bool,
}
fn protocol(loss: bool) {
    use pc::*;
    let init = Network {
        nodes: [State::fresh(); 4],
        prep: 0,
        vote: 0,
        yes: 0,
        result: 0,
        payload: false,
    };
    let key = |n: Network| {
        let parts = n.nodes.map(|s| (s.started, s.p, s.q, s.r, s.decision));
        format!("{:?}", (parts, n.prep, n.vote, n.yes, n.result, n.payload))
    };
    export(
        init,
        key,
        |n| {
            let c = n.nodes[0];
            let votes = [c.p, c.q, c.r];
            let mut bits = vec![
                ("started", c.started),
                ("allVoted", votes.iter().all(Option::is_some)),
                ("allYes", votes == [Some(true); 3]),
                ("noVote", votes.contains(&Some(false))),
                ("commit", c.decision == Some(true)),
                ("abort", c.decision == Some(false)),
                ("decided", c.decision.is_some()),
                (
                    "allReported",
                    n.nodes[1..].iter().all(|s| s.decision.is_some()),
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
            bits.retain(|(_, b)| *b);
            bits.into_iter().map(|(k, _)| k.to_owned()).collect()
        },
        |n| {
            let mut out = vec![];
            if !n.nodes[0].started {
                let mut t = n;
                let (s, plan) = on_timer(COORDINATOR, t.nodes[0], START);
                assert!(matches!(plan, Plan::Prepare));
                t.nodes[0] = s;
                t.prep = 7;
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
                        let (s, plan) =
                            on_frame(id, willing, n.nodes[i + 1], COORDINATOR, &prepare_frame());
                        t.nodes[i + 1] = s;
                        if let Plan::Vote(y) = plan {
                            t.vote |= bit;
                            if y {
                                t.yes |= bit;
                            }
                        }
                        out.push((format!("prepare {who} {willing}"), t));
                    }
                }
                if n.vote & bit != 0 {
                    let mut t = n;
                    t.vote &= !bit;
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
                    let (s, _) = on_frame(
                        id,
                        n.yes & bit != 0,
                        n.nodes[i + 1],
                        COORDINATOR,
                        &decision_frame(n.payload),
                    );
                    t.nodes[i + 1] = s;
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
fn main() {
    match std::env::args().nth(1).unwrap().as_str() {
        "base" => sdde(false),
        "deadline" => sdde(true),
        "reliable" => protocol(false),
        "loss" => protocol(true),
        _ => panic!("unknown scenario"),
    }
}
