// Execute a concrete history from scratch, without importing the graph driver.
#[path = "src/scheduler.rs"]
mod scheduler;
use scheduler::{step, Event, State};

fn main() {
    let mut args = std::env::args().skip(1);
    let regular_first = match args.next().as_deref() {
        Some("urgent") => false,
        Some("regular") => true,
        _ => panic!("unknown policy"),
    };
    let mut state = State::default();
    for action in args {
        let event = match action.as_str() {
            "SubmitUrgent" => Event::SubmitUrgent,
            "SubmitRegular" => Event::SubmitRegular,
            "Dispatch" => Event::Dispatch,
            _ => panic!("unknown event"),
        };
        state = step(regular_first, state, event).expect("disabled event");
    }
    // Probe on copies so observing an action never commits its effects.
    println!(
        "{} {} {} {} {} {}",
        state.urgent,
        state.regular,
        state.served_urgent,
        step(regular_first, state, Event::SubmitUrgent).is_some(),
        step(regular_first, state, Event::SubmitRegular).is_some(),
        step(regular_first, state, Event::Dispatch).is_some()
    );
}
