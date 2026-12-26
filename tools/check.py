"""Checks the protocol against itself: the text, both schemas, the examples and the cases.

    python tools/check.py [DIR]

DIR is another copy of the repository. Needs jsonschema (tools/requirements.txt).

What it cannot see is whether the text says the right thing, and whether the cases are right. For
the cases there is make_cases.mjs, which asks other rules engines.
"""

import copy
import json
import pathlib
import re
import subprocess
import sys

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(
    sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[1]
)


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


schema = json.loads(read("ugi.schema.json"))
Draft202012Validator.check_schema(schema)
defs = schema["$defs"]
text = read("ugi.md")
bad = []


def expect(name, value, ok=True, what=""):
    """The value fits this part of the schema or, if it is not `ok`, does not."""
    part = {"$schema": schema["$schema"], "$ref": f"#/$defs/{name}", "$defs": defs}
    errors = [error.message[:200] for error in Draft202012Validator(part).iter_errors(value)]
    if bool(errors) == ok:
        verdict = "refused" if ok else "ACCEPTED"
        shown = json.dumps(value, ensure_ascii=False)[:160]
        bad.append(f"{what or name}: {verdict} {shown} {errors[:1]}")


def same(what, a, b):
    if a != b:
        bad.append(f"{what}: {a!r} is not {b!r}"[:400])


# ---- reading the text


def section(head, end=r"\n#{2,3} "):
    found = re.search(rf"\n#+ {re.escape(head)}(.*?)(?={end}|\Z)", text, re.DOTALL)
    if not found:
        sys.exit(f"no section {head}")
    return found[1]


def table(part, first):
    """The names in the first column of the table whose head begins so."""
    rows = re.search(rf"^\| {first} \|.*?\n\|[-| ]+\n((?:\|.*\n)+)", part + "\n", re.MULTILINE)
    return names(rows[1]) if rows else []


def names(part):
    return re.findall(r"^\| `([\w-]+)`", part, re.MULTILINE)


def ticked(part):
    return re.findall(r"`([^`]+)`", part)


# ---- reading the schema


def props(name):
    return set(defs[name]["properties"])


def params(name):
    return set(defs[name]["properties"]["params"]["properties"])


# ---- the examples
METHODS = {v["properties"]["method"]["const"]: k for k, v in defs.items() if k.endswith("Request")}


def session(file):
    out = [json.loads(line) for line in read(f"examples/{file}").splitlines()]
    asked, open_ = {}, []
    for m in out:
        msg = m["message"]
        expect("ClientMessage" if m["from"] == "client" else "EngineMessage", msg, what=file)
        if m["from"] == "client":
            if "id" in msg:
                asked[msg["id"]] = msg
                open_.append(msg["id"])
        elif "method" in msg:
            if msg["params"]["search"] not in open_:
                bad.append(f"{file}: progress of no open search")
        else:
            if msg["id"] not in open_:
                bad.append(f"{file}: a response to no open request: {msg['id']}")
                continue
            open_.remove(msg["id"])
            if "result" in msg:
                expect(
                    METHODS[asked[msg["id"]]["method"]].replace("Request", "Result"),
                    msg["result"],
                    what=file,
                )
        r = msg.get("result", {})
        if "move" in r and r.get("lines") and r["lines"][0]["moves"][0] != r["move"]:
            bad.append(f"{file}: the first line does not begin with the move")
    if open_:
        bad.append(f"{file}: without a response: {open_}")
    return out


first, full = session("session.jsonl"), session("methods.jsonl")
same(
    "the session of ugi.md",
    [
        json.loads(line[2:])
        for line in re.search(r"```session\n(.*?)```", text, re.DOTALL)[1].strip().splitlines()
    ],
    [m["message"] for m in first],
)
used = {m["message"].get("method") for m in full if m["from"] == "client"}
same("methods.jsonl has every method", used, set(METHODS) | {"quit"})
for block, name in zip(
    re.findall(r"```json\n(.*?)```", text, re.DOTALL), ["Rules", "Position"], strict=True
):
    expect(name, json.loads(block))

# ---- the tables of the text against the schema
same("methods", set(names(section("4. Methods"))), set(METHODS) | {"progress", "quit"})
same(
    "initialize, params",
    set(table(section("4.1 `initialize`"), "Param")),
    params("InitializeRequest"),
)
same(
    "initialize, result",
    set(table(section("4.1 `initialize`"), "Result")),
    props("InitializeResult"),
)
same(
    "legalMoves, result",
    set(table(section("4.3 `legalMoves`"), "Result")),
    props("LegalMovesResult"),
)
search = section("4.4 `search`")
same("search, params", set(table(search, "Param")), params("SearchRequest"))
same("search, result", set(table(search, "Result")), props("SearchResult"))
limits = section("4.5 Limits")
same("limits", set(table(limits, "Limit")), props("Limits"))
same(
    "clock",
    {x for x in ticked(re.search(r"^`clock` has.*", limits, re.MULTILINE)[0]) if x.endswith("Ms")},
    props("PlayerClock"),
)
same(
    "limits in initialize",
    defs["InitializeResult"]["properties"]["limits"]["description"].split(", "),
    [name for name in table(limits, "Limit") if name != "infinite"],
)
same(
    "features",
    defs["InitializeResult"]["properties"]["features"]["description"].split(", "),
    ticked(re.search(r"^\| `features` \| (.*)\|$", text, re.MULTILINE)[1]),
)
same(
    "features in search",
    set(re.findall(r"^\| `(\w+)` \| Feature", search, re.MULTILINE)),
    set(ticked(re.search(r"^\| `features` \| (.*)\|$", text, re.MULTILINE)[1])),
)
same(
    "stats",
    set(ticked(re.search(r"^\| `stats` \| (.*)\|$", search, re.MULTILINE)[1])),
    props("Stats"),
)
same(
    "stop",
    {x for x in ticked(section("4.7 `stop`").split("\n\n")[1]) if x.isalpha() and x != "id"},
    params("StopRequest"),
)
same("stop, result", props("StopResult"), {"stopped"})
same(
    "stop, in the text",
    set(re.findall(r'`\{"(\w+)": (?:true|false)\}`', section("4.7 `stop`"))),
    props("StopResult"),
)
same("ponderHit", params("PonderHitRequest"), {"search", "clock"})
same("score", set(table(section("7. Scores", r"\n## "), "Field")), props("Score"))
same("start", set(table(section("6.2 `start`"), "Field")), props("Start"))
same(
    "types of options",
    {
        name
        for cell in re.findall(r"^\| (`.*?) \|", section("8. Options", r"\n## "), re.MULTILINE)
        for name in ticked(cell)
    }
    - {"type"},
    set(defs["Option"]["properties"]["type"]["description"].split(", ")),
)
same("formats", set(table(section("5.1 Formats"), "`format`")), set(defs["Format"]["enum"]))
same(
    "reasons",
    table(section("5.4 The end of a game"), "`reason`"),
    defs["Status"]["oneOf"][1]["properties"]["reason"]["enum"],
)
settings = re.findall(
    r"^\| `(\w+)` \| (.*?) \| `([\w-]+)` \| `([\w-]+)` \|$", section("5.2 Rulesets"), re.MULTILINE
)
same("settings", [s[0] for s in settings], list(defs["RulesetSettings"]["properties"]))
for name, says, *_ in settings:
    enum = defs["RulesetSettings"]["properties"][name].get("enum")
    if enum:
        same(f"values of {name}", [x for x in ticked(says) if x in enum or "-" in x], enum)
expression = re.search(r"```regex\n(.*?)\n```", text, re.DOTALL)[1]
same("the expression for moves", expression, defs["Move"]["pattern"])
part = text[text.index("### 6.4 Moves") : text.index("Every move has exactly one spelling")]
bad += [
    f"example {move} does not fit the expression"
    for move in ticked(part)
    if re.fullmatch(r"[a-i][1-9].*|.\*.*|done", move) and not re.match(expression, move)
]
errors = re.findall(r"^\| (-?\d+) \| `(\w+)` \|(.*)\|$", text, re.MULTILINE)
wanted = {}
for error in defs["Error"]["oneOf"]:
    data = error["properties"]["data"]["properties"]
    kind = data["kind"]["const"]
    wanted[kind] = error["properties"]["code"]["const"]
    says = next((row[2] for row in errors if row[1] == kind), "")
    same(f"data of {kind}", set(re.findall(r"`data\.(\w+)`", says)), set(data) - {"kind"})
same("errors", {kind: int(code) for code, kind, _ in errors}, wanted)

# ---- the cases
file = json.loads(read("conformance/cases.json"))
cases = file["cases"]
by = {c["id"]: c for c in cases}
if len(by) != len(cases):
    bad.append("two cases have one id")
for c in cases:
    expect("Rules", c["rules"])
    expect("Position", c["position"])
    expect("LegalMovesResult", c["result"], what=c["id"])
    for m in c["position"]["moves"]:
        expect("Move", m, what=c["id"])
    if c["result"]["moves"] != sorted(c["result"]["moves"]):
        bad.append(f"{c['id']}: not sorted")
for column, ruleset in ((2, "ligungi-0.26"), (3, "gungijs-3.6")):
    said = {"true": True, "false": False, "null": None}
    column_of_text = {row[0]: said.get(row[column], row[column]) for row in settings}
    same(ruleset, column_of_text, file["rulesets"][ruleset])
for ruleset in file["rulesets"]:
    if f"| `{ruleset}` " not in section("5.2 Rulesets"):
        bad.append(f"the ruleset {ruleset} of the cases is not in the text")
own = section("6.3 The formats' own starts")
for format_, start in file["starts"].items():
    row = next(line for line in own.splitlines() if line.startswith("|") and f"`{format_}`" in line)
    board, hand = ticked(row.split("|")[2])[0], json.loads(ticked(row)[-1])
    found = (start["board"], start["hands"]["white"], start["hands"]["black"])
    same(f"start of {format_}", found, (board, hand, hand))
    same(f"draft of {format_}", start["drafting"]["white"], "drafting" in row)
legal = by["draft-done-offered"]["result"]["moves"]
for m in first:
    if m["from"] == "engine":
        said = [m["message"].get("params", {}), m["message"].get("result", {})]
        moves = [line["moves"][0] for part in said for line in part.get("lines", [])]
        bad += [f"not legal: {move}" for move in moves if move not in legal]

# ---- the letters of the pieces
letters = "MGLJSNRYFPCAKT"
pieces = re.findall(r"`([A-Z])` \| [A-Z][A-Za-z ]+ \| (.)", section("6.2 `start`"))
same("letters", dict(pieces), dict(zip(letters, "帥大中小侍槍馬忍砦兵砲弓筒謀", strict=True)))
row = re.search(r"^\| gungi\.js \| (.*) \|$", text, re.MULTILINE)[1].split(" | ")
order = re.search(r"^\| \| (M \|.*) \|$", text, re.MULTILINE)[1].split(" | ")
same(
    "the letters of gungi.js",
    dict(zip(order, row, strict=True)),
    dict(zip(letters, "mgijwnrsfdcakt", strict=True)),
)

# ---- the version
version = re.search(r"^\*\*Version (\S+), draft of", text, re.MULTILINE)[1]
for name in ("conformance/cases.json", "client/scenarios.json", "client/vectors.json"):
    same(f"the version of {name}", json.loads(read(name))["protocol"], version)
for m in first + full:
    if "version" in m["message"].get("result", {}):
        same("the version of an example", m["message"]["result"]["version"], version)

# ---- messages that have to be refused, and some that must not be
request = next(m["message"] for m in first if m["message"].get("method") == "search")
for spoil in (
    lambda m: m["params"].update(limit={}),
    lambda m: m["params"].update(limits={}),
    lambda m: m["params"].update(limits={"infinite": True, "timeMs": 5}),
    lambda m: m["params"]["rules"].pop("ruleset"),
    lambda m: m["params"]["rules"].update(ruleset={"betrayal": "some"}),
    lambda m: m["params"]["rules"].update(ruleset={"archerPath": "line"}),
    lambda m: m["params"].update(limits={"x-mine": 1}),
    lambda m: m["params"].update(only=[]),
    lambda m: m["params"].update(seed=2**53),
    lambda m: m["params"].update(game=None),
    lambda m: m.pop("id"),
    lambda m: m.update(id=None),
    lambda m: m.update(id=2**53),
    lambda m: m["params"].update(lines=0),
    lambda m: m["params"]["limits"].update(timeMs=1.5),
    lambda m: m["params"]["limits"].update(timeMs=0),
):
    m = copy.deepcopy(request)
    spoil(m)
    expect("ClientMessage", m, ok=False, what="a wrong message")
ok = copy.deepcopy(request)
ok["params"]["x-mine"] = 1
ok["params"]["rules"]["ruleset"] = {}
expect("ClientMessage", ok, what="a private extension")
expect(
    "ClientMessage",
    {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"versions": ["0.1", "1.4"], "client": {"name": "n", "later": 1}, "later": 1},
    },
    what="initialize may gain fields",
)
for m, good in (
    ({"id": 9, "method": "ping", "params": {}}, True),
    ({"id": 9, "method": "ping", "params": {"x-a": 1}}, True),
    ({"id": 9, "method": "ping", "params": {"a": 1}}, False),
    ({"method": "quit", "params": {}}, True),
    ({"method": "x-note"}, True),
    ({"method": "note"}, False),
):
    expect("ClientMessage", {"jsonrpc": "2.0", **m}, ok=good)
expect("EngineMessage", {"jsonrpc": "2.0", "method": "x-note", "params": {}})
busy = {"code": 7, "message": "", "data": {"kind": "busy"}}
expect("EngineMessage", {"jsonrpc": "2.0", "id": 1, "result": {}, "error": busy}, ok=False)
expect(
    "EngineMessage",
    {"jsonrpc": "2.0", "id": 1, "error": {**busy, "data": {"kind": "gameOver"}}},
    ok=False,
)
for m in ("e2e4+", "e3e4=^21", "P*e3=", "p*e3", "e3e4^1", "e3e4x^1", "done!", "j1e1", "e0e1"):
    expect("Move", m, ok=False)
for b in (
    "45/9/9/9/9/9/9/9/9",
    "(p)8/9/9/9/9/9/9/9/9",
    "9/9/9/9/9/9/9/9",
    "(pppp)8/9/9/9/9/9/9/9/9",
    "x8/9/9/9/9/9/9/9/9",
):
    expect("Start", {"board": b, "hands": {"white": {}, "black": {}}, "turn": "white"}, ok=False)
for d in ({"kind": "illegalMove"}, {"kind": "illegalMove", "index": 0}):
    expect("Error", {"code": 5, "message": "", "data": d}, ok=False)
expect("LegalMovesResult", {"moves": ["done"], "status": {"over": False}}, ok=False)
expect(
    "LegalMovesResult",
    {"moves": [], "turn": "white", "status": {"over": True, "winner": None, "reason": "stalemate"}},
    ok=False,
)
expect("Score", {}, ok=False)
expect("Score", {"mate": 0}, ok=False)
expect("Score", {"wdl": [50, 20, 30]}, ok=False)
expect("Option", {"name": "n", "type": "integer", "default": "abc"}, ok=False)
expect("Option", {"name": "n", "type": "choice", "default": "a"}, ok=False)
expect("PlayerClock", {"remainingMs": -1}, ok=False)
whole = next(m["message"]["result"] for m in first if "version" in m["message"].get("result", {}))
for k in ("version", "engine", "rules", "limits", "features", "options"):
    expect("InitializeResult", {a: b for a, b in whole.items() if a != k}, ok=False)
expect("InitializeResult", {**whole, "limits": ["nodes"]}, ok=False)
expect(
    "InitializeResult",
    {
        **whole,
        "limits": ["timeMs", "later"],
        "features": ["later"],
        "rules": [{"format": "later", "ruleset": "x"}],
        "options": [{"name": "clear", "type": "button", "default": False}],
    },
    what="a later engine",
)

# ---- the second schema
made = subprocess.run(
    [sys.executable, "-B", pathlib.Path(__file__).with_name("make_types.py"), ROOT, "--check"],
    capture_output=True,
    encoding="utf-8",
)
if made.returncode:
    bad.append(made.stderr.strip()[-300:])

if bad:
    sys.exit("\n".join(bad))
moves = sum(len(case["result"]["moves"]) for case in cases)
print(f"OK: {len(first) + len(full)} messages, {len(cases)} cases, {moves} legal moves")
