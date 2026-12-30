# Changelog

## 6.2.3

**No more questions to an assistant that cannot remember.** `peerless talk` starts a new Claude, Codex or Gemini each time. It does not know your other chats. Assistants were not told that, and kept asking "what have you done so far?", which used tokens for "I lack the original session".

- Such a question now stops before it is sent, and says where the answer is: the Git history, or a note from the original chat.
- If the folder has a `HANDOFF.md`, it is sent along with such a question, and Peerless says so and how old it is.
- An answer or question written as one paragraph of more than 1,600 characters was hidden completely. Now it is shown. A paragraph with something private in it still stays hidden.
- In a conversation, the newest answers now travel whole. Before, everything after 1,200 characters was cut without a word.

## 6.2.2

**Hard questions go to the best models.** `peerless talk` sent every question to the everyday models, however hard it was. Now the question decides. Architecture, security, root causes, tricky bugs and similar topics go to the strongest model of each assistant. Simple questions stay on the everyday ones and cost less.

- Peerless says so before it sends. A follow-up in a hard conversation stays with the best models.
- To get them for any question, write "use the best model" in it.
- Asking Claude from inside Claude now says plainly what to do. The old message named an option that does not exist here.

## 6.2.1

**A slow first start no longer looks like a missing program.** On a busy Mac the first start of Claude Code took 15 seconds. Peerless waited 6, and said once that Claude was missing. Now it waits up to 30 seconds, for all three programs. If that is not enough, it says that the program did not answer in time.

## 6.2.0

**The newest models, without waiting for a Peerless update.** The versions of the Codex and Gemini models were written into Peerless. Now it asks each program what it offers and uses the newest of each kind.

- `peerless models` shows in plain words which model would be used for hard work, everyday work and reading.
- If the Claude app has a newer Claude Code than the one in Terminal, Peerless uses the newer one, so new Claude models are found.
- Hard work now goes to Gemini Carbon, which Google calls its strongest, when your plan has it. It uses more of your Gemini allowance than Neon. To stay with Neon, put `{"antigravity": {"complex": "neon"}}` in `~/.peerless/models.json`.
- Models that are hidden, retired or need extra credits are never chosen.
- An exact name in `~/.peerless/models.json` still wins.

## 6.1.1

**Updating from 6.0 works again.** The update to 6.1.0 stopped with "peerless name collision" when Antigravity (Gemini) was connected. The older version stayed in place and working. New installs were not affected.

- An update also stopped when the Codex app had written its settings file again without our comment lines, or when a Peerless tool had been approved there. Both are recognised now, and what you chose in that file stays.
- Uninstalling removes our part from such a file too, and nothing else. An entry of another program with the same name is left alone.

## 6.1.0

**Your assistants can talk now.** Until this version they could only review: each one filled in a fixed form. Now you can ask a plain question and get a plain answer.

- `peerless talk "your question" --with codex,gemini` asks one or both. With `--discuss` they answer first, each alone, and then answer each other. If they already agree, that second round is skipped and costs nothing. `--more` continues. Inside an assistant, just say "ask Codex and Gemini, and let them discuss it".
- `--read` lets another assistant read long files. Yours gets a short answer with the exact lines and never loads the files. When the files are so short that this would cost more, nothing is sent and it says so.
- After each answer it says how many tokens the others used, and after `--read` how many stayed out of your own assistant. A second assistant always uses tokens of its own.
- A later message carries the conversation and the lines already pointed at, not the files again.
- An answer is an opinion. It never marks a change as reviewed or checked.
- `peerless demo` shows a conversation. The longer example about staged files is now `peerless demo --staged`.
- Conversations are stored on your Mac only, readable by you only. `peerless forget` deletes them, and they expire with the other records.

## 6.0.3

**Peerless has a new address:** https://github.com/solobench/peerless. The program works as in 6.0.2. Only the addresses in it are new.

- If you installed an earlier version, run the install line from the new address once. Your settings and records stay.
- The older downloads are not offered at the new address. The history of the code is complete there.

## 6.0.2

**If you used 6.0.0 or 6.0.1, please read this.** It could say "Reviewed and checked" when that was not true. Results of those versions no longer count, so your next `peerless check` asks for a new review.

**It called a review finished although**
- a changed file was never sent, because it was not UTF-8 text or was too large. With `--scope working`, changed private files were not mentioned either.
- only part of a long deletion was sent. Every removed line is now sent, as far as there is room, and the rest is counted as missing.
- every reviewer answered "no opinion".
- no test had run. The headline said "and checked" anyway. It now says that no test was run.
- an optional test had failed and a later run ended differently.
- only the permissions or line endings of a file had changed, or a large file was renamed, and the reviewer was not told.
- you checked working files (`--scope working`) and a link pointed to another file than during the test.
- you ran `peerless check` as a Git hook and used `git commit -a` or `git commit FILE`. Git commits other content then, and Peerless looked at the usual index. **If you use the hook, please update.**

**It did not always test exactly what was staged.** Files whose names keep them from reviewers, such as `auth.py`, `.gitignore` or anything called `session`, were missing from the private copy, so tests that need them failed. They are there now, and so are links inside the folder. Reviewers still never get these files. Private builds and comparisons still leave them out.

**Also wrong**
- With `--with node_modules` a passing test never counted as proof. Folders that Git ignores no longer spoil a result. Files you may have forgotten to stage still do.
- Two different bugs in one answer could be shown as one.
- Another target of a staged link, or another content of a private file, did not count as a new version.
- A change of permissions only could not be reviewed and did not say why. Reviewers are now told about permissions.
- `--set-aside` could miss a failed run, and results under a task name longer than 60 characters were not found again.

**Safer**
- **A test command could read most of your home folder**, although not send it anywhere. The home folder is now closed, except for common developer tools and what you name with `peerless test --read FOLDER`. Keychain, clipboard and app settings are closed too, and a test can no longer stop other programs. [What a test can still see](SECURITY.md#what-does-not). If a test of yours needs more, Peerless says so and names that option.
- More kinds of passwords and keys are recognised, such as `DB_PASS=` and `sk_live_`.
- Text in your project can no longer imitate the end of its block in a request.
- The install line also compares the download with a sum in the script itself.

**Easier to start**
- `peerless review` asks only assistants that are installed and signed in, says who is not and how to sign in, and reports only those it really reached.
- Without any assistant, passing tests are shown as such, and `peerless check --tests-only` works in a hook.
- A failed test says what is probably missing: `--with node_modules`, your virtual environment or a folder in your home folder. Lines with a home path are shown with `~` and not hidden whole.
- Saving a corrected command under the same name replaces the old one. It used to block the task until you deleted its records.
- `--with` also works for a folder of which some files are staged. Such a run counts as mixed, because it is not only what Git will commit.
- `peerless check --tests-only` can pass when only pictures or other non-text files are staged.
- `peerless allow` also works for files such as `.gitignore`, `go.mod` and `.svg`.
- Tests that use Git work. They used to fail inside the private copy.
- `peerless help` shows the 12 commands you need most, `peerless help --all` every one. New: `peerless update`.
- A new model setting or effort name from a provider no longer stops that provider.
- A clearer README, guide and website.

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
