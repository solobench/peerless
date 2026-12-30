# Guide

A few words used here. **Staged**: what you chose with `git add`, and what the next commit will contain. **Version**: exactly the staged content, named A, B, C in the order Peerless saw it. **Finding**: one reported problem, with an ID such as `F-c90b3c`. **Check**: a command of yours, such as your tests. **Working files**: what is on screen, staged or not. **Gemini** is Google's AI, and **Antigravity** is the program it runs in. Peerless takes both names.

Every command works in a terminal. In Claude Code, Codex and Antigravity you can say the same in plain words. Add `--json` for scripts.

## Ask, discuss, or have files read

In your assistant, say it: "Ask Codex if this is right", "Ask both and let them discuss it", or "Let Codex read these logs and tell me what failed". In Terminal:

```sh
peerless talk "Do old links stop working at the deadline?" --with codex,gemini --files invites/expiry.py --discuss
peerless talk "I changed it. Is it right now?" --more
peerless talk "Which test failed first, and why?" --read --with codex --files report.txt
peerless talk
```

The first asks both. They answer alone, then read each other once. When both already say the same, that second round is skipped. The second continues. It sends the conversation and the lines they pointed at, not the whole file. The third lets one assistant read long files for you. The last shows the conversation again and sends nothing.

`--files` takes whole files or parts, such as `app.py:10-80`. A file you name in the question is sent too. All files of one message can be about 45,000 tokens. Lines that look private are hidden, and files such as `.env` or files Git ignores are refused.

**It starts new each time.** The assistant you ask does not know your other chats, even if it is the same one. Do not ask what it did before. Let the original chat write `HANDOFF.md` in the folder: Peerless sends it along when a question is about earlier work.

**Which model answers.** Simple questions go to the everyday models. Hard ones, such as architecture, security or a tricky bug, go to the best model of each assistant. Peerless says so before it sends. Write "use the best model" in a question to get it every time.

**What it saves.** A second assistant always uses tokens of its own. `--read` saves tokens for the assistant you work in, because the files never enter it. It does not make the total smaller: each message also carries what the other assistant's own program adds, in our test about 4,400 tokens for Codex and 12,600 for Gemini. Below about 3,000 tokens of files it refuses, because reading them directly costs less.

An answer is an opinion, not a check. `peerless status` does not change because of it. Cited lines are looked up in your files before you see them, and lines the assistant was never shown are removed.

## Stop an unreviewed commit

```sh
peerless check
```

It is local, quick and changes nothing. The exit code says why:

| Code | Meaning |
| --- | --- |
| 0 | this exact version was reviewed, and every required check passed |
| 1 | Peerless could not look, for example outside a Git repository |
| 2 | the command was typed wrong |
| 3 | an older version was reviewed |
| 4 | not finished: an answer, a recheck or a test is missing |
| 5 | changes were requested, or a check fails |
| 6 | you accepted this version yourself with `peerless waive --reason "..."` |
| 8 | nothing is staged |

If a command you only tried fails, it counts too. Set it aside with `peerless test "the command" --set-aside "why"`. Status, check and receipts keep showing that you did.

Without any assistant, `peerless check --tests-only` also exits with 0 when your tests pass on exactly this version and nothing else is open.

**Some files are not sent to reviewers, and then the review stays unfinished (code 4).** Names such as `auth.py`, `package-lock.json` or `.gitignore` are withheld, and types such as `.svg` or `go.mod` are not read as text. `peerless allow app/auth.py` lets reviews of this folder read that file, with recognised secrets removed. Run your tests again after that. Files made for credentials, such as `.env`, stay closed. You can also look at the file yourself and use `peerless waive --reason "..."`. Your tests always see every staged file.

To use it in a Git hook, create `.git/hooks/pre-commit` and make it executable with `chmod +x .git/hooks/pre-commit`. Peerless never adds a hook for you.

```sh
#!/bin/sh
"$HOME/.peerless/bin/peerless" check || exit 1
```

The hook also checks `git commit -a` and `git commit FILE`. It stops a version you waived, too (code 6). Without an assistant, use `check --tests-only` in it. To skip it once: `git commit --no-verify`.

## Test what is staged

```sh
peerless test ".venv/bin/python -m pytest -q" --with .venv --save unit
peerless test "npm test" --with node_modules --save unit
peerless test "make test" --save unit
```

Use the one that fits. The command runs on a private copy of the staged files, without network. Folders that Git ignores, such as `node_modules` or `.venv`, are not in that copy: add them with `--with`. For a virtual environment, name its Python as shown. An activated one is not used. Try a command first and add `--save` when it works. Saving another command under the same name replaces it. A test cannot read your home folder, except for common developer tools. If yours needs a tool that lives elsewhere there, name its folder once with `--read`. Python, Node and Make were tried. Rust and Go should work when their packages are already downloaded, but nobody has tried them yet. `--save` makes it a required check of this folder. `--scope working` runs it on the files on screen. The two results are kept apart.

## Review, then keep going

```sh
peerless review --with codex,gemini
peerless findings
peerless recheck
```

`review` shows the files, size, destination and number of calls first. After a fix, `findings` answers three separate questions for each issue: does it still happen, did someone independent confirm the fix, and is the review complete. `recheck` asks about the earlier issues only, and says that this is not a full review.

From the second round on you see what changed: new, still there, came back, closed, or not looked at. When another round would only repeat the last one, Peerless says so and suggests a test instead. `--anyway` asks regardless.

## See what it costs

The preview of `peerless review` says which assistant and model were picked and why, and how much each reviewer gets, next to the size of the changed files in full. The model follows the wording of your request, not the size of the change: an everyday model for an ordinary request, the strongest one when the request reads as high-impact. You can always choose with `--with`, `--model` and `--effort`.

```sh
peerless savings
peerless savings --days 7
```

This looks back over the reviews of this folder: tokens sent, the size of the whole changed files, and what each provider reported. The numbers are estimates, at three bytes per token. Peerless's own instructions and every later round count as sent, while the whole files are counted without any, so the real saving can be larger than shown. When nothing was saved, it says so. Nothing is sent anywhere.

## Settle a disagreement

```sh
peerless settle F-c90b3c "python check_deadline.py"
```

The check runs on the version with the issue and on yours. It only counts when it fails on one and passes on the other. If no test can decide, `peerless challenge F-c90b3c` has someone check the claim who did not make it.

## Let another assistant build

```sh
peerless build start --task "Refuse invitations exactly at the deadline" --builder codex --files invites --check unit
peerless build check B-0db70206
peerless build inspect B-0db70206 --with gemini
peerless build diff B-0db70206
peerless build apply B-0db70206
```

`start` prints the ID of the build. Use yours in place of `B-0db70206`. The builder works on a private copy and may change only the files you named. Whoever built it cannot inspect it. Large builds can take longer than the standard three minutes: `peerless setup --wait 600` allows 600 seconds. `apply` writes the files, refuses if yours changed in the meantime, and stages nothing. `peerless build undo B-0db70206` takes it back.

For larger work, write the plan first. `peerless plan new --title "..." --goal "..."` writes `PLAN.md` in your project. Fill in every section, then `peerless plan review` and `peerless plan approve`. Approval counts for that exact text. One changed character withdraws it. `peerless plan review --about "..."` adds your own question, or your answer to an earlier objection. Research is done by you or your assistant. The plan lists the sources.

## Continue in another assistant

```sh
peerless handoff --to codex
```

Then say "Continue the Peerless task in this folder" in Codex. It receives the open findings, the versions and the next step. It does not receive your chat or your private notes. One assistant coordinates at a time.

## Watch and replay

```sh
peerless live
peerless replay
```

`live` opens a page on this computer only. It shows who saw which version, the lines, the open issues, your checks and what is still missing. `live --text` prints the same in the terminal until you press Ctrl+C, or once with `--once`.

![The local page: a staged line, the finding about it, and what is still missing](media/page.png)

*The offline example. The reviewers in it are simulated.*

From the page you can also ask for a review, run your checks, plan, build, hand over and more. Each of these first shows what would be sent, written or run. One preview allows one action, for 60 seconds, and only while your files and the task stay as they were.

| In the page | What it does |
| --- | --- |
| Choose a finding | Keeps the line in place and shows who said what about which version, and which test would settle it |
| Replay, then *Inspect* | Shows what was known at that moment next to what is known now. It is read only |
| Evidence, *What does it affect?* | Names what expires if a file changes. If a connection is not certain, the list gets longer, not shorter |
| Builds, *Side by side* | The same file of two builds, scrolled together, with the lines they share |
| *Ask about this change* | One answer, or two that do not see each other. It never counts as a review |

`Cmd K` lists every action. `replay` plays back what was recorded and calls nobody.

To see every screen with invented people and answers, open *Guide*, then *Watch the scripted example*.

## Compare solutions

```sh
peerless branch other-fix --patch other-fix.diff
peerless compare B-0db70206 B-71c2aa90 --check unit
```

`branch` prints the ID of the new copy. Use it in place of the examples. Each alternative is a private copy with one change. The same checks run on the unchanged version and on each alternative, so a check that passes everywhere is visible as such.

## Take the result with you

```sh
peerless receipt export --out receipt.json
peerless receipt verify receipt.json --commit HEAD
```

The receipt contains no code. Verification says whether a commit holds the reviewed version. An imported receipt from someone else is shown as advice, never as your approval.
