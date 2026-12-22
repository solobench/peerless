# What was tested, and how

Version 6.0.2, December 2026. **The live results are from 6.0.0 and were not repeated.** What changed since then, including the rules for when a review is finished, what is sent and what a test may read, was tested offline only. Three kinds of evidence, kept apart:

- **Live**: real assistants with real accounts, on the small sample project.
- **Offline**: automatic tests with stand-ins for the assistants. Everything else is real.
- **No**: not tested, or not supported.

One live run shows that a path works. It does not show how often a reviewer finds a bug.

## Assistants

| | Codex CLI 0.179.0 alpha | Claude Code 2.1.352 | Antigravity CLI 1.6.1 (Gemini) |
| --- | --- | --- | --- |
| Reviews your staged change | Live | Live | Live |
| Builds in a private copy | Live | Offline | Offline |
| Inspects what another one built | Offline | Offline | Live |
| Uses Peerless from inside the app | Live, command line | Live, command line | Offline |
| Continues a task from another assistant | Live | Offline | Offline |

The desktop apps use the same connection as the command line programs. They were not tested separately.

## Computers

| | Local checks and example | Reviews and builds |
| --- | --- | --- |
| macOS, Apple silicon | Live on macOS 27, offline in CI on macOS 15 | Live on macOS 27 |
| macOS, Intel | Offline, in CI on an Intel Mac with macOS 15 | No |
| Linux | No download yet | No, the isolation needs the macOS sandbox |
| Windows | No | No |

## Features

| | Evidence |
| --- | --- |
| Staged version differs from the file on screen, also in a subfolder or for part of a file | Live and offline |
| Deleted, renamed, executable, linked, binary, conflicted files, submodules, sparse and linked worktrees, line endings, Git LFS pointers | Offline. What cannot be reviewed as text is named, not guessed |
| Tests on the staged bytes, without network | Live and offline |
| Findings keep their identity after edits, fix needs an independent recheck | Offline |
| Plan, build, inspect, apply, undo | Live for one build, offline for the rest |
| Hand over, continue, one coordinator | Live from Claude to Codex, offline for all six directions |
| Local page and replay, light and dark, 320 pixels and wider, keyboard | Offline, with simulated reviewers. Chromium, and a shorter run in the WebKit of macOS 27. Not tried with a screen reader by a person |
| Compare alternatives, settle a claim with one test, combine fixes | Offline |
| Picture comparison | Offline |
| Receipts, checked against a later commit | Offline |
| Your own program as a reviewer | Offline |
| `peerless learn` | Experiment, off. Offline. It never changes a review |
| Interrupted at each step, full disk, damaged records, two windows at once | Offline |
| Update from 5.3.0, go back, remove | Offline, with the real 5.3.0 |

## How much is sent

Peerless picks the changed lines and the code that uses what changed. Measured on changes in this repository:

| Staged change in this repository | Changed files in full | What each reviewer gets |
| --- | --- | --- |
| one line in a large file | 24,119 | 2,832 |
| three lines in each of three files | 12,550 | 5,152 |
| 40 lines in one file | 9,134 | 4,662 |
| a file and its test | 4,163 | 5,095 |
| one line in a page of text | 2,541 | 2,725 |
| a new file of 24 lines | 114 | 2,576 |

Estimated tokens, one for every three bytes, with about 2,200 for the instructions included. A few tokens differ from run to run. **For small changes Peerless sends more than the files themselves.** Fewer tokens is not proof of an equally good review. Peerless names the linked files it left out, and [33 test cases](../tests/test_selection.py) check that the line a change breaks in another file still reaches the reviewer. Measure it yourself with [`tools/measure_tokens.py`](../tools/measure_tokens.py), and see your own numbers with `peerless savings`.

## Speed of the local check

`peerless status` on one Apple silicon Mac, a new process each time, five runs, no model call:

| Files in the folder | Changed | Median | Range | Memory |
| --- | --- | --- | --- | --- |
| 20 | 1 | 0.5 s | 0.5 to 0.6 s | 50 MB |
| 20,000 | 100 | 0.9 s | 0.7 to 1.3 s | 84 MB |

Most of the half second is the program starting. Measure yours with `tools/bench/status.py`.

From the finished download, the offline example took about 10 seconds and installing about 2 seconds. A review takes as long as the assistants need. The small live ones above took 20 to 40 seconds, larger files took up to three and a half minutes.
