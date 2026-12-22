# Changelog

## 6.0.1

- **Fixed:** Ctrl+C while Peerless was loading or preparing printed a Python error. It now ends with one plain sentence and code 130, and cancels a review that had started.
- **Fixed:** on a very busy Mac a healthy review could be declared stopped, because it had only 45 seconds to start or check in. It now has minutes, and keeps checking in when its records are busy for a moment. A review that really crashed is noticed after two to three minutes instead.
- **Fixed, please read:** every review that was not blind also sent recent commit messages, names of uncommitted files and open handoff notes, and the preview did not say so. They are now sent only when you ask for project memory. And a blind review with two reviewers could have a second round, in which each saw the other's answer. It now has one round, and "blind review" in a request also leaves out open findings.
- **Fewer tokens for the same change.** A file that only imports the changed one, without using what changed, is no longer sent along. You and the reviewer are told how many were left out. The size in the preview is now an estimate of the very text that is sent. Before, it could name several times too much. For small files Peerless still sends more than the files.
- **Which assistant, and why.** The preview says why each assistant and model was picked. `peerless savings` shows what was sent, next to the size of the whole changed files.
- **Confirmed problems first.** Findings that a failing check shows, or that two companies' assistants reported separately, come before the rest. A serious one is never cut from the list.
- **Fixed:** an interrupted start or a crashed review no longer blocks the folder, Ctrl+C on `peerless ask` really stops the review, and Ctrl+C while installing puts your assistants' settings and the earlier version back.
- **Fixed:** two different problems on the same line were shown as one. A staged picture was called "nothing is staged". `peerless forget` left behind file and function names noted by a preview.
- **Fewer dead ends.** A mistyped command, a test command without quotes, nothing staged, and saying no to a review now each name the next step. A command you only tried can be set aside with a reason, and that stays visible. `peerless forget` asks first in a terminal.
- **One line to try, one line to install.** `get.sh` picks the right download and checks its published sum before anything runs.
- **A website** where you can use the workspace with a scripted example before you install anything.
- A new README and new pictures, also for phones and dark mode.

## 6.0.0

First public release.

**New**
- **The staged version is what counts.** Reviews, tests and the decision use the bytes in Git's index, also when the file on screen differs, in a subfolder, and for part of a file.
- **One decision everywhere.** Terminal, assistants, local page, JSON and receipts use the same rules. Who answered, for which version, and what the checks showed stay separate.
- **Findings survive edits.** Each issue keeps its identity when lines move. A fix stays "needs a recheck" until someone other than its author confirms it. From the second round on you see what changed, and when another round would not help.
- **Plans and builds.** Another assistant works in a private copy, may touch only the files you named, and is inspected by someone else. Apply refuses if your files changed, and can be undone.
- **Continue elsewhere.** Hand a task to another assistant with its findings and versions, without your chat or private notes.
- **Local page.** `peerless live` shows the whole task: lines, findings, checks, builds, evidence and receipt. You can look back at what was known at any moment, follow one claim from a sentence to the test that settles it, and start reviews, checks and builds, each after a preview.
- **More ways to decide.** One test that settles a disagreement, private alternatives with the same checks, picture comparison, a proof list per requirement, receipts without code, and your own local reviewer program.
- **Easier start.** An offline example, a download that needs no Python, three commands to know, and full removal.

**Safer**
- Inside a larger repository, commit messages and IDs of other folders are never read, and work in a neighbouring folder does not change a review.
- Blind reviews no longer receive earlier check results.
- A build writes only the exact content that was judged, never through a link, and never over something you typed in the meantime. Undo restores only what was written.
- Git has to hold still while a version is read. If it keeps changing, Peerless says so instead of mixing two states.
- Notes about files that are now ignored by Git, or that belong to a nested repository, are withheld.
- The newest answers count in very long tasks too.
- A change to a file that many others import can be reviewed. Every changed line goes along, related places only while there is room, and what was left out is named.

**Coming from 5.x**
- Run the installer. Your notes, history and settings stay. `peerless rollback` returns to 5.3.0, which does not have the stricter folder rules.
- All earlier tools and commands still work.
- The preferences added in 6.0 are in their own file, so 5.3.0 can still read `config.json`.

**Experimental and off:** `peerless learn`, see [docs/learning.md](docs/learning.md). It never changes a review.

## Before 6.0

Versions 5.0 to 5.3 were used privately and were not published.
