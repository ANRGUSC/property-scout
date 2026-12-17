export const states = ["Draft", "Queued", "Done"] as const;
export const actions = ["Submit", "Print", "Pause"] as const;
type State = (typeof states)[number];
type Action = (typeof actions)[number];

export function advance(s: State, a: Action): State | null {
    if (s === "Draft" && a === "Submit") return "Queued";
    if (s === "Queued" && a === "Print") return "Done";
    if (s === "Queued" && a === "Pause") return s;
    return null;
}
