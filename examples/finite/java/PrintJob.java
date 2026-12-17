public final class PrintJob {
    enum State { Draft, Queued, Done }
    enum Action { Submit, Print, Pause }

    static State advance(State s, Action a) {
        if (s == State.Draft && a == Action.Submit) return State.Queued;
        if (s == State.Queued && a == Action.Print) return State.Done;
        if (s == State.Queued && a == Action.Pause) return s;
        return null;
    }
}
