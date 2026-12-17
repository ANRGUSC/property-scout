export const states = ["Draft", "Queued", "Done"];
export const actions = ["Submit", "Print", "Pause"];

export function advance(s, a) {
    if (s === "Draft" && a === "Submit") return "Queued";
    if (s === "Queued" && a === "Print") return "Done";
    if (s === "Queued" && a === "Pause") return s;
    return null;
}
