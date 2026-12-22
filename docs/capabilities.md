# What was tested, and how

Version 6.0.1, December 2026. Compared with 6.0.0 it also changes what is sent, how related files are chosen, blind reviews, the preview, the order of findings, the installer and what Ctrl+C does. New around it: the one-line installer, the website and the README. The live results are from 6.0.0 and were not repeated, so those changes were tested offline only. Three kinds of evidence, kept apart:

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

## Speed of the local check

`peerless status` on one Apple silicon Mac, a new process each time, five runs, no model call:

| Files in the folder | Changed | Median | Range | Memory |
| --- | --- | --- | --- | --- |
| 20 | 1 | 0.5 s | 0.5 to 0.6 s | 50 MB |
| 20,000 | 100 | 0.9 s | 0.7 to 1.3 s | 84 MB |

Most of the half second is the program starting. Measure yours with `tools/bench/status.py`.

From the finished download, the offline example took about 10 seconds and installing about 2 seconds. A review takes as long as the assistants need. The small live ones above took 20 to 40 seconds, larger files took up to three and a half minutes.
