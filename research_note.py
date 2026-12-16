"""Render the study note with ReportLab, DejaVu fonts and Inter."""

from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from pathlib import Path
import json, os
from xml.sax.saxutils import escape

R = Path(__file__).parent
s = json.loads((R / "results/summary.json").read_text())
path = Path(os.environ.get("SCOUT_FONT_DIR", "/usr/share/fonts/truetype"))
for name, rel in [
    ("I", "artifacts/inter/Inter_400Regular.ttf"),
    ("B", "artifacts/inter/Inter_700Bold.ttf"),
    ("S", "dejavu/DejaVuSerif.ttf"),
    ("M", "dejavu/DejaVuSansMono.ttf"),
]:
    fm.registerFont(TTFont(name, str(path / rel)))
fm.registerFontFamily("I", normal="I", bold="B")
c = canvas.Canvas(str(R / "Property-Scout.pdf"), pagesize=(612, 792))
c.setTitle(
    "Property Scout | Discovering useful temporal properties for distributed systems"
)
c.setAuthor("Property Scout research prototype")
ink = "#13353a"
green = "#076d5d"
gray = "#466268"
muted = "#647577"
paper = "#f1f5f1"
line = "#cad7d1"
rust = "#a04a31"


def txt(x, y, t, font="I", size=10, color=ink, align="left"):
    c.setFont(font, size)
    c.setFillColor(colors.HexColor(color))
    if align == "left":
        c.drawString(x, 792 - y, t)
    else:
        c.drawRightString(x, 792 - y, t)


def rule(y, x=46, w=520):
    c.setStrokeColor(colors.HexColor(line))
    c.setLineWidth(0.6)
    c.line(x, 792 - y, x + w, 792 - y)


def rect(x, y, w, h, col=paper):
    c.setFillColor(colors.HexColor(col))
    c.rect(x, 792 - y - h, w, h, fill=1, stroke=0)


def para(y, t, x=46, w=520, size=10.25, leading=15, col=ink):
    p = Paragraph(
        t,
        ParagraphStyle(
            "p",
            fontName="I",
            fontSize=size,
            textColor=colors.HexColor(col),
            leading=leading,
            spaceAfter=0,
        ),
    )
    _, h = p.wrap(w, 780)
    p.drawOn(c, x, 792 - y - h)
    return y + h


def head(n, part, title, sub):
    txt(46, 38, "PROPERTY SCOUT     /     DISTRIBUTED SYSTEMS", "B", 8.4, green)
    txt(566, 38, "RESEARCH NOTE     •     16 DEC 2026", "B", 8.4, muted, "right")
    rule(51)
    txt(46, 82, str(n).zfill(2) + "    /    " + part.upper(), "B", 9, green)
    txt(46, 119, title, "S", 24)
    y = para(135, sub, size=11, leading=16, col=gray)
    rule(746)
    txt(46, 766, "STATERIGHT-TL     +     STATERIGHT FRONTENDS", "B", 8, muted)
    txt(566, 766, str(n) + "   /   5", "B", 8, green, "right")
    return y + 20


def section(y, title, t):
    txt(46, y + 13, title, "B", 12.4)
    return para(y + 22, t) + 16


def quote(y, t):
    rect(46, y, 520, 36, ink)
    txt(59, y + 23, t, "M", 10, "#f4faf4")
    return y + 48


def table(y, heads, widths, rows, h=24):
    assert sum(widths) == 520
    for i, row in enumerate([heads] + rows):
        if i % 2 == 0:
            rect(46, y, 520, h, ink if not i else paper)
        x = 46
        for j, (t, w) in enumerate(zip(row, widths)):
            ft = "B" if not i or j == 0 else "I"
            size = 8.8 if not i else 9.25
            if fm.stringWidth(str(t), ft, size) > w - 13:
                print("wide", t, w)
            txt(x + 7, y + h / 2 + 3.1, str(t), ft, size, "#ffffff" if i == 0 else ink)
            x += w
        y += h
    rule(y)
    return y + 12


def end(y):
    print("body ends at", y)
    c.showPage()


def links(y, items):
    for name, url in items:
        txt(46, y + 9, name, "I", 9.1, green)
        c.linkURL(url, (46, 792 - y - 13, 566, 792 - y + 1), relative=0, thickness=0)
        y += 16
    return y


y = head(
    1,
    "Overview",
    "Which properties earn a test?",
    "Property Scout turns program observations into temporal questions, searches for evidence that they matter and ranks a short list for human review.",
)
rect(46, y, 520, 84)
for k, (n, label) in enumerate(
    [
        ("5,973", "candidates checked"),
        ("707", "eligible for review"),
        ("16 / 16", "pilot faults in top ten"),
    ]
):
    x = 60 + k * 171
    txt(x, y + 38, n, "S", 24, green)
    txt(x, y + 60, label, "I", 9.3)
y += 105
y = section(
    y,
    "The strongest result came from a failed search",
    "A three-replica Raft upgrade continued to make progress after a controller deliberately changed an already committed value during migration. Searching harder for a progress formula could never have exposed the change. Under the selected vocabulary, every reachable state and every outgoing edge matched across the two models.",
)
y = quote(y, "G (A2 → X G A2)     Once replica 2 stores committed A, it keeps A.")
y = (
    para(
        y,
        "Adding one observation per replica made the difference visible after stopping and restarting replica 2. The inferred persistence property above ranked second. This is evidence about an injected storage fault in a bounded harness. It does not establish a defect in etcd.",
    )
    + 20
)
y = section(
    y,
    "What the prototype automates",
    "Given a finite harness, the tool binds patterns to selected predicates, checks reachability and temporal obligations, varies service assumptions, replays failures and compares changed implementations. A separate analysis searches for missing observations. A language model can help connect implementation details to intended behavior.",
)
y = section(
    y,
    "Where a reviewer is essential",
    "Real code leaves choices about identity, scheduling and fault bounds. The pilot used manually selected observations and a role-guided ranking. A second ranking used only the supplied observations and synthetic edits of their histories. It found 15 of the 16 pilot changes within ten properties per model. Neither result estimates maintainer acceptance or real-world defect recall.",
)
end(y)
y = head(
    2,
    "Method",
    "From an event to an obligation",
    "Separate the observer, the event or state being observed, the interval under consideration and the execution assumptions. A change in any one can reverse the verdict.",
)
y = section(
    y,
    "Bind the identity before instantiating a pattern",
    "Suppose requests A and B are issued and only B receives an acknowledgement. “Every issue eventually sees an acknowledgement” passes. A keyed obligation for A fails. Property Scout rejects mismatched declared keys, but an aggregate predicate can still hide the error. Introduce bounded ghost state when the implementation discards the key.",
)
y = quote(y, "G (issue[k] → F ack[k])       Exercise with F (issue[k] ∧ ¬ack[k]).")
y = (
    para(
        y,
        "G means always, F eventually, X next and U strong until. Exercise is a separate existential question, checked by refuting its negation. The delay probe above distinguishes a genuine outstanding debt from a same-state implication.",
    )
    + 16
)
y = table(
    y,
    ["Pattern family", "Distributed-system use"],
    [185, 335],
    [
        [
            "Absence / universality",
            "Conflicting outcomes, conservation, durable safety",
        ],
        [
            "Existence / bounded existence",
            "Completion or at most one application effect per key",
        ],
        ["Precedence / response", "Evidence before a grant or service after admission"],
        [
            "Chains in both directions",
            "Prepare, record and notify in a specified order",
        ],
        ["Constrained response", "Do not reset the epoch while a reply is owed"],
    ],
    23,
)
y = (
    para(
        y,
        "The five scopes are global, before, after, between and after-until. Between requires a closing event. After-until keeps the obligation alive when recovery never comes. An in-scope response must arrive strictly before closure. The compiler uses ¬R U (answer ∧ ¬R) so a late answer cannot rescue the property.",
    )
    + 16
)
y = section(
    y,
    "Filter with evidence, then rank",
    "Discard invalid bindings and symmetric duplicates. Check the trigger in its own interval under the same fairness choice. Separate immediate-only responses, constant guards and missing decision alternatives. Preserve high-priority failures as challenges. Compare no service, weak service for continuous enablement and strong service for recurring opportunities. A named service still needs an operational justification.",
)
end(y)
y = head(
    3,
    "Evaluation",
    "What a small review budget buys",
    "The pilot used eight teaching models, a mixed-version Go Raft harness, two escrow designs and a four-node ESP-NOW transaction harness. Ten faults came with the frontends and six were seeded in temporary Rust copies.",
)
y = table(
    y,
    ["Review order", "Top 1", "Top 3", "Top 5", "Top 10", "Top 20"],
    [185, 67, 67, 67, 67, 67],
    [
        ["Role-guided with diversity", 7, 14, 14, 16, 16],
        ["Role-guided score only", 8, 12, 16, 16, 16],
        ["Automatic contrast ranking", 8, 10, 13, 15, 15],
        ["Lexical roles alone", 3, 5, 8, 8, 8],
        ["Random passing properties", "2.93", "6.44", "8.58", "11.48", "13.65"],
    ],
    25,
)
y = (
    para(
        y,
        "Each cell counts distinct variants detected among 16, with the budget applied separately per model. Random is the exact expectation under uniform draws from the passing role-guided pool without replacement. The simple score did better at five. Diversity helped at three.",
        size=9.6,
        leading=14,
        col=gray,
    )
    + 19
)
y = section(
    y,
    "How contrast ranking works",
    "For each clean observation sequence, halt early, hide or repeat an action, skip a position or toggle a state fact. Favor formulas sensitive to different edits, using bit-parallel evaluation for speed. These synthetic sequences rank candidates. Only complete finite-model checks supply verdicts. The automatic run missed the refund failure because the action needed a service assumption.",
)
y = section(
    y,
    "A fair comparison has to keep the assumptions fixed",
    "Freeze the formulas, ranks and fairness choices before applying variants. Count a detection only when Verified changes to Violated. The pilot generated 8,060 bindings and screened out 2,087 before checking. Of 5,973 checked, 483 lacked an exercise and 180 responded only immediately. Another 821 high-priority refutations remained available for investigation.",
)
y = section(
    y,
    "Can the same workflow move across languages?",
    "An action-only test gave identical rankings in Go, C, C++, Java, Python and JavaScript. Each caught six of eight injected faults. The counter and election cases required more information about state. These are six encodings of the same lessons, so they contribute no additional independent cases to the pilot.",
)
end(y)
y = head(
    4,
    "Transfer test",
    "When correct event order hides bad data",
    "Two native Stateright-TL examples supplied four additional models and 108 mutations. The generator saw raw field projections and action labels. The authors’ safety and completion predicates were withheld from generation.",
)
y = table(
    y,
    ["Change", "Cases", "Top 10", "Top 20", "All passes"],
    [200, 80, 80, 80, 80],
    [
        ["Self-loop", 32, 32, 32, 32],
        ["Incorrect value", 32, 0, 20, 32],
        ["Removed transition", 32, 16, 16, 16],
        ["Other protocol controls", 12, 11, 11, 12],
        ["Total", 108, 59, 79, 92],
    ],
    24,
)
y = (
    para(
        y,
        "The frozen contrast ranking caught 59 of the 92 cases detected by the reference safety or terminal progress checks within ten reviews per model. Random selection from the passing pool would catch 36.4 in expectation. The full pool caught all 92. All 32 incorrect-value changes escaped the top ten.",
        size=9.7,
        leading=14,
        col=gray,
    )
    + 17
)
y = section(
    y,
    "Follow-up 1    Learn the relation among observations",
    "Infer a conjunction only when all four combinations of its two inputs occur and the output matches exactly. Nine such equations survived on the commit model. One says a recorded yes for participant 1 is equivalent to receiving its vote and that vote being yes. These equations detected all 32 value changes.",
)
y = section(
    y,
    "Follow-up 2    Check which choices remain available",
    "If two actions can occur in either order and lead to the same state, infer a short description of the branching point. Require both actions to remain enabled there. Two such checks exposed all 16 otherwise silent restrictions. Removing one valid ordering can preserve every universal trace property. Availability is a separate requirement for the model owner to review.",
)
y = (
    para(
        y,
        "<b>Exploratory outcome.</b> Adding the eleven commit checks to the original top ten caught 91 of the 92 reference failures. Duplicate application still escaped. The other 16 flags concern schedule restrictions. Both additions were designed after observing the misses and need validation on fresh projects.",
    )
    + 10
)
end(y)
y = head(
    5,
    "Practice",
    "What to accept as a requirement",
    "A useful property should support a decision that someone actually makes. Ask who observes the event, what the observation promises and which alternative execution would change that decision.",
)
y = section(
    y,
    "Keep a counterexample to an attractive overclaim",
    "In the four-node ESP-NOW case, the Rust transition kernel receives prepare, vote and decision frames. All three participants eventually learn the result under reliable delivery in the finite one-shot harness. Allow just the last notification to R to disappear. The coordinator decides, P and Q learn the outcome, and R waits forever. With no retry left, scheduling fairness cannot supply the missing message.",
)
y = section(
    y,
    "Do not silently assume user action",
    "The SDDE escrow kernel can idle indefinitely. Once both deposits arrive, settlement needs buyer approval. In the separate deadline design, an expired funded escrow needs someone to invoke refund. Weak service of an enabled action is a conditional model assumption. It does not prove user participation, ledger inclusion, or progress of time.",
)
y = section(
    y,
    "A prospective evaluation",
    "Freeze the method and select unfamiliar repositories with independently recorded requirements. Ask two maintainers to adjudicate anonymized shortlists before seeing fault scores. Measure accepted properties per review hour, precision at ten, coverage beyond authored assertions, false alarms on correct releases and agreement between reviewers. Group uncertainty by project or fault family.",
)
y = section(
    y,
    "Reproducibility checks",
    "There were 2,145 agreed comparisons against upstream Stateright on its shared fragment. An independent interval interpreter supplied 21,248 semantic comparisons across 73 pattern and scope combinations. The word evaluator agreed in 3,504 comparisons. All 707 eligible pilot properties survived equivalent edge reorderings and duplication. The Python frontend executed 105 exported checks.",
)
txt(46, y + 9, "SELECTED SOURCES   /   CLICK TO OPEN", "B", 8.6, green)
y += 18
y = links(
    y,
    [
        (
            "Dwyer, Avrunin and Corbett · ICSE 1999 · Property specification patterns and mappings",
            "https://matthewbdwyer.github.io/psp/",
        ),
        (
            "Beer et al. · 2001 · Efficient detection of vacuity in temporal model checking",
            "https://research.ibm.com/publications/efficient-detection-of-vacuity-in-temporal-model-checking",
        ),
        (
            "Lemieux, Park and Beschastnikh · ASE 2015 · General LTL Specification Mining",
            "https://www.cs.ubc.ca/~bestchai/papers/texada-ase15_final.pdf",
        ),
    ],
)
y = links(
    y,
    [
        (k + "   /   " + v[:12], "https://github.com/ANRGUSC/" + k + "/tree/" + v)
        for k, v in s["pins"].items()
    ],
)
end(y)
c.save()
