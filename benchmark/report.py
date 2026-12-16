"""Rebuild the four-page research note with ReportLab."""
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from .corpus import ROOT, require, PINS, REPOS
from .study import study
import json

ink, muted, accent, pale = "#17333C", "#425965", "#006F65", "#E5F1EE"
url = "https://github.com/ANRGUSC/property-scout"
branch = url + "/tree/cve-benchmark/benchmark"
c = canvas.Canvas(str(ROOT/"report.pdf"), pagesize=(612, 792), invariant=1)
c.setTitle("Property Scout | From records to requirements")
c.setAuthor("Property Scout research benchmark")
s = study()
cost = json.loads((ROOT/"cost.json").read_text())
require(s == json.loads((ROOT/"results.json").read_text()), "regenerate the study")
require(s['groups']['all']['domain'] == dict(F=6,H=9,D=40,Q=17,M=11,E=14,R=3), "update interpretation")


def line(x, y, string, size=10, font="Helvetica", color=ink):
    c.setFillColor(HexColor(color))
    c.setFont(font, size)
    c.drawString(x, y, str(string))


def rule(y):
    c.setStrokeColor(HexColor("#BACDCB"))
    c.line(48, y, 564, y)


def start(n, tag, title):
    global y
    line(48, 750, "ANRG     /     PROPERTY SCOUT                                     RESEARCH NOTE     01", 9, "Helvetica-Bold", accent)
    line(495, 750, "DEC  2026", 9, "Helvetica-Bold", accent)
    rule(738)
    line(48, 699, tag.upper(), 10, "Helvetica-Bold", accent)
    line(48, 662, title, 27, "Times-Bold")
    rule(48)
    link(48, 30, "Property Scout    /    cve-benchmark     +     Reproduction materials", branch)
    line(532, 30, f"{n} / 4", 9, "Helvetica-Bold", accent)
    y = 631


def link(x, y, title, location):
    line(x, y, title, 9, "Helvetica-Bold", accent)
    c.linkURL(location, (x, y-2, x+c.stringWidth(title, "Helvetica-Bold", 9), y+11), relative=0)


def paragraph(text):
    global y
    for part in simpleSplit(text, "Times-Roman", 12, 511):
        line(48, y, part, 12, "Times-Roman")
        y -= 15.5
    y -= 10


def heading(text):
    global y
    y -= 6
    line(48, y, text, 14, "Helvetica-Bold", accent)
    y -= 21


def table(widths, rows):
    global y
    for i, row in enumerate(rows):
        if i % 2 == 0:
            c.setFillColor(HexColor(pale if i == 0 else "#F1F5F4"))
            c.rect(48, y-6, 516, 20, stroke=0, fill=1)
        x = 56
        for w, label in zip(widths, row, strict=True):
            font = "Helvetica-Bold" if i == 0 else "Helvetica"
            require(c.stringWidth(str(label), font, 9.5) < w-6, str(label))
            line(x, y, label, 9.5, font, accent if i == 0 else ink)
            x += w
        y -= 20
    y -= 10


def end():
    print("Text ends at", y)
    require(y > 45, "page overflow")
    c.showPage()


start(1, "01   /   Evidence and scope", "From records to requirements")
paragraph("How much of a historical defect report can be turned into a meaningful formal specification? We cross-linked 1,000 published CVE records with maintainer fix evidence. For 100 of them we identified distinct repair commits and wrote a short interpretation of the intended behavior. The remaining 900 support inventory statistics only.")
heading("The strongest finding concerns the evidence")
paragraph("Among the 100 detailed cases, 58 fixes touched a recognizable test file and 30 included a named test method under the extraction rule. Test evidence is uneven. The selected Django and curl histories differ in their test conventions as well as their publication dates. A change to a test file alone cannot establish regression coverage.")
table([110,92,86,81,77,70], [["Archive","Split","Records","Fix SHAs","Test files*","Named*"]]+
      [[p.title() if p!="curl" else p, "Development" if p in ("django","mozilla") else "Evaluation",
        g["records"], g["detailed"] or "-", g["test_paths"] or "-",g["named_tests"] or "-"]
       for p in ["django","mozilla","curl","jenkins"] for g in [s["groups"][p]]])
paragraph("* Counts are cases with a selected file or method. A dash denotes a tier without commit inspection. The evidence register links each row to its sources.")
heading("What can the verifier see?")
paragraph("Six requirements describe finite policy choices and nine involve history or progress. These 15 are candidates for finite abstraction, subject to a validated interpretation of the observations. Only seven of the 15 also have a linked test file. The other 85 cases require additional semantics under our coding rubric. None of the 100 has a validated source-to-model binding in this release.")
heading("Reading the results")
paragraph("The report separates documentary evidence, classification of annotations, a neutral verification control and earlier agent results. The latter two establish that parts of the measurement procedure work on independent examples. The historical data do not establish a detection rate, a false-alarm rate or a probability of proof success.")
end()

start(2, "02   /   Methods", "A frozen, two-level sample")
paragraph("We joined CVE List V5 records by exact identifier to two types of maintainer evidence. We required PUBLISHED status, an English description and the first publication date in the CVE metadata. We retained the first recognizable CWE identifier in the assigning authority's problem-type field. Only 62 of 1,000 had one under this rule. Additional provider fields were outside this extraction.")
heading("Sampling rules")
paragraph("The detailed frame started with 75 Django and 78 curl archive entries with a resolvable repair. We required a project mention in the English description and retained the most recent 50 distinct repair commits in each eligible period. Django supplied the first listed patch and curl supplied its fixed-in reference. The two archives may describe the same underlying reasoning as their CVE records. Two links do not imply two independent adjudications.")
paragraph("For the release frame we required a Mozilla advisory listing a Firefox fix or a Jenkins issue block with a fixed plugin version. We used the first listed CVE per Jenkins issue, deduplicated by CVE ID and ordered eligible IDs by SHA-256. We retained 600 of 635 Mozilla records and 300 of 376 Jenkins records. A unique ID need not imply a unique root cause.")
heading("What was frozen")
paragraph("Development contains 650 records published before January 2021. Evaluation contains 350 published from January 2021 through December 2025. The project sets are disjoint. The two annotated groups have 50 cases each. The split was fixed for replay after source inspection. It is neither preregistered nor evidence of unseen model training data.")
heading("Interpretation of the links")
paragraph("The test column records a selected co-changed test path. We preferred a Python file with a newly added test method and otherwise recorded a recognized file in the test tree. This convention favors Python suites. The CSV contains no payloads or test bodies. No historical implementation or regression suite was executed.")
paragraph("The short obligations are AI-assisted paraphrases of intended behavior inferred from historical reports. They are neither quotations nor approved project specifications. One primary label was assigned per case. Independent review, inter-rater agreement and assessment of alternative readings remain open.")
end()

start(3, "03   /   Formalization", "Where the evidence stops")
paragraph("The rubric assigns the dominant missing semantics. A finite policy can depend on a complex predicate. Encoding the entire desired answer in a Boolean observation would move the verification problem into that observation. We therefore withhold formal coverage credit until there is a justified binding.")
g = s["groups"]
table([127,43,43,47,256], [["Primary domain","Dev","Eval","All","Additional interpretation required"]]+[
    [name,g["dev"]["domain"].get(k,0),g["eval"]["domain"].get(k,0),g["all"]["domain"][k],need]
    for k,name,need in [("F","Finite policy","Observable mode and action semantics"),
                         ("H","History / progress","Lifetime, event identity and scheduling assumptions"),
                         ("D","Data semantics","Value representation and a reference interpretation"),
                         ("Q","Resource cost","A cost metric, workload and bound"),
                         ("M","Memory semantics","Storage model and ownership semantics"),
                         ("E","Environment","Contract for an external service or platform"),
                         ("R","Relational / statistical","Multiple runs or a distributional model")]])
heading("Three distinct levels of expressibility")
paragraph("Property Scout compiles a finite set of temporal templates over supplied state and transition observations. Stateright-TL evaluates universal temporal claims on the supplied finite model. The F and H labels suggest a potential fit at the level of structure. The remaining labels call for enriched models or a different statement. This is a conservative assessment, not an impossibility result.")
paragraph("Lean can state mathematical predicates over explicit data, transitions, costs or relations between outcomes. Each use still requires a faithful model and a connection to the implementation. The existing Scout proof bridge targets a particular SDDE extraction. No proof about an archived project follows from that bridge.")
heading("Six gaps, with explicit denominators")
paragraph("Observation and modeling have zero validated bindings and zero validated models across the 100 detailed records. Expressiveness has 15 conditional candidates and 85 additional-semantics judgments. Generation and ranking recall have no validated target formulas. Verification has no historical proof attempts or adjudicated negative controls. Downstream rates are undefined. Treating every missing input as a tool failure would bias the results.")
end()

start(4, "04   /   Experiments and reproducibility", "Calibration and open questions")
paragraph("The document task predicts the primary domain of each held-out paraphrase. The frequency baseline orders labels by development frequency. The overlap baseline uses the best Jaccard word-set match per label with frequency and alphabetical tie breaks. Mean reciprocal rank gives zero credit beyond position three.")
table([192,84,84,156],[["Document method","Top 1","Top 3","MRR at 3"]]+
      [[label,str(m["top1"])+"/50",str(m["top3"])+"/50",format(m["mrr3"],".2f")]
       for k,label in [("frequency","Development frequency"),("token_overlap","Token overlap")]
       for m in [s["document_ranking"][k]]])
paragraph("The annotation author saw both sets. Language reuse and project differences may influence these scores. No independent LLM submissions were obtained for this task. A blinded packet and a common budget validator accompany the benchmark.")
heading("Separate verification controls")
paragraph("For a four-position print job Scout generated 113 candidates. The four predefined targets had initial ranks 1, 2, 3 and 10. Stateright-TL verified each original trace and rejected each altered counterpart. Only two targets appeared in the top 30 after contrast ranking, at 5 and 27. Lean checked four corresponding abstract lemmas without axioms. The two encodings have no proved equivalence.")
paragraph("The earlier six-agent study used 18 planted changes. At ten checks per project both agent arms covered 18 and unattended Scout covered 8. All three arms had zero alarms on three equivalent rewrites. One automatic driver error counted as a miss. Token and wall-time budgets were not matched. These scores apply only to that earlier experiment.")
heading("Cost and provenance")
paragraph(f"Across 31 local replays the median was {cost['median_ms']:.1f} ms, p95 {cost['p95_ms']:.1f} ms and process peak RSS {cost['max_rss_kib_linux']/1024:.1f} MiB on Linux x86-64, Python {cost['python']}. This excludes collection, rendering and native checks. One CI run measured 0.08 s and 20,728 KiB for the native wrapper, and 0.25 s and 485,184 KiB for Lean after installation. Timing comparisons across these environments are inappropriate.")
link(48, y, "CVE List V5", "https://github.com/CVEProject/cvelistV5/tree/"+PINS["cve"])
link(132, y, "Source pins and register", branch)
link(272, y, "Agent study", url+"/tree/"+PINS["scout"]+"/evaluation")
link(360, y, "Native and Lean logs", url+"/actions/runs/49919753958")
y -= 18
link(48, y, "Dwyer, Avrunin and Corbett. Patterns in Property Specifications for Finite-State Verification. ICSE 1999.", "https://doi.org/10.1145/302405.302672")
end()
c.save()
