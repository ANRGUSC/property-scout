// One waiting slot per class. The policy switch changes only tie breaking.
#[derive(Clone, Copy, Default)]
pub struct State {
    pub urgent: bool,
    pub regular: bool,
    pub served_urgent: bool,
}

pub enum Event {
    SubmitUrgent,
    SubmitRegular,
    Dispatch,
}

pub fn step(regular_first: bool, mut s: State, event: Event) -> Option<State> {
    s.served_urgent = false;
    match event {
        Event::SubmitUrgent if !s.urgent => s.urgent = true,
        Event::SubmitRegular if !s.regular => s.regular = true,
        Event::Dispatch if s.urgent && (!s.regular || !regular_first) => {
            s.urgent = false;
            s.served_urgent = true;
        }
        Event::Dispatch if s.regular => s.regular = false,
        _ => return None,
    }
    Some(s)
}
