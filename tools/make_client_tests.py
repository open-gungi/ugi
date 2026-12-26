"""Makes client/scenarios.json and client/vectors.json. client/client.md says what they mean.

    python tools/make_client_tests.py [--check]

With --check nothing is written: the files have to be what would be written. Needs jsonschema
(tools/requirements.txt): whether a value is good is asked of ugi.schema.json, so the vectors cannot
disagree with it.
"""

import json
import pathlib
import re
import sys

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[1]
MIB = 2**20


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


schema = load("ugi.schema.json")
cases = load("conformance/cases.json")["cases"]


def fits(name, value):
    part = {"$schema": schema["$schema"], "$ref": f"#/$defs/{name}", "$defs": schema["$defs"]}
    return Draft202012Validator(part).is_valid(value)


# ---- scenarios
LIG = {"format": "advanced", "ruleset": "ligungi-0.26"}
TWO = {"moves": ["M*e1", "M*e9"]}
INFO = {
    "version": "0.1",
    "engine": {"name": "Scripted", "version": "1"},
    "rules": [LIG, {"format": "advanced", "ruleset": "gungijs-3.6"}],
    "customRules": True,
    "limits": ["timeMs", "nodes", "depth", "clock"],
    "features": ["ponder", "lines", "only", "seed"],
    "options": [
        {"name": "threads", "type": "integer", "default": 1, "min": 1, "max": 64},
        {"name": "book", "type": "string", "default": ""},
    ],
}
FIRST = {"versions": ["0.1"], "client": "*"}


def call(method, as_, args=None, **k):
    return {
        "call": method,
        "as": as_,
        **({"args": args} if args is not None else {}),
        **k,
    }


def read(method, as_=None, params=None):
    return {
        "read": {"method": method, **({"params": params} if params is not None else {})},
        **({"as": as_} if as_ else {}),
    }


def res(name, value, **k):
    return {"write": {"jsonrpc": "2.0", "id": f"${name}", "result": value}, **k}


def err(name, code, kind, message="no", **data):
    return {
        "write": {
            "jsonrpc": "2.0",
            "id": f"${name}",
            "error": {"code": code, "message": message, "data": {"kind": kind, **data}},
        }
    }


def note(method, params):
    return {"write": {"jsonrpc": "2.0", "method": method, "params": params}}


def prog(name, n):
    return note("progress", {"search": f"${name}", "stats": {"nodes": n}})


def is_(name, value):
    return {"result": name, "is": value}


def error(name, code, kind, **data):
    return {
        "error": name,
        "is": {"kind": kind, "code": code, "message": "no", **({"data": data} if data else {})},
    }


def fails(name, why):
    return {"fails": name, "why": why}


READY, SEARCHING = {"setup": "ready"}, {"setup": "searching"}
SILENT, INPUT = {"silent": True}, {"inputClosed": True}
ARGS = {"rules": LIG, "position": TWO, "limits": {"timeMs": 2000}}


def clock(ms):
    return {
        "white": {"remainingMs": ms, "incrementMs": 1000},
        "black": {"remainingMs": 5000, "byoyomiMs": 3000},
    }


MOVE = {
    "move": "P*e3",
    "lines": [{"moves": ["P*e3", "P*e7"], "score": {"wdl": [0.5, 0.25, 0.25]}}],
    "stats": {"nodes": 9, "timeMs": 5},
}


def legal(n):
    return {
        "moves": [f"P*{f}3" for f in "abc"[:n]],
        "turn": "white",
        "status": {"over": False},
    }


setups = {
    "ready": [
        call("open", "open"),
        read("initialize", "init", FIRST),
        res("init", INFO),
        is_("open", INFO),
    ],
    "searching": [READY, call("search", "s", ARGS), read("search", "s", ARGS)],
}
S = []


def scenario(id, rules, about, *steps, **more):
    S.append({"id": id, "about": about, "rules": rules, **more, "steps": list(steps)})


def broken(id, about, *steps, setup=READY):
    """An engine that breaks the rules while a ping is open."""
    scenario(
        f"broken-{id}",
        [4, 9],
        about,
        setup,
        call("ping", "p"),
        read("ping", "p"),
        *steps,
        fails("p", "broken"),
        call("ping", "q"),
        fails("q", "broken"),
        INPUT,
    )


scenario(
    "handshake-first",
    [1],
    "Nothing is sent before the answer to initialize.",
    call("open", "open"),
    read("initialize", "init", FIRST),
    SILENT,
    res("init", INFO),
    is_("open", INFO),
    call("ping", "p"),
    read("ping", "p"),
    res("p", {}),
    is_("p", {}),
)
scenario(
    "handshake-version",
    [1, 9],
    "The engine picks a version that nobody offered.",
    call("open", "open"),
    read("initialize", "init", FIRST),
    res("init", {**INFO, "version": "9.9"}),
    fails("open", "broken"),
    INPUT,
)
scenario(
    "handshake-refused",
    [1, 4],
    "The engine speaks none of the versions.",
    call("open", "open"),
    read("initialize", "init", FIRST),
    err("init", 2, "unsupportedVersion"),
    error("open", 2, "unsupportedVersion"),
    INPUT,
)
scenario(
    "handshake-big-option",
    [9],
    "An integer option whose limit is 2^53: more than every language can hold.",
    call("open", "open"),
    read("initialize", "init", FIRST),
    res(
        "init",
        {**INFO, "options": [{"name": "size", "type": "integer", "default": 0, "max": 2**53}]},
    ),
    fails("open", "broken"),
    INPUT,
)
scenario(
    "handshake-number-too-large",
    [9],
    "A number that no double can hold, in a field that the schema knows.",
    call("open", "open"),
    read("initialize", "init", FIRST),
    res(
        "init",
        {**INFO, "options": [{"name": "x", "type": "number", "default": {"$number": "1e999"}}]},
    ),
    fails("open", "broken"),
    INPUT,
)
later_engine = {
    **INFO,
    "rules": [{"format": "later", "ruleset": "later-1.0"}, LIG],
    "limits": ["timeMs", "later"],
    "features": ["later"],
    "options": [{"name": "clear", "type": "button", "default": False}, INFO["options"][0]],
    "later": {"a": 1},
}
scenario(
    "handshake-later-engine",
    [8],
    "Entries and fields from a later version do no harm.",
    call("open", "open"),
    read("initialize", "init", FIRST),
    res("init", later_engine),
    {"result": "open", "is": {"version": "0.1", "engine": INFO["engine"]}},
    call("ping", "p"),
    read("ping", "p"),
    res("p", {"later": 1}),
    is_("p", {}),
)
scenario(
    "handshake-time-limit",
    [11],
    "The engine never answers.",
    call("open", "open", timeoutMs=50),
    read("initialize", "init", FIRST),
    fails("open", "timeout"),
    INPUT,
)
scenario(
    "handshake-ends",
    [13],
    "The engine ends before it answers.",
    call("open", "open"),
    read("initialize", "init", FIRST),
    {"engineEnds": True},
    fails("open", "ended"),
)


def L(n):
    return {"rules": LIG, "position": {"moves": TWO["moves"][:n]}}


scenario(
    "ids-any-order",
    [2],
    "Three answers in another order.",
    READY,
    *[
        s
        for n in (0, 1, 2)
        for s in (call("legalMoves", f"c{n}", L(n)), read("legalMoves", f"c{n}", L(n)))
    ],
    res("c2", legal(3)),
    res("c0", legal(1)),
    res("c1", legal(2)),
    is_("c1", legal(2)),
    is_("c0", legal(1)),
    is_("c2", legal(3)),
)
full = {
    "rules": {"format": "advanced", "ruleset": {"betrayal": "any", "plyLimit": 300}},
    "position": {
        "start": {
            "board": "4m4/9/9/9/3(rp)5/4(NT)4/9/9/4M4",
            "hands": {"white": {"P": 1, "R": 1}, "black": {}},
            "turn": "white",
            "drafting": {"white": False, "black": False},
            "firstPlayer": "black",
            "ply": 0,
        },
        "moves": [],
    },
    "limits": {"nodes": 9007199254740991, "depth": 3, "clock": clock(0)},
    "game": 'é 軍儀 "\\\n',
    "progress": True,
    "lines": 2,
    "only": ["e4d5=^12", "e1e2"],
    "seed": -7,
    "ponder": False,
}
scenario(
    "params-as-given",
    [3],
    "Everything a search can have arrives as it was given: 0, false, values that are the defaults, large numbers, any text.",
    READY,
    call("search", "s", full),
    read("search", "s", full),
    res("s", MOVE),
    is_("s", MOVE),
)
scenario(
    "params-left-out",
    [3],
    "What was not given is not sent.",
    SEARCHING,
    res("s", {"move": "done"}),
    is_("s", {"move": "done"}),
)
opts = {"options": {"a": 4, "b": 0.5, "c": True, "d": "", "e": -1}}
scenario(
    "option-too-large",
    [3],
    "The integer 2^53 is more than every language can hold, so it is not sent.",
    READY,
    call("setOptions", "o", {"options": {"a": 2**53}}),
    fails("o", "invalid"),
    SILENT,
    call("ping", "p"),
    read("ping", "p"),
    res("p", {}),
    is_("p", {}),
    needs="integers",
)
scenario(
    "options",
    [3, 4],
    "Options of every kind; one is refused, and the session goes on.",
    READY,
    call("setOptions", "o", opts),
    read("setOptions", "o", opts),
    err("o", 10, "invalidOption", option="b"),
    error("o", 10, "invalidOption", option="b"),
    call("setOptions", "r", {"options": {}}),
    read("setOptions", "r", {"options": {}}),
    res("r", {}),
    is_("r", {}),
)
over = {"over": True, "winner": None, "reason": "repetition"}
scenario(
    "errors-with-data",
    [4],
    "What an error carries reaches the program.",
    READY,
    call("search", "s", ARGS),
    read("search", "s", ARGS),
    err("s", 5, "illegalMove", index=1, move="M*e9"),
    error("s", 5, "illegalMove", index=1, move="M*e9"),
    call("search", "t", ARGS),
    read("search", "t", ARGS),
    err("t", 6, "gameOver", status=over),
    error("t", 6, "gameOver", status=over),
    call("legalMoves", "l", L(2)),
    read("legalMoves", "l", L(2)),
    res("l", {"moves": [], "status": over}),
    is_("l", {"moves": [], "status": over}),
)
scenario(
    "busy",
    [4, 5],
    "A second search is refused, the first goes on.",
    SEARCHING,
    call("search", "t", ARGS),
    read("search", "t", ARGS),
    err("t", 7, "busy"),
    error("t", 7, "busy"),
    prog("s", 1),
    res("s", MOVE),
    is_("s", MOVE),
    {"progress": "s", "nodes": [1]},
    {"progress": "t", "nodes": []},
)
scenario(
    "progress-in-order",
    [5],
    "Progress in its order, then the result.",
    SEARCHING,
    prog("s", 1),
    prog("s", 2),
    {"progress": "s", "nodes": [1, 2]},
    {"open": "s"},
    prog("s", 3),
    res("s", MOVE),
    is_("s", MOVE),
    {"progress": "s", "nodes": [1, 2, 3]},
)
scenario(
    "progress-flood",
    [6],
    "20,000 messages before the result.",
    SEARCHING,
    {"writeMany": 20000, "of": "s"},
    res("s", MOVE),
    is_("s", MOVE),
    {"progress": "s", "last": 20000},
)


def stop(as_, of="s", **k):
    return [
        call("stop", as_, {"of": of, **k}),
        read("stop", as_, {"search": f"${of}", **k}),
    ]


scenario(
    "stop",
    [7],
    "Stopping gives the best move so far.",
    SEARCHING,
    *stop("x"),
    {"open": "s"},
    res("s", MOVE),
    res("x", {"stopped": True}),
    is_("s", MOVE),
    is_("x", {"stopped": True}),
)
scenario(
    "progress-while-stopping",
    [5, 7],
    "What comes between the stop and the result is progress like any other.",
    SEARCHING,
    prog("s", 1),
    *stop("x"),
    prog("s", 2),
    res("s", MOVE),
    res("x", {"stopped": True}),
    is_("s", MOVE),
    is_("x", {"stopped": True}),
    {"progress": "s", "nodes": [1, 2]},
)
scenario(
    "stop-discard",
    [7],
    "With discard, the search ends as cancelled.",
    SEARCHING,
    *stop("x", discard=True),
    err("s", 8, "cancelled"),
    res("x", {"stopped": True}),
    error("s", 8, "cancelled"),
    is_("x", {"stopped": True}),
    call("ping", "p"),
    read("ping", "p"),
    res("p", {}),
    is_("p", {}),
)
scenario(
    "stop-at-once",
    [2, 7],
    "Stop right behind the search, before anything has come back.",
    READY,
    call("search", "s", ARGS),
    call("stop", "x", {"of": "s"}),
    read("search", "s", ARGS),
    read("stop", "x", {"search": "$s"}),
    res("s", MOVE),
    res("x", {"stopped": True}),
    is_("s", MOVE),
    is_("x", {"stopped": True}),
)
scenario(
    "stop-twice",
    [7],
    "The second one finds nothing to stop.",
    SEARCHING,
    *stop("x"),
    *stop("y"),
    res("s", MOVE),
    res("x", {"stopped": True}),
    res("y", {"stopped": False}),
    is_("s", MOVE),
    is_("x", {"stopped": True}),
    is_("y", {"stopped": False}),
)
scenario(
    "stop-after-the-end",
    [7],
    "The search ended while the stop was on its way.",
    SEARCHING,
    res("s", MOVE),
    is_("s", MOVE),
    *stop("x"),
    res("x", {"stopped": False}),
    is_("x", {"stopped": False}),
)
scenario(
    "stop-then-search",
    [2, 7],
    "The next search goes out together with the stop.",
    SEARCHING,
    call("stop", "x", {"of": "s", "discard": True}),
    call("search", "t", ARGS),
    read("stop", "x", {"search": "$s", "discard": True}),
    read("search", "t", ARGS),
    err("s", 8, "cancelled"),
    res("x", {"stopped": True}),
    prog("t", 5),
    res("t", MOVE),
    error("s", 8, "cancelled"),
    is_("t", MOVE),
    {"progress": "s", "nodes": []},
    {"progress": "t", "nodes": [5]},
)
think = {"rules": LIG, "position": TWO, "limits": {"clock": clock(60000)}, "ponder": True}
scenario(
    "ponder-hit",
    [7],
    "The expected move was played.",
    READY,
    call("search", "s", think),
    read("search", "s", think),
    prog("s", 1),
    call("ponderHit", "h", {"of": "s", "clock": clock(59000)}),
    read("ponderHit", "h", {"search": "$s", "clock": clock(59000)}),
    res("h", {}),
    is_("h", {}),
    {"open": "s"},
    res("s", MOVE),
    is_("s", MOVE),
)
quick = {**think, "limits": {"timeMs": 100}}
scenario(
    "ponder-hit-without-clock",
    [3, 7],
    "Without clocks nothing is sent for them; and a refusal is an error of the call.",
    READY,
    call("search", "s", quick),
    read("search", "s", quick),
    call("ponderHit", "h", {"of": "s"}),
    read("ponderHit", "h", {"search": "$s"}),
    res("h", {}),
    is_("h", {}),
    call("ponderHit", "i", {"of": "s"}),
    read("ponderHit", "i", {"search": "$s"}),
    err("i", -32602, "invalidParams", field="search"),
    error("i", -32602, "invalidParams", field="search"),
    res("s", MOVE),
    is_("s", MOVE),
)
scenario(
    "unknown-things",
    [8],
    "Fields, notifications and private extensions that nobody knows.",
    SEARCHING,
    note("later", {"a": 1}),
    note("x-debug", {"a": 1}),
    {"write": {"jsonrpc": "2.0", "method": "later"}},
    {
        "write": {
            "jsonrpc": "2.0",
            "method": "progress",
            "later": 1,
            "params": {"search": "$s", "stats": {"nodes": 4, "later": 1}, "later": [], "x-a": None},
        }
    },
    res("s", {**MOVE, "later": 1, "x-a": {}}),
    is_("s", MOVE),
    {"progress": "s", "nodes": [4]},
)
scenario(
    "progress-of-any-shape",
    [5, 8],
    "Progress with nothing in it, and with lines alone.",
    SEARCHING,
    note("progress", {"search": "$s"}),
    note("progress", {"search": "$s", "lines": []}),
    prog("s", 1),
    res("s", MOVE),
    is_("s", MOVE),
    {"progress": "s", "last": 1},
)

scenario(
    "progress-in-spite",
    [5],
    "The program wanted no progress. What comes is passed on all the same.",
    READY,
    call("search", "s", {**ARGS, "progress": False}),
    read("search", "s", {**ARGS, "progress": False}),
    prog("s", 1),
    res("s", MOVE),
    is_("s", MOVE),
    {"progress": "s", "nodes": [1]},
)
scenario(
    "minus-zero",
    [9],
    "-0 is an integer.",
    SEARCHING,
    note("progress", {"search": "$s", "stats": {"nodes": {"$number": "-0"}}}),
    prog("s", 1),
    res("s", MOVE),
    is_("s", MOVE),
    {"progress": "s", "last": 1},
)
scenario(
    "winner-of-no-end",
    [8],
    "A winner means nothing while the game goes on, so nobody looks at it.",
    READY,
    call("legalMoves", "l", L(2)),
    read("legalMoves", "l", L(2)),
    res("l", {**legal(1), "status": {"over": False, "winner": 5}}),
    is_("l", legal(1)),
)
scenario(
    "status-of-another-error",
    [8],
    "A status belongs to gameOver, so in another error nobody looks at it, and the session goes on.",
    SEARCHING,
    err("s", -32602, "invalidParams", field="limits", status="timeMs"),
    call("ping", "p"),
    read("ping", "p"),
    res("p", {}),
    is_("p", {}),
)


def later(params):
    """A notification that would be ignored, as a text."""
    return f'{{"jsonrpc":"2.0","method":"later","params":{params}}}'


def goes_on(id, rules, about, *steps):
    ping = (call("ping", "p"), read("ping", "p"), res("p", {}), is_("p", {}))
    scenario(id, rules, about, READY, *steps, *ping)


goes_on(
    "letters-as-escapes",
    [9],
    "Both halves of a surrogate pair make a letter, and behind two backslashes there is none at all.",
    {"writeText": later(r'["\ud83d\ude00", "\\ud800"]') + "\n"},
)
goes_on(
    "hundred-levels",
    [10],
    "The message itself is the first of 100 levels.",
    {"writeText": later("").removesuffix("}")},
    {"writeText": {"$repeat": ["[", 99]}},
    {"writeText": {"$repeat": ["]", 99]}},
    {"writeText": "}\n"},
)
broken("blanks", "A line of blanks is not empty.", {"writeText": "  \n"})
broken(
    "nul",
    "A NUL behind a message that would be ignored, and then something else.",
    {"writeText": later("{}") + "\0junk\n"},
)
broken(
    "byte-order-mark",
    "A byte order mark before a message that would be ignored.",
    {"writeText": "\ufeff" + later("{}") + "\n"},
)
broken(
    "half-a-letter",
    "Half of a surrogate pair in a message that would be ignored.",
    {"writeText": later(r'["\ud800"]') + "\n"},
)
broken("no-json", "A line for people.", {"writeText": "thinking...\n"})
broken(
    "no-utf8",
    "A message that would be ignored, with a byte in it that is no UTF-8.",
    {
        "writeHex": "7b226a736f6e727063223a22322e30222c226d6574686f64223a226c61746572222c22706172616d73223a7b2261223a22ff227d7d0a"
    },
)
broken(
    "nan",
    "NaN is no JSON.",
    {"writeText": '{"jsonrpc":"2.0","method":"later","params":{"a":NaN}}\n'},
)
broken(
    "deep",
    "100,000 brackets: too deep for many readers, which must not crash.",
    {"writeText": {"$repeat": ["[", 100000]}},
    {"writeText": "\n"},
)
broken("a-list", "A batch.", {"writeText": "[]\n"})
broken("no-object", "A bare number.", {"writeText": "7\n"})
broken("no-jsonrpc", "The field jsonrpc is missing.", {"write": {"id": "$p", "result": {}}})
broken("neither", "Neither a result nor an error.", {"write": {"jsonrpc": "2.0", "id": "$p"}})
broken(
    "both",
    "A result and an error.",
    {
        "write": {
            "jsonrpc": "2.0",
            "id": "$p",
            "result": {},
            "error": {"code": 7, "message": "", "data": {"kind": "busy"}},
        }
    },
)
broken(
    "unknown-id",
    "An answer to nothing.",
    {"write": {"jsonrpc": "2.0", "id": "nobody", "result": {}}},
)
broken(
    "id-of-another-type",
    "The right number as a text, or the right text as a number.",
    {"write": {"jsonrpc": "2.0", "id": "$~p", "result": {}}},
)
broken(
    "answered-twice",
    "The second answer to one request.",
    res("s", MOVE),
    is_("s", MOVE),
    res("s", MOVE),
    setup=SEARCHING,
)
broken(
    "null-id",
    "The engine could not read a line.",
    {
        "write": {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32700, "message": "what?", "data": {"kind": "parseError"}},
        }
    },
)
broken(
    "error-without-data",
    "An error that says no kind.",
    {"write": {"jsonrpc": "2.0", "id": "$p", "error": {"code": 7, "message": "busy"}}},
)
broken(
    "progress-of-nothing",
    "Progress of a search that never was.",
    note("progress", {"search": "nobody"}),
)
broken(
    "progress-after-the-end",
    "Progress after the result.",
    res("s", MOVE),
    is_("s", MOVE),
    prog("s", 3),
    setup=SEARCHING,
)
broken(
    "wrong-result",
    "A result that does not fit fails its own call and all others.",
    res("s", {"moves": ["P*e3"]}),
    fails("s", "broken"),
    setup=SEARCHING,
)
scenario(
    "long-message",
    [10],
    "A message of exactly 1 MiB is read.",
    SEARCHING,
    {"writeLong": MIB},
    prog("s", 2),
    res("s", MOVE),
    is_("s", MOVE),
    {"progress": "s", "last": 2},
)
broken("too-long", "One byte more ends the session.", {"writeLong": MIB + 1}, setup=SEARCHING)
broken(
    "endless-line",
    "Two MiB and no end of the line: the library does not wait for more.",
    {"writeText": {"$repeat": ["a", 2 * MIB]}},
)
broken(
    "endless-line-in-bytes",
    "600,000 letters of two bytes: the limit counts bytes.",
    {"writeText": {"$repeat": ["é", 600000]}},
)
scenario(
    "pieces",
    [10],
    "One byte at a time, with letters of several bytes; lines ended by \\r\\n; empty lines.",
    SEARCHING,
    {**note("progress", {"search": "$s", "stats": {"nodes": 1}, "x-é": "軍儀"}), "pieces": 1},
    {"writeText": "\n\r\n"},
    {**prog("s", 2), "end": "\r\n"},
    {**res("s", MOVE), "pieces": 3, "end": "\r\n"},
    is_("s", MOVE),
    {"progress": "s", "nodes": [1, 2]},
)
scenario(
    "many-at-once",
    [10],
    "Three messages in one piece.",
    SEARCHING,
    call("ping", "p"),
    read("ping", "p"),
    {"writeAll": [prog("s", 1)["write"], res("p", {})["write"], res("s", MOVE)["write"]]},
    is_("p", {}),
    is_("s", MOVE),
    {"progress": "s", "nodes": [1]},
)
scenario(
    "time-limit",
    [11],
    "A call that takes too long fails alone, and its late answer is dropped.",
    READY,
    call("ping", "p", timeoutMs=50),
    read("ping", "p"),
    fails("p", "timeout"),
    res("p", {}),
    call("ping", "q"),
    read("ping", "q"),
    res("q", {}),
    is_("q", {}),
)
scenario(
    "time-limit-of-a-search",
    [11],
    "The search is stopped, and what still comes for it is dropped.",
    READY,
    call("search", "s", ARGS, timeoutMs=50),
    read("search", "s", ARGS),
    read("stop", "x", {"search": "$s", "discard": True}),
    fails("s", "timeout"),
    prog("s", 1),
    err("s", 8, "cancelled"),
    res("x", {"stopped": True}),
    call("ping", "q"),
    read("ping", "q"),
    res("q", {}),
    is_("q", {}),
    {"progress": "s", "nodes": []},
)
scenario(
    "close",
    [4, 12],
    "Closing with calls open.",
    SEARCHING,
    call("ping", "p"),
    read("ping", "p"),
    call("close", "c"),
    read("quit"),
    INPUT,
    fails("s", "closed"),
    fails("p", "closed"),
    {"engineEnds": True},
    is_("c", {}),
    call("ping", "q"),
    fails("q", "closed"),
    call("close", "d"),
    is_("d", {}),
)
scenario(
    "close-at-once",
    [2, 12],
    "What was called before close() is sent before quit.",
    READY,
    call("ping", "p"),
    call("search", "s", ARGS),
    call("close", "c"),
    read("ping", "p"),
    read("search", "s", ARGS),
    read("quit"),
    INPUT,
    fails("p", "closed"),
    fails("s", "closed"),
    {"engineEnds": True},
    is_("c", {}),
)
scenario(
    "calls-after-the-end",
    [3, 4],
    "The end of the session comes first, also if the params do not fit or are too long.",
    READY,
    call("close", "c"),
    read("quit"),
    INPUT,
    {"engineEnds": True},
    is_("c", {}),
    call("search", "s", {**ARGS, "limits": {}}),
    fails("s", "closed"),
    call("setOptions", "o", {"options": {"book": {"$repeat": ["a", MIB]}}}),
    fails("o", "closed"),
)
long = {**ARGS, "game": {"$repeat": ["a", 1000000]}}
scenario(
    "close-while-the-engine-does-not-read",
    [2, 12],
    "What waits to be written when close() is called is sent before quit, and none of it is lost.",
    READY,
    {"engineStopsReading": True},
    call("search", "s", long),
    call("search", "t", ARGS),
    call("close", "c"),
    SILENT,
    {"engineReadsOn": True},
    read("search", "s", long),
    read("search", "t", ARGS),
    read("quit"),
    INPUT,
    fails("s", "closed"),
    fails("t", "closed"),
    {"engineEnds": True},
    is_("c", {}),
)
scenario(
    "close-before-the-answer",
    [1, 12],
    "Giving up while the engine still starts: no quit, only the end of its input.",
    call("open", "open", timeoutMs=50),
    read("initialize", "init", FIRST),
    fails("open", "timeout"),
    INPUT,
    SILENT,
)
scenario(
    "params-that-do-not-fit",
    [3],
    "A search without a limit, and one with two that exclude each other, are not sent.",
    READY,
    call("search", "s", {**ARGS, "limits": {}}),
    fails("s", "invalid"),
    call("search", "t", {**ARGS, "limits": {"infinite": True, "timeMs": 5}}),
    fails("t", "invalid"),
    SILENT,
    call("ping", "p"),
    read("ping", "p"),
    res("p", {}),
    is_("p", {}),
)
scenario(
    "engine-ends",
    [4, 13],
    "The engine ends in the middle.",
    SEARCHING,
    prog("s", 1),
    {"engineEnds": True},
    fails("s", "ended"),
    call("ping", "q"),
    fails("q", "ended"),
    {"progress": "s", "nodes": [1]},
)
scenario(
    "engine-ends-half-way",
    [4, 13],
    "The engine ends in the middle of a line, which is not taken for a message.",
    SEARCHING,
    {"writeText": '{"jsonrpc":"2.0"'},
    {"engineEnds": True},
    fails("s", "ended"),
)


def book(text, n):
    return {"options": {"book": {"$repeat": [text, n]}}}


for id, about, text, n in (
    ("by-little", "The value fits, the message around it does not.", "a", MIB - 60),
    ("in-bytes", "600,000 letters of two bytes.", "é", 600000),
):
    scenario(
        f"too-long-to-send-{id}",
        [14],
        about,
        READY,
        call("setOptions", "o", book(text, n)),
        fails("o", "tooLong"),
        SILENT,
        call("ping", "p"),
        read("ping", "p"),
        res("p", {}),
        is_("p", {}),
    )
scenario(
    "long-to-send",
    [3, 14],
    "A little under 1 MiB is sent.",
    READY,
    call("setOptions", "o", book("a", MIB - 200)),
    read("setOptions", "o", book("a", MIB - 200)),
    res("o", {}),
    is_("o", {}),
)
scenario(
    "too-long-to-send",
    [14],
    "A request of more than 1 MiB is not sent.",
    READY,
    call("setOptions", "o", {"options": {"book": {"$repeat": ["a", MIB]}}}),
    fails("o", "tooLong"),
    SILENT,
    call("ping", "p"),
    read("ping", "p"),
    res("p", {}),
    is_("p", {}),
)

# ---- vectors
status, line = (
    {"over": False},
    {"moves": ["P*e3"], "score": {"wdl": [0.5, 0.2, 0.3], "cp": -30, "mate": -2}},
)
good = {
    "SearchResult": [
        MOVE,
        {"move": "done"},
        {"move": "e3e4=^12", "lines": []},
        {"move": "P*e3!", "lines": [line, {"moves": ["e1e2"]}], "stats": {}},
        {"move": "a1b2x", "stats": {"nodes": 0, "depth": 0, "timeMs": 0}},
        {"move": "done", "lines": [{"moves": ["done"], "score": {"mate": 1}}]},
    ],
    "LegalMovesResult": [legal(3), {"moves": ["done"], "turn": "black", "status": status}]
    + [
        {"moves": [], "status": {"over": True, "winner": w, "reason": r}}
        for w, r in (
            ("white", "mate"),
            ("black", "marshal-captured"),
            ("white", "stalemate"),
            (None, "ply-limit"),
            (None, "repetition"),
            (None, "insufficient-material"),
        )
    ],
    "StopResult": [{"stopped": True}, {"stopped": False}],
    "PingResult": [{}, {"later": 1}],
    "InitializeResult": [
        INFO,
        {
            **INFO,
            "engine": {"name": "n", "version": "v", "author": "a", "url": "https://example.org"},
        },
        later_engine,
        {k: v for k, v in INFO.items() if k != "customRules"},
    ],
    "Progress": [
        {},
        {"lines": [line]},
        {"stats": {"depth": 3}},
        {"lines": [], "stats": {"nodes": 9007199254740991}},
    ],
}


def without(v, k):
    return {a: b for a, b in v.items() if a != k}


wrong = {
    "SearchResult": [
        {},
        {"move": None},
        {"move": "e2e9+"},
        {"move": ""},
        {"move": 7},
        {"move": "done", "lines": {}},
        {"move": "done", "lines": [{}]},
        {"move": "done", "lines": [{"moves": []}]},
        {"move": "done", "lines": [{"moves": ["nonsense"]}]},
    ]
    + [
        {"move": "done", "lines": [{"moves": ["done"], "score": s}]}
        for s in (
            {},
            {"wdl": [0.5, 0.5]},
            {"wdl": [50, 20, 30]},
            {"wdl": [0.5, 0.5, "0"]},
            {"cp": 1.5},
            {"cp": None},
            {"mate": 0},
        )
    ]
    + [
        {"move": "done", "stats": s}
        for s in ({"nodes": -1}, {"depth": "3"}, {"timeMs": 12.5}, {"nodes": 2**53}, [])
    ],
    "LegalMovesResult": [
        {},
        without(legal(1), "turn"),
        without(legal(1), "status"),
        without(legal(1), "moves"),
        {**legal(1), "turn": "w"},
        {**legal(1), "moves": "done"},
        {**legal(1), "moves": ["P*e0"]},
        {**legal(1), "status": {}},
        {"moves": [], "status": {"over": True}},
        {"moves": [], "status": {"over": True, "reason": "mate"}},
        {"moves": [], "status": {"over": True, "winner": "white", "reason": "boredom"}},
    ],
    "StopResult": [{}, {"stopped": None}, {"stopped": 1}],
    "PingResult": [[], None, 1],
    "InitializeResult": [
        without(INFO, k) for k in ("version", "engine", "rules", "limits", "features", "options")
    ]
    + [
        {**INFO, "engine": {}},
        {**INFO, "limits": ["nodes"]},
        {**INFO, "rules": []},
        {**INFO, "rules": [{"format": "advanced"}]},
        {**INFO, "customRules": "yes"},
    ],
    "Progress": [{"lines": [{"moves": []}]}, {"stats": {"nodes": -1}}, {"stats": None}],
}
E = {
    e["properties"]["data"]["properties"]["kind"]["const"]: e["properties"]["code"]["const"]
    for e in schema["$defs"]["Error"]["oneOf"]
}
need = {
    "illegalMove": {"index": 0, "move": "e2e9"},
    "gameOver": {"status": over},
    "invalidParams": {"field": "limits"},
    "unsupportedFeature": {"feature": "ponder"},
    "invalidOption": {"option": "threads"},
}
good["Error"] = [
    {"code": c, "message": "no", "data": {"kind": k, **need.get(k, {})}}
    for k, c in E.items()
    if k not in ("parseError", "notInitialized", "unsupportedVersion")
] + [
    {"code": 3, "message": "no", "data": {"kind": "unsupportedRules", "setting": "betrayal"}},
    {
        "code": 5,
        "message": "",
        "data": {"kind": "illegalMove", "index": 1, "move": "", "in": "only"},
    },
]
busy = {"code": 7, "message": "no", "data": {"kind": "busy"}}
wrong["Error"] = [
    {},
    without(busy, "code"),
    without(busy, "message"),
    without(busy, "data"),
    {**busy, "code": "7"},
    {**busy, "code": 6},
    {**busy, "message": None},
    {**busy, "data": {}},
    {**busy, "data": {"kind": "tired"}},
    {"code": 5, "message": "no", "data": {"kind": "illegalMove"}},
    {"code": 5, "message": "no", "data": {"kind": "illegalMove", "index": -1, "move": "x"}},
    {"code": 6, "message": "no", "data": {"kind": "gameOver"}},
    {"code": 9, "message": "no", "data": {"kind": "unsupportedFeature"}},
]
results = []
for t in good:
    for ok, values in ((True, good[t]), (False, wrong[t])):
        for v in values:
            fit = (
                fits(
                    "ProgressNotification",
                    {"jsonrpc": "2.0", "method": "progress", "params": {"search": 1, **v}},
                )
                if t == "Progress"
                else fits(t, v)
            )
            if fit != ok:
                sys.exit(f"{t}: the schema says {fit}: {json.dumps(v)}")
            results.append({"type": t, "value": v, "ok": ok})
params = (
    [
        {"type": "SearchParams", "value": v}
        for v in (
            ARGS,
            full,
            think,
            quick,
            {**ARGS, "limits": {"infinite": True}, "progress": False},
        )
    ]
    + [
        {"type": "LegalMovesParams", "value": {"rules": c["rules"], "position": c["position"]}}
        for c in cases[::7]
    ]
    + [
        {"type": "SetOptionsParams", "value": opts},
        {"type": "SetOptionsParams", "value": {"options": {}}},
        {"type": "PonderHitParams", "value": {"search": 3, "clock": clock(1)}},
        {"type": "StopParams", "value": {"search": "a", "discard": False}},
        {"type": "StopParams", "value": {"search": 1}},
    ]
)
for p in params:
    if not fits(
        p["type"].replace("Params", "Request"),
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": schema["$defs"][p["type"].replace("Params", "Request")]["properties"][
                "method"
            ]["const"],
            "params": p["value"],
        },
    ):
        sys.exit(f"does not fit: {p}")
RX = re.compile(schema["$defs"]["Move"]["pattern"].replace("^", "", 1).rstrip("$"))


def move(text):
    if not RX.fullmatch(text):
        return None
    if text == "done":
        return {"kind": "done"}
    m = re.fullmatch(r"(?:([A-Z])\*(..)|(..)(..))([x=]?)(?:\^(\d+))?(!?)", text)
    betray = [int(c) for c in m[6] or ""]
    return (
        {"kind": "drop", "piece": m[1], "to": m[2], "betray": betray, "done": m[7] == "!"}
        if m[1]
        else {
            "kind": "board",
            "from": m[3],
            "to": m[4],
            "action": {"": "move", "=": "stack", "x": "capture"}[m[5]],
            "betray": betray,
        }
    )


moves = [
    {"text": t, "move": move(t)}
    for t in (
        "done",
        "e3e4",
        "e3e4=",
        "e3e4x",
        "a1i9",
        "i9a1x",
        "e3e4=^1",
        "e3e4=^2",
        "e3e4=^12",
        "P*e3",
        "M*a1",
        "P*e3!",
        "T*e4^1",
        "T*e4^2",
        "T*e4^12",
        "T*e4^1!",
        "",
        " ",
        "Done",
        "done!",
        "done ",
        " e3e4",
        "e3e4\n",
        "e3",
        "e3e",
        "e3e4+",
        "e3e4=^",
        "e3e4=^3",
        "e3e4=^21",
        "e3e4=^11",
        "e3e4^1",
        "e3e4x^1",
        "e3e4!",
        "e3e4==",
        "E3E4",
        "j1e1",
        "e0e1",
        "e1e0",
        "e10e1",
        "P*e3=",
        "P*e3x",
        "p*e3",
        "Q*e3",
        "P*",
        "Pe3",
        "P*e3!!",
        "P*e3!^1",
        "٣",
        "e３e4",
    )
]


def board(text):
    if not re.fullmatch(
        schema["$defs"]["Start"]["properties"]["board"]["pattern"].strip("^$"), text
    ):
        return None
    out = {}
    for i, row in enumerate(text.split("/")):
        f = 0
        for t, p, d in re.findall(r"\(([A-Za-z]+)\)|([A-Za-z])|(\d)", row):
            if d:
                f += int(d)
            else:
                if f > 8:
                    return None
                out["abcdefghi"[f] + str(9 - i)] = t or p
                f += 1
        if f != 9:
            return None
    return out


E = "/9" * 8
boards = [
    {"text": t, "squares": board(t)}
    for t in dict.fromkeys(
        [c["position"]["start"]["board"] for c in cases if "start" in c["position"]]
        + [
            "3lmg3/1y2n2y1/p1fspsf1p/9/9/9/P1FSPSF1P/1Y2N2Y1/3GML3",
            "9" + E,
            "MGLJSNRYF" + E,
            "PCAKTpcak" + E,
            "tmgljsnry" + E,
            "8(PpN)" + E,
            "(Pp)8" + E,
            "",
            "9",
            "9/9/9/9/9/9/9/9",
            "9" + E + "/9",
            "9" + E + " ",
            "8" + E,
            "9P" + E,
            "45" + E,
            "0P8" + E,
            "(P)8" + E,
            "()9" + E,
            "(PPPP)8" + E,
            "(Pp8" + E,
            "Pp)7" + E,
            "(P1)7" + E,
            "X8" + E,
            "(PX)8" + E,
            "/" + E,
            "8PP" + E,
        ]
    )
]
assert (
    sum(m["move"] is None for m in moves) == 33 and sum(b["squares"] is None for b in boards) == 19
), (sum(m["move"] is None for m in moves), sum(b["squares"] is None for b in boards))

out = {
    "scenarios.json": {"protocol": "0.1", "setups": setups, "scenarios": S},
    "vectors.json": {
        "protocol": "0.1",
        "results": results,
        "params": params,
        "moves": moves,
        "boards": boards,
    },
}


def dump(value, indent=1):
    """JSON with one entry a line: long enough to be complete, short enough to be read."""
    if indent > 2 or not isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    start, end = "[]" if isinstance(value, list) else "{}"
    names = [""] * len(value) if isinstance(value, list) else [f'"{name}": ' for name in value]
    entries = value if isinstance(value, list) else value.values()
    lines = [
        " " * indent + name + dump(entry, indent + 1)
        for name, entry in zip(names, entries, strict=True)
    ]
    return f"{start}\n" + ",\n".join(lines) + f"\n{' ' * (indent - 1)}{end}"


for name, value in out.items():
    text = dump(value) + "\n"
    path = ROOT / "client" / name
    if "--check" not in sys.argv:
        path.write_text(text, encoding="utf-8", newline="\n")
    elif path.read_text(encoding="utf-8") != text:
        sys.exit(f"{path} is not what would be written")
print(
    f"{len(S)} scenarios, {len(results)} results, {len(params)} params, "
    f"{len(moves)} moves, {len(boards)} boards"
)
