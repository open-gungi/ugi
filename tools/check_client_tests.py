"""Tests the tests of client/: scenarios.json and the results of vectors.json.

    python tools/check_client_tests.py [SCENARIO...]

They are played against a small client, to show that a client can pass them all, and then against the
same client with one fault at a time, to show that they find it.

The client here is no library: it has no threads and starts no program, and time passes only when a
step waits for it. But it shows how little there is to it.
"""

import functools
import json
import math
import pathlib
import re
import sys

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[1]
MIB = 2**20
FOREVER = 10**9
QUIT = b'{"jsonrpc":"2.0","method":"quit"}\n'


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


schema = load("ugi.schema.json")


@functools.cache
def validator(name):
    part = {"$schema": schema["$schema"], "$ref": f"#/$defs/{name}", "$defs": schema["$defs"]}
    return Draft202012Validator(part)


def fits(name, value):
    return validator(name).is_valid(value)


# ---- the client

RESULTS = {
    "initialize": "InitializeResult",
    "legalMoves": "LegalMovesResult",
    "search": "SearchResult",
    "stop": "StopResult",
}

# Each is a way in which a client can be wrong. Two in one text belong together.
FAULTS = [
    "later-calls-hang",
    "same-ids",
    "null-for-absent",
    "floats",
    "sends-any-length",
    "sends-before-the-answer",
    "leaves-input-open",
    "open-calls-hang",
    "no-stop-after-time",
    "forgets-late-calls",
    "takes-half-a-line",
    "no-crlf cr-is-no-json",
    "one-byte-short",
    "any-length",
    "no-empty-lines",
    "waits-for-the-end-of-the-line",
    "one-line-a-piece",
    "any-bytes",
    "skips-noise",
    "no-jsonrpc-needed",
    "strict-notifications",
    "lenient-progress",
    "late-progress",
    "newest-first",
    "first-come",
    "ignores-unknown-ids",
    "result-before-error",
    "keeps-answered",
    "errors-end-all",
    "no-error-data",
    "strict-info",
    "any-result",
    "any-version",
    "reads-by-letters",
    "sends-by-letters",
    "sends-by-params",
    "nan",
    "loses-lines",
    "no-progress-after-stop",
    "loose-ids",
    "any-error",
    "no-message",
    "big-integers",
    "loses-scores",
    "sends-anything",
    "always-quits",
    "quit-overtakes",
    "close-forgets-what-waits",
    "closes-before-all-is-sent",
    "looks-at-params-first",
    "looks-at-length-first",
    "sends-large-integers",
    "drops-what-was-not-wanted",
    "no-minus-zero",
    "looks-at-any-winner",
    "looks-at-any-status",
    "fears-escapes",
    "few-levels",
    "skips-blanks",
    "ends-at-nul",
    "takes-a-byte-order-mark",
    "takes-half-a-letter",
    "takes-any-number",
]


class Call:
    """What a method of the client gives: something that ends with a result or in another way."""

    def __init__(self, method):
        self.method = method
        self.state = "open"
        self.value = None
        self.progress = []
        self.late = False

    def end(self, state, value=None):
        if self.state == "open":
            self.state, self.value = state, value


class Client:
    """The engine's output comes in through `feed` and `engine_ended`. `engine` is its input."""

    def __init__(self, engine, faults=()):
        self.engine = engine
        self.faults = set(faults)
        self.waiting = []  # what is in line to be written
        self.closing = False  # the input is closed behind it
        self.buffer = b""  # the beginning of a line that has not ended
        self.open = {}  # the calls without an answer, by id
        self.ended = None  # why the session has ended
        self.number = 0
        self.timers = []

    def fault(self, name):
        return name in self.faults

    # ---- what the program calls

    def start(self, limit=None):
        call = self.request("initialize", {"versions": ["0.1"], "client": {"name": "check"}}, limit)
        if self.fault("sends-before-the-answer"):
            self.request("ping")
        return call

    def stop(self, search, discard=None):
        return self.request("stop", {"search": search.id, **given(discard=discard)})

    def ponder_hit(self, search, clock=None):
        return self.request("ponderHit", {"search": search.id, **given(clock=clock)})

    def close(self):
        call = Call("close")
        if not self.ended:
            if self.fault("close-forgets-what-waits"):
                self.waiting.clear()
            self.waiting.insert(0 if self.fault("quit-overtakes") else len(self.waiting), QUIT)
            self.over("closed")
        call.end("result", {})
        return call

    def request(self, method, params=None, limit=None):
        call = Call(method)
        message = {"jsonrpc": "2.0", "id": 1, "method": method, **given(params=params)}
        wrong = not self.may_be_sent(message)
        if self.ended and not self.fault("later-calls-hang"):
            long = len(json.dumps(params)) > MIB
            if wrong and self.fault("looks-at-params-first"):
                call.end("fails", "invalid")
            elif long and self.fault("looks-at-length-first"):
                call.end("fails", "tooLong")
            else:
                call.end("fails", self.ended)
            return call
        if wrong:
            call.end("fails", "invalid")
            return call
        call.params = params or {}
        self.number += 1
        call.id = message["id"] = 1 if self.fault("same-ids") and method == "ping" else self.number
        if self.fault("null-for-absent") and method == "search":
            message["params"] = {"game": None, **params}
        if self.fault("floats") and method == "setOptions":
            options = params["options"].items()
            message["params"] = {
                "options": {k: float(v) if type(v) is int else v for k, v in options}
            }
        text = json.dumps(message, ensure_ascii=False)
        length = len(text.encode())
        if self.fault("sends-by-letters"):
            length = len(text)
        if self.fault("sends-by-params"):
            length = len(json.dumps(params))
        if length > MIB and not self.fault("sends-any-length"):
            call.end("fails", "tooLong")
            return call
        self.open[call.id] = call
        self.waiting.append(text.encode() + b"\n")
        self.write()
        if limit is not None:
            self.timers.append((limit, call))
        return call

    def may_be_sent(self, message):
        method = message["method"]
        if self.fault("sends-anything"):
            return True
        if method == "setOptions" and not self.fault("sends-large-integers"):
            for value in message["params"]["options"].values():
                if type(value) is int and abs(value) >= 2**53:
                    return False
        return fits(method[0].upper() + method[1:] + "Request", message)

    # ---- the session

    def write(self):
        """Write what waits, as far as the engine takes it."""
        while self.waiting and self.engine.reads:
            self.engine.take(self.waiting.pop(0))
        if self.closing and (not self.waiting or self.fault("closes-before-all-is-sent")):
            self.engine.input_closed = True

    def over(self, why):
        if self.ended:
            return
        self.ended = why
        if self.fault("always-quits") and why == "timeout":
            self.waiting.append(QUIT)
        if not (self.fault("leaves-input-open") and why == "broken"):
            self.closing = True
        self.write()
        if not self.fault("open-calls-hang"):
            for call in self.open.values():
                call.end("fails", why)

    def pass_time(self, ms):
        for limit, call in self.timers:
            if ms >= limit and call.state == "open":
                call.end("fails", "timeout")
                call.late = True
                if call.method == "initialize":
                    self.over("timeout")
                elif call.method == "search" and not self.fault("no-stop-after-time"):
                    self.stop(call, True)
                if self.fault("forgets-late-calls"):
                    self.open.pop(call.id, None)
        self.timers = []

    # ---- what the engine sends

    def engine_ended(self):
        if self.fault("takes-half-a-line") and self.buffer:
            self.message(self.buffer)
        self.over("ended")

    def length(self, line):
        letters = self.fault("reads-by-letters")
        return len(line.decode("utf-8", "replace")) if letters else len(line)

    def feed(self, data):
        self.buffer += data
        most = MIB - 1 if self.fault("one-byte-short") else MIB
        while (at := self.buffer.find(b"\n")) >= 0 and not self.ended:
            line, self.buffer = self.buffer[:at], self.buffer[at + 1 :]
            if line.endswith(b"\r") and not self.fault("no-crlf"):
                line = line[:-1]
            if self.length(line) > most and not self.fault("any-length"):
                self.over("broken")
            elif line or self.fault("no-empty-lines"):
                self.message(line)
        # One byte more, because it could be the \r of the end of the line.
        too_long = self.length(self.buffer) > MIB + 1
        if too_long and not self.fault("waits-for-the-end-of-the-line"):
            self.over("broken")
        if self.fault("one-line-a-piece"):
            self.buffer = b""

    def message(self, line):
        """Deal with one line."""
        if self.fault("cr-is-no-json") and line.endswith(b"\r"):
            return self.over("broken")
        if self.fault("skips-blanks") and not line.strip():
            return None
        if self.fault("ends-at-nul"):
            line = line.partition(b"\0")[0]
        if self.fault("takes-a-byte-order-mark"):
            line = line.removeprefix("\ufeff".encode())
        try:
            message = self.parsed(line)
        except (ValueError, RecursionError):
            return None if self.fault("skips-noise") else self.over("broken")
        if not isinstance(message, dict):
            return self.over("broken")
        if message.get("jsonrpc") != "2.0" and not self.fault("no-jsonrpc-needed"):
            return self.over("broken")
        # These say whether the message is one that an engine may send now.
        good = self.notification(message) if "method" in message else self.response(message, line)
        return None if good else self.over("broken")

    def parsed(self, line):
        def constant(name):  # NaN and Infinity, which Python takes for JSON
            if not self.fault("nan"):
                raise ValueError(name)

        def number(text):
            if self.fault("no-minus-zero") and text == "-0":
                raise ValueError(text)
            if math.isinf(float(text)) and not self.fault("takes-any-number"):
                raise ValueError(text)
            return int(text) if text.lstrip("-").isdigit() else float(text)

        text = line.decode("utf-8", "replace" if self.fault("any-bytes") else "strict")
        message = json.loads(text, parse_constant=constant, parse_int=number, parse_float=number)
        if re.search(r"\\u[dD][89a-fA-F]", text):
            if self.fault("fears-escapes"):
                raise ValueError("half of a surrogate pair")
            if not self.fault("takes-half-a-letter"):
                json.dumps(message, ensure_ascii=False).encode()  # fails at half of a pair
        if self.fault("few-levels") and levels(message) > 64:
            raise ValueError("too deep")
        return message

    def notification(self, message):
        if message["method"] != "progress":
            return not self.fault("strict-notifications")
        params = message.get("params")
        id_ = params.get("search") if isinstance(params, dict) else None
        search = self.open.get(id_) if type(id_) in (str, int) else None
        if search is None:
            return self.fault("lenient-progress")
        if not fits("ProgressNotification", {**message, "params": params}):
            return False
        if self.fault("loses-lines"):
            params = {k: v for k, v in params.items() if k != "lines"}
        stopping = any(call.method == "stop" for call in self.open.values())
        if search.late and not self.fault("late-progress"):
            return True
        if search.params.get("progress") is False and self.fault("drops-what-was-not-wanted"):
            return True
        if not (stopping and self.fault("no-progress-after-stop")):
            search.progress.append(params)
        if self.fault("newest-first"):
            search.progress.sort(key=lambda p: -p.get("stats", {}).get("nodes", 0))
        return True

    def response(self, message, line):
        id_ = message.get("id")
        if self.fault("loose-ids") and isinstance(id_, str) and id_.isdigit():
            id_ = int(id_)
        call = self.open.get(id_) if type(id_) in (str, int) else None
        if self.fault("first-come") and call is not None:
            id_, call = next(iter(self.open.items()))
        if call is None:
            return self.fault("ignores-unknown-ids")
        is_result = "result" in message
        if is_result == ("error" in message) and not (
            self.fault("result-before-error") and is_result
        ):
            return False
        if not self.fault("keeps-answered"):
            del self.open[id_]
        good = self.result(call, message, line) if is_result else self.error(call, message["error"])
        if not good:
            call.end("fails", "broken")
        return good

    def error(self, call, error):
        if not fits("Error", error) and not (
            self.fault("any-error")
            and isinstance(error, dict)
            and isinstance(error.get("data"), dict)
            and "kind" in error["data"]
            and "code" in error
        ):
            return False
        if self.fault("errors-end-all"):
            return False
        status = error["data"].get("status", {})
        if self.fault("looks-at-any-status") and not isinstance(status, dict):
            return False
        value = {"kind": error["data"]["kind"], "code": error["code"]}
        if not self.fault("no-message"):
            value["message"] = error.get("message")
        data = {k: v for k, v in error["data"].items() if k != "kind"}
        if data and not self.fault("no-error-data"):
            value["data"] = data
        call.end("error", value)
        if call.method == "initialize":
            self.over("closed")
        return True

    def result(self, call, message, line):
        value = message["result"]
        if self.fault("any-result"):
            good = isinstance(value, dict)
        else:
            good = fits(RESULTS.get(call.method, "PingResult"), value)
            good = good or (self.fault("big-integers") and str(2**53) in line.decode())
        if not good:
            return False
        if call.method == "initialize":
            if value["version"] != "0.1" and not self.fault("any-version"):
                return False
            if self.fault("strict-info") and any(o["type"] == "button" for o in value["options"]):
                return False
        winner = value.get("status", {}).get("winner")
        if self.fault("looks-at-any-winner") and winner not in (None, "white", "black"):
            return False
        if self.fault("loses-scores") and call.method == "search":
            text = json.dumps(value).replace('"cp"', '"x-cp"').replace('"mate"', '"x-mate"')
            value = json.loads(text)
        call.end("result", value)
        return True


def levels(value):
    if not isinstance(value, (dict, list)):
        return 0
    inner = value.values() if isinstance(value, dict) else value
    return 1 + max(map(levels, inner), default=0)


def given(**fields):
    """The fields that have a value."""
    return {name: value for name, value in fields.items() if value is not None}


# ---- the test


class Engine:
    """The engine's input, as the steps see it."""

    def __init__(self):
        self.reads = True
        self.input_closed = False
        self.arrived = []

    def take(self, data):
        if not self.input_closed:
            self.arrived.append(json.loads(data))


def need(ok, what):
    if not ok:
        raise AssertionError(what)


def short(value, length=200):
    return json.dumps(value, ensure_ascii=False)[:length]


def equal(want, got):
    """The same JSON. Numbers have to be of one kind too: 4 is not 4.0."""
    if want == "*":
        return got is not None
    if isinstance(want, dict):
        same_names = isinstance(got, dict) and want.keys() == got.keys()
        return same_names and all(equal(want[k], got[k]) for k in want)
    if isinstance(want, list):
        return isinstance(got, list) and len(want) == len(got) and all(map(equal, want, got))
    return type(want) is type(got) and want == got


def holds(want, got):
    """The same, but `got` may say more: what the types do not have is not looked at."""
    if isinstance(want, dict):
        return isinstance(got, dict) and all(k in got and holds(want[k], got[k]) for k in want)
    if isinstance(want, list):
        return isinstance(got, list) and len(want) == len(got) and all(map(holds, want, got))
    return want == got


def other_type(id_):
    if isinstance(id_, int):
        return str(id_)
    return int(id_) if id_.isdigit() else id_ + " "


class Play:
    """Plays a scenario. Each kind of step has a method: `on_` and its name."""

    def __init__(self, setups, faults=()):
        self.setups = setups
        self.engine = Engine()
        self.client = Client(self.engine, faults)
        self.ids = {}
        self.calls = {}

    def run(self, steps):
        """Give None, or what is wrong."""
        for number, step in enumerate(steps, 1):
            try:
                self.step(step)
            except AssertionError as error:
                return f"step {number} {short(step, 120)}: {error}"
        return None

    def step(self, step):
        kind = next(iter(step))
        getattr(self, f"on_{kind}")(step)

    def filled(self, value):
        """Put in the ids for their names, and the texts that are only described."""
        if isinstance(value, dict):
            if set(value) == {"$repeat"}:
                text, times = value["$repeat"]
                return text * times
            if set(value) == {"$number"}:
                return f"$number {value['$number']}"  # see `line`
            return {k: self.filled(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.filled(v) for v in value]
        if isinstance(value, str) and value.startswith("$~"):
            return other_type(self.ids[value[2:]])
        if isinstance(value, str) and value.startswith("$"):
            return self.ids[value[1:]]
        return value

    def on_setup(self, step):
        for each in self.setups[step["setup"]]:
            self.step(each)

    def on_call(self, step):
        method, limit, client = step["call"], step.get("timeoutMs"), self.client
        args = self.filled(step["args"]) if "args" in step else None
        if method == "open":
            call = client.start(limit)
        elif method == "close":
            call = client.close()
        elif method == "stop":
            call = client.stop(self.calls[args["of"]], args.get("discard"))
        elif method == "ponderHit":
            call = client.ponder_hit(self.calls[args["of"]], args.get("clock"))
        else:
            call = client.request(method, args, limit)
        self.calls[step["as"]] = call

    # ---- what the engine reads

    def on_read(self, step):
        want, arrived = step["read"], self.engine.arrived
        if not arrived:
            self.client.pass_time(FOREVER)
        need(arrived, "nothing was sent")
        got = arrived.pop(0)
        need(got["method"] == want["method"], f"{got['method']} was sent")
        params = got.get("params", {})
        need(equal(self.filled(want.get("params", {})), params), f"params {short(params)}")
        if "as" in step:
            need(got["id"] not in self.ids.values(), "an id twice")
            self.ids[step["as"]] = got["id"]

    def on_engineStopsReading(self, _):
        self.engine.reads = False

    def on_engineReadsOn(self, _):
        self.engine.reads = True
        self.client.write()

    def on_silent(self, _):
        need(not self.engine.arrived, f"sent {short(self.engine.arrived[:1])}")

    def on_inputClosed(self, _):
        need(self.engine.input_closed, "the input is open")

    # ---- what the engine writes

    def line(self, message, end="\n"):
        text = json.dumps(self.filled(message), ensure_ascii=False)
        return (re.sub(r'"\$number ([^"]*)"', r"\1", text) + end).encode()

    def on_write(self, step):
        data = self.line(step["write"], step.get("end", "\n"))
        size = step.get("pieces", len(data))
        for at in range(0, len(data), size):
            self.client.feed(data[at : at + size])

    def on_writeAll(self, step):
        self.client.feed(b"".join(map(self.line, step["writeAll"])))

    def on_writeText(self, step):
        self.client.feed(self.filled(step["writeText"]).encode())

    def on_writeHex(self, step):
        self.client.feed(bytes.fromhex(step["writeHex"]))

    def on_writeLong(self, step):
        def line(pad):
            params = {"search": self.ids["s"], "x-pad": pad}
            message = {"jsonrpc": "2.0", "method": "progress", "params": params}
            return json.dumps(message, separators=(",", ":")).encode()

        self.client.feed(line("a" * (step["writeLong"] - len(line("")))) + b"\n")

    def on_writeMany(self, step):
        for nodes in range(1, step["writeMany"] + 1):
            params = {"search": self.ids[step["of"]], "stats": {"nodes": nodes}}
            self.client.feed(self.line({"jsonrpc": "2.0", "method": "progress", "params": params}))

    def on_engineEnds(self, _):
        self.client.engine_ended()

    # ---- how the calls end

    def ending(self, name, state):
        call = self.calls[name]
        if call.state == "open":
            self.client.pass_time(FOREVER)
        need(call.state == state, f"{name} is {call.state} {short(call.value)}")
        return call.value

    def on_result(self, step):
        value = self.ending(step["result"], "result")
        need(holds(step["is"], value), f"it is {short(value)}")

    def on_error(self, step):
        value = self.ending(step["error"], "error")
        need(equal(step["is"], value), f"it is {short(value)}")

    def on_fails(self, step):
        why = self.ending(step["fails"], "fails")
        need(why == step["why"], f"it is {why}")

    def on_open(self, step):
        need(self.calls[step["open"]].state == "open", "it has ended")

    def on_progress(self, step):
        progress = self.calls[step["progress"]].progress
        nodes = [p["stats"]["nodes"] for p in progress if "stats" in p]
        if "nodes" in step:
            need(nodes == step["nodes"], f"it is {nodes[:9]}")
        else:
            rising = nodes == sorted(nodes)
            need(rising and nodes[-1:] == [step["last"]], f"it is {nodes[-9:]}")

    def on_took(self, step):
        """Only for the vectors: the newest progress has these fields."""
        call = self.calls[step["took"]]
        need(call.state == "open", f"it is {call.state}")
        need(holds(step["is"], call.progress[-1]), f"it is {short(call.progress[-1:])}")


# ---- the vectors

SEARCH = {
    "rules": {"format": "advanced", "ruleset": "ligungi-0.26"},
    "position": {"moves": []},
    "limits": {"infinite": True},
}
# For each type a call that can have such a result.
CALLS = {
    "SearchResult": ("search", SEARCH),
    "LegalMovesResult": ("legalMoves", {k: SEARCH[k] for k in ("rules", "position")}),
    "PingResult": ("ping", None),
    "Error": ("ping", None),
}


def steps_for(vector, setups):
    """A scenario in which the engine sends this value."""
    type_, value = vector["type"], vector["value"]
    response = {"jsonrpc": "2.0", "id": "$c", "error" if type_ == "Error" else "result": value}
    searching = [
        {"setup": "ready"},
        {"call": "search", "as": "s", "args": SEARCH},
        {"read": {"method": "search", "params": SEARCH}, "as": "s"},
    ]
    if type_ == "InitializeResult":
        opening = setups["ready"][0]
        steps = [{**opening, "as": "c"}, {**setups["ready"][1], "as": "c"}]
    elif type_ == "StopResult":
        steps = [
            *searching,
            {"call": "stop", "as": "c", "args": {"of": "s"}},
            {"read": {"method": "stop", "params": {"search": "$s"}}, "as": "c"},
        ]
    elif type_ == "Progress":
        params = {"search": "$s", **value}
        response = {"jsonrpc": "2.0", "method": "progress", "params": params}
        steps = searching
    else:
        method, params = CALLS[type_]
        steps = [
            {"setup": "ready"},
            {"call": method, "as": "c", **given(args=params)},
            {"read": {"method": method, **given(params=params)}, "as": "c"},
        ]
    return [*steps, {"write": response}, ending_for(vector)]


def ending_for(vector):
    type_, value = vector["type"], vector["value"]
    name = "s" if type_ == "Progress" else "c"
    if not vector["ok"]:
        return {"fails": name, "why": "broken"}
    known = {k: v for k, v in value.items() if k != "later"}
    if type_ == "Progress":
        return {"took": name, "is": known}
    if type_ == "Error":
        data = {k: v for k, v in known["data"].items() if k != "kind"}
        is_ = {k: known[k] for k in ("code", "message")}
        return {
            "error": name,
            "is": {"kind": known["data"]["kind"], **is_, **given(data=data or None)},
        }
    return {"result": name, "is": known}


# ---- all of it


def main(only):
    file, vectors = load("client/scenarios.json"), load("client/vectors.json")["results"]
    setups, scenarios = file["setups"], file["scenarios"]
    unknown = set(only) - {scenario["id"] for scenario in scenarios}
    if unknown:
        sys.exit(f"no such scenario: {', '.join(unknown)}")

    def wrong_scenarios(some, faults=()):
        for scenario in some:
            wrong = Play(setups, faults).run(scenario["steps"])
            if wrong:
                yield scenario["id"], wrong

    def wrong_vectors(faults=()):
        for number, vector in enumerate(vectors):
            wrong = Play(setups, faults).run(steps_for(vector, setups))
            if wrong:
                yield f"result {number} {short(vector, 120)}", wrong

    chosen = [scenario for scenario in scenarios if not only or scenario["id"] in only]
    bad = [f"{name}: {wrong}" for name, wrong in [*wrong_scenarios(chosen), *wrong_vectors()]]
    bad += undocumented_steps(setups, scenarios)
    if bad:
        sys.exit("\n".join(bad))
    print(f"the client passes {len(chosen)} scenarios and the vectors of results")
    if only:
        return

    # A flood takes long, so it is played only for a fault that nothing else has found.
    floods = [s for s in scenarios if any("writeMany" in step for step in s["steps"])]
    others = [s for s in scenarios if s not in floods]
    missed = []
    for fault in FAULTS:
        found = [name for name, _ in wrong_scenarios(others, fault.split())]
        if not found and any(wrong_vectors(fault.split())):
            found = ["the vectors"]
        if not found:
            found = [name for name, _ in wrong_scenarios(floods, fault.split())]
        if not found:
            missed.append(fault)
        more = " and more" if len(found) > 4 else ""
        print(f"{'found' if found else 'NOT FOUND':10}{fault:34}{', '.join(found[:4])}{more}")
    tested = {rule for scenario in scenarios for rule in scenario["rules"]}
    client_md = (ROOT / "client/client.md").read_text(encoding="utf-8")
    rules = {int(number) for number in re.findall(r"^(\d+)\. \*\*", client_md, re.MULTILINE)}
    print(f"rules without a scenario: {sorted(rules - tested)} (15 is each language's own)")
    if missed:
        sys.exit(f"faults that no test finds: {', '.join(missed)}")


def undocumented_steps(setups, scenarios):
    client_md = (ROOT / "client/client.md").read_text(encoding="utf-8")
    lists = [*setups.values(), *(scenario["steps"] for scenario in scenarios)]
    kinds = sorted({next(iter(step)) for steps in lists for step in steps})
    return [
        f"client.md does not explain the step {k}" for k in kinds if f'{{"{k}":' not in client_md
    ]


if __name__ == "__main__":
    main(sys.argv[1:])
