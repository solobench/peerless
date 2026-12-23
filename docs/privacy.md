# What leaves your computer

## Nothing, until you ask an assistant something

`demo`, `status`, `check`, `test`, `findings`, `settle`, `trace`, `receipt`, `live`, `replay` and `setup` make no network request. Two options do: `setup --probe` asks that assistant's program whether it is signed in, and `demo --with` sends the sample project to the assistant you name. What sends something from your project is `review`, `recheck`, `challenge`, `ask`, `followup`, `plan review`, `build start` and `build inspect`, and the same actions in the local page or from your assistant. Peerless has no server, no account and no usage statistics.

## When you ask a question

`peerless talk` sends your question, the files or lines you name, up to eight earlier messages of the same conversation, and a few lines around those already pointed at. In Terminal it shows the files and the size first and waits for a yes. Inside an assistant, asking is your yes, and the assistant may choose which files the question needs. In a discussion each one also gets the other's answer.

Conversations are stored on this Mac, readable by your user only, with recognised secrets replaced. `peerless forget` deletes those of a folder.

## When you do ask

In a terminal you see this first, and it waits for your yes:

```console
Nothing has been sent yet
Scope: staged changes in this folder. The working copy is not sent
  modified  invites/expiry.py  (1 changed line)

  Codex   gpt-6.2-sol  about 2,192 tokens
          why: installed here; its everyday model, for an ordinary request, medium effort
  Gemini  gemini-4-neon-medium  about 2,190 tokens
          why: installed here; its everyday model, for an ordinary request, medium effort
Goes to: Codex (OpenAI) and Gemini (Google). Planned calls: 2, at most 5. Cost: uses your
existing subscription or plan for each assistant, price unknown
Protection: each reviewer runs without tools, files or shell. It gets your question, lines
from the files above and from related files, some other file paths of this folder, and open
findings. Recognised secrets are replaced. What the provider keeps is up to the provider
Size: about 2,192 tokens each, instructions included. The changed files in full would be
about 37, so nothing is saved this time. Estimates.

Next  type y to send this, or press Enter to send nothing
```

If the files change between the preview and your yes, you get a new preview.

In an assistant, asking for a review is your yes for that review. The answer names who received what. To see it before, run `peerless review` in a terminal. A build always shows what it would do and waits.

| Sent | Not sent |
| --- | --- |
| your question or request, and what you say the change is for | your chat, unless your assistant puts part of it in the request |
| changed lines, the old lines they replace, and lines from related files, also unchanged ones. A small file can go whole | files outside the opened folder |
| paths inside the opened folder, also of some files whose text is not sent | credential files such as `.env`, keys and `.npmrc`, even if you allow the path |
| open findings, unless the review is blind. In a follow-up or later round, also earlier answers, check results and your assistant's own assessment | lines the filter recognises as secrets, email addresses or home folder paths. They are replaced. The filter can miss things |
| files, images and video frames you name | Git author names and emails |
| for a build: whole files up to about 30 KB, and for a repair the problems and the end of failing check output | |
| for ongoing work with another assistant (`work_turn`): saved notes that fit the task | |
| only if you ask for project memory: recent commit messages, activity and handoff notes, names of uncommitted files outside the review, and with `full` also notes and decisions | |

A review of working changes or of the whole project, and a build, can include uncommitted and untracked files, with their names and text. A review of staged changes does not.

Before 6.0.1, recent commit messages, names of uncommitted files and open handoff notes went along with every review that was not blind, and this page did not say so. That was wrong. Now commit messages and handoff notes are sent only when you ask for project memory. Before 6.0.1 a blind review with two reviewers could also have a second round, in which each saw what the other had said. Now it has one round.

The assistant you work in sees everything Peerless answers there, including notes, findings and the last lines of a saved check that failed. Each assistant's own program may also send its provider sign-in and system details, such as its working folder, whose path contains your user name. Before the first preview, Peerless may ask that program which models it offers. Nothing from your project is sent for that.

In a blind review no reviewer is told what another one said.

The local page loads nothing from the internet and keeps nothing about your project in the browser, only the key of the page itself. The scripted example also remembers its own place there.

The models shown above are what those assistants offered on one computer. Yours may differ.

## Your own rules

- Leave files out: `exclude` in `~/.peerless/config.json`, for example `["clients/**"]`.
- A path is withheld because of its name, such as `accounts/`, and you want it reviewed: `peerless allow accounts/`.
- See every rule in effect, strictest first: `peerless limits`.

## What stays on your computer

Findings, versions and results are kept for 30 days in `~/Library/Application Support/Peerless`, readable only by your user. `peerless forget` deletes those of one folder. With history off in `peerless setup`, nothing is kept after a command ends, and a task cannot be continued later.

The assistants have their own records and their own terms. Peerless cannot change or delete those.
