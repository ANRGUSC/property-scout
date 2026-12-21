// Direct API replay. This program never reads the exported graph.
mod scheduler;
use scheduler::{step, Event, State};
use std::io::{self, BufRead};

fn snapshot(s: State) {
    println!("{} {} {}", s.urgent, s.regular, s.served_urgent);
}

fn main() {
    let regular_first = match std::env::args().nth(1).as_deref() {
        Some("urgent") => false,
        Some("regular") => true,
        _ => panic!("unknown policy"),
    };
    let mut s = State::default();
    snapshot(s);
    for line in io::stdin().lock().lines() {
        let event = match line.unwrap().as_str() {
            "SubmitUrgent" => Event::SubmitUrgent,
            "SubmitRegular" => Event::SubmitRegular,
            "Dispatch" => Event::Dispatch,
            _ => panic!("unknown event"),
        };
        s = step(regular_first, s, event).expect("disabled event");
        snapshot(s);
    }
}
