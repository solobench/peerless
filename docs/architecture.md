# How it works

```text
your assistant, or a terminal
        |
   cli.py / hosttools.py          what you can ask for
        |
   track.py                       reads the folder, writes events, asks for the decision
        |
        +-- staged.py             the exact bytes: staged, working or committed
        +-- journal.py            events, in order, never changed afterwards
        +-- decision.py           events + bytes -> one decision. No files, no clock, no network
        +-- progress.py           what one review round changed
        |
   engine.py                      one review: choose, send, collect, stop
        +-- evidence.py, memory.py   which lines, with secrets removed
        +-- peers.py                 one reviewer in the macOS sandbox
        +-- meter.py                 reserves calls before they are made
```

`builds.py`, `plans.py`, `handover.py` and `room.py` add plans, builds, handing over and the conversation on the same events.

## The local page

`viewer.py` serves the page to this computer only. The address works once. After that a cookie, the host, the origin and a header are checked for every request. `desk.py` is the only way from the page to an action. `ask` describes it and returns a key, `do` uses the key up. Between the two, the files, the task and its records have to stay the same.

The page has one set of components, `web/ui.js`, and two sources of data. `web/live.js` reads your project. `web/demo.js` is a script with invented people and has no access to the server. Text is never turned into HTML.

## The staged version

Git's index is read directly, without filters, hooks or a checkout. Reviewers and tests get a private copy made from those bytes. The version has an identity made from the bytes, the base, the rules in effect and what was left out. If any of these change, it is a different version, and earlier answers stay with the earlier one.

## Events, then a decision

What happened is recorded: asked, answered, failed, tested, decided by you. The status is worked out from that each time. A late or repeated event cannot leave a wrong status behind, and the terminal, the assistants, the local page and a receipt cannot disagree.

Three things stay separate: who answered for which version, whether that is the version you have now, and what the tests showed. They are never mixed into a score. `tests/test_decision.py` holds the table of cases, with wrong rules that must fail it.

## One review

1. The question and the changed files decide how many reviewers and which size of model. You can name them yourself.
2. The changed lines come first, then what they depend on. What does not fit is listed, and a required line that is missing makes the review partial.
3. Reviewers answer independently, in a fixed form, with file and line. An answer that points to lines they were not shown is dropped.
4. Another round happens only for an open question. Agreement, repetition and the limit end it.

An interrupted call counts as "maybe used". Peerless does not repeat it on its own.

## Folders

| Place | Content |
| --- | --- |
| `~/.peerless` | the program, one folder for each version, your settings, backups of changed settings |
| `~/Library/Application Support/Peerless` | records, readable only by you |
| the settings of your assistants | one entry for Peerless and a short note on when to use it |

`PEERLESS_HOME` and `PEERLESS_STATE` move the first two.
