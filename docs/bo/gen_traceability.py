"""Generate the traceability matrix of docs/bo/02_traceability_matrix.md.

Scans the repository instead of relying on hand-written lists:
  * sql/01_schema_ddl.sql           where each rule code appears (CHECK constraints,
                                    triggers, procedure, views, tables / columns)
  * sql/tests/test_business_rules.sql  test numbers per rule code (zz_test_result
                                    numbers the tests 1, 2, 3 ... in file order)
  * api/app/errors.py               HTTP status and API error code per rule
  * docs/DEVIATIONS.md              titles of D1..D25

Usage (from the repository root):
    python docs/bo/gen_traceability.py [run_output.tsv]
The optional argument is the tab-separated output of a test run
(test_no, rule_code, ...); when given, the numbering is cross-checked against it.
Prints markdown to stdout.
"""
import ast
import re
import sys
from collections import OrderedDict, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
DDL = (ROOT / "sql/01_schema_ddl.sql").read_text(encoding="utf-8")
TESTS = (ROOT / "sql/tests/test_business_rules.sql").read_text(encoding="utf-8")
ERRORS = (ROOT / "api/app/errors.py").read_text(encoding="utf-8")
DEV = (ROOT / "docs/DEVIATIONS.md").read_text(encoding="utf-8")

CODE_RE = re.compile(r"\b(BR-\d{2}|D\d{1,2})\b")

# BR descriptions: report section 1.4 (docs/Squad_12_Assigment1.pdf), shortened.
BR = OrderedDict([
    ("BR-01", "A part cannot be added if stock is lower than the requested quantity"),
    ("BR-02", "A technician leads at most 2 active orders (Pending, In Progress, Testing)"),
    ("BR-03", "Order moves only forward; invoice only when Ready; Delivered only after the invoice is Paid"),
    ("BR-04", "Intake mileage not lower than the highest earlier mileage of the vehicle"),
    ("BR-05", "Adding a part reduces stock; warning below the critical threshold"),
    ("BR-06", "No invoice for an order without labor or part lines"),
    ("BR-07", "Cancelling an order returns its parts to stock"),
    ("BR-08", "Labor discount at most 20%; fleet default 10%"),
    ("BR-09", "Labor line only for a technician whose specialty matches the category"),
    ("BR-10", "Damage Repair records insurer and claim number"),
    ("BR-11", "Lines are locked after the invoice is issued"),
    ("BR-12", "Invoice amount is calculated, never stored"),
    ("BR-13", "Estimated delivery not before the check-in date"),
    ("BR-14", "One active order per vehicle"),
])
D = OrderedDict()
for m in re.finditer(r"^### (D\d+) — (.+)$", DEV, re.M):
    D[m.group(1)] = m.group(2).strip()
RULES = OrderedDict(list(BR.items()) + list(D.items()))


def sort_key(code):
    return (0 if code.startswith("BR") else 1, int(re.sub(r"\D", "", code)))


# ---------------------------------------------------------------- DDL scan
where = defaultdict(list)          # code -> ["`chk_x` (CHECK)", ...]


def add(code, item):
    if code in RULES and item not in where[code]:
        where[code].append(item)


lines = DDL.splitlines()
comment_codes, table = [], None
for i, line in enumerate(lines):
    s = line.strip()
    if s.startswith("--"):
        if i == 0 or not lines[i - 1].strip().startswith("--"):
            comment_codes = []                      # a new comment block starts
        comment_codes += CODE_RE.findall(s)
        continue
    m = re.match(r"CREATE TABLE (\w+)", s)
    if m:
        table = m.group(1)
        for c in comment_codes:
            add(c, f"`{table}` (table)")
        comment_codes = []
        continue
    if table and s.startswith(")"):
        table, comment_codes = None, []
        continue
    m = re.match(r"CONSTRAINT (chk_\w+) CHECK", s)
    if m:
        for c in comment_codes:
            add(c, f"`{m.group(1)}` (CHECK)")
        continue
    if table:
        m = re.match(r"(\w+)\s+(INT|VARCHAR|CHAR|ENUM|DECIMAL|TIMESTAMP|DATE|SMALLINT|BOOLEAN|TEXT)", s)
        if m and comment_codes:
            for c in comment_codes:
                add(c, f"`{table}.{m.group(1)}` (column)")
            comment_codes = []
        continue
    if not s:
        comment_codes = []

# triggers, procedure and views: header comment + body
last_header, proc_codes = {}, {}
blocks = re.split(r"(?m)^(?=CREATE (?:TRIGGER|PROCEDURE|(?:SQL SECURITY \w+ )?VIEW) )", DDL)
for k in range(1, len(blocks)):
    head = re.match(r"CREATE (TRIGGER|PROCEDURE|(?:SQL SECURITY \w+ )?VIEW) (\w+)", blocks[k])
    kind = "VIEW" if "VIEW" in head.group(1) else head.group(1)
    name = head.group(2)
    body = blocks[k].split(";\n")[0] if kind == "VIEW" else blocks[k].split("END$$")[0]
    prev = blocks[k - 1].rstrip().splitlines()
    header = []
    for pl in reversed(prev):
        if pl.strip().startswith("--"):
            header.append(pl)
        else:
            break
    label = {"TRIGGER": "trigger", "PROCEDURE": "procedure", "VIEW": "view"}[kind]
    codes = CODE_RE.findall("\n".join(header) + "\n" + body)
    if kind == "TRIGGER":
        table_of = re.search(r" ON (\w+)", blocks[k]).group(1)
        # a trigger without any rule code or helper call of its own shares the
        # header of the previous trigger on the same table (trg_vehicle_bu after
        # _bi, trg_customer_bu after _bi: identical bodies)
        own = CODE_RE.findall("\n".join(header) + "\n" + body) or "CALL " in body
        if not own and last_header.get(table_of):
            codes += last_header[table_of]
        elif CODE_RE.findall("\n".join(header)):
            last_header[table_of] = CODE_RE.findall("\n".join(header))
    # a call of the shared helper inherits the helper's rules (BR-11 / D8)
    for proc, pcodes in proc_codes.items():
        if f"CALL {proc}(" in body:
            codes += pcodes
    if kind == "PROCEDURE":
        proc_codes[name] = CODE_RE.findall("\n".join(header) + "\n" + body)
    for c in codes:
        add(c, f"`{name}` ({label})")

# ------------------------------------------------------------ errors.py scan
tree = ast.parse(ERRORS)
consts = {}
for node in tree.body:
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        target = node.targets[0] if isinstance(node, ast.Assign) else node.target
        if isinstance(target, ast.Name):
            consts[target.id] = ast.literal_eval(node.value)
friendly, unproc, check_codes = consts["FRIENDLY"], consts["UNPROCESSABLE_CODES"], consts["CHECK_CODES"]
api = defaultdict(set)
for msg in friendly:
    code = msg.split(":", 1)[0]
    api[code].add(f"{422 if code in unproc else 409} `{code}`")
for chk, (code, _) in check_codes.items():
    api[code].add(f"422 `{code}`")
    add(code, f"`{chk}` (CHECK)")        # errors.py names the rule of each CHECK
    if code == "CHECK":                  # errors.py: plain report CHECK, no rule;
        for c in where:                  # drop attributions from shared DDL comments
            where[c] = [x for x in where[c] if x != f"`{chk}` (CHECK)"]

# ------------------------------------------------------------- tests scan
start = TESTS.index("DELIMITER ;")                # after the harness definitions
calls = re.findall(r"CALL zz_(?:expect_ok|expect_error|check)\('([^']+)'", TESTS[start:])
tests = defaultdict(list)
for n, code in enumerate(calls, 1):
    tests[code].append(n)

if len(sys.argv) > 1:
    run = {}
    for l in Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace").splitlines():
        p = l.split("\t")
        if len(p) >= 6 and p[0].isdigit():
            run[int(p[0])] = p[1]
    scanned = {n: c for c, ns in tests.items() for n in ns}
    diff = [n for n in set(run) | set(scanned) if run.get(n) != scanned.get(n)]
    print(f"<!-- cross-check with test run: {len(scanned)} scanned, {len(run)} run, "
          f"{len(diff)} differences -->\n")


def ranges(ns):
    out, a = [], None
    for n in ns:
        if a is None:
            a = b = n
        elif n == b + 1:
            b = n
        else:
            out.append(f"#{a}" if a == b else f"#{a}–{b}")
            a = b = n
    if a is not None:
        out.append(f"#{a}" if a == b else f"#{a}–{b}")
    return ", ".join(out)


# ------------------------------------------------------------- output
print("| Rule | Description | Enforced in (DDL) | Test evidence (`test_business_rules.sql`) | API error (`errors.py`) |")
print("|---|---|---|---|---|")
gaps = []
for code, desc in RULES.items():
    w = "<br>".join(sorted(where.get(code, []), key=lambda x: (x.split("(")[-1], x))) or "—"
    t = f"{ranges(tests[code])} ({len(tests[code])})" if tests.get(code) else "—"
    a = ", ".join(sorted(api.get(code, []))) or "—"
    print(f"| {code} | {desc} | {w} | {t} | {a} |")
    missing = [n for n, v in (("DDL", w), ("test", t), ("API", a)) if v == "—"]
    if missing:
        gaps.append((code, missing))

print("\n### Rules without a match in one of the columns\n")
print("| Rule | Missing | ")
print("|---|---|")
for code, missing in gaps:
    print(f"| {code} | {', '.join(missing)} |")

extra = sorted({c for c in list(tests) + list(api) if c not in RULES}, key=str)
print(f"\nCodes found in the tests or in errors.py that are not BR-01…BR-14 / D1…D25: "
      f"{', '.join('`' + c + '`' for c in extra) or 'none'}")
print(f"\nTotal tests scanned: {len(calls)}")
