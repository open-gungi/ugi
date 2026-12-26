# Changelog

## 0.1, a draft

The first version, not final yet. It has

- the text of the protocol, with two rulesets, `ligungi-0.26` and `gungijs-3.6`;
- a schema for every message, and the same in a form for code generators;
- 74 conformance cases;
- what client libraries do, and their tests: 75 scenarios, vectors, and P1 to P20 with real programs.

### Since it became public

2026-12-26, after the four client libraries had been compared with each other:

- **Which JSON** (`ugi.md`, section 2): a message has no byte order mark, no half of a surrogate pair, no number too large for a double, no name twice in an object, and at most 100 levels.
- **When a client ends the session** (section 2): over what the schema does not allow, and not over what only the text asks for.
- **Client libraries** (`client/client.md`): after its end the session's error comes first (rule 3). What waits is also limited to 16 MiB (6). A field that means nothing where it stands is ignored (8). A time limit counts from the call, and the call fails at once when it passes (11). A signal can be told from being killed by the library (12). An engine has ended when its process has, whoever holds its pipes; an error in the program's function for the standard error does not stop the reading; no batch files (13). A search that the program lets go of is stopped (15).
- **Tests:** 13 scenarios more, `{"$number": ...}` for numbers that have to be written in a certain way, `"needs"` for scenarios that not every language can play, and P18 to P20.
