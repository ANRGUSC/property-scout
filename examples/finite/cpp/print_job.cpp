#include <optional>

enum class State { Draft, Queued, Done };
enum class Action { Submit, Print, Pause };

std::optional<State> advance(State s, Action a) {
    if (s == State::Draft && a == Action::Submit) return State::Queued;
    if (s == State::Queued && a == Action::Print) return State::Done;
    if (s == State::Queued && a == Action::Pause) return s;
    return std::nullopt;
}
