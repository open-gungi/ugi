"""Makes ugi.types.schema.json out of ugi.schema.json: the same params, results and errors, in a
form that code generators can read.

    python tools/make_types.py [DIR] [--check]

DIR is another copy of the repository. With --check nothing is written: the file has to be what would
be written.

Generators stop at, or silently misread, `if`, `not`, `contains`, `const` on booleans and numbers,
`anyOf` of `required` and `patternProperties`, and a union of all messages comes out as nonsense.
With `default`, some write every value that nobody gave. So this file has none of them: its root is
one object with `params` and `result` for each method, `progress` and `error`. It says less than the
first schema: that a search has at least one limit, for example, is not in it. Do not check messages
with it.
"""

import copy
import json
import pathlib
import sys

args = [arg for arg in sys.argv[1:] if arg != "--check"]
ROOT = pathlib.Path(args[0]) if args else pathlib.Path(__file__).resolve().parents[1]
schema = json.loads((ROOT / "ugi.schema.json").read_text(encoding="utf-8"))
D = schema["$defs"]
DROP = (
    "default",
    "if",
    "then",
    "else",
    "not",
    "allOf",
    "contains",
    "patternProperties",
    "uniqueItems",
    "propertyNames",
)


def plain(o):
    """A part of the schema without what generators cannot read."""
    if isinstance(o, list):
        return [plain(x) for x in o]
    if not isinstance(o, dict):
        return o
    if "anyOf" in o and all(set(x) == {"required"} for x in o["anyOf"]):
        o = {k: v for k, v in o.items() if k != "anyOf"}
    if "const" in o and isinstance(o["const"], bool):
        o = {"type": "boolean"}
    out = {}
    for k, v in o.items():
        if k in DROP:
            continue
        out[k] = {n: plain(x) for n, x in v.items()} if k == "properties" else plain(v)
    if "enum" in out and "type" not in out:
        out["type"] = "string"
    big = 2**53 - 1
    if out.get("minimum") == -big:
        out.pop("minimum")
    if out.get("maximum") == big:
        out.pop("maximum")
    if out.get("type") == "object" and out.get("additionalProperties") is True:
        out.pop("additionalProperties")
    return out


defs = {
    k: plain(v)
    for k, v in D.items()
    if not k.endswith(("Request", "Notification", "Message", "Response"))
    and k not in ("Error", "Status", "Move")
}
defs["Move"] = {"type": "string", "description": D["Move"]["description"]}
over = D["Status"]["oneOf"][1]["properties"]
defs["Status"] = {
    "type": "object",
    "description": "Section 5.4. `winner` and `reason` are there if `over` is true; `winner` is null for a draw.",
    "properties": {
        "over": {"type": "boolean"},
        "winner": {"anyOf": [{"$ref": "#/$defs/Color"}, {"type": "null"}]},
        "reason": {"type": "string", "enum": over["reason"]["enum"]},
    },
    "required": ["over"],
}
data = {
    "kind": {
        "type": "string",
        "enum": [
            e["properties"]["data"]["properties"]["kind"]["const"] for e in D["Error"]["oneOf"]
        ],
    }
}
for e in D["Error"]["oneOf"]:
    for k, v in e["properties"]["data"]["properties"].items():
        if k != "kind":
            data[k] = {"type": "string"} if "const" in v else plain(v)
defs["ErrorData"] = {"type": "object", "properties": data, "required": ["kind"]}
defs["Error"] = {
    "type": "object",
    "description": "Section 9.",
    "properties": {
        "code": {"type": "integer"},
        "message": {"type": "string"},
        "data": {"$ref": "#/$defs/ErrorData"},
    },
    "required": ["code", "message", "data"],
}


def name(owner, field, new):
    """What stands inside another object gets a name, or every generator makes one up."""
    defs[new] = defs[owner]["properties"][field]
    defs[owner]["properties"][field] = {"$ref": f"#/$defs/{new}"}


root = {}
for k, v in D.items():
    if not k.endswith("Request"):
        continue
    method = v["properties"]["method"]["const"]
    params = k.replace("Request", "Params")
    defs[params] = plain(copy.deepcopy(v["properties"]["params"]))
    defs[params].setdefault("properties", {})
    root[method] = {
        "type": "object",
        "properties": {
            "params": {"$ref": f"#/$defs/{params}"},
            "result": {"$ref": f"#/$defs/{k.replace('Request', 'Result')}"},
        },
        "required": ["params", "result"],
    }
defs["ProgressParams"] = plain(D["ProgressNotification"]["properties"]["params"])
name("InitializeParams", "client", "ClientInfo")
name("InitializeResult", "engine", "EngineInfo")
name("Start", "hands", "Hands")
name("Start", "drafting", "Drafting")
defs["SupportedRules"] = defs["InitializeResult"]["properties"]["rules"]["items"]
defs["InitializeResult"]["properties"]["rules"]["items"] = {"$ref": "#/$defs/SupportedRules"}
root["progress"] = {"$ref": "#/$defs/ProgressParams"}
root["error"] = {"$ref": "#/$defs/Error"}
# Generators take the title for the name of the type.
defs = {k: {"title": k, **v} for k, v in defs.items()}
text = (
    json.dumps(
        {
            "$schema": schema["$schema"],
            "title": "Ugi",
            "description": "Made by tools/make_types.py from ugi.schema.json, for code generators only. On the wire each entry is what stands in params, result or error of a message.",
            "type": "object",
            "properties": root,
            "required": sorted(root),
            "$defs": dict(sorted(defs.items())),
        },
        indent=1,
        ensure_ascii=False,
    )
    + "\n"
)
out = ROOT / "ugi.types.schema.json"
if "--check" not in sys.argv:
    out.write_text(text, encoding="utf-8", newline="\n")
elif out.read_text(encoding="utf-8") != text:
    sys.exit(f"{out} is not what would be written")
