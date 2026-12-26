# Universal Gungi Interface (UGI)

UGI is a protocol between two programs: one that shows or runs games of Gungi, and one that plays Gungi. Any program that speaks it can use any engine that speaks it. It is for Gungi what UCI is for chess.

The program with the board is the *client*: a website, an app, a match runner. It keeps the game, the clocks and the result. The other is the *engine*. It is asked one kind of question: what would you play here? The two send each other lines of JSON:

```
> {"jsonrpc":"2.0","id":3,"method":"search","params":{"rules":{"format":"advanced","ruleset":"ligungi-0.26"},"position":{"moves":["M*e1","M*e9"]},"limits":{"timeMs":2000}}}
< {"jsonrpc":"2.0","id":3,"result":{"move":"P*e3"}}
```

**This is version 0.1, a draft.** Everything may still change, and so far only test engines speak it. The protocol is in [ugi.md](ugi.md).

## Who it is for

- **You write an engine.** Read [ugi.md](ugi.md). It needs no library: an engine reads lines and writes lines. The [cases](#testing-an-engine) tell you whether you play by the same rules as others.
- **You write a program that uses engines.** Take a client library if there is one for your language: there are four, for [TypeScript](https://github.com/open-gungi/ugi-ts), [Python](https://github.com/open-gungi/ugi-py), [Rust](https://github.com/open-gungi/ugi-rs) and [C++](https://github.com/open-gungi/ugi-cpp). They start an engine, ask it and stop it.
- **You write such a library.** Read [client/client.md](client/client.md) too. It says what all of them do alike, and has [tests](#testing-a-client) that you can use as they are.

## What is here

| | |
|---|---|
| [`ugi.md`](ugi.md) | The protocol. |
| `ugi.schema.json` | A JSON Schema for every message, to check messages with. |
| `ugi.types.schema.json` | The same in a form that code generators can read. Do not check messages with it: it allows more. |
| `examples/` | Two complete sessions, one message a line, each with who sent it. |
| `conformance/cases.json` | Positions with all their legal moves, for engines. |
| [`client/`](client/client.md) | What a client library does, and its tests: conversations in `scenarios.json`, values in `vectors.json`, and tests with real programs in the text. |
| `tools/` | What makes these files, and what checks them. |

## Testing an engine

`conformance/cases.json` has a list `cases`. Each has `rules` and `position`, which are the params of the method `legalMoves`, and `result`, the only right answer to it: the same moves in the same order, and the same `turn` and `status`. `about` says what the case is for, and `checkedWith` which rules engines gave this answer.

1. Start your engine and send `initialize`.
2. Take the cases whose `rules` are in the engine's answer; with `customRules`, also those whose ruleset is an object with settings that it can play.
3. Send `legalMoves` for each, and compare the answer with `result`.

If only a few differ, `about` tells you which rule to look at. `tools/reference.mjs` has all the rules in one file, written to be read, and can be asked about other positions.

Every message that the engine sends has to fit `EngineMessage` in `ugi.schema.json`, and the result in it the definition for its method, such as `SearchResult`. `examples/methods.jsonl` uses every method; what the client says there is a good first conversation. Section 10 of `ugi.md` says when an engine conforms.

## Testing a client

`client/scenarios.json` has conversations. Each is a list of steps: what the program calls, what the engine then reads, what it answers, and how the calls end. A test plays the engine over streams in memory, and does what the steps say; section 3.1 of `client/client.md` explains each kind. `client/vectors.json` has values to read, to refuse and to write. Sections 3.3 and 3.4 have what cannot be written as data: the tests with a real program, P1 to P20, and what a library checks about itself.

A library keeps a copy of the shared files in its folder `spec/`, so that its tests need nothing else. From here:

    python tools/copy_spec.py ../my-library          # copies them, or brings the copy up to date
    python tools/copy_spec.py --check ../my-library  # says whether the copy is that of today

The copy has two more files. `spec/SOURCE` has the version and the hash of the content. `spec/SHA256SUMS` has the hash of each file, so that a library can see without this repository that its copy is whole and unchanged: `sha256sum --check SHA256SUMS` in `spec/`, or better a test, which finds files that do not belong there as well. The hashes count every byte. So a library needs a `.gitattributes` with `* text=auto eol=lf`, or git changes the ends of the lines on Windows.

## Versions

The version is 0.1, and the client and the engine agree on one in their first messages. While it is a draft, any later 0.x may break it. From 1.0 on, a change of the second number only adds things, and only a change of the first may break them.

As long as 0.1 is a draft, it can change without a new number. Then the date at the top of `ugi.md` moves, with every change of the text, the schemas, the cases or the shared tests. The hash in `spec/SOURCE` tells apart what has the same date, and [CHANGELOG.md](CHANGELOG.md) says what has changed.

Rulesets have versions too, for example `ligungi-0.26`. What such a name means never changes; other rules get another name.

## Proposing a change

Open an [issue](https://github.com/open-gungi/ugi/issues) first, and say what goes wrong today: which two programs would misunderstand each other, or what cannot be said. Appendix C of `ugi.md` has the questions that are open already.

A change comes as one pull request with everything that belongs to it:

- the text, and the schema if a message changes;
- the date of the day at the top of `ugi.md`, also if only the schemas, the cases or the shared tests change;
- an example or a test that would have failed before: a case for a rule of the game, a scenario or a vector for a client;
- for a new ruleset its name with a version, its settings, where its rules can be read, and cases that two rules engines have answered which share no code;
- a line in the changelog.

`ugi.types.schema.json`, `conformance/cases.json` and the two files in `client/` are made by the tools. Do not edit them by hand: change the tool, and run it.

## Working on it

With [nix](https://nixos.org):

    nix flake check      # everything that has to be right
    nix run .#generate   # makes the generated files again, but for the cases
    nix fmt

Without it, Python 3.11 and Node 22 or later do. `pip install -r tools/requirements.txt` gets the one package that is needed.

| | |
|---|---|
| `python tools/check.py` | The text, the schemas, the examples and the cases say the same. |
| `python tools/check_client_tests.py` | A small client passes the shared tests, and with a fault planted in it, it does not. |
| `python tools/test_copy_spec.py` | Tests of `copy_spec.py`. |
| `python tools/make_types.py` | Makes `ugi.types.schema.json`. |
| `python tools/make_client_tests.py` | Makes `client/scenarios.json` and `client/vectors.json`. |
| `node tools/make_cases.mjs` | Makes `conformance/cases.json`. It asks three other rules engines, and says at its top where to get them. |

With `--check`, those that make files only say whether the files are up to date. For the cases that needs none of the other engines.

## License

MIT, for the protocol, its schemas, cases and tests as well as for the tools: see [LICENSE](LICENSE).
